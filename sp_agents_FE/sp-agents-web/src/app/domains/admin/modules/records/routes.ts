import { Routes } from '@angular/router';

const routes: Routes = [
  {
    path: 'new',
    loadComponent: () => import('./components/add-record/add-record.component').then(c => c.AddRecordComponent),
    data: { pageTitle: 'Add Record' },
  },
];

export default routes;
