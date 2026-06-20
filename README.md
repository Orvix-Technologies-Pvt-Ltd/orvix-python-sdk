# Orvix Python SDK

Python client for the [Orvix](https://orvixtech.com) REST & WebSocket Trading API.

## Requirements

- Python 3.8+
- `requests >= 2.28`
- `websockets >= 11.0`
- `python-dotenv >= 1.0.0`

## Installation

```bash
cd orvix-python-sdk
pip install -e .
```

The `-e` flag installs in editable mode — changes to the source files take effect immediately without reinstalling.

## Folder Structure

```
orvix-python-sdk/
├── src/                        # Package source
│   ├── __init__.py
│   ├── client.py               # OrvixClient (REST)
│   ├── exceptions.py           # OrvixError, AuthenticationError, APIError, RateLimitError
│   ├── websocket_client.py     # MarketFeedClient, InteractiveWSClient, NetPositionWSClient
│   └── config/
│       └── endpoints.json      # All base URLs and paths (single source of truth)
├── examples/
│   └── all_features.py         # Full walkthrough of every endpoint
├── setup.py
└── README.md
```

## Quick Start

Create a `.env` file in the project root:

```env
ORVIX_API_KEY=your-api-key
ORVIX_API_SECRET=your-api-secret
```

```python
import os
from dotenv import load_dotenv
from orvix_sdk import OrvixClient

load_dotenv()

client = OrvixClient(
    api_key=os.getenv("ORVIX_API_KEY"),
    api_secret=os.getenv("ORVIX_API_SECRET"),
)

# Step 1 — Login (returns request_token)
client.login()

# Step 2 — Upgrade to access_token (required before calling any other endpoint)
client.get_session_token()

# User
profile = client.get_profile()
margins = client.get_margins()

# Orders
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
print(order["orderid"])

orders  = client.get_orders()
client.cancel_all_orders()

# Trades & Positions
trades    = client.get_trades()
positions = client.get_net_positions("expiry")

# Logout
client.logout()
```

## Authentication Flow

```
POST /connect/login         →  request_token  (temporary)
GET  /session/token         →  access_token   (use for all subsequent calls)
DELETE /connect/login       →  logout (sends api_key + api_secrets in body)
```

`get_session_token()` automatically upgrades the stored token — call it right after `login()`.

## REST API Reference

| Method                  | SDK Call                                    | HTTP                           |
| ----------------------- | ------------------------------------------- | ------------------------------ |
| Login                   | `client.login()`                            | POST `/connect/login`          |
| Session Token           | `client.get_session_token()`                | GET `/session/token`           |
| Logout                  | `client.logout()`                           | DELETE `/connect/login`        |
| User Profile            | `client.get_profile()`                      | GET `/user/profile`            |
| User Margins            | `client.get_margins()`                      | GET `/user/margins`            |
| Place Order             | `client.place_order(...)`                   | POST `/orders/regular`         |
| Modify Order            | `client.modify_order(order_id, ...)`        | PUT `/orders/regular/{id}`     |
| Cancel Order            | `client.cancel_order(order_id)`             | DELETE `/orders/regular/{id}`  |
| Cancel All Orders       | `client.cancel_all_orders()`                | DELETE `/orders/cancelall`     |
| Get All Orders          | `client.get_orders()`                       | GET `/orders`                  |
| Get Order by ID         | `client.get_order(order_id)`                | GET `/orders/{id}`             |
| Get Orders by Reference | `client.get_orders_by_reference(ref, id)`   | GET `/orders/{ref}/{id}`       |
| Get All Trades          | `client.get_trades()`                       | GET `/trades`                  |
| Get Trade by ID         | `client.get_trade(order_id)`                | GET `/trades/{id}`             |
| Get Trades by Reference | `client.get_trades_by_reference(ref, id)`   | GET `/trades/{ref}/{id}`       |
| Instruments CSV         | `client.get_instruments_csv()`              | GET `/instruments`             |
| Expiry Dates            | `client.get_expiry_dates(symbol, exchange)` | GET `/expirydate`              |
| Instrument ID           | `client.get_instrument_id(...)`             | GET `/instrumentid`            |
| Net Positions           | `client.get_net_positions(position_type)`   | POST `/netposition`            |
| Square Up All           | `client.square_up_all(...)`                 | POST `/squareupall`            |
| Place Auction Order     | `client.place_auction_order(...)`           | POST `/auctionorder`           |
| Auction Data CSV        | `client.get_auction_data_csv()`             | GET `/auctions`                |
| Historical Data         | `client.get_historical_data(...)`           | GET `/ticks` (feed server)     |
| Market Quote            | `client.get_market_quote(exc, secid)`       | GET `/quote` (feed server)     |
| LTP Quote               | `client.get_ltp_quote(exc, secid)`          | GET `/quote/ltp` (feed server) |

## WebSocket

### Market Feed (no auth, port 15208)

```python
import asyncio
from orvix_sdk import MarketFeedClient

async def main():
    feed = MarketFeedClient()

    def on_tick(data):
        print(f"LTP={data.get('LTP')} VWAP={data.get('VWAP')}")

    await feed.stream_broadcast("NSECM", "3045", on_tick)  # SBIN

asyncio.run(main())
```

Stream types: `stream_broadcast`, `stream_ltp`, `stream_ohlcl`, `stream_watch`, `stream_auction`

### Interactive — Order/Trade updates (port 15207)

```python
import asyncio
import os
from dotenv import load_dotenv
from orvix_sdk import InteractiveWSClient

load_dotenv()

async def main():
    ws = InteractiveWSClient(
        api_key=os.getenv("ORVIX_API_KEY"),
        request_token=os.getenv("ORVIX_REQUEST_TOKEN"),
    )
    await ws.connect()
    await ws.listen(
        on_order=lambda o: print("Order:", o["data"].get("order_id")),
        on_trade=lambda t: print("Trade:", t["data"].get("trade_id")),
    )

asyncio.run(main())
```

### Net Position (port 15207/netposition)

```python
import asyncio
import os
from dotenv import load_dotenv
from orvix_sdk import NetPositionWSClient

load_dotenv()

async def main():
    ws = NetPositionWSClient(
        api_key=os.getenv("ORVIX_API_KEY"),
        request_token=os.getenv("ORVIX_REQUEST_TOKEN"),
    )
    await ws.connect()
    await ws.subscribe("expiry")
    await ws.listen(on_netpos=lambda p: print(p.get("symbol"), p.get("netqty")))

asyncio.run(main())
```

## Credentials

Create a `.env` file in the project root and add your credentials:

```env
ORVIX_API_KEY=your-api-key
ORVIX_API_SECRET=your-api-secret
ORVIX_REQUEST_TOKEN=your-request-token   # required for WebSocket clients
```

Load them in your script with `python-dotenv`:

```python
import os
from dotenv import load_dotenv

load_dotenv()

api_key    = os.getenv("ORVIX_API_KEY")
api_secret = os.getenv("ORVIX_API_SECRET")
```

> **Never commit `.env` to version control.** Add it to `.gitignore`.

## Error Handling

```python
from orvix_sdk import OrvixClient, AuthenticationError, APIError, RateLimitError

try:
    client.place_order(...)
except AuthenticationError:
    # Token expired or invalid — call login() again
    pass
except RateLimitError:
    # HTTP 429 — back off and retry
    pass
except APIError as e:
    print(f"API error {e.status_code}: {e}")
```

## Run the Full Example

```bash
python examples/all_features.py
```

## API Support

Contact: support@orvixtech.com | +91 92745 41010
