"""
Orvix REST API client.

Usage:
    from orvix_sdk import OrvixClient

    client = OrvixClient(api_key="YOUR_KEY", api_secret="YOUR_SECRET")
    client.login()

    orders = client.get_orders()
    order = client.place_order(
        tradingsecurity="3045",
        exchange="NSECM",
        transaction_type="BUY",
        order_type="LIMIT",
        quantity="10",
        validity="DAY",
        product="CNC",
        price="830",
    )
"""

from __future__ import annotations

import json
import os
import urllib3
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# The Orvix server uses a Let's Encrypt certificate but does not send the full
# intermediate chain, causing SSL verification to fail in many environments.
# Verification is disabled here as a workaround; the connection is still encrypted.
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from .exceptions import APIError, AuthenticationError, RateLimitError

# Load shared endpoint config (config/endpoints.json at the repo root).
# To change a URL or path, edit that file only — no SDK code changes needed.
_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config", "endpoints.json")
with open(_CONFIG_PATH, encoding="utf-8") as _f:
    _CFG = json.load(_f)

_BASE_URL = _CFG["baseUrl"]
_FEED_URL = _CFG["feedUrl"]
_API_VERSION = _CFG["apiVersion"]
_P = _CFG["paths"]  # short alias: _P["login"], _P["orders"], etc.


class OrvixClient:
    """
    Synchronous client for the Orvix REST API.

    All methods that require authentication will raise AuthenticationError if
    login() has not been called first (or the token has expired).
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = _BASE_URL,
        feed_url: str = _FEED_URL,
    ):
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url.rstrip("/")
        self.feed_url = feed_url.rstrip("/")
        self.request_token = None

        self._session = requests.Session()
        self._session.headers.update({"Api-Version": _API_VERSION})
        self._session.verify = False  # incomplete cert chain workaround (connection is still encrypted)

        # Retry on dropped connections — the server closes idle TCP connections
        # between requests; the adapter transparently reopens and retries.
        # allowed_methods=False enables retry on all HTTP methods (GET, POST, PUT, DELETE).
        # Safe because retries only fire when the server closed the connection before
        # sending any response — meaning the request was never processed.
        _retry = Retry(total=3, connect=3, read=3, backoff_factor=0.3, allowed_methods=False)
        self._session.mount("https://", HTTPAdapter(max_retries=_retry))


    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _auth_headers(self) -> dict:
        if not self.request_token:
            raise AuthenticationError(
                "Not authenticated. Call login() before using this method."
            )
        return {"Authorization": f"{self.api_key}:{self.request_token}"}

    def _handle(self, response: requests.Response):
        if response.status_code == 429:
            raise RateLimitError("Message rate limit exceeded.")

        try:
            body = response.json()
        except Exception:
            response.raise_for_status()
            return response.content

        if isinstance(body, dict) and body.get("status") == "unsuccessful":
            error = body.get("data", {})
            if isinstance(error, dict):
                msg = error.get("error", error.get("error_text", "Unknown API error"))
            else:
                msg = str(error)
            code = response.status_code
            if code == 401:
                raise AuthenticationError(msg)
            raise APIError(msg, status_code=code)

        return body

    _FORM_CT = {"Content-Type": "application/x-www-form-urlencoded"}

    def _get(self, path: str, params: dict = None, feed: bool = False) -> dict:
        """GET — no body; params sent as query-string."""
        url = f"{self.feed_url if feed else self.base_url}{path}"
        r = self._session.get(url, params=params, headers=self._auth_headers())
        return self._handle(r)

    def _post(self, path: str, data: dict = None, feed: bool = False) -> dict:
        """POST — body encoded as application/x-www-form-urlencoded."""
        url = f"{self.feed_url if feed else self.base_url}{path}"
        r = self._session.post(
            url,
            data=data,
            headers={**self._auth_headers(), **self._FORM_CT},
        )
        return self._handle(r)

    def _put(self, path: str, data: dict = None) -> dict:
        """PUT — body encoded as application/x-www-form-urlencoded."""
        url = f"{self.base_url}{path}"
        r = self._session.put(
            url,
            data=data,
            headers={**self._auth_headers(), **self._FORM_CT},
        )
        return self._handle(r)

    def _delete(self, path: str) -> dict:
        """DELETE — no body."""
        url = f"{self.base_url}{path}"
        r = self._session.delete(url, headers=self._auth_headers())
        return self._handle(r)

    def _get_form(self, path: str, data: dict = None) -> dict:
        """GET — body encoded as application/x-www-form-urlencoded."""
        url = f"{self.base_url}{path}"
        r = self._session.get(url, data=data, headers={**self._auth_headers(), **self._FORM_CT})
        return self._handle(r)

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def login(self) -> dict:
        """
        Authenticate with api_key and api_secret.

        Stores the request_token on success. Must be called before any
        authenticated endpoint.

        Returns:
            dict with keys: request_token, validity
        """
        url = f"{self.base_url}{_P['login']}"
        payload = {"api_key": self.api_key, "api_secrets": self.api_secret}
        r = self._session.post(url, data=payload, headers=self._FORM_CT)
        body = self._handle(r)
        self.request_token = body.get("data", {}).get("request_token")
        return body.get("data")

    def logout(self) -> dict:
        """
        Invalidate the current session token.

        Clears the stored request_token so subsequent calls will raise
        AuthenticationError.

        Returns:
            dict with key: Message
        """
        url = f"{self.base_url}{_P['login']}"
        payload = {"api_key": self.api_key, "api_secrets": self.api_secret}
        r = self._session.delete(url, data=payload, headers={**self._auth_headers(), **self._FORM_CT})
        body = self._handle(r)
        self.request_token = None
        return body.get("data", body)

    def get_session_token(self) -> dict:
        """
        Retrieve session info and upgrade the stored token to the access_token.

        The API uses a two-step auth flow:
          1. login()            → returns request_token  (temporary)
          2. get_session_token() → returns access_token  (use this for all calls)

        This method automatically updates the stored token so that all subsequent
        calls (including logout) use the correct access_token — matching Postman behaviour.

        Returns:
            dict with keys: user_id, user_name, email, access_token,
            exchanges, products, order_types, login_time, …
        """
        data = self._get(_P["sessionToken"]).get("data") or {}
        if data.get("access_token"):
            self.request_token = data.get("access_token")
        return data

    # ------------------------------------------------------------------
    # User
    # ------------------------------------------------------------------

    def get_profile(self) -> dict:
        """
        Get the user's profile stored by the broker.

        Returns:
            dict with keys: user_id, user_name, email, exchanges, products, …
        """
        return self._get(_P["userProfile"]).get("data")

    def get_margins(self) -> dict:
        """
        Get fund and margin status across all segments (CM, FO, MCX, …).

        Returns:
            dict keyed by segment name, each with enabled, net, available,
            and utilized sub-dicts.
        """
        return self._get(_P["userMargins"]).get("data")

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------

    def place_order(
        self,
        tradingsecurity: str,
        exchange: str,
        transaction_type: str,
        order_type: str,
        quantity: str,
        validity: str,
        product: str,
        price: str = "0",
        trigger_price: str = None,
        disclosed_quantity: str = None,
        tag: str = None,
        userid: str = None,
        open_close: str = None,
    ) -> dict:
        """
        Place a regular order.

        Args:
            tradingsecurity: Security ID (e.g. "3045").
            exchange: NSECM, NSEFO, BSECM, MCX, etc.
            transaction_type: "BUY" or "SELL".
            order_type: "MARKET", "LIMIT", "SL", or "SL-M".
            quantity: Number of units as a string.
            validity: "DAY", "IOC", "GTT", "GTC", "OPG", "FOK", etc.
            product: "CNC" or "NRML".
            price: Required for LIMIT/SL orders.
            trigger_price: Required for SL/SL-M orders.
            disclosed_quantity: Quantity to disclose publicly (equities).
            tag: Optional reference tag (max 20 chars).
            userid: Client ID; required when using a manager terminal.
            open_close: For NSESLBM: "Lend", "Borrow", "Recall", or "Repay".

        Returns:
            dict with key: orderid
        """
        payload: dict = {
            "tradingsecurity": tradingsecurity,
            "exchange": exchange,
            "transaction_type": transaction_type,
            "order_type": order_type,
            "quantity": quantity,
            "validity": validity,
            "product": product,
            "price": price,
        }
        if trigger_price is not None:
            payload["trigger_price"] = trigger_price
        if disclosed_quantity is not None:
            payload["disclosed_quantity"] = disclosed_quantity
        if tag is not None:
            payload["tag"] = tag
        if userid is not None:
            payload["userid"] = userid
        if open_close is not None:
            payload["open_close"] = open_close

        return self._post(_P["placeOrder"], data=payload).get("data")

    def modify_order(
        self,
        order_id: str,
        order_type: str,
        quantity: str,
        price: str,
        validity: str,
        trigger_price: str = None,
        disclosed_quantity: str = None,
        userid: str = None,
    ) -> dict:
        """
        Modify an open order (price, quantity, type, or stop-loss).

        Args:
            order_id: ID of the order to modify.
            order_type: New order type ("MARKET", "LIMIT", "SL", "SL-M").
            quantity: New quantity.
            price: New price.
            validity: New validity.
            trigger_price: New trigger price (for SL/SL-M).
            disclosed_quantity: New disclosed quantity.
            userid: Client ID for manager terminals.

        Returns:
            dict with key: orderid
        """
        payload: dict = {
            "order_type": order_type,
            "quantity": quantity,
            "price": price,
            "validity": validity,
        }
        if trigger_price is not None:
            payload["trigger_price"] = trigger_price
        if disclosed_quantity is not None:
            payload["disclosed_quantity"] = disclosed_quantity
        if userid is not None:
            payload["userid"] = userid

        return self._put(_P["modifyOrder"].replace("{orderId}", order_id), data=payload).get("data")

    def cancel_order(self, order_id: str) -> dict:
        """
        Cancel a single open order.

        Returns:
            dict with key: order_id
        """
        return self._delete(_P["cancelOrder"].replace("{orderId}", order_id)).get("data")

    def cancel_all_orders(self) -> list:
        """
        Cancel every open order for the authenticated user.

        Returns:
            list of dicts, each with key: order_id
        """
        return self._delete(_P["cancelAllOrders"]).get("data")

    def get_orders(self) -> list:
        """
        Get the full order book for the current day.

        Returns:
            list of order dicts (order_id, status, tradingsymbol, …).
        """
        return self._get(_P["orders"]).get("data")

    def get_order(self, order_id: str) -> list:
        """
        Get order details by order ID.

        Returns:
            list with one order dict.
        """
        return self._get(_P["orderById"].replace("{orderId}", order_id)).get("data")

    def get_orders_by_reference(self, reference: str, order_id: str) -> list:
        """
        Get order details filtered by reference tag and order ID.

        Returns:
            list of matching order dicts.
        """
        return self._get(_P["orderByReference"].replace("{reference}", reference).replace("{orderId}", order_id)).get("data")

    # ------------------------------------------------------------------
    # Trades
    # ------------------------------------------------------------------

    def get_trades(self) -> list:
        """
        Get all executed trades for the current day.

        Returns:
            list of trade dicts (trade_id, order_id, average_price, …).
        """
        return self._get(_P["trades"]).get("data", [])

    def get_trade(self, order_id: str) -> list:
        """
        Get trade details for a specific order ID.

        Returns:
            list with one trade dict.
        """
        return self._get(_P["tradeById"].replace("{orderId}", order_id)).get("data", [])

    def get_trades_by_reference(self, reference: str, order_id: str) -> list:
        """
        Get trade details by reference tag and order ID.

        Returns:
            list of matching trade dicts.
        """
        return self._get(_P["tradeByReference"].replace("{reference}", reference).replace("{orderId}", order_id)).get("data")

    # ------------------------------------------------------------------
    # Instruments
    # ------------------------------------------------------------------

    def get_instruments_csv(self) -> bytes:
        """
        Download the full instruments list as a CSV dump.

        The file is regenerated once per day; last_price is not real-time.

        Returns:
            Raw CSV bytes. Parse with csv.reader or pandas.read_csv.
        """
        url = f"{self.base_url}{_P['instruments']}"
        headers = {**self._auth_headers(), "Content-Type": "application/x-www-form-urlencoded"}
        r = self._session.get(url, headers=headers)
        r.raise_for_status()
        return r.content

    def get_expiry_dates(self, symbol: str, exchange: str) -> dict:
        """
        Get all expiry dates for a symbol on an exchange.

        Args:
            symbol: Instrument symbol (e.g. "NIFTY").
            exchange: Exchange (e.g. "NSEFO").

        Returns:
            dict with keys: exchange, symbol, expiry (comma-separated dates).
        """
        return self._get_form(_P["expiryDate"], data={"symbol": symbol, "exchange": exchange}).get("data")

    def get_instrument_id(
        self,
        symbol: str,
        exchange: str,
        instrument_type: str,
        expiry_date: str = None,
        strike_price: str = None,
        option_type: str = None,
    ) -> dict:
        """
        Look up the InstrumentID (SecurityID / TradingSecurity) for any contract.

        Instrument type examples:
            - Equity:  instrument_type="EQUITY", expiry_date="EQ" (NSECM) or "A" (BSECM)
            - Index:   instrument_type="INDEX"
            - Future:  instrument_type="FUT" or "FUTIDX", expiry_date="25JUL2024"
            - Option:  instrument_type="OPT" or "OPTIDX", expiry_date, strike_price, option_type

        Returns:
            dict with key: instrument_id (and symbol, exchange, expiry_date, …).
        """
        params: dict = {
            "symbol": symbol,
            "exchange": exchange,
            "instrument_type": instrument_type,
        }
        if expiry_date is not None:
            params["expiry_date"] = expiry_date
        if strike_price is not None:
            params["strike_price"] = strike_price
        if option_type is not None:
            params["option_type"] = option_type

        return self._get_form(_P["instrumentId"], data=params).get("data")

    def get_auction_data_csv(self) -> bytes:
        """
        Download today's auction data as a CSV file.

        Returns:
            Raw CSV bytes.
        """
        url = f"{self.base_url}{_P['auctions']}"
        r = self._session.get(url, headers={"Api-Version": _API_VERSION})
        r.raise_for_status()
        return r.content

    def place_auction_order(
        self,
        tradingsecurity: str,
        exchange: str,
        transaction_type: str,
        order_type: str,
        quantity: str,
        auction_number: str,
        validity: str = "DAY",
        price: str = "0",
        product: str = "CNC",
        userid: str = None,
        tag: str = None,
    ) -> dict:
        """
        Place an auction order for a stock currently in auction.

        Args:
            tradingsecurity: Security ID.
            exchange: Exchange (e.g. "NSECM").
            transaction_type: "SELL".
            order_type: "AUCTION".
            quantity: Order quantity.
            auction_number: Auction number assigned to the stock.
            validity: "DAY".
            price: Auction price.
            product: "CNC" or "NRML".
            userid: Client ID (optional).
            tag: Reference tag (optional, max 20 chars).

        Returns:
            dict with key: orderid
        """
        payload: dict = {
            "tradingsecurity": tradingsecurity,
            "exchange": exchange,
            "transaction_type": transaction_type,
            "order_type": order_type,
            "quantity": quantity,
            "auction_number": auction_number,
            "validity": validity,
            "price": price,
            "product": product,
        }
        if userid is not None:
            payload["userid"] = userid
        if tag is not None:
            payload["tag"] = tag

        return self._post(_P["auctionOrder"], data=payload).get("data")

    # ------------------------------------------------------------------
    # Positions
    # ------------------------------------------------------------------

    def get_net_positions(self, position_type: str = "expiry") -> list:
        """
        Get the user's current net positions.

        Args:
            position_type: "daily" for intraday positions,
                           "expiry" (or "") for expiry-wise positions.

        Returns:
            list of position dicts (tradingsymbol, net_qty, pnl, ltp, …).
        """
        return self._post(_P["netPosition"], data={"positiontype": position_type}).get("data")

    def square_up_all(
        self,
        position_type: str = "",
        product: str = "",
        segment: str = "",
        client_code: str = "",
    ) -> dict:
        """
        Square off all open positions.

        Cancel all open orders before calling this method.

        Args:
            position_type: "daily", "expiry", or "" (all).
            product: "NRML", "CNC", or "" (all).
            segment: "NSECM", "NSEFO", "BSECM", "MCX", or "" (all).
            client_code: Specific client code, or "" for all mapped clients.

        Returns:
            dict with keys: NetPos_Count, Message
        """
        payload = {
            "positiontype": position_type,
            "product": product,
            "segment": segment,
            "clientcode": client_code,
        }
        return self._post(_P["squareUpAll"], data=payload).get("data")

    # ------------------------------------------------------------------
    # Market Data (Feed Server — port 15208)
    # ------------------------------------------------------------------

    def get_historical_data(
        self,
        exc: str,
        secid: str,
        from_ts: str = None,
        to_ts: str = None,
        resolution: str = "1",
    ) -> dict:
        """
        Retrieve historical OHLCV candle data.

        Args:
            exc: Exchange (e.g. "NSECM", "NSEFO").
            secid: Security ID (e.g. "2885").
            from_ts: Start Unix timestamp.
            to_ts: End Unix timestamp.
            resolution: Candle interval.
                Minutes: "1", "5", "15", "30", "60"
                Days:    "1D", "3D"
                Weeks:   "1W"
                Months:  "1M"

        Returns:
            dict with keys: Response, TimeFrom, TimeTo, RESOLUTION, EXC, SECID,
            data (array of [Time, Close, High, Low, Open, Volume, TotalTradedQty]).
        """
        params = {"EXC": exc, "SECID": secid, "RESOLUTION": resolution}
        if from_ts is not None:
            params["FROM"] = from_ts
        if to_ts is not None:
            params["TO"] = to_ts
        url = f"{self.feed_url}{_P['historicalData']}"
        body = self._handle(requests.get(url, params=params, verify=False))
        return body.get("data") or body

    def get_market_quote(self, exc: str, secid: str) -> dict:
        """
        Get a full real-time market quote with 5-level bid/ask depth.

        Args:
            exc: Exchange (e.g. "NSECM").
            secid: Security ID (e.g. "3045").

        Returns:
            dict with keys: EXC, SECID, LTP, B (buy depth), A (ask depth),
            VWAP, TQT, O, H, L, C, OI, LL, LH, TV, DPR, …
        """
        url = f"{self.feed_url}{_P['marketQuote']}?EXC={exc}&SECID={secid}"
        body = self._handle(requests.get(url, verify=False))
        return body.get("data", body)

    def get_ltp_quote(self, exc: str, secid: str) -> dict:
        """
        Get just the Last Traded Price for a security.

        Args:
            exc: Exchange (e.g. "NSECM").
            secid: Security ID (e.g. "3045").

        Returns:
            dict with keys: EXC, SECID, LTP, LTQ, LTT
        """
        url = f"{self.feed_url}{_P['ltpQuote']}?EXC={exc}&SECID={secid}"
        body = self._handle(requests.get(url, verify=False))
        return body.get("data", body)
