"""Slash command group: ``/client`` (create, list)."""
from __future__ import annotations

import logging

from discord import app_commands
from pydantic import ValidationError

from discord_bot.interaction_helpers import linked_firebase_uid, send_not_linked
from lib.client_models import ClientCreate
from lib.client_repo import ClientRepo

_log = logging.getLogger(__name__)

client_group = app_commands.Group(
    name="client",
    description="Create and list SP Agents client profiles (Firestore).",
)


@client_group.command(name="create", description="Create a new client in Firestore")
@app_commands.describe(
    name="Display name",
    slug="URL-safe slug (e.g. kebab-case)",
    industry="Optional industry label",
)
async def client_create(
    interaction: discord.Interaction,
    name: str,
    slug: str,
    industry: str | None = None,
) -> None:
    try:
        payload = ClientCreate(
            name=name,
            slug=slug,
            industry=industry,
        )
    except ValidationError as e:
        await interaction.response.send_message(f"Invalid input: {e}", ephemeral=True)
        return

    await interaction.response.defer(thinking=True)

    firebase_uid = await linked_firebase_uid(interaction)
    if not firebase_uid:
        await send_not_linked(interaction)
        return

    try:
        created = await ClientRepo().create(payload, firebase_uid)
    except Exception:
        _log.exception("client create failed")
        await interaction.followup.send(
            "Failed to create client (check logs / Firestore credentials).",
            ephemeral=True,
        )
        return

    cid = created.get("id", "?")
    msg = f"Created client **{created.get('name', name)}** (`{cid}`), slug `{slug}`."
    dch = created.get("discord_channel_id")
    if dch:
        msg += f"\nDiscord channel: <#{dch}>"
    await interaction.followup.send(msg)


@client_group.command(name="list", description="List clients you have access to")
async def client_list(interaction: discord.Interaction) -> None:
    await interaction.response.defer(thinking=True, ephemeral=True)

    firebase_uid = await linked_firebase_uid(interaction)
    if not firebase_uid:
        await send_not_linked(interaction)
        return

    try:
        page = await ClientRepo().list_for_user(firebase_uid, limit=25)
    except Exception:
        _log.exception("client list failed")
        await interaction.followup.send(
            "Failed to list clients (check logs / Firestore credentials).",
            ephemeral=True,
        )
        return

    items = page.get("items") or []
    if not items:
        await interaction.followup.send("You have no clients yet.", ephemeral=True)
        return

    lines: list[str] = []
    for row in items:
        nm = row.get("name") or "?"
        cid = row.get("id") or "?"
        sl = row.get("slug") or "?"
        lines.append(f"• **{nm}** · `{cid}` · `{sl}`")

    text = "\n".join(lines)
    if len(text) > 1900:
        text = text[:1897] + "…"

    more = page.get("next_cursor")
    if more:
        text += "\n_(More available — pagination not shown; use the SP Agents app for full lists.)_"

    await interaction.followup.send(text, ephemeral=True)
