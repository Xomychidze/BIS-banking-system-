import { Component, computed, inject, signal } from '@angular/core';
import { MatDialog } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { StatusChip } from '../../../shared/status-chip/status-chip';
import { KycReviewDialog } from '../kyc-review-dialog/kyc-review-dialog';
import { KycApplication, KycStatus } from '../kyc.model';

@Component({
  selector: 'app-kyc-queue',
  imports: [MatButtonModule, StatusChip],
  templateUrl: './kyc-queue.html',
  styleUrl: './kyc-queue.scss',
})
export class KycQueue {
  private dialog = inject(MatDialog);

  items = signal<KycApplication[]>([
    { id: '1', name: 'Аружан Сейткали', email: 'aruzhan@example.com', submittedAt: '2026-11-04', status: 'pending' },
    { id: '2', name: 'Данияр Ахметов', email: 'daniyar@example.com', submittedAt: '2026-11-03', status: 'pending' },
    { id: '3', name: 'Айгерим Нурлан', email: 'aigerim@example.com', submittedAt: '2026-11-02', status: 'approved' },
    { id: '4', name: 'Ерлан Бекмуратов', email: 'erlan@example.com', submittedAt: '2026-11-01', status: 'rejected' },
  ]);

  stats = computed(() => {
    const list = this.items();
    const n = (s: KycStatus) => list.filter(i => i.status === s).length;
    return [
      { label: 'На проверке', value: n('pending'), icon: 'hourglass_top', tone: 'pending' },
      { label: 'Одобрено', value: n('approved'), icon: 'check_circle', tone: 'approved' },
      { label: 'Отклонено', value: n('rejected'), icon: 'cancel', tone: 'rejected' },
    ];
  });

  review(app: KycApplication) {
    this.dialog
      .open<KycReviewDialog, KycApplication, KycStatus>(KycReviewDialog, { data: app, width: '420px' })
      .afterClosed()
      .subscribe(status => {
        if (!status) return;
        this.items.update(list => list.map(i => (i.id === app.id ? { ...i, status } : i)));
      });
  }
}