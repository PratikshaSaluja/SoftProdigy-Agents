# SEO Brief Agent — SSE Step Streaming Design Spec

**Date:** 2026-04-02
**Status:** Approved
**Scope:** Replace `POST /seo-brief` with a Server-Sent Events streaming endpoint that emits real-time step labels as the LangGraph agent executes, then delivers the final `SEOBrief` result.

---

## 1. Goals

- Show the user which step the agent is on in real time (SEMrush keyword fetch, cluster expand, Asana task creation).
- Stream actual LangGraph tool-call events — not simulated progress.
- Single endpoint, single connection: step events + final result delivered over one SSE stream.
- Keep all 39 existing tests passing — `AgentRunner.run()` is not modified.

---

## 2. Stack

No new dependencies. Uses:
- FastAPI `StreamingResponse` (`text/event-stream`)
- LangGraph `astream_events()` (already in `langgraph>=0.2`)
- Browser `fetch()` with `ReadableStream` (Angular frontend)

---

## 3. Event Protocol

All events are newline-delimited SSE lines. Each `data:` field is a JSON object.

```
data: {"type": "step",   "label": "Fetching keyword data from SEMrush..."}

data: {"type": "step",   "label": "Expanding keyword cluster..."}

data: {"type": "step",   "label": "Creating Asana task..."}

data: {"type": "result", "data": { ...SEOBrief fields... }}

data: {"type": "done"}
```

On error mid-stream:
```
data: {"type": "error", "message": "SEMrush API returned 429"}
```

### Tool → Label Mapping

| Tool name | Label |
|---|---|
| `get_keyword_overview` | `"Fetching keyword data from SEMrush..."` |
| `get_related_keywords` | `"Expanding keyword cluster..."` |
| `create_asana_task` | `"Creating Asana task..."` |

Any unknown tool name falls back to `"Running {tool_name}..."`.

---

## 4. Backend Changes

### 4.1 `lib/runner.py` — New `stream()` method on `AgentRunner`

Add alongside the existing `run()` method. Does **not** modify `run()`.

```python
async def stream(
    self, user_message: str, client_id: str = "default"
) -> AsyncGenerator[dict, None]:
    """
    Async generator that yields dicts:
      {"type": "step",   "label": str}
      {"type": "result", "data": dict}
      {"type": "error",  "message": str}
    Caller is responsible for emitting "done".
    """
    config = self._make_config(self.agent_name, client_id)
    try:
        async for event in self.graph.astream_events(
            {"messages": [{"role": "user", "content": user_message}]},
            config=config,
            version="v2",
        ):
            kind = event.get("event")
            if kind == "on_tool_start":
                tool_name = event.get("name", "")
                yield {"type": "step", "label": self._tool_label(tool_name)}
            elif kind == "on_chain_end":
                messages = (
                    event.get("data", {}).get("output", {}).get("messages", [])
                )
                if messages:
                    text = self._extract_last_text(messages)
                    if text:
                        try:
                            parsed = self._parse_json(text)
                            yield {"type": "result", "data": parsed}
                        except ValueError:
                            pass  # intermediate chain end — not the final JSON output
    except Exception as exc:
        yield {"type": "error", "message": str(exc)}

@staticmethod
def _tool_label(tool_name: str) -> str:
    labels = {
        "get_keyword_overview": "Fetching keyword data from SEMrush...",
        "get_related_keywords": "Expanding keyword cluster...",
        "create_asana_task":    "Creating Asana task...",
    }
    return labels.get(tool_name, f"Running {tool_name}...")
```

### 4.2 `agents/seo_brief/agent.py` — New `stream()` entry point

Add alongside the existing `run()`. Does **not** modify `run()`.

```python
from typing import AsyncGenerator

async def stream(request: SEOBriefRequest) -> AsyncGenerator[dict, None]:
    user_message = (
        f"Keyword cluster: {json.dumps(request.keyword_cluster)}\n"
        f"Target geography: {request.geo}\n"
        f"Competitor domains: {json.dumps(request.competitors)}"
    )
    async for event in _runner.stream(user_message, request.client_id):
        yield event
```

### 4.3 `api/routes/seo_brief.py` — Replace POST handler with SSE stream

```python
import json as _json
from typing import AsyncGenerator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

import agents.seo_brief.agent as agent
from agents.seo_brief.schema import SEOBriefRequest

router = APIRouter()


async def _event_generator(request: SEOBriefRequest) -> AsyncGenerator[str, None]:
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
```

**Note:** HTTP `422` validation errors still fire before the stream opens — FastAPI handles these before `_event_generator` is called.

**Note:** Mid-stream errors (SEMrush, Asana, JSON parse) are emitted as `{"type": "error"}` events at HTTP 200. This is standard SSE practice — headers are already sent once streaming begins.

---

## 5. Frontend Changes

### 5.1 `core/api/seo-brief.models.ts` — Add SSE event types

```typescript
export type SseStepEvent   = { type: 'step';   label: string };
export type SseResultEvent = { type: 'result'; data: SeoBriefResponseDto };
export type SseErrorEvent  = { type: 'error';  message: string };
export type SseDoneEvent   = { type: 'done' };

export type SseEvent =
  | SseStepEvent
  | SseResultEvent
  | SseErrorEvent
  | SseDoneEvent;
```

### 5.2 `core/api/seo-brief.service.ts` — Replace `createBrief()` with `createBriefStream()`

Uses `fetch()` with `ReadableStream` (POST + SSE body). Returns `Observable<SseEvent>`.

```typescript
createBriefStream(body: SeoBriefRequestDto): Observable<SseEvent> {
  return new Observable<SseEvent>((observer) => {
    const controller = new AbortController();
    const url = `${environment.apiBaseUrl.replace(/\/$/, '')}/seo-brief`;

    fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...body, client_id: body.client_id ?? 'default' }),
      signal: controller.signal,
    })
      .then(async (res) => {
        if (!res.ok || !res.body) {
          observer.error(new Error(`Request failed (${res.status})`));
          return;
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n\n');
          buffer = lines.pop() ?? '';
          for (const line of lines) {
            const data = line.replace(/^data: /, '').trim();
            if (!data) continue;
            try {
              observer.next(JSON.parse(data) as SseEvent);
            } catch {
              // malformed line — skip
            }
          }
        }
        observer.complete();
      })
      .catch((err: Error) => {
        if (err.name !== 'AbortError') observer.error(err);
      });

    return () => controller.abort();
  });
}
```

### 5.3 `features/seo-brief-agent.ts` — Add step signals + subscribe to stream

**New signals:**
```typescript
protected steps = signal<string[]>([]);
protected currentStep = signal<string | null>(null);
```

**Updated `submit()`:**
```typescript
submit(): void {
  this.error.set(null);
  this.steps.set([]);
  this.currentStep.set(null);
  this.result.set(null);
  // ... existing validation ...
  this.submitting.set(true);
  this.seoBrief
    .createBriefStream({ keyword_cluster, geo, competitors })
    .subscribe({
      next: (event) => {
        if (event.type === 'step') {
          this.steps.update(s => [...s, event.label]);
          this.currentStep.set(event.label);
        } else if (event.type === 'result') {
          this.result.set(event.data);
          this.currentStep.set(null);
        } else if (event.type === 'error') {
          this.error.set(event.message);
          this.submitting.set(false);
        } else if (event.type === 'done') {
          this.submitting.set(false);
        }
      },
      error: (e: Error) => {
        this.error.set(e.message ?? 'Connection failed');
        this.submitting.set(false);
      },
    });
}
```

**Updated template — replace spinner with step list:**
```html
@if (submitting() || steps().length) {
  <div class="flex flex-col gap-1 text-sm">
    @for (step of steps(); track step) {
      <div class="flex items-center gap-2 text-neutral-500">
        <mat-icon class="text-green-500" style="font-size:16px">check_circle</mat-icon>
        {{ step }}
      </div>
    }
    @if (currentStep()) {
      <div class="flex items-center gap-2 text-neutral-700 dark:text-neutral-300">
        <mat-spinner diameter="16" />
        {{ currentStep() }}
      </div>
    }
  </div>
}
```

---

## 6. Error Handling Summary

| Scenario | Behaviour |
|---|---|
| Bad request body (missing fields) | HTTP 422 before stream opens — unchanged |
| SEMrush / Asana API failure mid-stream | `{"type":"error"}` event at HTTP 200, stream closes |
| JSON parse failure (agent bad output) | `{"type":"error"}` event at HTTP 200, stream closes |
| Network failure / server down | `fetch()` rejects, `error` signal set with `"Connection failed"` |
| Stream closes without `result` event | Treated as error: `"Agent did not return a result"` |

---

## 7. Testing

**Backend (new tests only — existing 39 tests unchanged):**
- `tests/lib/test_runner.py` — `TestStream` class: mock `astream_events`, assert correct events yielded for `on_tool_start` and `on_chain_end`
- `tests/api/test_seo_brief_route.py` — add SSE route tests: read stream lines, assert step + result events, assert error event on `ValueError`

**Frontend:**
- `seo-brief.service.spec.ts` — mock `fetch`, assert `SseEvent` sequence emitted from `createBriefStream()`
- `seo-brief-agent.spec.ts` — assert `steps` and `currentStep` signals update on `step` events

---

## 8. Out of Scope

- Authentication on the stream endpoint
- Reconnection / retry logic on the frontend
- Token usage or cost events in the stream
- Any other agent beyond SEO Brief
