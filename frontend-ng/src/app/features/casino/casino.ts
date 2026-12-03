import { DatePipe } from '@angular/common';
import { Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { forkJoin } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { errorMessage, problemOf } from '../../core/api/errors';
import type { CasinoBet, CasinoRules, CasinoSeed, CasinoVerify } from '../../core/api/extra.model';
import type { Account } from '../../core/api/models';
import { formatMoney } from '../../shared/format-money';
import { createToast } from '../../shared/money-ui';
import { parseMoney } from '../../shared/parse-money';

/** Та же формула, что в бэкенде (apps/casino/fair.py): выплата костей = ставка * 99 / шанс. */
export const payoutMinor = (amount: number, target: number) => Math.floor((amount * 99) / target);

/** Символы слота (имена приходят с бэкенда, apps/casino/slots.py). */
export const SYMBOL: Record<string, string> = { cherry: '🍒', lemon: '🍋', bell: '🔔', diamond: '💎', seven: '7️⃣' };
const SYMBOL_KEYS = Object.keys(SYMBOL);
const COMBO_ICONS: Record<string, string> = {
  'seven seven seven': '7️⃣7️⃣7️⃣', 'diamond diamond diamond': '💎💎💎', 'bell bell bell': '🔔🔔🔔',
  'lemon lemon lemon': '🍋🍋🍋', 'cherry cherry cherry': '🍒🍒🍒', 'две cherry': '🍒🍒', 'любая пара': 'любая пара',
};
const CHIPS = [100, 500, 1_000, 5_000, 10_000];

@Component({
  selector: 'app-casino',
  imports: [DatePipe],
  templateUrl: './casino.html',
  styleUrls: ['../../shared/page-kit.scss', './casino.scss'],
})
export class Casino implements OnInit, OnDestroy {
  private api = inject(ApiService);
  protected readonly money = formatMoney;
  protected readonly toast = createToast();
  protected readonly symbol = (k: string) => SYMBOL[k] ?? '❔';
  protected readonly comboIcon = (c: string) => COMBO_ICONS[c] ?? c;
  protected readonly chips = CHIPS;

  game = signal<'slots' | 'dice'>('slots');
  rules = signal<CasinoRules | null>(null);
  seed = signal<CasinoSeed | null>(null);
  accounts = signal<Account[]>([]);
  bets = signal<CasinoBet[]>([]);
  loading = signal(true);
  error = signal<string | null>(null);

  accountId = signal('');
  amountText = signal('500');
  target = signal(50);
  clientSeedText = signal('');
  placing = signal(false);
  formError = signal<string | null>(null);
  last = signal<CasinoBet | null>(null);
  revealed = signal<CasinoSeed | null>(null);
  verify = signal<Record<string, CasinoVerify | 'loading'>>({});

  // барабаны слота
  reels = signal<string[]>(['seven', 'diamond', 'cherry']);
  stopped = signal<boolean[]>([true, true, true]);
  spinning = computed(() => this.stopped().some(s => !s));
  private timers: ReturnType<typeof setTimeout>[] = [];
  private ticker?: ReturnType<typeof setInterval>;

  kztAccounts = computed(() => this.accounts().filter(a => a.currency === 'KZT' && a.status === 'active'));
  account = computed(() => this.kztAccounts().find(a => a.id === this.accountId()) ?? null);
  amountMinor = computed(() => parseMoney(this.amountText()));
  win = computed(() => { const m = this.amountMinor(); return m ? payoutMinor(m, this.target()) : 0; });
  multiplier = computed(() => (99 / this.target()).toFixed(2));
  lastSlot = computed(() => { const b = this.last(); return b && b.game === 'slots' ? b : null; });
  lastDice = computed(() => { const b = this.last(); return b && b.game === 'dice' ? b : null; });
  lossLeft = computed(() => { const r = this.rules(); return r ? Math.max(0, r.daily_loss_limit.amount_minor - r.lost_last_24h.amount_minor) : 0; });

  invalid = computed(() => {
    const r = this.rules(), a = this.account(), m = this.amountMinor();
    if (!a) return 'Нужен активный счёт в тенге';
    if (m === null) return 'Введите сумму, например 500';
    if (r && m < r.min_bet.amount_minor) return `Минимальная ставка ${formatMoney(r.min_bet.amount_minor, 'KZT')}`;
    const max = this.game() === 'slots' ? r?.slots.max_bet.amount_minor : r?.max_bet.amount_minor;
    if (max && m > max) return `Максимальная ставка ${formatMoney(max, 'KZT')}`;
    if (m > a.balance.amount_minor) return 'На счёте недостаточно денег';
    if (this.game() === 'dice' && r && this.win() > r.max_payout.amount_minor) return 'Выигрыш выше максимального, уменьшите ставку';
    return null;
  });

  ngOnInit() { this.load(); }
  ngOnDestroy() { this.timers.forEach(clearTimeout); clearInterval(this.ticker); }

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

  setGame(g: 'slots' | 'dice') { if (!this.placing()) { this.game.set(g); this.formError.set(null); } }
  setChip(n: number) { this.amountText.set(String(n)); }
  setTarget(e: Event) { this.target.set(Number((e.target as HTMLInputElement).value)); }

  play() {
    const a = this.account(), m = this.amountMinor();
    if (this.invalid() || !a || m === null || this.placing()) return;
    const slots = this.game() === 'slots';
    this.placing.set(true);
    this.formError.set(null);
    this.last.set(null);
    const started = Date.now();
    if (slots) this.startSpin();
    this.api.casinoBet({ account_id: a.id, amount: { amount_minor: m, currency: 'KZT' }, game: this.game(), ...(slots ? {} : { target: this.target() }) }).subscribe({
      next: b => {
        const done = () => { this.placing.set(false); this.last.set(b); this.toast.show(this.resultText(b)); this.load(); };
        if (!slots) return done();
        const wait = Math.max(0, 900 - (Date.now() - started));
        this.stopSpin(b.reels ?? [], wait, done);
      },
      error: e => { this.abortSpin(); this.placing.set(false); this.formError.set(this.betError(e)); },
    });
  }

  private startSpin() {
    this.timers.forEach(clearTimeout); this.timers = []; clearInterval(this.ticker);
    this.stopped.set([false, false, false]);
    this.ticker = setInterval(() => {
      this.reels.update(r => r.map((k, i) => (this.stopped()[i] ? k : SYMBOL_KEYS[Math.floor(Math.random() * SYMBOL_KEYS.length)])));
    }, 70);
  }

  private stopSpin(final: string[], wait: number, done: () => void) {
    [0, 1, 2].forEach(i => {
      this.timers.push(setTimeout(() => {
        this.reels.update(r => r.map((k, j) => (j === i ? final[i] : k)));
        this.stopped.update(s => s.map((v, j) => (j === i ? true : v)));
        if (i === 2) { clearInterval(this.ticker); done(); }
      }, wait + i * 450));
    });
  }

  private abortSpin() {
    this.timers.forEach(clearTimeout); this.timers = []; clearInterval(this.ticker);
    this.stopped.set([true, true, true]);
  }

  private resultText(b: CasinoBet) {
    return b.win ? `Выигрыш ${formatMoney(b.payout.amount_minor, 'KZT')}` : 'Не повезло, попробуйте ещё';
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
