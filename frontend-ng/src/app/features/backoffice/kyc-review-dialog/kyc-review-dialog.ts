import { Component, inject } from '@angular/core';
import { MAT_DIALOG_DATA, MatDialogModule } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { KycApplication } from '../kyc.model';

@Component({
  selector: 'app-kyc-review-dialog',
  imports: [MatDialogModule, MatButtonModule],
  templateUrl: './kyc-review-dialog.html',
  styleUrl: './kyc-review-dialog.scss',
})
export class KycReviewDialog {
  app = inject<KycApplication>(MAT_DIALOG_DATA);
}