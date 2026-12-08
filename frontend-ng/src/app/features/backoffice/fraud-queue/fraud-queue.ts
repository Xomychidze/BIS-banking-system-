import { DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { ApiService } from '../../../core/api/api.service';
import { StaffCounters } from '../../../core/staff-counters.service';
import { errorMessage } from '../../../core/api/errors';
import { formatMoney } from '../../../shared/format-money';
import { FraudCase, FraudStatus } from '../fraud.model';
import { TPipe } from '../../../core/i18n/i18n';

const STATUS_LABEL: Record<FraudStatus, string> = {
  pending: 'Ожидает решения',
  released: 'Отпущен',
  rejected: 'Отклонён',
};

@Component({
  selector: 'app-fraud-queue',
  imports: [TPipe, DatePipe, MatButtonModule],
  templateUrl: './fraud-queue.html',
  styleUrl: './fraud-queue.scss',
})
export class FraudQueue implements OnInit {
  private api = inject(ApiService);
  private counters = inject(StaffCounters);

  tab = signal<FraudStatus | 'all'>('pending');
  tabs: { id: FraudStatus | 'all'; label: string }[] = [
    { id: 'pending', label: 'Ожидают' },
    { id: 'released', label: 'Отпущены' },
    { id: 'rejected', label: 'Отклонены' },
  ];
  items = signal<FraudCase[]>([]);
  loading = signal(true);
  error = signal<string | null>(null);
  busy = signal<string | null>(null);
  notes = signal<Record<string, string>>({});

  total = computed(() => this.items().length);
  protected readonly money = formatMoney;
  protected readonly label = (s: FraudStatus) => STATUS_LABEL[s];

  ngOnInit() { this.load(); }

  setTab(t: FraudStatus | 'all') { this.tab.set(t); this.load(); }
  setNote(id: string, v: string) { this.notes.update(n => ({ ...n, [id]: v })); }
  tail(id: string) { return '•••• ' + id.replace(/-/g, '').slice(-4); }

  load() {
    this.loading.set(true);
    this.error.set(null);
    this.api.fraudCases(this.tab()).subscribe({
      next: list => { this.items.set(list); this.loading.set(false); },
      error: e => { this.error.set(errorMessage(e)); this.loading.set(false); },
    });
  }

  decide(c: FraudCase, action: 'release' | 'reject') {
    if (this.busy()) return;
    this.busy.set(c.id);
    this.api.fraudDecide(c.id, action, (this.notes()[c.id] ?? '').trim()).subscribe({
      next: () => { this.busy.set(null); this.load(); this.counters.refresh(); },
      error: e => { this.busy.set(null); this.error.set(errorMessage(e)); this.load(); },
    });
  }
}
