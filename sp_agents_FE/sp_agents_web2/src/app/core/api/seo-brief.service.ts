import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { catchError, Observable, throwError } from 'rxjs';
import {
  SeoBriefRequestDto,
  SeoBriefResponseDto,
  SseEvent,
} from '@/app/core/api/seo-brief.models';
import { environment } from '@/environments/environment';

@Injectable({ providedIn: 'root' })
export class SeoBriefService {
  private http = inject(HttpClient);

  createBrief(body: SeoBriefRequestDto): Observable<SeoBriefResponseDto> {
    const base = environment.apiBaseUrl.replace(/\/$/, '');
    const url = `${base}/seo-brief`;
    return this.http
      .post<SeoBriefResponseDto>(url, {
        ...body,
        client_id: body.client_id ?? 'default',
      })
      .pipe(catchError((err) => throwError(() => this.mapError(err))));
  }

  createBriefStream(body: SeoBriefRequestDto): Observable<SseEvent> {
    const url = `${environment.apiBaseUrl.replace(/\/$/, '')}/seo-brief`;
    return new Observable<SseEvent>((observer) => {
      const controller = new AbortController();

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
            const parts = buffer.split('\n\n');
            buffer = parts.pop() ?? '';
            for (const part of parts) {
              const data = part.replace(/^data:\s*/, '').trim();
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
        .catch((err: unknown) => {
          if (err instanceof Error && err.name !== 'AbortError') {
            observer.error(err);
          }
        });

      return () => controller.abort();
    });
  }

  private mapError(err: unknown): Error {
    if (err instanceof HttpErrorResponse) {
      const detail = (err.error as { detail?: string })?.detail;
      if (typeof detail === 'string') {
        return new Error(detail);
      }
      return new Error(err.message || `Request failed (${err.status})`);
    }
    return err instanceof Error ? err : new Error('Request failed');
  }
}
