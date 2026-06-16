"""Shared Discord interaction helpers (link check, ephemeral replies)."""
from __future__ import annotations

import logging

import discord

from lib.discord_user_link_repo import DiscordUserLinkRepo

_log = logging.getLogger(__name__)


async def linked_firebase_uid(interaction: discord.Interaction) -> str | None:
    return await DiscordUserLinkRepo().get_firebase_uid_for_discord(str(interaction.user.id))


async def send_not_linked(interaction: discord.Interaction) -> None:
    did = str(interaction.user.id)
    msg = (
        "Your Discord account is not linked to SP Agents yet. "
        f"An admin must create Firestore doc `discord_user_links/{did}` "
        "with field `firebase_uid` set to your Firebase Auth user id "
        "(Firebase Console → Authentication → Users → User UID)."
    )
    if interaction.response.is_done():
        await interaction.followup.send(msg, ephemeral=True)
    else:
        await interaction.response.send_message(msg, ephemeral=True)
