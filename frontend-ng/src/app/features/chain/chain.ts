import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { ApiService } from '../../core/api/api.service';
import { errorMessage } from '../../core/api/errors';
import type { ChainState, ChainVerify, TransferProof } from '../../core/api/extra.model';
import { TPipe } from '../../core/i18n/i18n';

@Component({
  selector: 'app-chain',
  imports: [TPipe, DatePipe],
  templateUrl: './chain.html',
  styleUrls: ['../../shared/page-kit.scss', './chain.scss'],
})
export class Chain implements OnInit {
  private api = inject(ApiService);

  state = signal<ChainState | null>(null);
  report = signal<ChainVerify | null>(null);
  proof = signal<TransferProof | null>(null);
  loading = signal(true);
  verifying = signal(false);
  proving = signal(false);
  error = signal<string | null>(null);
  proofError = signal<string | null>(null);
  transferId = signal('');

  ngOnInit() { this.load(); }

  load() {
    this.loading.set(true);
    this.error.set(null);
    this.api.chain().subscribe({
      next: s => { this.state.set(s); this.loading.set(false); },
      error: e => { this.error.set(errorMessage(e)); this.loading.set(false); },
    });
  }

  verify() {
    if (this.verifying()) return;
    this.verifying.set(true);
    this.api.chainVerify().subscribe({
      next: r => { this.report.set(r); this.verifying.set(false); this.load(); },
      error: e => { this.error.set(errorMessage(e)); this.verifying.set(false); },
    });
  }

  getProof() {
    const id = this.transferId().trim();
    if (!id || this.proving()) return;
    this.proving.set(true);
    this.proofError.set(null);
    this.proof.set(null);
    this.api.transferProof(id).subscribe({
      next: p => { this.proof.set(p); this.proving.set(false); },
      error: e => { this.proofError.set(errorMessage(e)); this.proving.set(false); },
    });
  }

  short(h: string) { return h.length > 18 ? `${h.slice(0, 10)}…${h.slice(-6)}` : h; }
  copy(text: string) { try { navigator.clipboard.writeText(text); } catch { /* буфер недоступен */ } }
}
