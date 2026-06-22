import { Routes } from '@angular/router';
import { authGuard } from '@/app/core/auth';
import { AdminLayout } from './layout/layout';

const routes: Routes = [
  {
    path: '',
    component: AdminLayout,
    canActivate: [authGuard],
    children: [
      { path: '', pathMatch: 'full', redirectTo: '/auth/sign-in' },
      {
        path: 'agents',
        loadChildren: () => import('./modules/agents/routes'),
        data: { pageTitle: 'Agents' },
      },
      {
        path: 'chats',
        loadChildren: () =>
          import('@/app/domains/admin/modules/chats/routes'),
        data: { pageTitle: 'Chats', showNewChat: true },
      },
      {
        path: 'clients',
        loadChildren: () => import('./modules/clients/routes'),
        data: { pageTitle: 'Clients' },
      },
      {
        path: 'records',
        loadChildren: () => import('./modules/records/routes'),
        data: { pageTitle: 'Records' },
      },
      {
        path: '404',
        pathMatch: 'full',
        loadComponent: () =>
          import('./modules/extras/error/features/error-404'),
        data: { pageTitle: 'Not found' },
      },
      { path: '**', redirectTo: '404' },
    ],
  },
];

export default routes;
