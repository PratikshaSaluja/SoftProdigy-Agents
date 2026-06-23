import { Routes } from '@angular/router';

const routes: Routes = [
  {
    path: '',
    loadComponent: () => import('./features/workflows-list'),
  },
  {
    path: 'create',
    loadComponent: () => import('./features/create-workflow'),
    data: { pageTitle: 'Create workflow' },
  },
  {
    path: ':slug',
    loadComponent: () => import('./features/workflow-editor'),
    data: { pageTitle: 'Workflow editor' },
  },
];

export default routes;
