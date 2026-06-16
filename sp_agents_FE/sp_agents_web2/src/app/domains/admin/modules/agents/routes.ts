import { Routes } from '@angular/router';

const routes: Routes = [
  {
    path: '',
    loadComponent: () => import('./features/agents-list'),
  },
  {
    path: ':slug',
    loadComponent: () => import('./features/agent-detail'),
  },
];

export default routes;
