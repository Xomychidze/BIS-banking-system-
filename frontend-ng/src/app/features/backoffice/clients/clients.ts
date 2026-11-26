import { RouterLink } from '@angular/router';
import { Component, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { ApiService } from '../../../core/api/api.service';
import { errorMessage } from '../../../core/api/errors';
import type { paths } from '../../../core/api/schema';

type Client = paths['/backoffice/clients']['get']['responses'][200]['content']['application/json']['items'][number];

@Component({
  selector: 'app-clients',
  imports: [DatePipe, FormsModule, MatButtonModule, RouterLink],
  templateUrl: './clients.html',
  styleUrl: './clients.scss',
})
export class Clients implements OnInit {
  private api = inject(ApiService);

  items = signal<Client[]>([]);
  loading = signal(false);
  error = signal<string | null>(null);
  q = '';

  ngOnInit() {
    this.load();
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
