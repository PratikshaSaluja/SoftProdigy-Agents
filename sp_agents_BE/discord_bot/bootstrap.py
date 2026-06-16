"""Install certifi-backed SSL defaults before ``import discord`` (aiohttp)."""
from __future__ import annotations

import ssl
from typing import Any

import certifi

_orig_create_default_context = ssl.create_default_context


def _create_default_context_with_certifi(*args: Any, **kwargs: Any) -> ssl.SSLContext:
    if (
        kwargs.get("cafile") is None
        and kwargs.get("capath") is None
        and kwargs.get("cadata") is None
    ):
        kwargs = {**kwargs, "cafile": certifi.where()}
    return _orig_create_default_context(*args, **kwargs)


def install_ssl_patch() -> None:
    """Monkey-patch ``ssl.create_default_context`` once (idempotent)."""
    if ssl.create_default_context is not _create_default_context_with_certifi:
        ssl.create_default_context = _create_default_context_with_certifi
