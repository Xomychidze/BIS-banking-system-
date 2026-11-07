import { Component, computed, input } from '@angular/core';
import { KycStatus } from '../../features/backoffice/kyc.model';

const LABELS: Record<KycStatus, string> = {
  pending: 'На проверке',
  approved: 'Одобрено',
  rejected: 'Отклонено',
};

@Component({
  selector: 'app-status-chip',
  templateUrl: './status-chip.html',
  styleUrl: './status-chip.scss',
})
export class StatusChip {
  status = input.required<KycStatus>();
  label = computed(() => LABELS[this.status()]);
}