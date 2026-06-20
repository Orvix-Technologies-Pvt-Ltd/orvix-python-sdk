"""
Orvix SDK — Complete Python example covering every API endpoint.

Content-Type mapping (mirroring the OpenAPI spec):
  POST /connect/login           → application/x-www-form-urlencoded
  DELETE /connect/login         → application/x-www-form-urlencoded (api_key, api_secrets in body) + Authorization header
  GET  /session/token           → no body
  GET  /user/profile            → no body
  GET  /user/margins            → no body
  POST /orders/regular          → application/x-www-form-urlencoded
  PUT  /orders/regular/{id}     → application/x-www-form-urlencoded
  DELETE /orders/regular/{id}   → no body
  DELETE /orders/cancelall      → no body
  GET  /orders                  → no body
  GET  /orders/{id}             → no body
  GET  /orders/{ref}/{id}       → no body
  GET  /trades                  → no body
  GET  /trades/{id}             → no body
  GET  /trades/{ref}/{id}       → no body
  GET  /instruments             → no body  (returns CSV bytes)
  GET  /expirydate              → form body (application/x-www-form-urlencoded)
  GET  /instrumentid            → form body (application/x-www-form-urlencoded)
  POST /netposition             → application/x-www-form-urlencoded
  POST /squareupall             → application/x-www-form-urlencoded
  POST /auctionorder            → application/x-www-form-urlencoded
  GET  /auctions                → no body  (returns CSV bytes)
  GET  /ticks                   → query-string params (feed server :15208)
  GET  /quote                   → query-string params (feed server :15208)
  GET  /quote/ltp               → query-string params (feed server :15208)

WebSocket:
  wss://:15208                  → JSON messages (Broadcast / LTP / OHLCL / Watch / Auction)
  wss://:15207                  → JSON messages (Login → Order/Trade push)
  wss://:15207/netposition      → JSON messages (Login → NETPOS push)

Set credentials in a .env file at the project root:
  ORVIX_API_KEY=your-api-key
  ORVIX_API_SECRET=your-api-secret
"""

import asyncio
import os
import sys

# Windows consoles default to cp1252 which can't render → or — characters.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from dotenv import load_dotenv

# Load .env from orvix-python-sdk/ (one level up from examples/)
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

# Allow running from both the repo root and the examples directory
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from orvix_sdk import (
    OrvixClient,
    MarketFeedClient,
    InteractiveWSClient,
    NetPositionWSClient,
    AuthenticationError,
    APIError,
)

API_KEY    = os.getenv("ORVIX_API_KEY")
API_SECRET = os.getenv("ORVIX_API_SECRET")

if not API_KEY or not API_SECRET:
    raise ValueError("Set ORVIX_API_KEY and ORVIX_API_SECRET in orvix-python-sdk/.env")


# =============================================================================
# Section 1 — Authentication (Login Process)
# =============================================================================

def section_auth(client: OrvixClient) -> str:
    """
    POST /connect/login   → application/x-www-form-urlencoded
      Body: api_key, api_secrets
      Returns: request_token, validity

    GET /session/token    → Authorization header only
      Returns: access_token, user_id, user_name, email, …

    DELETE /connect/login → application/x-www-form-urlencoded (api_key, api_secrets in body) + Authorization header
      Returns: Message (logged out)
    """
    print("\n" + "=" * 60)
    print("SECTION 1 — Authentication")
    print("=" * 60)

    # Step 1: Login — content-type: application/x-www-form-urlencoded
    token_info = client.login()
    print(f"[POST /connect/login] request_token={token_info.get('request_token')!r}")
    print(f"  Token valid until: {token_info.get('validity')}")

    # Step 2: Exchange the request_token for an access_token
    # The SDK automatically upgrades the stored token after this call.
    print(f"\n[GET /session/token]  ")
    session = client.get_session_token()
    print(f"\n[GET /session/token]  access_token={session.get('acess_token')!r}")
    print(f"  User: {session.get('user_id')} — {session.get('user_name')}")
    print(f"  Login time: {session.get('login_time')}")

    return session.get("access_token") or token_info.get("request_token", "")


# =============================================================================
# Section 2 — User APIs
# =============================================================================

def section_user(client: OrvixClient):
    """
    GET /user/profile  → Authorization header only (no body)
    GET /user/margins  → Authorization header only (no body)
    """
    print("\n" + "=" * 60)
    print("SECTION 2 — User APIs")
    print("=" * 60)

    # User Profile
    profile = client.get_profile()
    print(f"[GET /user/profile]")
    print(f"  User ID:   {profile.get('user_id')}")
    print(f"  Email:     {profile.get('email')}")
    print(f"  Exchanges: {profile.get('exchanges')}")
    print(f"  Products:  {profile.get('products')}")

    # User Margins
    margins = client.get_margins()
    print(f"\n[GET /user/margins]")
    for segment, info in (margins or {}).items():
        if isinstance(info, dict):
            print(f"  {segment}: net={info.get('net')}  enabled={info.get('enabled')}")


# =============================================================================
# Section 3 — Instrument Lookup
# =============================================================================

def section_instruments(client: OrvixClient):
    """
    GET /expirydate    → form body: symbol, exchange
    GET /instrumentid  → form body: symbol, exchange, instrument_type [, expiry_date, strike_price, option_type]
    GET /instruments   → Authorization header only (returns gzipped CSV bytes)
    GET /auctions      → Api-Version header only  (returns CSV bytes)
    """
    print("\n" + "=" * 60)
    print("SECTION 3 — Instrument Lookup")
    print("=" * 60)

    # --- Expiry dates ---
    exp = client.get_expiry_dates(symbol="NIFTY", exchange="NSEFO")
    print(f"[GET /expirydate  body: symbol=NIFTY exchange=NSEFO]")
    print(f"  Expiries: {exp}")

    # --- InstrumentID: Index ---
    idx = client.get_instrument_id(symbol="NIFTY", exchange="NSECM", instrument_type="INDEX")
    print(f"\n[GET /instrumentid] INDEX — NIFTY/NSECM")
    print(f"  instrument_id={idx.get('instrument_id')}")

    # --- InstrumentID: Equity ---
    # NSECM equity uses expiry_date="EQ"; BSECM uses "A"
    eq = client.get_instrument_id(
        symbol="TCS", exchange="NSECM", instrument_type="EQUITY", expiry_date="EQ"
    )
    print(f"\n[GET /instrumentid] EQUITY — TCS/NSECM")
    print(f"  instrument_id={eq.get('instrument_id')}")

    # --- InstrumentID: Option ---
    opt = client.get_instrument_id(
        symbol="NIFTY",
        exchange="NSEFO",
        instrument_type="OPTIDX",
        expiry_date="30JUN2026",
        strike_price="21000",
        option_type="PE",
    )
    print(f"\n[GET /instrumentid] OPTION — NIFTY 21000 PE / NSEFO")
    print(f"  instrument_id={opt.get('instrument_id')}")

    # --- InstrumentID: Future ---
    fut = client.get_instrument_id(
        symbol="NIFTY",
        exchange="NSEFO",
        instrument_type="FUTIDX",
        expiry_date="30JUN2026",
    )
    print(f"\n[GET /instrumentid] FUTURE — NIFTY JUN 2026 / NSEFO")
    print(f"  instrument_id={fut.get('instrument_id')}")

    # --- Instruments CSV dump ---
    csv_bytes = client.get_instruments_csv()
    out_path = "instruments_all.csv"
    with open(out_path, "wb") as f:
        f.write(csv_bytes)
    print(f"\n[GET /instruments]  Saved {len(csv_bytes):,} bytes → {out_path}")

    # --- Auction data CSV ---
    # auction_bytes = client.get_auction_data_csv()
    # out_path2 = "auctions_all.csv"
    # with open(out_path2, "wb") as f:
    #     f.write(auction_bytes)
    # print(f"\n[GET /auctions]     Saved {len(auction_bytes):,} bytes → {out_path2}")


# =============================================================================
# Section 4 — Orders
# =============================================================================

def section_orders(client: OrvixClient) -> str | None:
    """
    POST   /orders/regular         → application/x-www-form-urlencoded
    PUT    /orders/regular/{id}    → application/x-www-form-urlencoded
    DELETE /orders/regular/{id}    → no body
    DELETE /orders/cancelall       → no body
    GET    /orders                 → no body
    GET    /orders/{id}            → no body
    GET    /orders/{ref}/{id}      → no body
    """
    print("\n" + "=" * 60)
    print("SECTION 4 — Orders")
    print("=" * 60)

    # --- Place a LIMIT buy order ---
    # Content-Type: application/x-www-form-urlencoded
    result = client.place_order(
        tradingsecurity="3045",       # SBIN security ID on NSECM
        exchange="NSECM",
        transaction_type="BUY",
        order_type="LIMIT",
        quantity="10",
        validity="DAY",
        product="CNC",
        price="830",
        tag="ALLFEATURES",
    )
    order_id = result.get("orderid")
    print(f"[POST /orders/regular] LIMIT BUY — order_id={order_id}")

    # --- Place a SL order (requires trigger_price) ---
    sl_result = client.place_order(
        tradingsecurity="3045",
        exchange="NSECM",
        transaction_type="SELL",
        order_type="SL",
        quantity="5",
        validity="DAY",
        product="CNC",
        price="825",
        trigger_price="826",
        tag="ALLFEATURES",
    )
    sl_id = sl_result.get("orderid")
    print(f"[POST /orders/regular] SL SELL — order_id={sl_id}")

    # --- Place a MARKET order ---
    mkt_result = client.place_order(
        tradingsecurity="3045",
        exchange="NSECM",
        transaction_type="BUY",
        order_type="MARKET",
        quantity="1",
        validity="DAY",
        product="CNC",
    )
    mkt_id = mkt_result.get("orderid")
    print(f"[POST /orders/regular] MARKET BUY — order_id={mkt_id}")

    # --- SLBM order (Stock Lending & Borrowing Market) ---
    # Same endpoint /orders/regular, exchange=NSESLBM + open_close required
    # slbm_result = client.place_order(
    #     tradingsecurity="150013",
    #     exchange="NSESLBM",
    #     transaction_type="SELL",
    #     order_type="LIMIT",
    #     quantity="8",
    #     validity="DAY",
    #     product="NRML",
    #     price="800",
    #     open_close="Lend",
    #     userid="DAPI1",
    # )
    # print(f"[POST /orders/regular] SLBM SELL — order_id={slbm_result.get('orderid')}")

    # --- Modify the LIMIT order (quantity & price change) ---
    # Content-Type: application/x-www-form-urlencoded
    if order_id:
        mod = client.modify_order(
            order_id=order_id,
            order_type="LIMIT",
            quantity="5",
            price="835",
            validity="DAY",
        )
        print(f"\n[PUT /orders/regular/{order_id}] Modified — new order_id={mod.get('order_id')}")

        # --- Modify to MARKET ---
        mod2 = client.modify_order(
            order_id=order_id,
            order_type="MARKET",
            quantity="5",
            price="0",
            validity="DAY",
        )
        print(f"[PUT /orders/regular/{order_id}] → MARKET — new order_id={mod2.get('order_id')}")

    # --- Get all orders ---
    orders = client.get_orders() or []
    print(f"\n[GET /orders]  Total orders today: {len(orders)}")
    for o in orders[:3]:  # show first 3
        print(f"  id={o.get('order_id')} sym={o.get('tradingsymbol')} "
              f"status={o.get('status')} type={o.get('order_type')}")

    # --- Get order by ID ---
    if order_id:
        detail = client.get_order(order_id)
        print(f"\n[GET /orders/{order_id}]  status={detail[0].get('status') if detail else 'N/A'}")

    # --- Get order by reference tag ---
    ref_orders = client.get_orders_by_reference("ALLFEATURES", order_id or "0") or []
    print(f"\n[GET /orders/ALLFEATURES/{order_id}]  count={len(ref_orders)}")

    # --- Cancel the SL order ---
    if sl_id:
        try:
            cancelled = client.cancel_order(sl_id)
            print(f"\n[DELETE /orders/regular/{sl_id}]  cancelled order_id={cancelled.get('order_id')}")
        except APIError as e:
            print(f"\n[DELETE /orders/regular/{sl_id}]  {e}")

    # # --- Cancel ALL open orders ---
    # all_cancelled = client.cancel_all_orders()
    # print(f"\n[DELETE /orders/cancelall]  cancelled {len(all_cancelled) if all_cancelled else 0} order(s)")

    return mkt_id


# =============================================================================
# Section 5 — Trades
# =============================================================================

def section_trades(client: OrvixClient, order_id: str | None = None):
    """
    GET /trades              → no body
    GET /trades/{OrderID}    → no body
    GET /trades/{ref}/{id}   → no body
    """
    print("\n" + "=" * 60)
    print("SECTION 5 — Trades")
    print("=" * 60)

    # --- Get all trades ---
    trades = client.get_trades() or []
    print(f"[GET /trades]  Total trades today: {len(trades)}")
    for t in trades[:3]:
        print(f"  trade_id={t.get('trade_id')} order_id={t.get('order_id')} "
              f"sym={t.get('tradingsymbol')} price={t.get('average_price')} qty={t.get('quantity')}")

    # --- Get trade by order ID ---
    lookup_id = order_id or (trades[0].get("order_id") if trades else None)
    if lookup_id:
        trade_detail = client.get_trade(lookup_id) or []
        print(f"\n[GET /trades/{lookup_id}]  count={len(trade_detail)}")
        if trade_detail:
            t = trade_detail[0]
            print(f"  trade_id={t.get('trade_id')} price={t.get('average_price')}")

    # --- Get trades by reference ---
    if lookup_id:
        ref_trades = client.get_trades_by_reference("ALLFEATURES", lookup_id) or []
        print(f"\n[GET /trades/ALLFEATURES/{lookup_id}]  count={len(ref_trades)}")


# =============================================================================
# Section 6 — Positions & Square Up
# =============================================================================

def section_positions(client: OrvixClient):
    """
    POST /netposition  → application/x-www-form-urlencoded
      Body: positiontype (expiry | daily | expiry_s | daily_s)

    POST /squareupall  → application/x-www-form-urlencoded
      Body: positiontype, product, segment, clientcode
      NOTE: Cancel all orders before calling square_up_all.
    """
    print("\n" + "=" * 60)
    print("SECTION 6 — Net Positions & Square Up All")
    print("=" * 60)

    # --- Expiry-wise positions ---
    pos_expiry = client.get_net_positions("expiry") or []
    print(f"[POST /netposition] positiontype=expiry  count={len(pos_expiry)}")
    for p in pos_expiry[:3]:
        print(f"  {p.get('tradingsymbol')} | net_qty={p.get('net_qty')}"
              f" | ltp={p.get('ltp')} | pnl={p.get('pnl')}")

    # --- Daily positions ---
    pos_daily = client.get_net_positions("daily") or []
    print(f"\n[POST /netposition] positiontype=daily   count={len(pos_daily)}")

    # --- Square up all (COMMENTED — destructive; cancel orders first) ---
    # client.cancel_all_orders()
    # squareup = client.square_up_all(
    #     position_type="daily",
    #     product="NRML",
    #     segment="NSECM",
    #     client_code="",   # "" = all mapped clients
    # )
    # print(f"\n[POST /squareupall]  {squareup}")


# =============================================================================
# Section 7 — Auction Orders
# =============================================================================

def section_auction_orders(client: OrvixClient):
    """
    POST /auctionorder  → application/x-www-form-urlencoded
      Body: tradingsecurity, exchange, transaction_type, order_type, quantity,
            auction_number [, validity, price, product, userid, tag]
    """
    print("\n" + "=" * 60)
    print("SECTION 7 — Auction Orders")
    print("=" * 60)

    # Only stocks present in your demat account appear in auction lists.
    # Uncomment and fill in a valid auction_number from /auctions CSV.
    # result = client.place_auction_order(
    #     tradingsecurity="220",
    #     exchange="NSECM",
    #     transaction_type="SELL",
    #     order_type="AUCTION",
    #     quantity="10",
    #     auction_number="2044",
    #     validity="DAY",
    #     price="830",
    #     product="CNC",
    #     tag="AUCTION_TEST",
    # )
    # print(f"[POST /auctionorder]  order_id={result.get('orderid')}")
    print("[POST /auctionorder]  (skipped — requires a valid auction_number from /auctions CSV)")


# =============================================================================
# Section 8 — Market Data (Feed Server :15208)
# =============================================================================

def section_market_data(client: OrvixClient):
    """
    GET /ticks      → query-string: EXC, SECID, FROM, TO, RESOLUTION
                      (no auth required; served from feed server port 15208)

    GET /quote      → query-string: EXC, SECID
                      (no auth required; served from feed server port 15208)

    GET /quote/ltp  → query-string: EXC, SECID
                      (no auth required; served from feed server port 15208)
    """
    print("\n" + "=" * 60)
    print("SECTION 8 — Market Data (REST, feed server :15208)")
    print("=" * 60)

    # --- Historical OHLCV data ---
    hist = client.get_historical_data(
        exc="NSECMN",
        secid="2885",           # RELIANCE security ID
        # from_ts="1781249340",   # Unix timestamps
        # to_ts="1781249340",
        resolution="15",        # 15-minute candles
    )
    print(f"[GET /ticks]  EXC=NSECM SECID=2885 RESOLUTION=15")
    print(f"  Response={hist.get('Response')}  data={hist}")

    # --- Full market quote (5-level depth) ---
    quote = client.get_market_quote(exc="NSECM", secid="3045")  # SBIN
    print(f"\n[GET /quote]  EXC=NSECM SECID=3045 (SBIN)")
    print(f"  LTP={quote.get('LTP')}  VWAP={quote.get('VWAP')}")
    print(f"  O={quote.get('O')} H={quote.get('H')} L={quote.get('L')} C={quote.get('C')}")
    buy_depth = quote.get("B", [])
    ask_depth = quote.get("A", [])
    print(f"  Buy depth  (5-levels): {buy_depth}")
    print(f"  Ask depth  (5-levels): {ask_depth}")
    print(f"  DPR={quote.get('DPR')}  OI={quote.get('OI')}")

    # --- LTP-only quote ---
    ltp_data = client.get_ltp_quote(exc="NSECM", secid="3045")
    print(f"\n[GET /quote/ltp]  EXC=NSECM SECID=3045")
    print(f"  LTP={ltp_data.get('LTP')}  LTQ={ltp_data.get('LTQ')}  LTT={ltp_data.get('LTT')}")


# =============================================================================
# Section 9 — WebSocket: Market Feed (port 15208)
# =============================================================================

async def section_ws_market_feed():
    """
    WebSocket feed server: wss://wss.orvixtech.com:15208
    No authentication required.

    Supported message types:
      Broadcast → full 5-level depth + OHLCVWAP data, real-time
      LTP       → last traded price only
      OHLCL     → open, high, low, close, ltp
      Watch     → compact quote (LTP, LTQ, BP, BQ, SP, SQ, OI, …)
      Auction   → auction market depth (same structure as Broadcast)

    Protocol: after connection, server sends "HandShake" text.
    Client then sends a JSON subscription message.
    Server streams JSON updates (may be newline-delimited multi-message frames).
    """
    print("\n" + "=" * 60)
    print("SECTION 9 — WebSocket Market Feed (port 15208)")
    print("=" * 60)

    results = {}

    # ---- Broadcast (full depth) ----
    feed = MarketFeedClient()
    count = [0]

    def on_broadcast(data: dict):
        count[0] += 1
        results["broadcast"] = data
        if count[0] >= 2:
            asyncio.ensure_future(feed.disconnect())

    try:
        await asyncio.wait_for(feed.stream_broadcast("NSECM", "3045", on_broadcast), timeout=10)
    except (asyncio.TimeoutError, Exception):
        await feed.disconnect()

    if "broadcast" in results:
        d = results["broadcast"]
        print(f"[WS Broadcast] EXC={d.get('EXC')} SECID={d.get('SECID')}")
        print(f"  LTP={d.get('LTP')} VWAP={d.get('VWAP')} TQT={d.get('TQT')}")
    else:
        print("[WS Broadcast] No data received within timeout.")

    # ---- LTP ----
    feed2 = MarketFeedClient()
    count2 = [0]

    def on_ltp(data: dict):
        count2[0] += 1
        results["ltp"] = data
        if count2[0] >= 1:
            asyncio.ensure_future(feed2.disconnect())

    try:
        await asyncio.wait_for(feed2.stream_ltp("NSEFO", "35020", on_ltp), timeout=10)
    except (asyncio.TimeoutError, Exception):
        await feed2.disconnect()

    if "ltp" in results:
        d = results["ltp"]
        print(f"\n[WS LTP] EXC={d.get('EXC')} SECID={d.get('SECID')} LTP={d.get('LTP')}")
    else:
        print("\n[WS LTP] No data received within timeout.")

    # ---- OHLCL ----
    feed3 = MarketFeedClient()
    count3 = [0]

    def on_ohlcl(data: dict):
        count3[0] += 1
        results["ohlcl"] = data
        if count3[0] >= 1:
            asyncio.ensure_future(feed3.disconnect())

    try:
        await asyncio.wait_for(feed3.stream_ohlcl("NSEFO", "35707", on_ohlcl), timeout=10)
    except (asyncio.TimeoutError, Exception):
        await feed3.disconnect()

    if "ohlcl" in results:
        d = results["ohlcl"]
        print(f"\n[WS OHLCL] O={d.get('O')} H={d.get('H')} L={d.get('L')} "
              f"C={d.get('C')} LTP={d.get('LTP')}")
    else:
        print("\n[WS OHLCL] No data received within timeout.")

    # ---- Watch ----
    feed4 = MarketFeedClient()
    count4 = [0]

    def on_watch(data: dict):
        count4[0] += 1
        results["watch"] = data
        if count4[0] >= 1:
            asyncio.ensure_future(feed4.disconnect())

    try:
        await asyncio.wait_for(feed4.stream_watch("NSEFO", "71441", on_watch), timeout=10)
    except (asyncio.TimeoutError, Exception):
        await feed4.disconnect()

    if "watch" in results:
        d = results["watch"]
        print(f"\n[WS Watch] LTP={d.get('LTP')} BP={d.get('BP')} SP={d.get('SP')} OI={d.get('OI')}")
    else:
        print("\n[WS Watch] No data received within timeout.")

    # ---- Auction ----
    feed5 = MarketFeedClient()
    count5 = [0]

    def on_auction(data: dict):
        count5[0] += 1
        results["auction"] = data
        if count5[0] >= 1:
            asyncio.ensure_future(feed5.disconnect())

    try:
        await asyncio.wait_for(feed5.stream_auction("NSECM", "10397", on_auction), timeout=10)
    except (asyncio.TimeoutError, Exception):
        await feed5.disconnect()

    if "auction" in results:
        d = results["auction"]
        print(f"\n[WS Auction] LTP={d.get('LTP')} DPR={d.get('DPR')}")
    else:
        print("\n[WS Auction] No data received within timeout.")


# =============================================================================
# Section 10 — WebSocket: Interactive (Order/Trade updates, port 15207)
# =============================================================================

async def section_ws_interactive(api_key: str, request_token: str):
    """
    WebSocket interactive server: wss://wss.orvixtech.com:15207

    Auth: send {"Message":"Login","API_KEY":"...","REQUEST_TOKEN":"..."}
    Response: {"Message":"LoginResponse","Status":"success"}

    Server then pushes:
      {"Message":"Order", "status":"Successful", "data":{order fields}, "tag":"..."}
      {"Message":"Trade", "status":"Successful", "data":{trade fields}}

    These fire for ANY order event on the account — API or terminal.
    """
    print("\n" + "=" * 60)
    print("SECTION 10 — WebSocket Interactive (port 15207)")
    print("=" * 60)

    ws = InteractiveWSClient(api_key=api_key, request_token=request_token)

    try:
        login_resp = await ws.connect()
        print(f"[WS Interactive] Login: {login_resp}")
    except ConnectionError as e:
        print(f"[WS Interactive] Login failed: {e}")
        return

    events = []

    def on_order(data: dict):
        o = data.get("data", {})
        events.append(("order", data))
        print(f"  [Order] id={o.get('order_id')} sym={o.get('tradingsymbol')} "
              f"status={o.get('status')} type={o.get('order_type')}")

    def on_trade(data: dict):
        t = data.get("data", {})
        events.append(("trade", data))
        print(f"  [Trade] trade_id={t.get('trade_id')} sym={t.get('tradingsymbol')} "
              f"price={t.get('average_price')} qty={t.get('quantity')}")

    print("[WS Interactive] Listening for 8 seconds (place an order to trigger events)…")
    try:
        await asyncio.wait_for(ws.listen(on_order=on_order, on_trade=on_trade), timeout=8)
    except asyncio.TimeoutError:
        pass
    finally:
        await ws.disconnect()

    print(f"[WS Interactive] Received {len(events)} event(s).")


# =============================================================================
# Section 11 — WebSocket: Net Position (port 15207/netposition)
# =============================================================================

async def section_ws_netposition(api_key: str, request_token: str):
    """
    WebSocket net position server: wss://wss.orvixtech.com:15207/netposition

    Auth: {"Message":"Login","API_KEY":"...","REQUEST_TOKEN":"..."}
    Response: {"Message":"LoginResponse","Status":"success"}

    Subscribe: {"Message":"NETPOS","positiontype":"expiry"}
    Supported: expiry (default), daily, daily_s, expiry_s

    Server pushes NETPOS messages for each position line.
    iscomplete="true" marks the last message in a batch.
    """
    print("\n" + "=" * 60)
    print("SECTION 11 — WebSocket Net Position (port 15207/netposition)")
    print("=" * 60)

    ws = NetPositionWSClient(api_key=api_key, request_token=request_token)

    try:
        login_resp = await ws.connect()
        print(f"[WS NetPos] Login: {login_resp}")
    except ConnectionError as e:
        print(f"[WS NetPos] Login failed: {e}")
        return

    await ws.subscribe("expiry")
    print("[WS NetPos] Subscribed to expiry-wise updates. Listening for 8 seconds…")

    positions = []

    def on_netpos(data: dict):
        positions.append(data)
        print(f"  [{len(positions)}] symbol={data.get('symbol')} "
              f"netqty={data.get('netqty')} exchange={data.get('exchange')} "
              f"complete={data.get('iscomplete')}")

    try:
        await asyncio.wait_for(ws.listen(on_netpos=on_netpos), timeout=8)
    except asyncio.TimeoutError:
        pass
    finally:
        await ws.disconnect()

    print(f"[WS NetPos] Received {len(positions)} position update(s).")


# =============================================================================
# Section 12 — Logout
# =============================================================================

def section_logout(client: OrvixClient):
    """DELETE /connect/login → api_key and api_secrets in body + Authorization header"""
    print("\n" + "=" * 60)
    print("SECTION 12 — Logout")
    print("=" * 60)

    result = client.logout()
    print(f"[DELETE /connect/login]  {result}")


# =============================================================================
# Entry point
# =============================================================================

async def main():
    client = OrvixClient(api_key=API_KEY, api_secret=API_SECRET)

    try:
        # --- Auth (stores access_token in client.request_token) ---
        access_token = section_auth(client)

        # --- REST APIs ---
        # section_user(client)
        # section_instruments(client)
        # order_id = section_orders(client)
        # section_trades(client, order_id)
        # section_positions(client)
        # section_auction_orders(client)
        # section_market_data(client)

        # --- WebSocket: Market Feed (no auth needed) ---
        await section_ws_market_feed()

        # --- WebSocket: Interactive & Net Position (need valid token) ---
        if access_token and access_token != "YOUR_API_KEY":
            await section_ws_interactive(API_KEY, access_token)
            await section_ws_netposition(API_KEY, access_token)

        # --- Logout ---
        section_logout(client)

    except AuthenticationError as e:
        print(f"\n[AuthenticationError] {e}")
        print("Ensure your API_KEY and API_SECRET are correct and the session is active.")
    except APIError as e:
        print(f"\n[APIError {e.status_code}] {e}")
    except Exception as e:
        print(f"\n[Error] {type(e).__name__}: {e}")


if __name__ == "__main__":
    asyncio.run(main())
