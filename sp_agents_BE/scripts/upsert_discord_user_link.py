#!/usr/bin/env python3
"""Create or update a ``discord_user_links`` document (Discord user → Firebase Auth UID).

Used by the Discord bot so ``!createclient`` can set ``authorized_users`` to the correct
Firebase user for whoever ran the command.

Run from ``sp_agents_BE`` with Application Default Credentials, e.g.:

  export FIREBASE_PROJECT_ID=your-project-id
  export GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
  python scripts/upsert_discord_user_link.py <discord_user_id> <firebase_uid>

``discord_user_id`` is the numeric snowflake (Developer Mode → Copy User ID).
``firebase_uid`` is from Firebase Console → Authentication → Users → User UID.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lib.discord_user_link_repo import DiscordUserLinkRepo


async def _run(discord_user_id: str, firebase_uid: str) -> None:
    await DiscordUserLinkRepo().upsert(discord_user_id, firebase_uid)
    print(f"Upserted discord_user_links/{discord_user_id} (firebase_uid={firebase_uid})")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Upsert Firestore discord_user_links/{discord_user_id} with firebase_uid.",
    )
    parser.add_argument(
        "discord_user_id",
        help="Discord user snowflake (digits only, e.g. from Copy User ID)",
    )
    parser.add_argument(
        "firebase_uid",
        help="Firebase Authentication User UID for that person",
    )
    args = parser.parse_args()

    if not args.discord_user_id.isdigit():
        print("discord_user_id must be numeric.", file=sys.stderr)
        sys.exit(2)

    if not (os.environ.get("FIREBASE_PROJECT_ID") or os.environ.get("GOOGLE_CLOUD_PROJECT")):
        print(
            "Set FIREBASE_PROJECT_ID or GOOGLE_CLOUD_PROJECT so Firestore knows the project.",
            file=sys.stderr,
        )
        sys.exit(1)

    asyncio.run(_run(args.discord_user_id, args.firebase_uid))


if __name__ == "__main__":
    main()
