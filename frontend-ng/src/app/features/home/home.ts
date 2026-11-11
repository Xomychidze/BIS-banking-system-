import { DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/api/api.service';
import { errorMessage } from '../../core/api/errors';
import type { Account } from '../../core/api/models';
import { AuthService } from '../../core/auth/auth.service';
import { formatMoney } from '../../shared/format-money';

const STATUS: Record<Account['status'], { label: string; icon: string }> = {
  active: { label: 'Активен', icon: 'check_circle' },
  frozen: { label: 'Заморожен', icon: 'ac_unit' },
  closed: { label: 'Закрыт', icon: 'block' },
};

const CURRENCY_NAME: Record<Account['currency'], string> = {
  KZT: 'Тенге',
  USD: 'Доллар США',
  EUR: 'Евро',
};

@Component({
  selector: 'app-home',
  imports: [DatePipe, RouterLink, MatButtonModule],
  templateUrl: './home.html',
  styleUrl: './home.scss',
})
export class Home implements OnInit {
  private api = inject(ApiService);
  protected auth = inject(AuthService);

  protected readonly formatMoney = formatMoney;
  protected readonly STATUS = STATUS;
  protected readonly CURRENCY_NAME = CURRENCY_NAME;

  accounts = signal<Account[]>([]);
  loading = signal(true);
  error = signal<string | null>(null);

  firstName = computed(() => {
    const parts = (this.auth.user()?.full_name ?? '').trim().split(/\s+/).filter(Boolean);
    return parts[1] ?? parts[0] ?? '';
  });
  activeCount = computed(() => this.accounts().filter(a => a.status === 'active').length);

  ngOnInit() {
    this.load();
  }

  load() {
    if (!this.auth.isAuthenticated()) {
      this.loading.set(false);
      return;
    }
    this.loading.set(true);
    this.error.set(null);
    this.api.accounts().subscribe({
      next: items => {
        this.accounts.set(items);
        this.loading.set(false);
      },
      error: e => {
        this.error.set(errorMessage(e));
        this.loading.set(false);
      },
    });
  }
}