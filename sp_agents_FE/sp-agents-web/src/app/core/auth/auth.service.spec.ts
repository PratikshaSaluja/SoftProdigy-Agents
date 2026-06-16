import { PLATFORM_ID } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import Keycloak from 'keycloak-js';
import { AuthService } from './auth.service';

describe('AuthService', () => {
  let service: AuthService;
  let keycloak: {
    authenticated: boolean;
    tokenParsed: Record<string, unknown>;
    updateToken: ReturnType<typeof vi.fn>;
    login: ReturnType<typeof vi.fn>;
    logout: ReturnType<typeof vi.fn>;
    token: string | undefined;
  };

  beforeEach(() => {
    keycloak = {
      authenticated: true,
      tokenParsed: { email: 'user@example.com', name: 'Test User', sub: 'user-123' },
      updateToken: vi.fn().mockResolvedValue(true),
      login: vi.fn().mockResolvedValue(undefined),
      logout: vi.fn().mockResolvedValue(undefined),
      token: 'test-token',
    };

    TestBed.configureTestingModule({
      providers: [
        { provide: PLATFORM_ID, useValue: 'browser' },
        { provide: Keycloak, useValue: keycloak },
      ],
    });
    service = TestBed.inject(AuthService);
  });

  it('reports authenticated when Keycloak session is active', () => {
    expect(service.isAuthenticated()).toBe(true);
  });

  it('reads email and display name from token claims', () => {
    expect(service.email()).toBe('user@example.com');
    expect(service.displayName()).toBe('Test User');
    expect(service.userId()).toBe('user-123');
  });

  it('getAccessToken refreshes and returns token', async () => {
    await expect(service.getAccessToken()).resolves.toBe('test-token');
    expect(keycloak.updateToken).toHaveBeenCalledWith(30);
  });
});
