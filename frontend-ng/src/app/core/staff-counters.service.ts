import { Injectable, inject, signal } from '@angular/core';
import { ApiService } from './api/api.service';

/**
 * Сколько работы ждёт сотрудника: заявки KYC и задержанные переводы.
 * Числа показываются бейджами в меню и на «Обзоре». Обновляются раз в 30 секунд
 * и сразу после решения оператора (refresh() вызывают очереди).
 */
@Injectable({ providedIn: 'root' })
export class StaffCounters {
  private api = inject(ApiService);
  private timer: ReturnType<typeof setInterval> | undefined;

  readonly kycPending = signal<number | null>(null);
  readonly fraudPending = signal<number | null>(null);

  refresh() {
    this.api.kycQueue('pending').subscribe({ next: l => this.kycPending.set(l.length), error: () => this.kycPending.set(null) });
    this.api.fraudCases('pending').subscribe({ next: l => this.fraudPending.set(l.length), error: () => this.fraudPending.set(null) });
  }

  start() {
    if (this.timer) return;
    this.refresh();
    this.timer = setInterval(() => this.refresh(), 30_000);
  }

  stop() {
    clearInterval(this.timer);
    this.timer = undefined;
    this.kycPending.set(null);
    this.fraudPending.set(null);
  }
}
