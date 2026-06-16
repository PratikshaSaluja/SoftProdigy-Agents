import json as _json
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

import agents.seo_brief.agent as agent
from agents.seo_brief.schema import SEOBriefRequest

router = APIRouter()


async def _event_generator(request: SEOBriefRequest) -> AsyncIterator[str]:
    async for event in agent.stream(request):
        yield f"data: {_json.dumps(event)}\n\n"
    yield f"data: {_json.dumps({'type': 'done'})}\n\n"


@router.post("/seo-brief")
async def create_seo_brief(request: SEOBriefRequest) -> StreamingResponse:
    return StreamingResponse(
        _event_generator(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
