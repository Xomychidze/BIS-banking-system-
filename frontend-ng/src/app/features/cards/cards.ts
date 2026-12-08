import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/api/api.service';
import { errorMessage } from '../../core/api/errors';
import type { Account, Card, CardIssued } from '../../core/api/models';
import { formatCardNumber } from '../../shared/card-number';
import { formatMoney } from '../../shared/format-money';
import { TPipe } from '../../core/i18n/i18n';

const STATUS = { active: 'Активна', frozen: 'Заморожена', closed: 'Закрыта' } as const;

@Component({
  selector: 'app-cards',
  imports: [TPipe, FormsModule, RouterLink],
  templateUrl: './cards.html',
  styleUrls: ['../../shared/page-kit.scss', './cards.scss'],
})
export class Cards implements OnInit {
  private api = inject(ApiService);
  protected readonly STATUS = STATUS;
  protected readonly formatMoney = formatMoney;
  protected readonly fmtPan = formatCardNumber;

  cards = signal<Card[]>([]);
  accounts = signal<Account[]>([]);
  loading = signal(true);
  error = signal<string | null>(null);
  busy = signal<string | null>(null);
  /** Карта, для которой показан вопрос «Закрыть навсегда?». */
  confirmId = signal<string | null>(null);
  copied = signal(false);

  // форма выпуска
  accountId = signal('');
  brand = signal<'visa' | 'mastercard'>('visa');
  holder = signal('');
  issuing = signal(false);
  issueError = signal<string | null>(null);
  /** Полный номер и CVV: показываются один раз, потом пропадают из памяти. */
  fresh = signal<CardIssued | null>(null);

  activeCount = computed(() => this.cards().filter(c => c.status === 'active').length);
  frozenCount = computed(() => this.cards().filter(c => c.status === 'frozen').length);
  customerAccounts = computed(() => this.accounts().filter(a => a.status === 'active'));

  ngOnInit() { this.load(); }

  load() {
    this.loading.set(true);
    this.error.set(null);
    this.api.accounts().subscribe({
      next: a => {
        this.accounts.set(a);
        if (!this.accountId() && a[0]) this.accountId.set(a.find(x => x.status === 'active')?.id ?? '');
        this.api.cards().subscribe({
          next: c => { this.cards.set(c); this.loading.set(false); },
          error: e => { this.error.set(errorMessage(e)); this.loading.set(false); },
        });
      },
      error: e => { this.error.set(errorMessage(e)); this.loading.set(false); },
    });
  }

  issue() {
    if (!this.accountId()) return;
    this.issuing.set(true);
    this.issueError.set(null);
    const holder = this.holder().trim().toUpperCase();
    this.api.issueCard({ account_id: this.accountId(), brand: this.brand(), ...(holder ? { holder_name: holder } : {}) }).subscribe({
      next: c => { this.fresh.set(c); this.issuing.set(false); this.load(); },
      error: e => { this.issueError.set(errorMessage(e)); this.issuing.set(false); },
    });
  }

  act(c: Card, action: 'freeze' | 'unfreeze' | 'close') {
    this.busy.set(c.id);
    this.api.cardAction(c.id, action).subscribe({
      next: () => { this.busy.set(null); this.confirmId.set(null); this.load(); },
      error: e => { this.busy.set(null); this.error.set(errorMessage(e)); },
    });
  }

  accountLabel(id: string) {
    const a = this.accounts().find(x => x.id === id);
    return a ? `${a.currency} · ${formatMoney(a.balance.amount_minor, a.balance.currency)}` : '';
  }

  copy(text: string) {
    navigator.clipboard?.writeText(text).then(() => {
      this.copied.set(true);
      setTimeout(() => this.copied.set(false), 2000);
    }).catch(() => undefined);
  }
}
