import { Routes } from '@angular/router';

const routes: Routes = [
  {
    path: '',
    loadComponent: () => import('./layout'),
    children: [
      {
        path: '',
        pathMatch: 'full',
        redirectTo: 'sign-in',
      },
      {
        path: 'sign-in',
        loadComponent: () => import('./features/sign-in/sign-in'),
      },
      {
        path: 'sign-out',
        loadComponent: () => import('./features/sign-out/sign-out'),
      },
      // Email/password flows removed — app uses Google Sign-In only
      { path: 'sign-up', redirectTo: 'sign-in' },
      { path: 'forgot-password', redirectTo: 'sign-in' },
      { path: 'reset-password', redirectTo: 'sign-in' },
    ],
  },
];

export default routes;
