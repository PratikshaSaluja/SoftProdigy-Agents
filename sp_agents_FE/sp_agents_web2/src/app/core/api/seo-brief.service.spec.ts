import { TestBed } from '@angular/core/testing';
import type { SseEvent } from './seo-brief.models';
import { SeoBriefService } from './seo-brief.service';

function makeReadableStream(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
}

describe('SeoBriefService.createBriefStream', () => {
  let service: SeoBriefService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(SeoBriefService);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('emits step, result, and done events from a single-chunk SSE stream', async () => {
    const chunk =
      'data: {"type":"step","label":"Fetching keyword data from SEMrush..."}\n\n' +
      'data: {"type":"result","data":{"title":"Test"}}\n\n' +
      'data: {"type":"done"}\n\n';

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, body: makeReadableStream([chunk]) }),
    );

    const events: SseEvent[] = await new Promise((resolve, reject) => {
      const collected: SseEvent[] = [];
      service
        .createBriefStream({ keyword_cluster: ['kw'], geo: 'us', competitors: ['ex.com'] })
        .subscribe({ next: (e) => collected.push(e), complete: () => resolve(collected), error: reject });
    });

    expect(events[0]).toEqual({ type: 'step', label: 'Fetching keyword data from SEMrush...' });
    expect(events[1]).toEqual({ type: 'result', data: { title: 'Test' } });
    expect(events[2]).toEqual({ type: 'done' });
  });

  it('handles events split across multiple stream chunks', async () => {
    const part1 = 'data: {"type":"step","label":"Fetch';
    const part2 = 'ing keyword data from SEMrush..."}\n\n';

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, body: makeReadableStream([part1, part2]) }),
    );

    const events: SseEvent[] = await new Promise((resolve, reject) => {
      const collected: SseEvent[] = [];
      service
        .createBriefStream({ keyword_cluster: ['kw'], geo: 'us', competitors: ['ex.com'] })
        .subscribe({ next: (e) => collected.push(e), complete: () => resolve(collected), error: reject });
    });

    expect(events[0]).toEqual({ type: 'step', label: 'Fetching keyword data from SEMrush...' });
  });

  it('errors the observable when fetch returns a non-ok response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: false, status: 422, body: null }),
    );

    const errorMessage: string = await new Promise((resolve) => {
      service
        .createBriefStream({ keyword_cluster: ['kw'], geo: 'us', competitors: ['ex.com'] })
        .subscribe({ error: (e: Error) => resolve(e.message) });
    });

    expect(errorMessage).toContain('422');
  });

  it('sends the request body with client_id defaulting to "default"', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, body: makeReadableStream(['']) }),
    );

    await new Promise<void>((resolve) => {
      service
        .createBriefStream({ keyword_cluster: ['kw'], geo: 'us', competitors: ['ex.com'] })
        .subscribe({ complete: resolve, error: resolve });
    });

    const fetchArgs = (fetch as ReturnType<typeof vi.fn>).mock.calls[0];
    const body = JSON.parse(fetchArgs[1].body as string);
    expect(body.client_id).toBe('default');
    expect(body.keyword_cluster).toEqual(['kw']);
  });

  it('calls abort() on the AbortController when the subscriber unsubscribes', async () => {
    const abortSpy = vi.spyOn(AbortController.prototype, 'abort');

    // fetch never resolves — simulates a slow/infinite stream
    vi.stubGlobal(
      'fetch',
      vi.fn().mockReturnValue(new Promise<void>(() => undefined)),
    );

    const subscription = service
      .createBriefStream({ keyword_cluster: ['kw'], geo: 'us', competitors: ['ex.com'] })
      .subscribe({
        next: () => undefined,
        error: () => undefined,
      });

    subscription.unsubscribe();

    expect(abortSpy).toHaveBeenCalledTimes(1);

    abortSpy.mockRestore();
  });
});
