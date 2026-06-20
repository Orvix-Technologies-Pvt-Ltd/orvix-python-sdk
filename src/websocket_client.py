"""
WebSocket clients for the Orvix platform.

Two distinct WebSocket servers exist:
    - MarketFeedClient  → wss://…:15208  (market data: Broadcast, LTP, OHLCL, Watch, Auction)
    - InteractiveWSClient → wss://…:15207  (order/trade notifications after login)

Both clients are async and require the websockets library.
"""

from __future__ import annotations

import json
import os
import ssl
import asyncio
from typing import Callable, Optional

try:
    import websockets
except ImportError as exc:
    raise ImportError(
        "websockets is required for WebSocket support. "
        "Install it with: pip install websockets"
    ) from exc

# The Orvix server uses a Let's Encrypt certificate but sends an incomplete
# intermediate chain, causing SSL verification to fail in many environments.
# Verification is disabled here as a workaround; the connection is still encrypted.
_ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config", "endpoints.json")
with open(_CONFIG_PATH, encoding="utf-8") as _f:
    _WS_CFG = json.load(_f)

_WS_FEED_URL = _WS_CFG["wsFeedUrl"]
_WS_INTERACTIVE_URL = _WS_CFG["wsInteractiveUrl"]
_WS_NETPOS_URL = _WS_CFG["wsNetPositionUrl"]

MessageHandler = Callable[[dict], None]


class MarketFeedClient:
    """
    Async WebSocket client for the Orvix market data feed (port 15208).

    Supports Broadcast (full depth), LTP, OHLCL, Watch, and Auction streams.
    No authentication is required for market data.

    Example::

        import asyncio
        from orvix_sdk import MarketFeedClient

        async def main():
            feed = MarketFeedClient()

            def on_tick(data: dict):
                print(data.get("LTP"))

            await feed.stream("Broadcast", exc="NSECM", secid="3045", on_message=on_tick)

        asyncio.run(main())
    """

    def __init__(self, url: str = _WS_FEED_URL):
        self.url = url
        self._ws = None
        self._running = False

    async def connect(self) -> bool:
        """
        Open the WebSocket connection and wait for the server handshake.

        Returns:
            True if handshake was received, False otherwise.
        """
        self._ws = await websockets.connect(self.url, ssl=_ssl_ctx)
        response = await self._ws.recv()
        if isinstance(response, bytes):
            response = response.decode("utf-8")
        return "HandShake" in response

    async def subscribe(self, message_type: str, exc: str, secid: str):
        """
        Subscribe to a market data stream.

        Args:
            message_type: "Broadcast", "LTP", "OHLCL", "Watch", or "Auction".
            exc: Exchange (e.g. "NSECM", "NSEFO").
            secid: Security ID (e.g. "3045").
        """
        payload = json.dumps({"Message": message_type, "EXC": exc, "SECID": secid})
        await self._ws.send(payload)

    async def listen(self, on_message: MessageHandler):
        """
        Continuously receive messages and forward parsed JSON to on_message.

        Handles multi-message frames (split by double newlines).

        Args:
            on_message: Callable that receives one parsed dict per tick.
        """
        self._running = True
        async for raw in self._ws:
            if not self._running:
                break
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            for chunk in raw.strip().split("\n\n"):
                chunk = chunk.strip()
                if not chunk:
                    continue
                try:
                    on_message(json.loads(chunk))
                except json.JSONDecodeError:
                    pass

    async def disconnect(self):
        """Close the WebSocket connection."""
        self._running = False
        if self._ws:
            await self._ws.close()
            self._ws = None

    async def stream(
        self,
        message_type: str,
        exc: str,
        secid: str,
        on_message: MessageHandler,
    ):
        """
        Convenience method: connect → subscribe → listen in one call.

        Args:
            message_type: One of "Broadcast", "LTP", "OHLCL", "Watch", "Auction".
            exc: Exchange code.
            secid: Security ID.
            on_message: Handler called for each received message.

        Raises:
            ConnectionError: If the server handshake is not received.
        """
        if not await self.connect():
            raise ConnectionError(
                "WebSocket handshake failed. Check the feed server URL."
            )
        await self.subscribe(message_type, exc, secid)
        await self.listen(on_message)

    # ------------------------------------------------------------------
    # Convenience wrappers for each stream type
    # ------------------------------------------------------------------

    async def stream_broadcast(self, exc: str, secid: str, on_message: MessageHandler):
        """Subscribe to full depth (Broadcast) stream."""
        await self.stream("Broadcast", exc, secid, on_message)

    async def stream_ltp(self, exc: str, secid: str, on_message: MessageHandler):
        """Subscribe to LTP-only stream."""
        await self.stream("LTP", exc, secid, on_message)

    async def stream_ohlcl(self, exc: str, secid: str, on_message: MessageHandler):
        """Subscribe to OHLCL stream."""
        await self.stream("OHLCL", exc, secid, on_message)

    async def stream_watch(self, exc: str, secid: str, on_message: MessageHandler):
        """Subscribe to Watch (compact quote) stream."""
        await self.stream("Watch", exc, secid, on_message)

    async def stream_auction(self, exc: str, secid: str, on_message: MessageHandler):
        """Subscribe to Auction stream."""
        await self.stream("Auction", exc, secid, on_message)


class InteractiveWSClient:
    """
    Async WebSocket client for real-time order and trade notifications (port 15207).

    After connecting and authenticating, the server pushes Order and Trade
    events whenever orders are placed, filled, or rejected — regardless of
    whether the action originated from this SDK or from the ORVIX terminal.

    Example::

        import asyncio
        from orvix_sdk import InteractiveWSClient

        async def main():
            ws = InteractiveWSClient(
                api_key="YOUR_KEY",
                request_token="YOUR_REQUEST_TOKEN",
            )
            login_resp = await ws.connect()
            print("Login:", login_resp)

            await ws.listen(
                on_order=lambda o: print("Order update:", o),
                on_trade=lambda t: print("Trade fill:", t),
            )

        asyncio.run(main())
    """

    def __init__(
        self,
        api_key: str,
        request_token: str,
        url: str = _WS_INTERACTIVE_URL,
    ):
        self.api_key = api_key
        self.request_token = request_token
        self.url = url
        self._ws = None
        self._running = False

    async def connect(self) -> dict:
        """
        Open the WebSocket connection and authenticate.

        Returns:
            dict with keys: Message ("LoginResponse"), Status ("success" | "failure").

        Raises:
            ConnectionError: If the login response indicates failure.
        """
        self._ws = await websockets.connect(self.url, ssl=_ssl_ctx)
        payload = json.dumps(
            {
                "Message": "Login",
                "API_KEY": self.api_key,
                "REQUEST_TOKEN": self.request_token,
            }
        )
        await self._ws.send(payload)
        raw = await self._ws.recv()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        response = json.loads(raw)
        if response.get("Status") != "success":
            await self._ws.close()
            raise ConnectionError(f"Interactive WS login failed: {response}")
        return response

    async def listen(
        self,
        on_order: Optional[MessageHandler] = None,
        on_trade: Optional[MessageHandler] = None,
        on_message: Optional[MessageHandler] = None,
    ):
        """
        Receive and dispatch order/trade update messages.

        Args:
            on_order: Called when a Message="Order" event arrives.
            on_trade: Called when a Message="Trade" event arrives.
            on_message: Fallback handler for any other message type.
        """
        self._running = True
        async for raw in self._ws:
            if not self._running:
                break
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue

            msg_type = data.get("Message", "")
            if msg_type == "Order" and on_order:
                on_order(data)
            elif msg_type == "Trade" and on_trade:
                on_trade(data)
            elif on_message:
                on_message(data)

    async def disconnect(self):
        """Close the WebSocket connection."""
        self._running = False
        if self._ws:
            await self._ws.close()
            self._ws = None


class NetPositionWSClient:
    """
    Async WebSocket client for real-time net position streaming (port 15207/netposition).

    Connects to the net position endpoint, authenticates, then subscribes to
    live position updates pushed by the server whenever positions change.

    Supported positiontype values: "expiry" (default), "daily", "daily_s", "expiry_s"

    Example::

        import asyncio
        from orvix_sdk import NetPositionWSClient

        async def main():
            ws = NetPositionWSClient(
                api_key="YOUR_KEY",
                request_token="YOUR_REQUEST_TOKEN",
            )
            login_resp = await ws.connect()
            print("Login:", login_resp)

            await ws.subscribe("expiry")
            await ws.listen(on_netpos=lambda p: print("Position:", p))

        asyncio.run(main())
    """

    def __init__(
        self,
        api_key: str,
        request_token: str,
        url: str = _WS_NETPOS_URL,
    ):
        self.api_key = api_key
        self.request_token = request_token
        self.url = url
        self._ws = None
        self._running = False

    async def connect(self) -> dict:
        """
        Open the WebSocket connection and authenticate.

        Returns:
            dict with keys: Message ("LoginResponse"), Status ("success" | "failure").

        Raises:
            ConnectionError: If the login response indicates failure.
        """
        self._ws = await websockets.connect(self.url, ssl=_ssl_ctx)
        payload = json.dumps(
            {
                "Message": "Login",
                "API_KEY": self.api_key,
                "REQUEST_TOKEN": self.request_token,
            }
        )
        await self._ws.send(payload)
        raw = await self._ws.recv()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        response = json.loads(raw)
        if response.get("Status") != "success":
            await self._ws.close()
            raise ConnectionError(f"Net Position WS login failed: {response}")
        return response

    async def subscribe(self, position_type: str = "expiry"):
        """
        Subscribe to real-time net position updates.

        Args:
            position_type: "expiry" (default), "daily", "daily_s", or "expiry_s".
        """
        payload = json.dumps({"Message": "NETPOS", "positiontype": position_type})
        await self._ws.send(payload)

    async def listen(
        self,
        on_netpos: Optional[MessageHandler] = None,
        on_message: Optional[MessageHandler] = None,
    ):
        """
        Receive and dispatch net position update messages.

        Args:
            on_netpos: Called when a Message="NETPOS" event arrives.
            on_message: Fallback handler for any other message type.
        """
        self._running = True
        async for raw in self._ws:
            if not self._running:
                break
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue

            if data.get("Message") == "NETPOS" and on_netpos:
                on_netpos(data)
            elif on_message:
                on_message(data)

    async def disconnect(self):
        """Close the WebSocket connection."""
        self._running = False
        if self._ws:
            await self._ws.close()
            self._ws = None
