import { Routes } from '@angular/router';

const routes: Routes = [
  {
    path: '',
    loadComponent: () => import('./features/orchestrator-agents-list'),
  },
  {
    path: ':slug',
    loadComponent: () => import('./features/orchestrator-agent-detail'),
  },
];

export default routes;
