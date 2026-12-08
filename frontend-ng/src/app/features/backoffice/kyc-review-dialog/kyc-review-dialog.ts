import { DatePipe } from '@angular/common';
import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { KycApplication } from '../kyc.model';
import { TPipe } from '../../../core/i18n/i18n';

export interface KycDecision {
  decision: 'approved' | 'rejected';
  reason: string;
}

@Component({
  selector: 'app-kyc-review-dialog',
  imports: [TPipe, DatePipe, FormsModule, MatDialogModule, MatButtonModule],
  templateUrl: './kyc-review-dialog.html',
  styleUrl: './kyc-review-dialog.scss',
})
export class KycReviewDialog {
  app = inject<KycApplication>(MAT_DIALOG_DATA);
  private ref = inject(MatDialogRef<KycReviewDialog, KycDecision>);
  rejecting = signal(false);
  reason = signal('');

  approve() {
    this.ref.close({ decision: 'approved', reason: '' } satisfies KycDecision);
  }

  reject() {
    if (!this.rejecting()) {
      this.rejecting.set(true);
      return;
    }
    if (this.reason().trim().length < 3) return;
    this.ref.close({ decision: 'rejected', reason: this.reason().trim() } satisfies KycDecision);
  }
}
