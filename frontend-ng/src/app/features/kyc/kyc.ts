import { DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/api/api.service';
import { errorMessage, problemOf } from '../../core/api/errors';
import type { KycApplication } from '../../core/api/models';
import { AuthService } from '../../core/auth/auth.service';

@Component({
  selector: 'app-kyc',
  imports: [DatePipe, FormsModule, MatButtonModule, RouterLink],
  templateUrl: './kyc.html',
  styleUrl: './kyc.scss',
})
export class Kyc implements OnInit {
  private api = inject(ApiService);
  private auth = inject(AuthService);

  item = signal<KycApplication | null>(null);
  loading = signal(true);
  sending = signal(false);
  error = signal<string | null>(null);
  fieldErrors = signal<Record<string, string>>({});

  fullName = signal('');
  iin = signal('');
  birthDate = signal('');
  documentNumber = signal('');

  status = computed(() => this.auth.user()?.kyc_status ?? 'none');
  /** Форму показываем, пока заявки нет или последняя отклонена. */
  canSubmit = computed(() => this.status() === 'none' || this.status() === 'rejected');

  localProblem = computed(() => {
    if (this.fullName().trim().length < 2) return 'Укажите ФИО';
    if (!/^\d{12}$/.test(this.iin())) return 'ИИН состоит из 12 цифр';
    if (!this.birthDate()) return 'Укажите дату рождения';
    if (!/^[A-Za-z0-9]{5,20}$/.test(this.documentNumber())) return 'Номер документа: 5-20 букв и цифр';
    return null;
  });

  ngOnInit() {
    this.fullName.set(this.auth.user()?.full_name ?? '');
    this.auth.reloadUser().subscribe({ error: () => undefined });
    this.api.kycMine().subscribe({
      next: i => { this.item.set(i); this.loading.set(false); },
      error: e => { this.error.set(errorMessage(e)); this.loading.set(false); },
    });
  }

  setIin(v: string) {
    this.iin.set(v.replace(/\D/g, '').slice(0, 12));
  }

  refresh() {
    this.auth.reloadUser().subscribe();
    this.api.kycMine().subscribe(i => this.item.set(i));
  }

  submit() {
    if (this.localProblem() || this.sending()) return;
    this.sending.set(true);
    this.error.set(null);
    this.fieldErrors.set({});
    this.api.kycSubmit({
      full_name: this.fullName().trim(),
      iin: this.iin(),
      birth_date: this.birthDate(),
      document_number: this.documentNumber(),
    }).subscribe({
      next: a => {
        this.item.set(a);
        this.sending.set(false);
        this.auth.reloadUser().subscribe();
      },
      error: e => {
        this.sending.set(false);
        const fe: Record<string, string> = {};
        for (const x of problemOf(e)?.errors ?? []) if (x.field) fe[x.field] = x.message ?? '';
        this.fieldErrors.set(fe);
        this.error.set(Object.keys(fe).length ? 'Проверьте выделенные поля' : errorMessage(e));
      },
    });
  }
}
