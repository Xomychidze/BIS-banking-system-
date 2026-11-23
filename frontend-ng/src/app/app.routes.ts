import { Routes } from '@angular/router';
import { Shell } from './layout/shell/shell';
import { roleGuard } from './core/auth/role.guard';
export const routes: Routes = [
  {
    path: '',
    component: Shell,
    children: [
      { path: '', pathMatch: 'full', loadComponent: () => import('./features/home/home').then(m => m.Home) },
      { path: 'register', loadComponent: () => import('./features/auth/register/register').then(m => m.Register) },
      { path: 'login', loadComponent: () => import('./features/auth/login/login').then(m => m.Login) },
      { path: 'transfer', loadComponent: () => import('./features/transfer/transfer').then(m => m.Transfer) },
      { path: 'kyc', loadComponent: () => import('./features/kyc/kyc').then(m => m.Kyc) },
      { path: 'cards', loadComponent: () => import('./features/cards/cards').then(m => m.Cards) },
      ...['payments:Платежи', 'loans:Кредиты', 'deposits:Депозиты', 'investments:Инвестиции', 'services:Сервисы', 'settings:Настройки'].map(item => {
      const [path, title] = item.split(':');
      return { path, data: { title }, loadComponent: () => import('./shared/placeholder/placeholder').then(m => m.Placeholder) };}),
      { path: 'dev/msw', loadComponent: () => import('./features/dev/msw-test/msw-test').then(m => m.MswTest) },
      {
          path: 'backoffice',
          canActivate: [roleGuard(['operator', 'admin'])],
          loadComponent: () => import('./layout/backoffice-shell/backoffice-shell').then(m => m.BackofficeShell),
          children: [ /* как было */ 
          { path: '', pathMatch: 'full', loadComponent: () => import('./features/backoffice/kyc-queue/kyc-queue').then(m => m.KycQueue) },
          { path: 'clients', data: { title: 'Клиенты' }, loadComponent: () => import('./shared/placeholder/placeholder').then(m => m.Placeholder) },
          { path: 'audit', data: { title: 'Аудит' }, loadComponent: () => import('./shared/placeholder/placeholder').then(m => m.Placeholder) },
          { path: 'clock', data: { title: 'Демо-часы' }, loadComponent: () => import('./shared/placeholder/placeholder').then(m => m.Placeholder) },
        ],
      },
    ],
  },
];