import { isPlatformBrowser } from '@angular/common';
import { inject, Injectable, PLATFORM_ID } from '@angular/core';
import Keycloak from 'keycloak-js';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private platformId = inject(PLATFORM_ID);
  private keycloak = inject(Keycloak, { optional: true });

  isAuthenticated(): boolean {
    return Boolean(this.keycloak?.authenticated);
  }

  email(): string {
    const parsed = this.keycloak?.tokenParsed as Record<string, unknown> | undefined;
    const email = parsed?.['email'];
    return typeof email === 'string' ? email : '';
  }

  displayName(): string {
    const parsed = this.keycloak?.tokenParsed as Record<string, unknown> | undefined;
    const name = parsed?.['name'];
    if (typeof name === 'string' && name.trim()) {
      return name.trim();
    }
    return this.email() || 'User';
  }

  userId(): string {
    const parsed = this.keycloak?.tokenParsed as Record<string, unknown> | undefined;
    const sub = parsed?.['sub'];
    return typeof sub === 'string' ? sub : '';
  }

  async login(): Promise<void> {
    if (!isPlatformBrowser(this.platformId) || !this.keycloak) {
      return;
    }
    await this.keycloak.login({
      redirectUri: `${window.location.origin}/admin/chats`,
    });
  }

  async logout(): Promise<void> {
    if (!isPlatformBrowser(this.platformId) || !this.keycloak) {
      return;
    }
    await this.keycloak.logout({
      redirectUri: `${window.location.origin}/auth/sign-in`,
    });
  }

  async getAccessToken(): Promise<string | null> {
    if (!isPlatformBrowser(this.platformId) || !this.keycloak) {
      return null;
    }
    await this.keycloak.updateToken(30);
    return this.keycloak.token ?? null;
  }
}
