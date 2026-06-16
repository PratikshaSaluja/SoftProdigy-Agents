#!/bin/sh
set -e

echo "Waiting for Postgres..."
until python -c "
import asyncio
import os
import asyncpg

async def check():
    url = os.environ.get('DATABASE_URL', '')
    # postgresql+asyncpg://user:pass@host:port/db -> asyncpg connect params
    dsn = url.replace('postgresql+asyncpg://', 'postgresql://')
    conn = await asyncpg.connect(dsn)
    await conn.close()

asyncio.run(check())
" 2>/dev/null; do
  sleep 2
done
echo "Postgres is ready."

echo "Initializing database..."
python scripts/init_db.py

echo "Starting API..."
exec uvicorn api.main:app --host 0.0.0.0 --port 8000
