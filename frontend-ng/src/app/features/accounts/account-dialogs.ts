import { Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { ApiService } from '../../core/api/api.service';
import { errorMessage } from '../../core/api/errors';
import type { Account } from '../../core/api/models';
import { formatMoney } from '../../shared/format-money';
import { parseMoney } from '../../shared/parse-money';
import { CURRENCY_SYMBOL, QUICK_AMOUNTS, groupDigits } from '../../shared/money-ui';
import { TPipe } from '../../core/i18n/i18n';

const CURRENCIES: { code: Account['currency']; name: string }[] = [
  { code: 'KZT', name: 'Тенге' },
  { code: 'USD', name: 'Доллар США' },
  { code: 'EUR', name: 'Евро' },
];

/** Открыть счёт: выбор валюты. Закрывается с созданным Account. */
@Component({
  selector: 'app-open-account-dialog',
  imports: [TPipe, MatDialogModule, MatButtonModule],
  styles: `.opts{display:grid;gap:10px;margin:8px 0}
    .opt{display:flex;gap:12px;align-items:center;padding:12px 14px;border-radius:14px;cursor:pointer;
      border:1px solid var(--mat-sys-outline-variant);background:transparent;color:inherit;font:inherit;text-align:left}
    .opt.on{border-color:var(--mat-sys-primary);background:color-mix(in srgb,var(--mat-sys-primary) 12%,transparent)}
    .err{color:#f87171;margin:8px 0 0;font-size:14px}`,
  template: `
    <h2 mat-dialog-title>{{ 'Открыть счёт' | t }}</h2>
    <mat-dialog-content>
      <div class="opts">
        @for (c of currencies; track c.code) {
          <button type="button" class="opt" [class.on]="cur() === c.code" (click)="cur.set(c.code)">
            <b>{{ c.code }}</b> {{ c.name | t }}
          </button>
        }
      </div>
      @if (error()) { <p class="err">{{ error() }}</p> }
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button mat-button mat-dialog-close>{{ 'Отмена' | t }}</button>
      <button mat-flat-button [disabled]="loading()" (click)="open()">{{ (loading() ? 'Открываем…' : 'Открыть') | t }}</button>
    </mat-dialog-actions>`,
})
export class OpenAccountDialog {
  private api = inject(ApiService);
  private ref = inject(MatDialogRef<OpenAccountDialog, Account>);
  protected currencies = CURRENCIES;
  cur = signal<Account['currency']>('KZT');
  loading = signal(false);
  error = signal<string | null>(null);

  open() {
    this.loading.set(true);
    this.error.set(null);
    this.api.openAccount(this.cur()).subscribe({
      next: a => this.ref.close(a),
      error: e => { this.loading.set(false); this.error.set(errorMessage(e)); },
    });
  }
}

/** Демо-пополнение. Idempotency-Key живёт, пока сумма не менялась: повтор после обрыва связи не задвоит деньги. */
@Component({
  selector: 'app-topup-dialog',
  imports: [TPipe, MatDialogModule, FormsModule],
  templateUrl: './topup-dialog.html',
  styleUrl: './topup-dialog.scss',
})
export class TopupDialog {
  private api = inject(ApiService);
  private ref = inject(MatDialogRef<TopupDialog, Account>);
  protected data = inject<Account>(MAT_DIALOG_DATA);
  protected name = CURRENCIES.find(c => c.code === this.data.currency)?.name ?? this.data.currency;
  protected last4 = (this.data.number ?? this.data.id).slice(-4);
  protected symbol = CURRENCY_SYMBOL[this.data.currency];
  protected quick = QUICK_AMOUNTS[this.data.currency];
  text = signal('');
  loading = signal(false);
  error = signal<string | null>(null);
  private key = crypto.randomUUID();

  minor = computed(() => parseMoney(this.text()));
  valid = computed(() => !!this.minor());
  invalid = computed(() => this.text().trim() !== '' && !this.valid());
  fmt = (n: number) => formatMoney(n, this.data.currency);
  group = groupDigits;

  changed(v: string) {
    this.text.set(v);
    this.error.set(null);
    this.key = crypto.randomUUID(); // другая сумма = другая операция = новый ключ
  }

  pick(q: number) {
    this.changed(this.group(q));
  }

  go() {
    const m = this.minor();
    if (!m || this.loading()) return;
    this.loading.set(true);
    this.error.set(null);
    this.api.topup(this.data.id, { amount_minor: m, currency: this.data.currency }, this.key).subscribe({
      next: a => this.ref.close(a),
      error: e => { this.loading.set(false); this.error.set(errorMessage(e)); },
    });
  }
}
