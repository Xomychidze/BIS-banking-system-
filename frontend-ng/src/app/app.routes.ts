import { Routes } from '@angular/router';
import { Shell } from './layout/shell/shell';
import { roleGuard } from './core/auth/role.guard';
import { clientAreaGuard } from './core/auth/staff.guard';
export const routes: Routes = [
  {
    path: '',
    component: Shell,
    children: [
      { path: '', pathMatch: 'full', canActivate: [clientAreaGuard], loadComponent: () => import('./features/home/home').then(m => m.Home) },
      { path: 'register', loadComponent: () => import('./features/auth/register/register').then(m => m.Register) },
      { path: 'login', loadComponent: () => import('./features/auth/login/login').then(m => m.Login) },
      { path: 'statement', canActivate: [clientAreaGuard], loadComponent: () => import('./features/statement/statement').then(m => m.Statement) },
      { path: 'transfer', canActivate: [clientAreaGuard], loadComponent: () => import('./features/transfer/transfer').then(m => m.Transfer) },
      { path: 'kyc', canActivate: [clientAreaGuard], loadComponent: () => import('./features/kyc/kyc').then(m => m.Kyc) },
      { path: 'cards', canActivate: [clientAreaGuard], loadComponent: () => import('./features/cards/cards').then(m => m.Cards) },
      { path: 'payments', canActivate: [clientAreaGuard], loadComponent: () => import('./features/payments/payments').then(m => m.Payments) },
      { path: 'loans', canActivate: [clientAreaGuard], loadComponent: () => import('./features/loans/loans').then(m => m.Loans) },
      { path: 'deposits', canActivate: [clientAreaGuard], loadComponent: () => import('./features/deposits/deposits').then(m => m.Deposits) },
      { path: 'investments', canActivate: [clientAreaGuard], loadComponent: () => import('./features/investments/investments').then(m => m.Investments) },
      { path: 'services', canActivate: [clientAreaGuard], loadComponent: () => import('./features/services/services').then(m => m.Services) },
      { path: 'casino', canActivate: [clientAreaGuard], loadComponent: () => import('./features/casino/casino').then(m => m.Casino) },
      { path: 'chain', canActivate: [clientAreaGuard], loadComponent: () => import('./features/chain/chain').then(m => m.Chain) },
      { path: 'settings', canActivate: [clientAreaGuard], loadComponent: () => import('./features/settings/settings').then(m => m.Settings) },
      { path: 'dev/msw', loadComponent: () => import('./features/dev/msw-test/msw-test').then(m => m.MswTest) },
      {
          path: 'backoffice',
          canActivate: [roleGuard(['operator', 'admin'])],
          loadComponent: () => import('./layout/backoffice-shell/backoffice-shell').then(m => m.BackofficeShell),
          children: [
          { path: '', pathMatch: 'full', loadComponent: () => import('./features/backoffice/overview/overview').then(m => m.Overview) },
          { path: 'kyc', loadComponent: () => import('./features/backoffice/kyc-queue/kyc-queue').then(m => m.KycQueue) },
          { path: 'clients', loadComponent: () => import('./features/backoffice/clients/clients').then(m => m.Clients) },
          { path: 'clients/:id', loadComponent: () => import('./features/backoffice/client-details/client-details').then(m => m.ClientDetails) },
          { path: 'audit', data: { title: 'Аудит' }, loadComponent: () => import('./shared/placeholder/placeholder').then(m => m.Placeholder) },
          { path: 'fraud', loadComponent: () => import('./features/backoffice/fraud-queue/fraud-queue').then(m => m.FraudQueue) },
          { path: 'clock', loadComponent: () => import('./features/backoffice/demo-clock/demo-clock').then(m => m.DemoClockPage) },
        ],
      },
    ],
  },
];