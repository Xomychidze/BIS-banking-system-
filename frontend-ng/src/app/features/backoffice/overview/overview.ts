import { DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';
import { ApiService } from '../../../core/api/api.service';
import { errorMessage } from '../../../core/api/errors';
import { AuthService } from '../../../core/auth/auth.service';
import { StaffCounters } from '../../../core/staff-counters.service';
import { formatMoney } from '../../../shared/format-money';
import type { DemoClock, FraudCase } from '../fraud.model';
import type { KycApplication } from '../kyc.model';
import { TPipe, t } from '../../../core/i18n/i18n';

const SHOW = 5;

/** «Обзор» бэк-офиса: что ждёт решения прямо сейчас, самые старые дела сверху. */
@Component({
  selector: 'app-bo-overview',
  imports: [TPipe, DatePipe, RouterLink],
  templateUrl: './overview.html',
  styleUrl: './overview.scss',
})
export class Overview implements OnInit {
  private api = inject(ApiService);
  private auth = inject(AuthService);
  private counters = inject(StaffCounters);

  protected readonly money = formatMoney;

  kyc = signal<KycApplication[]>([]);
  fraud = signal<FraudCase[]>([]);
  clients = signal<number | null>(null);
  clock = signal<DemoClock | null>(null);
  loading = signal(true);
  error = signal<string | null>(null);

  firstName = computed(() => {
    const p = (this.auth.user()?.full_name ?? '').trim().split(/\s+/).filter(Boolean);
    return p[1] ?? p[0] ?? '';
  });
  kycTop = computed(() => this.kyc().slice(0, SHOW));
  fraudTop = computed(() => this.fraud().slice(0, SHOW));
  allClear = computed(() => !this.loading() && !this.error() && this.kyc().length === 0 && this.fraud().length === 0);

  ngOnInit() { this.load(); }

  load() {
    this.loading.set(true);
    this.error.set(null);
    forkJoin({ kyc: this.api.kycQueue('pending'), fraud: this.api.fraudCases('pending') }).subscribe({
      next: ({ kyc, fraud }) => {
        const oldest = <T>(key: (x: T) => string) => (a: T, b: T) => key(a).localeCompare(key(b));
        this.kyc.set([...kyc].sort(oldest<KycApplication>(x => x.submitted_at)));
        this.fraud.set([...fraud].sort(oldest<FraudCase>(x => x.created_at)));
        this.counters.kycPending.set(kyc.length);
        this.counters.fraudPending.set(fraud.length);
        this.loading.set(false);
      },
      error: e => { this.error.set(errorMessage(e)); this.loading.set(false); },
    });
    // Второстепенное: если не пришло, плитка покажет прочерк, страница не ломается.
    this.api.backofficeClients().subscribe({ next: l => this.clients.set(l.filter(c => c.role === 'client').length), error: () => this.clients.set(null) });
    this.api.demoClock().subscribe({ next: c => this.clock.set(c), error: () => this.clock.set(null) });
  }

  /** «3 ч», «2 дн.»: сколько дело ждёт решения. */
  waiting(iso: string) {
    const min = this.ageMinutes(iso);
    if (min < 60) return t('{n} мин', { n: min });
    const h = Math.round(min / 60);
    return h < 24 ? t('{n} ч', { n: h }) : t('{n} дн.', { n: Math.round(h / 24) });
  }

  /** Ждёт решения больше суток. */
  isOld(iso: string) { return this.ageMinutes(iso) >= 60 * 24 - 30; }

  private ageMinutes(iso: string) { return Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000)); }

  tail(id: string) { return '•••• ' + id.replace(/-/g, '').slice(-4); }
}
