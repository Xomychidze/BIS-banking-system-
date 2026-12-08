import { DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { errorMessage, problemOf } from '../../core/api/errors';
import type { Account, Deposit } from '../../core/api/models';
import { formatMoney } from '../../shared/format-money';
import { CURRENCY_SYMBOL, createToast } from '../../shared/money-ui';
import { parseMoney } from '../../shared/parse-money';
import { TPipe, plural, t } from '../../core/i18n/i18n';

/** Как в бэкенде (services/bank/apps/lending/deposits.py): ставку выбирает банк по сроку. */
const RATE_TABLE: [upto: number, bps: number][] = [[89, 800], [179, 1000], [365, 1200]];
export const rateForTerm = (days: number) => RATE_TABLE.find(([upto]) => days <= upto)?.[1] ?? 1200;

/** Проценты за days дней, целые тиыны с округлением половины вверх (та же формула, что в БД). */
export const interestMinor = (p: number, bps: number, days: number) =>
  Math.floor((2 * p * bps * days + 10000 * 365) / (2 * 10000 * 365));

const MIN_TERM = 30, MAX_TERM = 365;
const MIN_MAJOR = 1_000, MAX_MAJOR = 10_000_000;
const MAX_ACTIVE = 5;

@Component({
  selector: 'app-deposits',
  imports: [TPipe, DatePipe, RouterLink],
  templateUrl: './deposits.html',
  styleUrls: ['../../shared/page-kit.scss', './deposits.scss'],
})
export class Deposits implements OnInit {
  private api = inject(ApiService);

  protected readonly money = formatMoney;
  protected readonly SYM = CURRENCY_SYMBOL;
  protected readonly toast = createToast();
  protected readonly MIN_TERM = MIN_TERM;
  protected readonly MAX_TERM = MAX_TERM;
  protected readonly MAX_ACTIVE = MAX_ACTIVE;
  protected readonly tiers = RATE_TABLE.map(([upto, bps], i) => ({
    from: i === 0 ? MIN_TERM : RATE_TABLE[i - 1][0] + 1, upto, pct: bps / 100,
  }));

  deposits = signal<Deposit[]>([]);
  accounts = signal<Account[]>([]);
  bankNow = signal<string | null>(null);
  loading = signal(true);
  error = signal<string | null>(null);

  // форма открытия
  accountId = signal<string>('');
  amountText = signal('100 000');
  term = signal(180);
  opening = signal(false);
  formError = signal<string | null>(null);

  // закрытие: id вклада, для которого показано подтверждение
  confirmId = signal<string | null>(null);
  closing = signal<string | null>(null);

  active = computed(() => this.deposits().filter(d => d.status === 'active'));
  closed = computed(() => this.deposits().filter(d => d.status === 'closed'));
  openAccounts = computed(() => this.accounts().filter(a => a.status === 'active'));
  account = computed(() => this.accounts().find(a => a.id === this.accountId()) ?? null);

  rateBps = computed(() => rateForTerm(this.term()));
  termPct = computed(() => `${((this.term() - MIN_TERM) / (MAX_TERM - MIN_TERM)) * 100}%`);
  amountMinor = computed(() => parseMoney(this.amountText()));
  expected = computed(() => {
    const m = this.amountMinor();
    return m ? interestMinor(m, this.rateBps(), this.term()) : 0;
  });

  /** Текст проблемы с формой или null, если можно открывать. */
  invalid = computed(() => {
    const a = this.account(), m = this.amountMinor();
    if (!a) return 'Выберите счёт';
    if (m === null) return 'Введите сумму, например 150 000';
    if (m < MIN_MAJOR * 100) return t('Минимум {sum}', { sum: `${MIN_MAJOR.toLocaleString('ru-RU')} ${this.SYM[a.currency]}` });
    if (m > MAX_MAJOR * 100) return t('Максимум {sum}', { sum: `${MAX_MAJOR.toLocaleString('ru-RU')} ${this.SYM[a.currency]}` });
    if (m > a.balance.amount_minor) return 'На счёте недостаточно денег';
    if (this.active().length >= MAX_ACTIVE) return t('Не больше {n} активных вкладов', { n: MAX_ACTIVE });
    return null;
  });

  totalActive = computed(() => {
    const byCur = new Map<string, { body: number; interest: number }>();
    for (const d of this.active()) {
      const t = byCur.get(d.amount.currency) ?? { body: 0, interest: 0 };
      t.body += d.amount.amount_minor;
      t.interest += d.accrued_interest.amount_minor;
      byCur.set(d.amount.currency, t);
    }
    return [...byCur].map(([currency, t]) => ({ currency: currency as Account['currency'], ...t }));
  });

  ngOnInit() { this.load(); }

  load() {
    this.loading.set(true);
    this.error.set(null);
    forkJoin({ deposits: this.api.deposits(), accounts: this.api.accounts() }).subscribe({
      next: ({ deposits, accounts }) => {
        this.deposits.set(deposits);
        this.accounts.set(accounts);
        if (!accounts.some(a => a.id === this.accountId() && a.status === 'active')) {
          this.accountId.set(accounts.find(a => a.status === 'active')?.id ?? '');
        }
        this.loading.set(false);
      },
      error: e => { this.error.set(errorMessage(e)); this.loading.set(false); },
    });
    // Банковская дата: чтобы после перемотки демо-часов было видно, «какое сегодня число» для процентов.
    this.api.demoClock().subscribe({ next: c => this.bankNow.set(c.now), error: () => this.bankNow.set(null) });
  }

  setTerm(e: Event) { this.term.set(Number((e.target as HTMLInputElement).value)); }

  open() {
    const a = this.account(), m = this.amountMinor();
    if (this.invalid() || !a || m === null || this.opening()) return;
    this.opening.set(true);
    this.formError.set(null);
    this.api.openDeposit({ account_id: a.id, amount: { amount_minor: m, currency: a.currency }, term_days: this.term() }).subscribe({
      next: d => {
        this.opening.set(false);
        this.toast.show(t('Вклад открыт: {sum} под {rate}', { sum: formatMoney(d.amount.amount_minor, d.amount.currency), rate: this.pct(d.rate_bps) }));
        this.load();
      },
      error: e => { this.opening.set(false); this.formError.set(this.depositError(e)); },
    });
  }

  close(d: Deposit) {
    if (this.closing()) return;
    this.closing.set(d.id);
    this.api.closeDeposit(d.id).subscribe({
      next: r => {
        this.closing.set(null);
        this.confirmId.set(null);
        this.toast.show(t('Вклад закрыт, на счёт вернулось {sum}', { sum: formatMoney(r.payout?.amount_minor ?? r.amount.amount_minor, r.amount.currency) }));
        this.load();
      },
      error: e => { this.closing.set(null); this.confirmId.set(null); this.error.set(errorMessage(e)); this.load(); },
    });
  }

  /** Ошибки бэкенда понятным текстом (общий словарь + поле из validation_error). */
  private depositError(e: unknown) {
    const p = problemOf(e);
    if (p?.code === 'limit_exceeded') return t('Не больше {n} активных вкладов. Закройте один, чтобы открыть новый.', { n: MAX_ACTIVE });
    if (p?.code === 'validation_error' && p.errors?.[0]) return t('Проверьте данные: {msg}', { msg: p.errors[0].message ?? '' });
    return errorMessage(e);
  }

  /** Доля срока, прошедшая с открытия, 0..100. */
  progress(d: Deposit) { return Math.min(100, (d.days_elapsed / d.term_days) * 100); }
  pct(bps: number) { return (bps / 100).toLocaleString('ru-RU') + '%'; }
  accountTail(id: string) {
    const a = this.accounts().find(x => x.id === id);
    return '•••• ' + (a?.number ?? id).slice(-4);
  }
  daysWord(n: number) { return plural(n, ['день', 'дня', 'дней']); }
}
