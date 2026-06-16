import { isPlatformBrowser } from '@angular/common';
import {
  HttpErrorResponse,
  HttpInterceptorFn,
  HttpRequest,
} from '@angular/common/http';
import { inject, PLATFORM_ID } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, throwError } from 'rxjs';
import { environment } from '@/environments/environment';

let unauthorizedRedirectInFlight = false;

function isBackendApiRequest(req: HttpRequest<unknown>): boolean {
  const base = environment.apiBaseUrl.replace(/\/$/, '');
  if (!base || base.includes('__API_BASE_URL__')) {
    return false;
  }
  return req.url.startsWith(base);
}

/**
 * When the backend returns 401/403, sends the user through `/auth/sign-out` so
 * Keycloak session state is cleared before sign-in.
 */
export const authErrorInterceptor: HttpInterceptorFn = (req, next) => {
  const router = inject(Router);
  const platformId = inject(PLATFORM_ID);

  return next(req).pipe(
    catchError((err: unknown) => {
      if (!isPlatformBrowser(platformId)) {
        return throwError(() => err);
      }
      if (!(err instanceof HttpErrorResponse)) {
        return throwError(() => err);
      }
      if (err.status !== 401 && err.status !== 403) {
        return throwError(() => err);
      }
      if (!isBackendApiRequest(req)) {
        return throwError(() => err);
      }
      if (!unauthorizedRedirectInFlight) {
        unauthorizedRedirectInFlight = true;
        void router
          .navigateByUrl('/auth/sign-out', { replaceUrl: true })
          .finally(() => {
            unauthorizedRedirectInFlight = false;
          });
      }
      return throwError(() => err);
    }),
  );
};
