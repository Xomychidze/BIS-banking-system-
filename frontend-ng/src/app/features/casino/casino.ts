import { DatePipe } from '@angular/common';
import { Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';
import { ApiService } from '../../core/api/api.service';
import { errorMessage, problemOf } from '../../core/api/errors';
import type { CasinoBet, CasinoRules, CasinoSeed, CasinoVerify } from '../../core/api/extra.model';
import type { Account } from '../../core/api/models';
import { formatMoney } from '../../shared/format-money';
import { groupDigits } from '../../shared/money-ui';
import { parseMoney } from '../../shared/parse-money';
import { TPipe, t } from '../../core/i18n/i18n';

/** Та же формула, что в бэкенде (apps/casino/fair.py): выплата костей = ставка * 99 / шанс. */
export const payoutMinor = (amount: number, target: number) => Math.floor((amount * 99) / target);

/** Символы слота (имена приходят с бэкенда, apps/casino/slots.py). */
export const SYMBOL: Record<string, string> = { cherry: '🍒', lemon: '🍋', bell: '🔔', diamond: '💎', seven: '7️⃣' };
const SYMBOL_KEYS = Object.keys(SYMBOL);
const COMBO_ICONS: Record<string, string> = {
  'seven seven seven': '7️⃣7️⃣7️⃣', 'diamond diamond diamond': '💎💎💎', 'bell bell bell': '🔔🔔🔔',
  'lemon lemon lemon': '🍋🍋🍋', 'cherry cherry cherry': '🍒🍒🍒', 'две cherry': '🍒🍒 + любой', 'любая пара': 'любая пара',
};
/** Быстрые ставки в тенге. */
const CHIPS = [100, 500, 1_000, 5_000, 10_000];
/** Быстрый выбор шанса в костях, %. */
const CHANCES = [10, 25, 50, 75, 90];
/** Сколько последних ставок показывать до «Показать все». */
const HISTORY = 8;
const DAY = 86_400_000;

type Game = 'slots' | 'dice';

@Component({
  selector: 'app-casino',
  imports: [TPipe, DatePipe, RouterLink],
  templateUrl: './casino.html',
  styleUrls: ['../../shared/page-kit.scss', './casino.scss'],
})
export class Casino implements OnInit, OnDestroy {
  private api = inject(ApiService);
  protected readonly money = formatMoney;
  protected readonly symbol = (k: string) => SYMBOL[k] ?? '❔';
  protected readonly comboIcon = (c: string) => COMBO_ICONS[c] ?? c;
  protected readonly chips = CHIPS;
  protected readonly chances = CHANCES;

  game = signal<Game>('slots');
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
  rotating = signal(false);
  verify = signal<Record<string, CasinoVerify | 'loading'>>({});
  showAll = signal(false);

  // барабаны слота
  reels = signal<string[]>(['seven', 'diamond', 'cherry']);
  stopped = signal<boolean[]>([true, true, true]);
  spinning = computed(() => this.stopped().some(s => !s));
  private timers: ReturnType<typeof setTimeout>[] = [];
  private ticker?: ReturnType<typeof setInterval>;

  // кости: число на табло «докручивается» до выпавшего
  shownRoll = signal<number | null>(null);
  private raf = 0;

  kztAccounts = computed(() => this.accounts().filter(a => a.currency === 'KZT' && a.status === 'active'));
  account = computed(() => this.kztAccounts().find(a => a.id === this.accountId()) ?? null);
  amountMinor = computed(() => parseMoney(this.amountText()));
  maxBet = computed(() => {
    const r = this.rules();
    return r ? (this.game() === 'slots' ? r.slots.max_bet.amount_minor : r.max_bet.amount_minor) : 0;
  });
  win = computed(() => { const m = this.amountMinor(); return m ? payoutMinor(m, this.target()) : 0; });
  multiplier = computed(() => (99 / this.target()).toFixed(2).replace('.', ','));
  lastSlot = computed(() => { const b = this.last(); return b && b.game === 'slots' ? b : null; });
  lastDice = computed(() => { const b = this.last(); return b && b.game === 'dice' ? b : null; });

  /** Ответственная игра: сколько ещё можно проиграть за 24 часа и какая доля лимита уже ушла. */
  lossLeft = computed(() => { const r = this.rules(); return r ? Math.max(0, r.daily_loss_limit.amount_minor - r.lost_last_24h.amount_minor) : 0; });
  lossPct = computed(() => {
    const r = this.rules();
    return r && r.daily_loss_limit.amount_minor ? Math.min(100, (r.lost_last_24h.amount_minor / r.daily_loss_limit.amount_minor) * 100) : 0;
  });
  limitReached = computed(() => !!this.rules() && this.lossLeft() < (this.rules()?.min_bet.amount_minor ?? 0));

  /** Итоги за последние 24 часа по моим ставкам. */
  session = computed(() => {
    const since = Date.now() - DAY;
    const day = this.bets().filter(b => new Date(b.created_at).getTime() >= since);
    return {
      count: day.length,
      wins: day.filter(b => b.win).length,
      net: day.reduce((s, b) => s + b.net.amount_minor, 0),
    };
  });
  shownBets = computed(() => (this.showAll() ? this.bets() : this.bets().slice(0, HISTORY)));

  invalid = computed(() => {
    const r = this.rules(), a = this.account(), m = this.amountMinor();
    if (!a) return 'Нужен активный счёт в тенге';
    if (m === null) return 'Введите ставку, например 500';
    if (r && m < r.min_bet.amount_minor) return t('Минимальная ставка {sum}', { sum: formatMoney(r.min_bet.amount_minor, 'KZT') });
    if (this.maxBet() && m > this.maxBet()) return t('Максимальная ставка {sum}', { sum: formatMoney(this.maxBet(), 'KZT') });
    if (m > a.balance.amount_minor) return 'На счёте недостаточно денег';
    if (r && m > this.lossLeft()) return t('Ставка больше остатка дневного лимита ({sum})', { sum: formatMoney(this.lossLeft(), 'KZT') });
    if (this.game() === 'dice' && r && this.win() > r.max_payout.amount_minor) return 'Выигрыш выше максимального, уменьшите ставку';
    return null;
  });

  ngOnInit() { this.load(); }
  ngOnDestroy() { this.timers.forEach(clearTimeout); clearInterval(this.ticker); cancelAnimationFrame(this.raf); }

  /** Первая загрузка и «Повторить»: со скелетоном. */
  load() {
    this.loading.set(true);
    this.error.set(null);
    this.fetch();
  }

  /** После ставки обновляем тихо, без скелетона, чтобы автомат не мигал. */
  protected fetch() {
    forkJoin({ rules: this.api.casinoRules(), seed: this.api.casinoSeed(), accounts: this.api.accounts(), bets: this.api.casinoBets() }).subscribe({
      next: ({ rules, seed, accounts, bets }) => {
        this.rules.set(rules); this.seed.set(seed); this.accounts.set(accounts); this.bets.set(bets);
        if (!accounts.some(a => a.id === this.accountId() && a.currency === 'KZT' && a.status === 'active')) {
          this.accountId.set(accounts.find(a => a.currency === 'KZT' && a.status === 'active')?.id ?? '');
        }
        this.loading.set(false);
      },
      error: e => { this.error.set(errorMessage(e)); this.loading.set(false); },
    });
  }

  setGame(g: Game) {
    if (this.placing()) return;
    this.game.set(g);
    this.formError.set(null);
    this.last.set(null);
    this.shownRoll.set(null);
  }
  setTarget(v: number) { this.target.set(Math.min(98, Math.max(2, Math.round(v)))); }

  /** Ставка в целых тенге (поле ввода работает в тенге, бэкенд в тиынах). */
  private setAmountMinor(m: number) {
    const tenge = Math.max(0, Math.floor(m / 100));
    this.amountText.set(groupDigits(tenge));
    this.formError.set(null);
  }
  setChip(tenge: number) { this.setAmountMinor(tenge * 100); }
  half() { this.setAmountMinor(Math.max(this.rules()?.min_bet.amount_minor ?? 0, Math.floor((this.amountMinor() ?? 0) / 2))); }
  double() { this.setAmountMinor((this.amountMinor() ?? 0) * 2); }
  /** Наибольшая ставка, которую сейчас можно сделать: лимит игры, баланс и остаток дневного лимита. */
  maxOut() {
    const caps = [this.maxBet(), this.account()?.balance.amount_minor ?? 0, this.lossLeft()].filter(n => n > 0);
    if (caps.length) this.setAmountMinor(Math.min(...caps));
  }

  play() {
    const a = this.account(), m = this.amountMinor();
    if (this.invalid() || !a || m === null || this.placing() || this.limitReached()) return;
    const slots = this.game() === 'slots';
    this.placing.set(true);
    this.formError.set(null);
    this.last.set(null);
    const started = Date.now();
    if (slots) this.startSpin();
    this.api.casinoBet({ account_id: a.id, amount: { amount_minor: m, currency: 'KZT' }, game: this.game(), ...(slots ? {} : { target: this.target() }) }).subscribe({
      next: b => {
        const done = () => { this.placing.set(false); this.last.set(b); this.fetch(); };
        if (slots) this.stopSpin(b.reels ?? [], Math.max(0, 900 - (Date.now() - started)), done);
        else this.rollTo(b.roll, done);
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

  /** Табло костей: быстро перебирает числа и останавливается на выпавшем (без анимации, если она отключена в системе). */
  private rollTo(roll: number, done: () => void) {
    cancelAnimationFrame(this.raf);
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) { this.shownRoll.set(roll); return done(); }
    const start = performance.now(), ms = 700;
    const step = (t: number) => {
      const k = Math.min(1, (t - start) / ms);
      this.shownRoll.set(k < 1 ? Math.random() * 100 : roll);
      if (k < 1) this.raf = requestAnimationFrame(step);
      else done();
    };
    this.raf = requestAnimationFrame(step);
  }

  rotate() {
    if (this.rotating()) return;
    this.rotating.set(true);
    this.api.casinoRotate(this.clientSeedText().trim() || undefined).subscribe({
      next: r => {
        this.rotating.set(false);
        this.revealed.set(r.revealed);
        this.clientSeedText.set('');
        this.fetch();
      },
      error: e => { this.rotating.set(false); this.error.set(errorMessage(e)); },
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
  /** Строка таблицы выплат, которая только что сыграла (подсвечиваем). */
  isLastCombo(mult: number) { const b = this.lastSlot(); return !!b?.win && b.multiplier === mult; }
  group(n: number) { return groupDigits(n); }
  lossPctRounded() { return Math.round(this.lossPct()); }
  roll2(n: number) { return n.toFixed(2).replace('.', ','); }

  private betError(e: unknown) {
    const p = problemOf(e);
    if (p?.code === 'validation_error' && p.errors?.[0]) return t('Проверьте данные: {msg}', { msg: p.errors[0].message ?? '' });
    return (p as { detail?: string } | null)?.detail ?? errorMessage(e);
  }
}
