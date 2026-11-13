import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { map } from 'rxjs';
import type { Account, AccessToken, LoginRequest, RegisterRequest, StatementPage, Transfer, TransferRequest, User } from './models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  private base = '/api/v1';

  login(body: LoginRequest) {
    return this.http.post<AccessToken>(`${this.base}/auth/login`, body);
  }

  register(body: RegisterRequest) {
    return this.http.post<User>(`${this.base}/auth/register`, body);
  }

  accounts() {
    return this.http
      .get<{ items: Account[] }>(`${this.base}/accounts`)
      .pipe(map(r => r.items));
  }

  statement(accountId: string, limit = 3) {
    return this.http.get<StatementPage>(`${this.base}/accounts/${accountId}/statement`, { params: { limit } });
  }

  transfer(body: TransferRequest, idempotencyKey: string = crypto.randomUUID()) {
    return this.http.post<Transfer>(`${this.base}/transfers`, body, {
      headers: { 'Idempotency-Key': idempotencyKey },
    });
  }

  me() {
  return this.http.get<User>(`${this.base}/auth/me`);
}

  refresh() {
    return this.http.post<AccessToken>(`${this.base}/auth/refresh`, {}, { withCredentials: true });
  }

  logout() {
    return this.http.post<void>(`${this.base}/auth/logout`, {}, { withCredentials: true });
  }
}