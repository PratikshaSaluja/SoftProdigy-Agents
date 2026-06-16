import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { PLATFORM_ID } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { vi } from 'vitest';
import { environment } from '@/environments/environment';
import { authErrorInterceptor } from './auth.error-interceptor';

describe('authErrorInterceptor', () => {
  let http: HttpClient;
  let httpMock: HttpTestingController;
  let navigateByUrl: ReturnType<typeof vi.fn>;
  let previousApiBase: string;

  const apiUrl = 'http://127.0.0.1:8000';

  beforeEach(() => {
    previousApiBase = environment.apiBaseUrl;
    environment.apiBaseUrl = apiUrl;

    navigateByUrl = vi.fn().mockResolvedValue(true);

    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([authErrorInterceptor])),
        provideHttpClientTesting(),
        { provide: PLATFORM_ID, useValue: 'browser' },
        {
          provide: Router,
          useValue: { navigateByUrl },
        },
      ],
    });

    http = TestBed.inject(HttpClient);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    environment.apiBaseUrl = previousApiBase;
    httpMock.verify();
  });

  it('navigates to sign-out on 401 for backend URL', async () => {
    http.get(`${apiUrl}/clients`).subscribe({ error: () => undefined });
    await Promise.resolve();

    const req = httpMock.expectOne(`${apiUrl}/clients`);
    req.flush('Unauthorized', { status: 401, statusText: 'Unauthorized' });
    await Promise.resolve();

    expect(navigateByUrl).toHaveBeenCalledWith('/auth/sign-out', {
      replaceUrl: true,
    });
  });

  it('navigates to sign-out on 403 for backend URL', async () => {
    http.get(`${apiUrl}/memories`).subscribe({ error: () => undefined });
    await Promise.resolve();

    const req = httpMock.expectOne(`${apiUrl}/memories`);
    req.flush('Forbidden', { status: 403, statusText: 'Forbidden' });
    await Promise.resolve();

    expect(navigateByUrl).toHaveBeenCalledWith('/auth/sign-out', {
      replaceUrl: true,
    });
  });

  it('does not navigate on 401 for non-API URL', async () => {
    http.get('https://example.com/api').subscribe({ error: () => undefined });
    await Promise.resolve();

    const req = httpMock.expectOne('https://example.com/api');
    req.flush('Unauthorized', { status: 401, statusText: 'Unauthorized' });
    await Promise.resolve();

    expect(navigateByUrl).not.toHaveBeenCalled();
  });
});
