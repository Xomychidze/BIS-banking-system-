import { Component, computed, input } from '@angular/core';
import { KycStatus } from '../../features/backoffice/kyc.model';
import { TPipe } from '../../core/i18n/i18n';

const LABELS: Record<KycStatus, string> = {
  pending: 'На проверке',
  approved: 'Одобрено',
  rejected: 'Отклонено',
};

@Component({
  imports: [TPipe],
  selector: 'app-status-chip',
  templateUrl: './status-chip.html',
  styleUrl: './status-chip.scss',
})
export class StatusChip {
  status = input.required<KycStatus>();
  label = computed(() => LABELS[this.status()]);
}