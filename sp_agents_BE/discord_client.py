"""
SP Agents Discord bot entrypoint.

Loads the certifi SSL patch before importing discord, then starts :mod:`discord_bot.main`.
"""
from __future__ import annotations

from discord_bot.bootstrap import install_ssl_patch

install_ssl_patch()

from discord_bot.main import main

if __name__ == "__main__":
    main()
