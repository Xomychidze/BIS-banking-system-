import { Component, computed, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { AuthService } from '../../core/auth/auth.service';
import { ThemeService } from '../../core/theme.service';
import { createToast } from '../../shared/money-ui';

const ROLE = { client: 'Клиент', operator: 'Оператор', admin: 'Администратор' } as const;
const KYC = {
  none: { text: 'Не пройдена', icon: 'error', cls: 'warn' },
  pending: { text: 'На проверке', icon: 'hourglass_top', cls: 'wait' },
  approved: { text: 'Подтверждена', icon: 'verified', cls: 'ok' },
  rejected: { text: 'Отклонена', icon: 'cancel', cls: 'bad' },
} as const;

interface Prefs { push: boolean; email: boolean; promo: boolean }
const PREFS_KEY = 'nurbank.prefs';

@Component({
  selector: 'app-settings',
  imports: [RouterLink],
  templateUrl: './settings.html',
  styleUrls: ['../../shared/page-kit.scss', './settings.scss'],
})
export class Settings {
  protected auth = inject(AuthService);
  protected theme = inject(ThemeService);
  private router = inject(Router);
  protected readonly toast = createToast();
  protected readonly ROLE = ROLE;

  user = this.auth.user;
  kyc = computed(() => KYC[this.user()?.kyc_status ?? 'none']);
  initials = computed(() => {
    const p = (this.user()?.full_name ?? '').trim().split(/\s+/).filter(Boolean);
    return ((p[1]?.[0] ?? p[0]?.[0] ?? '') + (p[0]?.[0] ?? '')).toUpperCase().slice(0, 2) || '?';
  });

  /** Настройки уведомлений хранятся только в этом браузере (на сервере их пока нет). */
  prefs = signal<Prefs>(this.loadPrefs());

  toggle(key: keyof Prefs) {
    this.prefs.update(p => ({ ...p, [key]: !p[key] }));
    try { localStorage.setItem(PREFS_KEY, JSON.stringify(this.prefs())); } catch { /* приватный режим */ }
  }

  soon(what: string) {
    this.toast.show(`${what}: появится в следующей версии.`);
  }

  logout() {
    this.auth.logout().subscribe(() => this.router.navigateByUrl('/login'));
  }

  private loadPrefs(): Prefs {
    const def: Prefs = { push: true, email: true, promo: false };
    try { return { ...def, ...JSON.parse(localStorage.getItem(PREFS_KEY) ?? '{}') }; } catch { return def; }
  }
}
