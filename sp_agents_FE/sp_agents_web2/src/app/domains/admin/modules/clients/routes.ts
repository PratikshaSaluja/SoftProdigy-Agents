import { Routes } from '@angular/router';
import { ClientLayout } from './components/client-layout/client-layout';

const routes: Routes = [
  {
    path: '',
    component: ClientLayout,
    data: { pageTitle: 'Clients' },
  },
  {
    path: ':id',
    component: ClientLayout,
    data: { pageTitle: 'Clients' },
  },
];

export default routes;
