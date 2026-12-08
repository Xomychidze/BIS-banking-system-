import { ActivatedRoute, RouterLink } from '@angular/router';
import { DestroyRef } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Component, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { ApiService } from '../../../core/api/api.service';
import { errorMessage } from '../../../core/api/errors';
import type { paths } from '../../../core/api/schema';
import { TPipe } from '../../../core/i18n/i18n';

type Client = paths['/backoffice/clients']['get']['responses'][200]['content']['application/json']['items'][number];

@Component({
  selector: 'app-clients',
  imports: [TPipe, DatePipe, FormsModule, MatButtonModule, RouterLink],
  templateUrl: './clients.html',
  styleUrl: './clients.scss',
})
export class Clients implements OnInit {
  private api = inject(ApiService);
  private route = inject(ActivatedRoute);
  private destroyRef = inject(DestroyRef);

  items = signal<Client[]>([]);
  loading = signal(false);
  error = signal<string | null>(null);
  q = '';

  ngOnInit() {
    // ?q= приходит из поиска в шапке; новый поиск на этой же странице тоже перезапускает загрузку
    this.route.queryParamMap.pipe(takeUntilDestroyed(this.destroyRef)).subscribe(p => {
      this.q = p.get('q') ?? '';
      this.load();
    });
  }

  load() {
    this.loading.set(true);
    this.error.set(null);

    this.api.backofficeClients(this.q.trim()).subscribe({
      next: items => {
        this.items.set(items);
        this.loading.set(false);
      },
      error: e => {
        this.items.set([]);
        this.error.set(errorMessage(e));
        this.loading.set(false);
      },
    });
  }
}
