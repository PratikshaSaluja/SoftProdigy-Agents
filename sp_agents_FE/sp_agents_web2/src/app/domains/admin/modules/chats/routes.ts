import { Routes } from '@angular/router';
import { ChatLayout } from './components/chat-layout/chat-layout';

const routes: Routes = [
  {
    path: '',
    component: ChatLayout,
    data: { composeNew: false },
  },
  {
    path: 'history',
    loadComponent: () => import('./features/chat-history'),
    data: { pageTitle: 'Chats' },
  },
  /**
   * Single ChatLayout for both compose and conversation: `/chats/new` uses id param
   * literal `new`; real ids replace it so the same component instance survives the
   * first-message navigation (streaming subscription is not destroyed).
   */
  {
    path: ':id',
    component: ChatLayout,
    data: { composeNew: false },
  },
];

export default routes;
