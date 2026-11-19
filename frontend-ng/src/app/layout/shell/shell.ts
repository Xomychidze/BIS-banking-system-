import { Component, computed, inject, signal } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from '../../core/auth/auth.service';
import { MatDialog } from '@angular/material/dialog';

@Component({
  selector: 'app-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './shell.html',
  styleUrl: './shell.scss',
})
export class Shell {
  auth = inject(AuthService);
  private router = inject(Router);
  private dialog = inject(MatDialog);

  links = computed(() => {
    const role = this.auth.role();
    const l = [
      { to: '/', label: 'Главная', icon: 'home', exact: true },
      { to: '/transfer', label: 'Переводы', icon: 'swap_horiz', exact: false },
      { to: '/payments', label: 'Платежи', icon: 'receipt_long', exact: false },
      { to: '/cards', label: 'Карты', icon: 'credit_card', exact: false },
      { to: '/loans', label: 'Кредиты', icon: 'percent', exact: false },
      { to: '/deposits', label: 'Депозиты', icon: 'layers', exact: false },
      { to: '/investments', label: 'Инвестиции', icon: 'bar_chart', exact: false },
      { to: '/services', label: 'Сервисы', icon: 'grid_view', exact: false },
      { to: '/kyc', label: 'Верификация', icon: 'verified_user', exact: false },
      { to: '/settings', label: 'Настройки', icon: 'settings', exact: false },
    ];
    if (role === 'operator' || role === 'admin') {
      l.push({ to: '/backoffice', label: 'Бэк-офис', icon: 'admin_panel_settings', exact: false });
    }
    return l;
  });

  dark = signal(true);

  menuOpen = signal(false);

  private nameParts = computed(() =>
    (this.auth.user()?.full_name ?? '').trim().split(/\s+/).filter(Boolean),
  );

  /** «Назарбаева Аяна» -> «АН» */
  initials = computed(() => {
    const p = this.nameParts();
    return ((p[1]?.[0] ?? p[0]?.[0] ?? '') + (p[0]?.[0] ?? '')).toUpperCase().slice(0, 2);
  });

  /** «Назарбаева Аяна» -> «Аяна Н.» */
  shortName = computed(() => {
    const p = this.nameParts();
    return p.length > 1 ? `${p[1]} ${p[0][0]}.` : (p[0] ?? '');
  });

  constructor() {
    document.documentElement.style.colorScheme = 'dark';
  }

  async openCalculator() {
    const { CalculatorDialog } = await import('../../features/calculator/calculator-dialog');
    this.dialog.open(CalculatorDialog, { width: '580px', maxWidth: '95vw', autoFocus: false });
  }

  async openRates() {
    const { RatesDialog } = await import('../../features/rates/rates-dialog');
    this.dialog.open(RatesDialog, { width: '580px', maxWidth: '95vw', autoFocus: false });
  }
  
  logout() {
    this.auth.logout().subscribe(() => this.router.navigateByUrl('/login'));
  }

  toggleTheme() {
    this.dark.update(v => !v);
    document.documentElement.style.colorScheme = this.dark() ? 'dark' : 'light';
  }
}