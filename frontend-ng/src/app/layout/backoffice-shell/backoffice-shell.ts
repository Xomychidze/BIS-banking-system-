import { Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';

/** Обёртка разделов бэк-офиса. Навигация по разделам: боковое меню сотрудника (layout/shell). */
@Component({
  selector: 'app-backoffice-shell',
  imports: [RouterOutlet],
  template: '<section class="bo"><router-outlet /></section>',
  styleUrl: './backoffice-shell.scss',
})
export class BackofficeShell {}
