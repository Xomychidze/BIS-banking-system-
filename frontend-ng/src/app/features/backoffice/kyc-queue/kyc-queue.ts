import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { DatePipe } from '@angular/common';
import { ApiService } from '../../../core/api/api.service';
import { StaffCounters } from '../../../core/staff-counters.service';
import { errorMessage } from '../../../core/api/errors';
import { StatusChip } from '../../../shared/status-chip/status-chip';
import { KycDecision, KycReviewDialog } from '../kyc-review-dialog/kyc-review-dialog';
import { KycApplication, KycStatus } from '../kyc.model';
import { TPipe } from '../../../core/i18n/i18n';

@Component({
  selector: 'app-kyc-queue',
  imports: [TPipe, DatePipe, MatButtonModule, StatusChip],
  templateUrl: './kyc-queue.html',
  styleUrl: './kyc-queue.scss',
})
export class KycQueue implements OnInit {
  private dialog = inject(MatDialog);
  private api = inject(ApiService);
  private counters = inject(StaffCounters);

  items = signal<KycApplication[]>([]);
  loading = signal(true);
  error = signal<string | null>(null);

  stats = computed(() => {
    const list = this.items();
    const n = (s: KycStatus) => list.filter(i => i.status === s).length;
    return [
      { label: 'На проверке', value: n('pending'), icon: 'hourglass_top', tone: 'pending' },
      { label: 'Одобрено', value: n('approved'), icon: 'check_circle', tone: 'approved' },
      { label: 'Отклонено', value: n('rejected'), icon: 'cancel', tone: 'rejected' },
    ];
  });

  ngOnInit() {
    this.load();
  }

  load() {
    this.loading.set(true);
    this.error.set(null);
    this.api.kycQueue().subscribe({
      next: list => {
        // на проверке сверху, внутри группы новые выше
        const order: Record<KycStatus, number> = { pending: 0, approved: 1, rejected: 2 };
        this.items.set([...list].sort((a, b) => order[a.status] - order[b.status] || b.submitted_at.localeCompare(a.submitted_at)));
        this.loading.set(false);
      },
      error: e => {
        this.error.set(errorMessage(e));
        this.loading.set(false);
      },
    });
  }

  review(app: KycApplication) {
    this.dialog
      .open<KycReviewDialog, KycApplication, KycDecision>(KycReviewDialog, { data: app, width: '440px' })
      .afterClosed()
      .subscribe(res => {
        if (!res) return;
        this.api.kycDecide(app.id, res.decision, res.reason).subscribe({
          next: () => { this.load(); this.counters.refresh(); },
          error: e => {
            this.error.set(errorMessage(e));
            this.load();
          },
        });
      });
  }
}
