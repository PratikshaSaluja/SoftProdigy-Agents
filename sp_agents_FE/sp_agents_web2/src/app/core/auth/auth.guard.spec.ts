import { PLATFORM_ID } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import Keycloak from 'keycloak-js';
import { KEYCLOAK_EVENT_SIGNAL } from 'keycloak-angular';
import { signal } from '@angular/core';
import { authGuard } from './auth.guard';

function runGuard(): Promise<boolean> {
  return TestBed.runInInjectionContext(async () => {
    const result = authGuard({} as never, {} as never);
    if (result instanceof Promise) {
      return result as Promise<boolean>;
    }
    return new Promise<boolean>((resolve) => {
      (result as { subscribe: (fn: (v: boolean) => void) => void }).subscribe(resolve);
    });
  });
}

describe('authGuard', () => {
  let keycloak: { authenticated: boolean; login: ReturnType<typeof vi.fn> };
  let platformId: 'browser' | 'server';

  beforeEach(() => {
    platformId = 'browser';
    keycloak = {
      authenticated: true,
      login: vi.fn().mockResolvedValue(undefined),
    };

    TestBed.configureTestingModule({
      providers: [
        { provide: Router, useValue: { parseUrl: vi.fn() } },
        { provide: PLATFORM_ID, useFactory: () => platformId },
        { provide: Keycloak, useValue: keycloak },
        {
          provide: KEYCLOAK_EVENT_SIGNAL,
          useValue: signal({ type: 0, args: keycloak.authenticated }),
        },
      ],
    });
  });

  it('allows navigation when user is authenticated', async () => {
    const result = await runGuard();
    expect(result).toBe(true);
  });

  it('triggers Keycloak login when not authenticated', async () => {
    keycloak.authenticated = false;
    const result = await runGuard();
    expect(keycloak.login).toHaveBeenCalled();
    expect(result).toBe(false);
  });
});
