import { DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { ApiService } from '../../core/api/api.service';
import { errorMessage } from '../../core/api/errors';
import type { Account, StatementEntry } from '../../core/api/models';
import { formatMoney } from '../../shared/format-money';
import { TPipe, locale, t } from '../../core/i18n/i18n';
import { txText } from '../../core/i18n/tx-text';

const PAGE = 20;

/** Как показывать строку выписки: иконка, цвет и направление денег. */
const KIND: Record<StatementEntry['kind'], { icon: string; label: string; out: boolean }> = {
  topup: { icon: 'add_card', label: 'Пополнение', out: false },
  transfer_in: { icon: 'south_west', label: 'Входящий перевод', out: false },
  transfer_out: { icon: 'north_east', label: 'Списание', out: true },
  fx: { icon: 'currency_exchange', label: 'Обмен валют', out: false },
  interest: { icon: 'percent', label: 'Проценты', out: false },
  fee: { icon: 'receipt_long', label: 'Комиссия', out: true },
  reversal: { icon: 'undo', label: 'Возврат', out: false },
};

type Filter = 'all' | 'in' | 'out';

const dayKey = (d: Date) => `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`;

@Component({
  selector: 'app-statement',
  imports: [TPipe, DatePipe, RouterLink],
  templateUrl: './statement.html',
  styleUrls: ['../../shared/page-kit.scss', './statement.scss'],
})
export class Statement implements OnInit {
  private api = inject(ApiService);
  private route = inject(ActivatedRoute);
  private router = inject(Router);

  protected readonly KIND = KIND;
  protected readonly money = formatMoney;

  accounts = signal<Account[]>([]);
  accountId = signal<string | null>(null);
  items = signal<StatementEntry[]>([]);
  cursor = signal<string | null>(null);
  filter = signal<Filter>('all');

  loadingAccounts = signal(true);
  loading = signal(false);
  loadingMore = signal(false);
  error = signal<string | null>(null);

  account = computed(() => this.accounts().find(a => a.id === this.accountId()) ?? null);

  /** Строки после фильтра, сгруппированные по дню (ключ: yyyy-mm-dd по местному времени). */
  groups = computed(() => {
    const f = this.filter();
    const rows = this.items().filter(e => f === 'all' || (f === 'out') === KIND[e.kind].out);
    const out: { day: string; label: string; rows: StatementEntry[] }[] = [];
    const today = dayKey(new Date());
    const yesterday = dayKey(new Date(Date.now() - 86400000));
    const dayFmt = new Intl.DateTimeFormat(locale(), { day: 'numeric', month: 'long', year: 'numeric' });
    for (const e of rows) {
      const d = new Date(e.created_at);
      const day = dayKey(d);
      const last = out[out.length - 1];
      if (last?.day === day) last.rows.push(e);
      else out.push({ day, label: day === today ? 'Сегодня' : day === yesterday ? 'Вчера' : dayFmt.format(d), rows: [e] });
    }
    return out;
  });

  /** Итоги по загруженным строкам: сколько пришло и сколько ушло. */
  totals = computed(() => {
    let inc = 0, out = 0;
    for (const e of this.items()) {
      if (KIND[e.kind].out) out += e.amount.amount_minor;
      else inc += e.amount.amount_minor;
    }
    return { inc, out };
  });

  ngOnInit() { this.loadAccounts(); }

  loadAccounts() {
    this.loadingAccounts.set(true);
    this.error.set(null);
    this.api.accounts().subscribe({
      next: list => {
        this.accounts.set(list);
        this.loadingAccounts.set(false);
        const wanted = this.route.snapshot.queryParamMap.get('account');
        const first = list.find(a => a.id === wanted) ?? list.find(a => a.status === 'active') ?? list[0];
        if (first) this.select(first.id);
      },
      error: e => { this.error.set(errorMessage(e)); this.loadingAccounts.set(false); },
    });
  }

  select(id: string) {
    this.accountId.set(id);
    this.router.navigate([], { queryParams: { account: id }, replaceUrl: true });
    this.reload();
  }

  reload() {
    const id = this.accountId();
    if (!id) return;
    this.loading.set(true);
    this.error.set(null);
    this.items.set([]);
    this.cursor.set(null);
    this.api.statement(id, PAGE).subscribe({
      next: p => { this.items.set(p.items); this.cursor.set(p.next_cursor ?? null); this.loading.set(false); },
      error: e => { this.error.set(errorMessage(e)); this.loading.set(false); },
    });
  }

  more() {
    const id = this.accountId(), c = this.cursor();
    if (!id || !c || this.loadingMore()) return;
    this.loadingMore.set(true);
    this.api.statement(id, PAGE, c).subscribe({
      next: p => {
        this.items.update(list => [...list, ...p.items]);
        this.cursor.set(p.next_cursor ?? null);
        this.loadingMore.set(false);
      },
      error: e => { this.error.set(errorMessage(e)); this.loadingMore.set(false); },
    });
  }

  /** «+50 000,00 ₸» / «−15 000,00 ₸» */
  signed(e: StatementEntry) {
    return (KIND[e.kind].out ? '−' : '+') + formatMoney(e.amount.amount_minor, e.amount.currency);
  }

  /** Бэкенд пишет «Открытие вклада <uuid>»: uuid клиенту не нужен. */
  text(e: StatementEntry) {
    return txText(e.description) || t(KIND[e.kind].label);
  }

  tail(a: Account) { return '•••• ' + (a.number ?? a.id).slice(-4); }
}
