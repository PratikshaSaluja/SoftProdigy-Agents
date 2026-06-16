import { TestBed } from '@angular/core/testing';
import { AuthService } from '@/app/core/auth';
import type { ChatSseEvent } from '../models/message.model';
import { StreamService } from './stream.service';

function makeReadableStream(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
}

describe('StreamService', () => {
  let service: StreamService;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        {
          provide: AuthService,
          useValue: { getAccessToken: async () => 'test-token' },
        },
      ],
    });
    service = TestBed.inject(StreamService);
  });

  afterEach(() => vi.unstubAllGlobals());

  it('emits step, result, and done events from SSE stream', async () => {
    const chunk =
      'data: {"type":"meta","agent_id":"seo_brief"}\n\n' +
      'data: {"type":"step","label":"Fetching..."}\n\n' +
      'data: {"type":"result","data":{"title":"Test"}}\n\n' +
      'data: {"type":"done"}\n\n';

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, body: makeReadableStream([chunk]) }),
    );

    const events: ChatSseEvent[] = [];
    await new Promise<void>((resolve, reject) => {
      service
        .sendMessage('conv-1', 'hello', 'seo_brief')
        .subscribe({ next: (e) => events.push(e), complete: () => resolve(), error: reject });
    });

    expect(events[0]).toEqual({ type: 'meta', agent_id: 'seo_brief' });
    expect(events[1]).toEqual({ type: 'step', label: 'Fetching...' });
    expect(events[2]).toEqual({ type: 'result', data: { title: 'Test' } });
    expect(events[3]).toEqual({ type: 'done' });
  });

  it('errors the observable when fetch returns non-ok response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: false, status: 500, body: null }),
    );

    const errorMsg: string = await new Promise((resolve) => {
      service
        .sendMessage('conv-1', 'hello', 'seo_brief')
        .subscribe({ error: (e: Error) => resolve(e.message) });
    });

    expect(errorMsg).toContain('500');
  });

  it('calls abort() when subscriber unsubscribes', async () => {
    const abortSpy = vi.spyOn(AbortController.prototype, 'abort');
    vi.stubGlobal(
      'fetch',
      vi.fn().mockReturnValue(new Promise<void>(() => undefined)),
    );

    const sub = service
      .sendMessage('conv-1', 'hello', 'seo_brief')
      .subscribe({
        next: () => undefined,
        error: () => undefined,
      });
    sub.unsubscribe();

    expect(abortSpy).toHaveBeenCalledTimes(1);
    abortSpy.mockRestore();
  });
});
