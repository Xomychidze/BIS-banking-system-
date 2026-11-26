import { Component, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { forkJoin, switchMap, of } from 'rxjs';
import { ApiService } from '../../../core/api/api.service';
import { errorMessage } from '../../../core/api/errors';
import type { Account, Card } from '../../../core/api/models';
import type { paths } from '../../../core/api/schema';

type Client = paths['/backoffice/clients']['get']['responses'][200]['content']['application/json']['items'][number];

@Component({
  selector: 'app-client-details',
  imports: [DatePipe, RouterLink],
  templateUrl: './client-details.html',
  styleUrl: './client-details.scss',
})
export class ClientDetails implements OnInit {
  private api = inject(ApiService);
  private route = inject(ActivatedRoute);

  client = signal<Client | null>(null);
  accounts = signal<Account[]>([]);
  cards = signal<Card[]>([]);
  loading = signal(true);
  error = signal<string | null>(null);

  ngOnInit() {
    const id = this.route.snapshot.paramMap.get('id') ?? '';

    this.api.backofficeClients().pipe(
      switchMap(clients => {
        const client = clients.find(c => c.id === id);

        if (!client) {
          return of(null);
        }

        return forkJoin({
          client: of(client),
          data: this.api.backofficeClientAccounts(id),
        });
      })
    ).subscribe({
      next: result => {
        if (!result) {
          this.error.set('Клиент не найден');
        } else {
          this.client.set(result.client);
          this.accounts.set(result.data.accounts);
          this.cards.set(result.data.cards);
        }

        this.loading.set(false);
      },
      error: e => {
        this.error.set(errorMessage(e));
        this.loading.set(false);
      },
    });
  }
}
