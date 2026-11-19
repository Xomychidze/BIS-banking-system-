import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { ApiService } from '../../core/api/api.service';
import { errorMessage } from '../../core/api/errors';
import type { Account } from '../../core/api/models';
import { formatMoney } from '../../shared/format-money';
import { parseMoney } from '../../shared/parse-money';

const CURRENCIES: { code: Account['currency']; name: string }[] = [
  { code: 'KZT', name: 'Тенге' },
  { code: 'USD', name: 'Доллар США' },
  { code: 'EUR', name: 'Евро' },
];

/** Открыть счёт: выбор валюты. Закрывается с созданным Account. */
@Component({
  selector: 'app-open-account-dialog',
  imports: [MatDialogModule, MatButtonModule],
  styles: `.opts{display:grid;gap:10px;margin:8px 0}
    .opt{display:flex;gap:12px;align-items:center;padding:12px 14px;border-radius:14px;cursor:pointer;
      border:1px solid var(--mat-sys-outline-variant);background:transparent;color:inherit;font:inherit;text-align:left}
    .opt.on{border-color:var(--mat-sys-primary);background:color-mix(in srgb,var(--mat-sys-primary) 12%,transparent)}
    .err{color:#f87171;margin:8px 0 0;font-size:14px}`,
  template: `
    <h2 mat-dialog-title>Открыть счёт</h2>
    <mat-dialog-content>
      <div class="opts">
        @for (c of currencies; track c.code) {
          <button type="button" class="opt" [class.on]="cur() === c.code" (click)="cur.set(c.code)">
            <b>{{ c.code }}</b> {{ c.name }}
          </button>
        }
      </div>
      @if (error()) { <p class="err">{{ error() }}</p> }
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button mat-button mat-dialog-close>Отмена</button>
      <button mat-flat-button [disabled]="loading()" (click)="open()">{{ loading() ? 'Открываем…' : 'Открыть' }}</button>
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
  imports: [MatDialogModule, MatButtonModule, FormsModule],
  styles: `.in{width:100%;box-sizing:border-box;padding:12px 14px;border-radius:12px;font:inherit;font-size:18px;
      border:1px solid var(--mat-sys-outline-variant);background:var(--mat-sys-surface-container-high);color:inherit}
    .hint{margin:8px 0 0;font-size:13px;color:var(--mat-sys-on-surface-variant)}
    .err{color:#f87171;margin:8px 0 0;font-size:14px}`,
  template: `
    <h2 mat-dialog-title>Пополнить счёт</h2>
    <mat-dialog-content>
      <input class="in" inputmode="decimal" placeholder="Сумма, {{ data.currency }}" autofocus
             [ngModel]="text()" (ngModelChange)="changed($event)" />
      <p class="hint">Демо-режим: деньги зачисляются из кассы банка. Баланс сейчас: {{ fmt(data.balance.amount_minor) }}</p>
      @if (error()) { <p class="err">{{ error() }}</p> }
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button mat-button mat-dialog-close>Отмена</button>
      <button mat-flat-button [disabled]="loading() || minor() === null || minor() === 0" (click)="go()">
        {{ loading() ? 'Зачисляем…' : 'Пополнить' }}
      </button>
    </mat-dialog-actions>`,
})
export class TopupDialog {
  private api = inject(ApiService);
  private ref = inject(MatDialogRef<TopupDialog, Account>);
  protected data = inject<Account>(MAT_DIALOG_DATA);
  text = signal('');
  loading = signal(false);
  error = signal<string | null>(null);
  private key = crypto.randomUUID();

  minor = () => parseMoney(this.text());
  fmt = (n: number) => formatMoney(n, this.data.currency);

  changed(v: string) {
    this.text.set(v);
    this.key = crypto.randomUUID(); // другая сумма = другая операция = новый ключ
  }

  go() {
    const m = this.minor();
    if (!m) return;
    this.loading.set(true);
    this.error.set(null);
    this.api.topup(this.data.id, { amount_minor: m, currency: this.data.currency }, this.key).subscribe({
      next: a => this.ref.close(a),
      error: e => { this.loading.set(false); this.error.set(errorMessage(e)); },
    });
  }
}
