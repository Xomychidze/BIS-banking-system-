import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/api/api.service';
import { errorMessage } from '../../core/api/errors';
import type { Account, Transfer as TransferDto, TransferRequest } from '../../core/api/models';
import { digitsOnly, formatCardNumber, luhnValid } from '../../shared/card-number';
import { formatMoney } from '../../shared/format-money';
import { parseMoney } from '../../shared/parse-money';
import { CURRENCY_SYMBOL, QUICK_AMOUNTS, groupDigits } from '../../shared/money-ui';
import { TPipe } from '../../core/i18n/i18n';

@Component({
  selector: 'app-transfer',
  imports: [TPipe, FormsModule, RouterLink],
  templateUrl: './transfer.html',
  styleUrls: ['../../shared/page-kit.scss', './transfer.scss'],
})
export class Transfer implements OnInit {
  private api = inject(ApiService);
  protected readonly formatMoney = formatMoney;

  accounts = signal<Account[]>([]);
  loading = signal(true);
  loadError = signal<string | null>(null);

  mode = signal<'own' | 'card' | 'email'>('own');
  fromId = signal('');
  toId = signal('');
  cardText = signal('');
  amountText = signal('');
  comment = signal('');

  sending = signal(false);
  error = signal<string | null>(null);
  done = signal<TransferDto | null>(null);

  /** Один ключ на одну «попытку»: повтор после обрыва не задвоит перевод. Любое изменение формы = новый ключ. */
  private key = crypto.randomUUID();

  active = computed(() => this.accounts().filter(a => a.status === 'active'));
  from = computed(() => this.accounts().find(a => a.id === this.fromId()));
  targets = computed(() => this.active().filter(a => a.id !== this.fromId() && a.currency === this.from()?.currency));
  minor = computed(() => parseMoney(this.amountText()));
  cardOk = computed(() => luhnValid(this.cardText()));
  emailText = signal('');
  emailOk = computed(() => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(this.emailText().trim()));
  symbol = computed(() => CURRENCY_SYMBOL[this.from()?.currency ?? 'KZT']);
  quick = computed(() => QUICK_AMOUNTS[this.from()?.currency ?? 'KZT']);
  after = computed(() => (this.from()?.balance.amount_minor ?? 0) - (this.minor() ?? 0));
  protected readonly group = groupDigits;

  problem = computed(() => {
    if (!this.from()) return 'Выберите счёт списания';
    const m = this.minor();
    if (m === null || m === 0) return 'Введите сумму, например 1500 или 1500,50';
    if (m > this.from()!.balance.amount_minor) return 'Недостаточно средств на счёте';
    if (this.mode() === 'own' && !this.toId()) return 'Выберите счёт получателя';
    if (this.mode() === 'card' && !this.cardOk()) return 'Проверьте номер карты (16 цифр)';
    if (this.mode() === 'email' && !this.emailOk()) return 'Введите email получателя, например name@example.com';
    return null;
  });

  /** Причины задержки (приходят только при статусе flagged). */
  reasonsOf(t: TransferDto): { code: string; message: string }[] {
    return (t as TransferDto & { reasons?: { code: string; message: string }[] }).reasons ?? [];
  }

  ngOnInit() { this.load(); }

  load() {
    this.loading.set(true);
    this.api.accounts().subscribe({
      next: a => {
        this.accounts.set(a);
        const first = a.find(x => x.status === 'active');
        if (first && !this.fromId()) this.fromId.set(first.id);
        this.loading.set(false);
      },
      error: e => { this.loadError.set(errorMessage(e)); this.loading.set(false); },
    });
  }

  touch() { this.key = crypto.randomUUID(); this.error.set(null); }
  setFrom(id: string) { this.fromId.set(id); this.toId.set(''); this.touch(); }
  setMode(m: 'own' | 'card' | 'email') { this.mode.set(m); this.touch(); }
  setEmail(v: string) { this.emailText.set(v); this.touch(); }
  setCard(v: string) { this.cardText.set(formatCardNumber(v)); this.touch(); }
  pick(q: number) { this.amountText.set(groupDigits(q)); this.touch(); }
  /** Вся сумма со счёта: «12 345,67». */
  all() {
    const m = this.from()?.balance.amount_minor ?? 0;
    this.amountText.set(`${groupDigits(Math.floor(m / 100))},${String(m % 100).padStart(2, '0')}`);
    this.touch();
  }

  send() {
    if (this.problem() || this.sending()) return;
    const from = this.from()!;
    const body: TransferRequest = {
      from_account_id: from.id,
      amount: { amount_minor: this.minor()!, currency: from.currency },
      ...(this.comment().trim() ? { comment: this.comment().trim() } : {}),
      ...(this.mode() === 'own'
        ? { to_account_id: this.toId() }
        : this.mode() === 'email'
          ? { to_email: this.emailText().trim() }
          : { to_card_number: digitsOnly(this.cardText()) }),
    };
    this.sending.set(true);
    this.error.set(null);
    this.api.transfer(body, this.key).subscribe({
      next: t => {
        this.sending.set(false);
        this.done.set(t);
        this.amountText.set('');
        this.comment.set('');
        this.cardText.set('');
        this.emailText.set('');
        this.key = crypto.randomUUID();
        this.load();
      },
      error: e => { this.sending.set(false); this.error.set(errorMessage(e)); },
    });
  }
}
