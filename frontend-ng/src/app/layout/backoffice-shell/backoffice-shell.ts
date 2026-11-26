import { Component } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-backoffice-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './backoffice-shell.html',
  styleUrl: './backoffice-shell.scss',
})
export class BackofficeShell {
  links = [
    { to: '/backoffice', label: 'Очередь KYC', icon: 'fact_check', exact: true },
    { to: '/backoffice/clients', label: 'Клиенты', icon: 'group', exact: false },
    { to: '/backoffice/fraud', label: 'Антифрод', icon: 'shield', exact: false },
    { to: '/backoffice/audit', label: 'Аудит', icon: 'history', exact: false },
    { to: '/backoffice/clock', label: 'Демо-часы', icon: 'schedule', exact: false },
  ];
}