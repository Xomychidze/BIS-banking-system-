import { DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { RouterLink } from '@angular/router';
import { OpenAccountDialog, TopupDialog } from '../accounts/account-dialogs';
import { ApiService } from '../../core/api/api.service';
import { errorMessage } from '../../core/api/errors';
import { AuthService } from '../../core/auth/auth.service';
import { formatMoney } from '../../shared/format-money';
import type { Account, StatementEntry } from '../../core/api/models';
import { TPipe } from '../../core/i18n/i18n';
import { txText } from '../../core/i18n/tx-text';

const STATUS: Record<Account['status'], { label: string; icon: string }> = {
  active: { label: 'Активен', icon: 'check_circle' },
  frozen: { label: 'Заморожен', icon: 'ac_unit' },
  closed: { label: 'Закрыт', icon: 'block' },
};

const CURRENCY_NAME: Record<Account['currency'], string> = {
  KZT: 'Тенге',
  USD: 'Доллар США',
  EUR: 'Евро',
};

@Component({
  selector: 'app-home',
  imports: [TPipe, DatePipe, RouterLink, MatButtonModule],
  templateUrl: './home.html',
  styleUrl: './home.scss',
})
export class Home implements OnInit {
  private api = inject(ApiService);
  protected auth = inject(AuthService);
  private dialog = inject(MatDialog);

  protected readonly formatMoney = formatMoney;
  protected readonly txText = txText;
  protected readonly STATUS = STATUS;
  protected readonly CURRENCY_NAME = CURRENCY_NAME;

  protected readonly quick = [
    { icon: 'swap_horiz', label: 'Перевод', to: '/transfer', gray: false },
    { icon: 'credit_card', label: 'Мои карты', to: '/cards', gray: false },
    { icon: 'receipt', label: 'Выписка', to: '/statement', gray: false },
    { icon: 'savings', label: 'Вклады', to: '/deposits', gray: false },
    { icon: 'verified_user', label: 'Верификация', to: '/kyc', gray: false },
    { icon: 'grid_view', label: 'Ещё', to: '/services', gray: true },
  ];

  protected readonly KIND: Record<StatementEntry['kind'], { icon: string; out: boolean; color: string }> = {
    transfer_in: { icon: 'add', out: false, color: 'green' },
    transfer_out: { icon: 'swap_horiz', out: true, color: 'dark' },
    topup: { icon: 'add_card', out: false, color: 'green' },
    fx: { icon: 'currency_exchange', out: false, color: 'green' },
    interest: { icon: 'percent', out: false, color: 'green' },
    fee: { icon: 'smartphone', out: true, color: 'blue' },
    reversal: { icon: 'undo', out: false, color: 'green' },
  };

  ops = signal<StatementEntry[]>([]);

  /** −50 000 ₸ / +100 000 ₸ */
  signed(e: StatementEntry) {
    const txt = formatMoney(Math.abs(e.amount.amount_minor), e.amount.currency).replace(',00', '');
    return (this.KIND[e.kind].out ? '−' : '+') + txt;
  }

  accounts = signal<Account[]>([]);
  loading = signal(true);
  error = signal<string | null>(null);

  firstName = computed(() => {
    const parts = (this.auth.user()?.full_name ?? '').trim().split(/\s+/).filter(Boolean);
    return parts[1] ?? parts[0] ?? '';
  });
  activeCount = computed(() => this.accounts().filter(a => a.status === 'active').length);

  openAccount() {
    this.dialog.open(OpenAccountDialog, { width: '380px' }).afterClosed().subscribe(a => a && this.load());
  }

  topup(a: Account) {
    this.dialog.open(TopupDialog, { width: '460px', maxWidth: '95vw', data: a, autoFocus: '#topup-amount' }).afterClosed().subscribe(r => r && this.load());
  }

  ngOnInit() {
    this.load();
  }

  load() {
    if (!this.auth.isAuthenticated()) {
      this.loading.set(false);
      return;
    }
    this.loading.set(true);
    this.error.set(null);
    this.api.accounts().subscribe({
      next: items => {
        this.accounts.set(items);
          if (items[0]) {
            this.api.statement(items[0].id).subscribe({
              next: p => this.ops.set(p.items),
              error: () => this.ops.set([]),
          });
        }
        this.loading.set(false);
      },
      error: e => {
        this.error.set(errorMessage(e));
        this.loading.set(false);
      },
    });
  }
}