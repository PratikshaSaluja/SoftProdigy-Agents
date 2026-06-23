import { IsActiveMatchOptions } from '@angular/router';

export type NavigationItem = {
  id: string;
  label: string;
  route?: string;
  /** Opens in a new tab; use instead of `route` for external URLs (e.g. LangSmith). */
  externalHref?: string;
  icon?: string;
  badge?: string;
  children?: NavigationItem[];
  disabled?: boolean;
  expanded?: boolean;
  activeOptions?: { exact: boolean } | IsActiveMatchOptions;
};

export const NAVIGATION: NavigationItem[] = [
  {
    id: 'agents',
    label: 'Agents',
    children: [
      {
        id: 'agents/list',
        label: 'All agents',
        icon: 'layout-grid',
        route: '/admin/agents',
        activeOptions: { exact: true },
      },
    ],
  },
  {
    id: 'sub-agents',
    label: 'Sub-agents',
    children: [
      {
        id: 'sub-agents/list',
        label: 'All sub-agents',
        icon: 'bot',
        route: '/admin/sub-agents',
        activeOptions: { exact: true },
      },
    ],
  },
  {
    id: 'monitoring',
    label: 'Monitering',
    children: [
      {
        id: 'monitoring/langsmith',
        label: 'LangSmith',
        icon: 'chart-line',
        externalHref: 'https://smith.langchain.com/',
      },
    ],
  },
  {
    id: 'workflows',
    label: 'Workflows',
    children: [
      {
        id: 'workflows/list',
        label: 'All workflows',
        icon: 'git-branch',
        route: '/admin/workflows',
        activeOptions: { exact: true },
      },
      {
        id: 'workflows/create',
        label: 'Create workflow',
        icon: 'plus-circle',
        route: '/admin/workflows/create',
        activeOptions: { exact: true },
      },
    ],
  },
  {
    id: 'chats',
    label: 'Chats',
    children: [
      {
        id: 'chats/history',
        label: 'Chats',
        icon: 'history',
        route: '/admin/chats',
        activeOptions: { exact: true },
      },
    ],
  },
  {
    id: 'records',
    label: 'Records',
    children: [
      {
        id: 'records/new',
        label: 'Add Record',
        icon: 'plus',
        route: '/admin/records/new',
        activeOptions: { exact: true },
      },
    ],
  },
  /*
  {
    id: 'clients',
    label: 'Clients',
    children: [
      {
        id: 'clients/list',
        label: 'All clients',
        icon: 'users',
        route: '/admin/clients',
        activeOptions: { exact: false },
      },
    ],
  },
  */
];
