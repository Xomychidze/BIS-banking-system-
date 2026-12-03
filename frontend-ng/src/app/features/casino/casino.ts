import { DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { forkJoin } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { errorMessage, problemOf } from '../../core/api/errors';
import type { CasinoBet, CasinoRules, CasinoSeed, CasinoVerify } from '../../core/api/extra.model';
import type { Account } from '../../core/api/models';
import { formatMoney } from '../../shared/format-money';
import { createToast } from '../../shared/money-ui';
import { parseMoney } from '../../shared/parse-money';

/** Та же формула, что в бэкенде (apps/casino/fair.py): выплата = ставка * 99 / шанс. */
export const payoutMinor = (amount: number, target: number) => Math.floor((amount * 99) / target);

@Component({
  selector: 'app-casino',
  imports: [DatePipe],
  templateUrl: './casino.html',
  styleUrls: ['../../shared/page-kit.scss', './casino.scss'],
})
export class Casino implements OnInit {
  private api = inject(ApiService);
  protected readonly money = formatMoney;
  protected readonly toast = createToast();

  rules = signal<CasinoRules | null>(null);
  seed = signal<CasinoSeed | null>(null);
  accounts = signal<Account[]>([]);
  bets = signal<CasinoBet[]>([]);
  loading = signal(true);
  error = signal<string | null>(null);

  accountId = signal('');
  amountText = signal('1 000');
  target = signal(50);
  clientSeedText = signal('');
  placing = signal(false);
  formError = signal<string | null>(null);
  last = signal<CasinoBet | null>(null);
  revealed = signal<CasinoSeed | null>(null);
  verify = signal<Record<string, CasinoVerify | 'loading'>>({});

  kztAccounts = computed(() => this.accounts().filter(a => a.currency === 'KZT' && a.status === 'active'));
  account = computed(() => this.kztAccounts().find(a => a.id === this.accountId()) ?? null);
  amountMinor = computed(() => parseMoney(this.amountText()));
  win = computed(() => { const m = this.amountMinor(); return m ? payoutMinor(m, this.target()) : 0; });
  multiplier = computed(() => (99 / this.target()).toFixed(2));

  invalid = computed(() => {
    const r = this.rules(), a = this.account(), m = this.amountMinor();
    if (!a) return 'Нужен активный счёт в тенге';
    if (m === null) return 'Введите сумму, например 1 000';
    if (r && m < r.min_bet.amount_minor) return `Минимальная ставка ${formatMoney(r.min_bet.amount_minor, 'KZT')}`;
    if (r && m > r.max_bet.amount_minor) return `Максимальная ставка ${formatMoney(r.max_bet.amount_minor, 'KZT')}`;
    if (m > a.balance.amount_minor) return 'На счёте недостаточно денег';
    if (r && this.win() > r.max_payout.amount_minor) return 'Выигрыш выше максимального, уменьшите ставку';
    return null;
  });

  ngOnInit() { this.load(); }

  load() {
    this.loading.set(true);
    this.error.set(null);
    forkJoin({ rules: this.api.casinoRules(), seed: this.api.casinoSeed(), accounts: this.api.accounts(), bets: this.api.casinoBets() }).subscribe({
      next: ({ rules, seed, accounts, bets }) => {
        this.rules.set(rules); this.seed.set(seed); this.accounts.set(accounts); this.bets.set(bets);
        if (!accounts.some(a => a.id === this.accountId() && a.currency === 'KZT')) {
          this.accountId.set(accounts.find(a => a.currency === 'KZT' && a.status === 'active')?.id ?? '');
        }
        this.loading.set(false);
      },
      error: e => { this.error.set(errorMessage(e)); this.loading.set(false); },
    });
  }

  setTarget(e: Event) { this.target.set(Number((e.target as HTMLInputElement).value)); }

  place() {
    const a = this.account(), m = this.amountMinor();
    if (this.invalid() || !a || m === null || this.placing()) return;
    this.placing.set(true);
    this.formError.set(null);
    this.api.casinoBet({ account_id: a.id, amount: { amount_minor: m, currency: 'KZT' }, target: this.target() }).subscribe({
      next: b => {
        this.placing.set(false);
        this.last.set(b);
        this.toast.show(b.win ? `Выигрыш ${formatMoney(b.payout.amount_minor, 'KZT')}` : 'Не повезло, попробуйте ещё');
        this.load();
      },
      error: e => { this.placing.set(false); this.formError.set(this.betError(e)); },
    });
  }

  rotate() {
    this.api.casinoRotate(this.clientSeedText().trim() || undefined).subscribe({
      next: r => {
        this.revealed.set(r.revealed);
        this.clientSeedText.set('');
        this.toast.show('Сид заменён, старый раскрыт: ставки можно проверить');
        this.load();
      },
      error: e => this.error.set(errorMessage(e)),
    });
  }

  check(b: CasinoBet) {
    this.verify.update(v => ({ ...v, [b.id]: 'loading' }));
    this.api.casinoVerify(b.id).subscribe({
      next: r => this.verify.update(v => ({ ...v, [b.id]: r })),
      error: e => { this.verify.update(v => { const { [b.id]: _, ...rest } = v; return rest; }); this.error.set(errorMessage(e)); },
    });
  }

  verdict(id: string): CasinoVerify | null { const v = this.verify()[id]; return v && v !== 'loading' ? v : null; }
  isLoading(id: string) { return this.verify()[id] === 'loading'; }
  allOk(v: Extract<CasinoVerify, { verifiable: true }>) { return v.hash_matches && v.roll_matches && v.win_matches; }

  private betError(e: unknown) {
    const p = problemOf(e);
    if (p?.code === 'validation_error' && p.errors?.[0]) return `Проверьте данные: ${p.errors[0].message}`;
    return (p as { detail?: string } | null)?.detail ?? errorMessage(e);
  }
}
