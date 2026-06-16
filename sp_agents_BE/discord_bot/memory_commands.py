"""Slash command group: ``/memory`` (add, query)."""
from __future__ import annotations

import logging

import discord
from discord import app_commands
from pydantic import ValidationError

from discord_bot.interaction_helpers import linked_firebase_uid, send_not_linked
from lib.client_models import MemoryWrite
from lib.client_repo import ClientRepo
from lib.memory_service import MemoryService

_log = logging.getLogger(__name__)

memory_group = app_commands.Group(
    name="memory",
    description="Add and search client memories.",
)

async def _resolve_single_client_row(
    client_name: str,
    firebase_uid: str,
) -> tuple[dict | None, str | None]:
    """Return ``(row, None)`` on success, or ``(None, user_message)`` on failure."""
    try:
        candidates = await ClientRepo().find_clients_by_display_name(
            client_name, firebase_uid
        )
    except Exception:
        _log.exception("memory: resolve client failed")
        return None, "Could not look up clients (check logs / Firestore)."

    if not candidates:
        return None, (
            f"No client named **{client_name.strip() or '(empty)'}** found among your clients."
        )

    if len(candidates) > 1:
        lines = [
            f"• **{(c.get('name') or '?').strip()}** · `{c.get('id', '?')}` · slug `{c.get('slug', '?')}`"
            for c in candidates[:10]
        ]
        extra = f"\n… and {len(candidates) - 10} more." if len(candidates) > 10 else ""
        return None, (
            "Multiple clients match that name. Use a more specific name or fix duplicates in SP Agents.\n"
            + "\n".join(lines)
            + extra
        )

    row = candidates[0]
    cid = str(row.get("id") or "")
    if not cid:
        return None, "Resolved client has no id."
    return row, None


def _lookup_discord_channel_id(interaction: discord.Interaction) -> int | None:
    """Text channel id for the client (thread → parent text channel)."""
    if not interaction.guild or interaction.channel is None:
        return None
    ch = interaction.channel
    if isinstance(ch, discord.Thread):
        return ch.parent_id if ch.parent_id is not None else None
    return ch.id


def _format_search_results(
    rows: list[dict],
    client_label: str,
    *,
    show_client: bool = False,
) -> str:
    lines = [f"**Semantic search** · {client_label}\n"]
    for i, row in enumerate(rows, 1):
        mem_id = row.get("id", "?")
        score = row.get("score")
        cid = row.get("client_id", "")
        body = (row.get("content") or "").strip().replace("\n", " ")
        if len(body) > 350:
            body = body[:347] + "…"
        sc = f" · `{score:.3f}`" if isinstance(score, (int, float)) else ""
        prefix = f"`{cid}` · " if show_client and cid else ""
        lines.append(f"**{i}.** {prefix}`{mem_id}`{sc}\n{body}")

    text = "\n\n".join(lines)
    if len(text) > 1900:
        text = text[:1897] + "…"
    return text


@memory_group.command(
    name="add",
    description="Append a memory for this client (only in that client’s Discord channel)",
)
@app_commands.describe(
    content="What to remember (plain text; Google links need the web app)",
)
async def memory_add(
    interaction: discord.Interaction,
    content: str,
) -> None:
    text = (content or "").strip()
    if not text:
        await interaction.response.send_message("Content cannot be empty.", ephemeral=True)
        return

    if not interaction.guild:
        await interaction.response.send_message(
            "Use `/memory add` only in your SP Agents Discord server.",
            ephemeral=True,
        )
        return

    lookup_id = _lookup_discord_channel_id(interaction)
    if lookup_id is None:
        await interaction.response.send_message(
            "Could not resolve this channel.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(thinking=True, ephemeral=True)

    firebase_uid = await linked_firebase_uid(interaction)
    if not firebase_uid:
        await send_not_linked(interaction)
        return

    try:
        row = await ClientRepo().get_by_discord_channel_id(lookup_id, firebase_uid)
    except Exception:
        _log.exception("memory add: lookup client by channel failed")
        await interaction.followup.send(
            "Could not look up this channel (check logs / Firestore).",
            ephemeral=True,
        )
        return

    if not row:
        await interaction.followup.send(
            "**`/memory add` only works in a client channel** — the text channel created for that "
            "client in SP Agents (or a thread under it). This channel is not linked to a client you can access.",
            ephemeral=True,
        )
        return

    client_id = str(row.get("id", ""))
    if not client_id:
        await interaction.followup.send("Resolved client has no id.", ephemeral=True)
        return

    try:
        payload = MemoryWrite(
            client_id=client_id,
            source_kind="text",
            source_ref=text,
            agent_id="discord",
            tags=[],
            source="discord",
        )
    except ValidationError as e:
        await interaction.followup.send(f"Invalid memory: {e}", ephemeral=True)
        return

    try:
        created = await MemoryService().write(payload)
    except Exception:
        _log.exception("memory add: write failed")
        await interaction.followup.send(
            "Failed to save memory (check logs / Pinecone / Firestore).",
            ephemeral=True,
        )
        return

    mid = created.get("id", "?")
    cname = (row.get("name") or "?").strip()
    await interaction.followup.send(
        f"Saved memory for **{cname}** (`{client_id}`) · `{mid}`",
        ephemeral=True,
    )


@memory_group.command(
    name="query",
    description="Semantic search over a client's memories (Pinecone + Firestore)",
)
@app_commands.describe(
    client_name="Client display name (case-insensitive)",
    question="What to search for",
    top_k="How many hits to return (1–10)",
)
async def memory_query(
    interaction: discord.Interaction,
    client_name: str,
    question: str,
    top_k: int = 5,
) -> None:
    q = (question or "").strip()
    if not q:
        await interaction.response.send_message("Question cannot be empty.", ephemeral=True)
        return

    top_k = max(1, min(10, int(top_k)))

    await interaction.response.defer(thinking=True, ephemeral=True)

    firebase_uid = await linked_firebase_uid(interaction)
    if not firebase_uid:
        await send_not_linked(interaction)
        return

    row, err = await _resolve_single_client_row(client_name, firebase_uid)
    if err:
        await interaction.followup.send(err, ephemeral=True)
        return

    client_id = str(row.get("id", ""))
    cname = (row.get("name") or client_name).strip()

    try:
        hits = await MemoryService().search(
            q,
            top_k=top_k,
            allowed_client_ids=[client_id],
        )
    except Exception:
        _log.exception("memory query: search failed")
        await interaction.followup.send(
            "Search failed (check logs / Pinecone / OpenAI embeddings).",
            ephemeral=True,
        )
        return

    if not hits:
        await interaction.followup.send(
            f"No matching memories for **{cname}** (`{client_id}`).",
            ephemeral=True,
        )
        return

    msg = _format_search_results(hits, f"**{cname}** (`{client_id}`)", show_client=False)
    await interaction.followup.send(msg, ephemeral=True)


@memory_group.command(
    name="query-all",
    description="Semantic search across all clients you can access",
)
@app_commands.describe(
    question="What to search for",
    top_k="How many hits to return (1–10)",
)
async def memory_query_all(
    interaction: discord.Interaction,
    question: str,
    top_k: int = 5,
) -> None:
    q = (question or "").strip()
    if not q:
        await interaction.response.send_message("Question cannot be empty.", ephemeral=True)
        return

    top_k = max(1, min(10, int(top_k)))

    await interaction.response.defer(thinking=True, ephemeral=True)

    firebase_uid = await linked_firebase_uid(interaction)
    if not firebase_uid:
        await send_not_linked(interaction)
        return

    try:
        allowed = await ClientRepo().list_client_ids_for_user(firebase_uid)
    except Exception:
        _log.exception("memory query-all: list clients failed")
        await interaction.followup.send(
            "Could not list your clients (check logs / Firestore).",
            ephemeral=True,
        )
        return

    if not allowed:
        await interaction.followup.send("You have no clients yet.", ephemeral=True)
        return

    try:
        hits = await MemoryService().search(
            q,
            top_k=top_k,
            allowed_client_ids=allowed,
        )
    except Exception:
        _log.exception("memory query-all: search failed")
        await interaction.followup.send(
            "Search failed (check logs / Pinecone / OpenAI embeddings).",
            ephemeral=True,
        )
        return

    if not hits:
        await interaction.followup.send(
            "No matching memories across your clients.",
            ephemeral=True,
        )
        return

    msg = _format_search_results(
        hits,
        f"all your clients ({len(allowed)} profile(s))",
        show_client=True,
    )
    await interaction.followup.send(msg, ephemeral=True)
