import { Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { ApiService } from '../../../core/api/api.service';
import { errorMessage } from '../../../core/api/errors';
import { TPipe } from '../../../core/i18n/i18n';

const FROM = '11111111-1111-4111-8111-111111111111';
const TO = '22222222-2222-4222-8222-222222222222';

@Component({
  selector: 'app-msw-test',
  imports: [TPipe, MatButtonModule],
  templateUrl: './msw-test.html',
})
export class MswTest {
  private api = inject(ApiService);
  output = signal('Нажми кнопку');

  private show(label: string, value: unknown) {
    this.output.set(`${label}\n${JSON.stringify(value, null, 2)}`);
  }

  login() {
    this.api.login({ email: 'test@example.com', password: 'password123' }).subscribe({
      next: r => this.show('login: OK', r),
      error: e => this.show('login: ошибка', errorMessage(e)),
    });
  }

  accounts() {
    this.api.accounts().subscribe({
      next: r => this.show('accounts: OK', r),
      error: e => this.show('accounts: ошибка', errorMessage(e)),
    });
  }

  transfer(amountMinor: number) {
    this.api
      .transfer({
        from_account_id: FROM,
        to_account_id: TO,
        amount: { amount_minor: amountMinor, currency: 'KZT' },
      })
      .subscribe({
        next: r => this.show('transfer: 201', r),
        error: e => this.show('transfer: ошибка', errorMessage(e)),
      });
  }
}