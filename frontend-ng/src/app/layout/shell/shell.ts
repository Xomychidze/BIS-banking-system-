import { DatePipe } from '@angular/common';
import { Component, computed, effect, inject, signal } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from '../../core/auth/auth.service';
import { MatDialog } from '@angular/material/dialog';
import { ThemeService } from '../../core/theme.service';
import { ApiService } from '../../core/api/api.service';
import { isStaffRole } from '../../core/auth/staff.guard';
import { StaffCounters } from '../../core/staff-counters.service';
import { TPipe } from '../../core/i18n/i18n';
import { LangSwitch } from '../../shared/lang-switch/lang-switch';
import { SiteSearch } from './site-search';

interface NavLink { to: string; label: string; icon: string; exact: boolean; badge?: number | null }

@Component({
  selector: 'app-shell',
  imports: [TPipe, LangSwitch, SiteSearch, DatePipe, RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './shell.html',
  styleUrl: './shell.scss',
})
export class Shell {
  auth = inject(AuthService);
  private router = inject(Router);
  private dialog = inject(MatDialog);

  /** Сотрудник банка (оператор, админ): видит рабочее место, а не клиентские продукты. */
  staff = computed(() => isStaffRole(this.auth.role()));
  roleLabel = computed(() => (this.auth.role() === 'admin' ? 'Администратор' : 'Оператор'));
  home = computed(() => (this.staff() ? '/backoffice' : '/'));

  links = computed<NavLink[]>(() => {
    if (this.staff()) {
      return [
        { to: '/backoffice', label: 'Обзор', icon: 'space_dashboard', exact: true },
        { to: '/backoffice/kyc', label: 'Очередь KYC', icon: 'fact_check', exact: false, badge: this.counters.kycPending() },
        { to: '/backoffice/fraud', label: 'Антифрод', icon: 'gpp_maybe', exact: false, badge: this.counters.fraudPending() },
        { to: '/backoffice/clients', label: 'Клиенты', icon: 'group', exact: false },
        { to: '/backoffice/clock', label: 'Демо-часы', icon: 'schedule', exact: false },
      ];
    }
    return [
      { to: '/', label: 'Главная', icon: 'home', exact: true },
      { to: '/statement', label: 'Выписка', icon: 'receipt', exact: false },
      { to: '/transfer', label: 'Переводы', icon: 'swap_horiz', exact: false },
      { to: '/cards', label: 'Карты', icon: 'credit_card', exact: false },
      { to: '/loans', label: 'Кредиты', icon: 'percent', exact: false },
      { to: '/deposits', label: 'Вклады', icon: 'savings', exact: false },
      { to: '/chain', label: 'Блокчейн', icon: 'link', exact: false },
      { to: '/casino', label: 'Казино', icon: 'casino', exact: false },
      { to: '/services', label: 'Сервисы', icon: 'grid_view', exact: false },
      { to: '/kyc', label: 'Верификация', icon: 'verified_user', exact: false },
      { to: '/settings', label: 'Настройки', icon: 'settings', exact: false },
    ];
  });

  private counters = inject(StaffCounters);
  private api = inject(ApiService);
  bankNow = signal<string | null>(null);

  constructor() {
    // Счётчики очередей и банковская дата нужны только сотруднику; при выходе всё сбрасываем.
    effect(() => {
      if (this.staff()) {
        this.counters.start();
        this.api.demoClock().subscribe({ next: c => this.bankNow.set(c.now), error: () => this.bankNow.set(null) });
      } else {
        this.counters.stop();
      }
    });
  }

  /** Поиск в шапке у сотрудника: клиент по email. */
  findClient(e: Event) {
    e.preventDefault();
    const q = (new FormData(e.target as HTMLFormElement).get('q') ?? '').toString().trim();
    this.router.navigate(['/backoffice/clients'], { queryParams: q ? { q } : {} });
  }

  private theme = inject(ThemeService);
  dark = this.theme.dark;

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
    this.theme.toggle();
  }
}