import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '@/environments/environment';

export type CanvaIntegrationStatus = {
  connected: boolean;
  oauth_configured: boolean;
  redirect_uri?: string;
  scopes?: string;
};

@Injectable({ providedIn: 'root' })
export class CanvaIntegrationService {
  private http = inject(HttpClient);
  private base = environment.apiBaseUrl.replace(/\/$/, '');

  getStatus(): Observable<CanvaIntegrationStatus> {
    return this.http.get<CanvaIntegrationStatus>(`${this.base}/integrations/canva/status`);
  }

  startConnect(): Observable<{ authorize_url: string }> {
    return this.http.post<{ authorize_url: string }>(
      `${this.base}/integrations/canva/start`,
      {},
    );
  }

  disconnect(): Observable<void> {
    return this.http.delete<void>(`${this.base}/integrations/canva`);
  }

  /** Open Canva OAuth in a popup and resolve when the user returns to the app tab. */
  connectWithPopup(): Observable<void> {
    return new Observable<void>((observer) => {
      this.startConnect().subscribe({
        next: ({ authorize_url }) => {
          const popup = window.open(
            authorize_url,
            'canva_oauth',
            'width=520,height=720,menubar=no,toolbar=no',
          );
          if (!popup) {
            observer.error(new Error('Popup blocked. Allow popups for this site and try again.'));
            return;
          }

          const onFocus = () => {
            this.getStatus().subscribe({
              next: (status) => {
                if (status.connected) {
                  cleanup();
                  observer.next();
                  observer.complete();
                }
              },
            });
          };

          const interval = window.setInterval(() => {
            if (popup.closed) {
              cleanup();
              this.getStatus().subscribe({
                next: (status) => {
                  if (status.connected) {
                    observer.next();
                    observer.complete();
                  } else {
                    observer.error(new Error('Canva connection was not completed.'));
                  }
                },
                error: (err) => observer.error(err),
              });
            }
          }, 500);

          const cleanup = () => {
            window.removeEventListener('focus', onFocus);
            window.clearInterval(interval);
          };

          window.addEventListener('focus', onFocus);
        },
        error: (err) => observer.error(err),
      });
    });
  }
}
