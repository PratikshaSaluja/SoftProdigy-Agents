"""
Discord bot runtime: slash commands for clients and memories.

Environment:
  DISCORD_BOT_TOKEN — required.

  Optional (auto-create/delete client text channels on client create/delete):
  DISCORD_GUILD_ID — server id; DISCORD_CLIENT_CHANNELS_CATEGORY_ID — parent category.
  Private channels (default): DISCORD_CLIENT_CHANNELS_PRIVATE=true (deny @everyone; allow bot + roles).
  DISCORD_CLIENT_CHANNEL_ACCESS_ROLE_IDS — comma-separated role ids that may use client channels.

  Per-user ownership: Firestore ``discord_user_links/{discord_user_id}`` with ``firebase_uid``.

  FIREBASE_PROJECT_ID / GOOGLE_CLOUD_PROJECT and ADC for Firestore (same as API).

Register slash commands in the Discord Developer Portal (``applications.commands`` scope).
After deploy, commands may take ~1 minute to appear globally.
"""
from __future__ import annotations

import logging
import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

from discord_bot.client_commands import client_group
from discord_bot.memory_commands import memory_group

load_dotenv()

logging.basicConfig(level=logging.INFO)
_log = logging.getLogger(__name__)

TOKEN = os.environ.get("DISCORD_BOT_TOKEN")
if not TOKEN:
    raise SystemExit("Missing DISCORD_BOT_TOKEN in environment.")

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="\u200b", intents=intents)


@bot.event
async def setup_hook() -> None:
    bot.tree.add_command(client_group)
    bot.tree.add_command(memory_group)
    await bot.tree.sync()
    _log.info("Slash commands synced (global).")


@bot.event
async def on_ready() -> None:
    print(f"Logged in as {bot.user} (id: {bot.user.id})")


def main() -> None:
    bot.run(TOKEN)
