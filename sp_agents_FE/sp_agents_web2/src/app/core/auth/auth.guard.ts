import { isPlatformBrowser } from '@angular/common';
import { inject, PLATFORM_ID } from '@angular/core';
import { CanActivateFn } from '@angular/router';
import { AuthGuardData, createAuthGuard } from 'keycloak-angular';
import Keycloak from 'keycloak-js';

const isAccessAllowed = async (
  _route: unknown,
  _state: unknown,
  authData: AuthGuardData,
): Promise<boolean> => {
  const platformId = inject(PLATFORM_ID);
  if (!isPlatformBrowser(platformId)) {
    return true;
  }

  if (authData.authenticated) {
    return true;
  }

  const keycloak = inject(Keycloak);
  await keycloak.login({
    redirectUri: `${window.location.origin}/admin/chats`,
  });
  return false;
};

export const authGuard: CanActivateFn = createAuthGuard(isAccessAllowed);
