/**
 * Default production env file on disk. `ng build` uses `environment.production.ts` via
 * `fileReplacements` in angular.json — keep this aligned for tooling that reads this path only.
 */
export const environment = {
  production: true,
  apiBaseUrl: '',
  keycloak: {
    url: '',
    realm: 'sp_agents',
    clientId: 'sp-agents-web',
  },
};
