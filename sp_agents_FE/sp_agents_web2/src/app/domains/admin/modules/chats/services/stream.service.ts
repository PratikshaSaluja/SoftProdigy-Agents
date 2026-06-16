import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { AuthService } from '@/app/core/auth';
import { environment } from '@/environments/environment';
import type { ChatSseEvent } from '../models/message.model';

@Injectable({ providedIn: 'root' })
export class StreamService {
  private auth = inject(AuthService);
  private base = environment.apiBaseUrl.replace(/\/$/, '');

  sendMessage(
    conversationId: string,
    content: string,
    agentId: string,
    selectedClientId?: string | null,
  ): Observable<ChatSseEvent> {
    return new Observable<ChatSseEvent>((observer) => {
      const controller = new AbortController();

      this.auth
        .getAccessToken()
        .then((token) =>
          fetch(`${this.base}/chat/conversations/${conversationId}/messages`, {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              ...(token ? { Authorization: `Bearer ${token}` } : {}),
            },
            body: JSON.stringify({
              content,
              agent_id: agentId,
              ...(selectedClientId?.trim()
                ? { selected_client_id: selectedClientId.trim() }
                : {}),
            }),
            signal: controller.signal,
          }),
        )
        .then(async (res) => {
          if (!res.ok || !res.body) {
            let detail = `Request failed (${res.status})`;
            try {
              const body = (await res.json()) as { detail?: string };
              if (body?.detail) detail = body.detail;
            } catch {
              /* ignore */
            }
            observer.error(new Error(detail));
            return;
          }
          const reader = res.body.getReader();
          const decoder = new TextDecoder();
          let buffer = '';

          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const parts = buffer.split('\n\n');
            buffer = parts.pop() ?? '';
            for (const part of parts) {
              const data = part.replace(/^data:\s*/, '').trim();
              if (!data) continue;
              try {
                observer.next(JSON.parse(data) as ChatSseEvent);
              } catch {
                // malformed SSE line — skip
              }
            }
          }
          observer.complete();
        })
        .catch((err: unknown) => {
          if (err instanceof Error && err.name !== 'AbortError') {
            observer.error(err);
          }
        });

      return () => controller.abort();
    });
  }
}
