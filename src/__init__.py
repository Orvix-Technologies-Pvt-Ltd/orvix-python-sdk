"""
Orvix SDK — Python client for the Orvix REST & WebSocket API.

Quick start::

    from orvix_sdk import OrvixClient

    client = OrvixClient(api_key="YOUR_KEY", api_secret="YOUR_SECRET")
    client.login()

    profile   = client.get_profile()
    margins   = client.get_margins()
    positions = client.get_net_positions()
    orders    = client.get_orders()
"""

from .client import OrvixClient
from .exceptions import APIError, AuthenticationError, OrvixError, RateLimitError
from .websocket_client import InteractiveWSClient, MarketFeedClient, NetPositionWSClient

__version__ = "4.0.0"
__all__ = [
    "OrvixClient",
    "MarketFeedClient",
    "InteractiveWSClient",
    "NetPositionWSClient",
    "OrvixError",
    "AuthenticationError",
    "APIError",
    "RateLimitError",
]
