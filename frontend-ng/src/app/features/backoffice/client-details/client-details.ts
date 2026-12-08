import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { forkJoin, switchMap, of } from 'rxjs';
import { ApiService } from '../../../core/api/api.service';
import { errorMessage } from '../../../core/api/errors';
import type { Account, Card } from '../../../core/api/models';
import type { paths } from '../../../core/api/schema';
import { formatMoney } from '../../../shared/format-money';
import { TPipe, t } from '../../../core/i18n/i18n';

type Client = paths['/backoffice/clients']['get']['responses'][200]['content']['application/json']['items'][number];

const ACCOUNT_STATUS: Record<Account['status'], string> = { active: 'Активен', frozen: 'Заморожен', closed: 'Закрыт' };
const CARD_STATUS: Record<Card['status'], string> = { active: 'Активна', frozen: 'Заморожена', closed: 'Закрыта' };
const KYC_STATUS: Record<string, string> = { none: 'Не подавал', pending: 'На проверке', approved: 'Одобрен', rejected: 'Отклонён' };
const ROLE: Record<string, string> = { client: 'Клиент', operator: 'Оператор', admin: 'Администратор' };

@Component({
  selector: 'app-client-details',
  imports: [TPipe, DatePipe, RouterLink],
  templateUrl: './client-details.html',
  styleUrl: './client-details.scss',
})
export class ClientDetails implements OnInit {
  private api = inject(ApiService);
  private route = inject(ActivatedRoute);

  protected readonly money = formatMoney;
  protected readonly ACCOUNT_STATUS = ACCOUNT_STATUS;
  protected readonly CARD_STATUS = CARD_STATUS;
  protected readonly KYC_STATUS = KYC_STATUS;
  protected readonly ROLE = ROLE;

  client = signal<Client | null>(null);
  accounts = signal<Account[]>([]);
  cards = signal<Card[]>([]);
  loading = signal(true);
  error = signal<string | null>(null);

  // закрытие счёта: для какого счёта открыто подтверждение, причина, идёт ли запрос, ошибка, итог
  confirmId = signal<string | null>(null);
  reason = signal('');
  closing = signal(false);
  closeError = signal<string | null>(null);
  notice = signal<string | null>(null);

  openCount = computed(() => this.accounts().filter(a => a.status !== 'closed').length);

  ngOnInit() { this.load(); }

  load() {
    const id = this.route.snapshot.paramMap.get('id') ?? '';
    this.loading.set(true);
    this.error.set(null);
    this.api.backofficeClients().pipe(
      switchMap(clients => {
        const client = clients.find(c => c.id === id);
        return client ? forkJoin({ client: of(client), data: this.api.backofficeClientAccounts(id) }) : of(null);
      }),
    ).subscribe({
      next: result => {
        if (!result) {
          this.error.set('Клиент не найден. Возможно, ссылка устарела: вернитесь к списку и найдите его по email.');
        } else {
          this.client.set(result.client);
          this.accounts.set(result.data.accounts);
          this.cards.set(result.data.cards);
        }
        this.loading.set(false);
      },
      error: e => { this.error.set(errorMessage(e)); this.loading.set(false); },
    });
  }

  /** Закрыть можно только пустой счёт: подсказываем заранее, а окончательно проверяет бэкенд. */
  blocker(a: Account): string | null {
    if (a.balance.amount_minor !== 0) return 'На счёте остаток. Сначала клиент должен вывести деньги.';
    if ((a.hold?.amount_minor ?? 0) !== 0) return 'Есть зарезервированные деньги (задержанный перевод).';
    return null;
  }

  cardsOf(accountId: string) {
    return this.cards().filter(c => c.account_id === accountId && c.status !== 'closed').length;
  }

  askClose(a: Account) {
    this.confirmId.set(a.id);
    this.reason.set('');
    this.closeError.set(null);
    this.notice.set(null);
  }

  cancelClose() {
    this.confirmId.set(null);
    this.closeError.set(null);
  }

  close(a: Account) {
    if (this.closing()) return;
    this.closing.set(true);
    this.closeError.set(null);
    this.api.backofficeCloseAccount(a.id, this.reason().trim()).subscribe({
      next: updated => {
        this.accounts.update(list => list.map(x => (x.id === updated.id ? updated : x)));
        this.cards.update(list => list.map(c => (c.account_id === a.id ? { ...c, status: 'closed' as const } : c)));
        this.closing.set(false);
        this.confirmId.set(null);
        this.notice.set(t('Счёт {n} закрыт. Клиент больше его не видит, история операций сохранена.', { n: a.number ?? '' }));
      },
      error: e => { this.closing.set(false); this.closeError.set(errorMessage(e)); },
    });
  }
}
