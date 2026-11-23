import { Injectable, computed, inject, signal } from '@angular/core';
import { Observable, catchError, finalize, map, of, shareReplay, switchMap, tap } from 'rxjs';
import { ApiService } from '../api/api.service';
import type { LoginRequest, User } from '../api/models';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private api = inject(ApiService);

  private _token = signal<string | null>(null);
  readonly user = signal<User | null>(null);
  readonly isAuthenticated = computed(() => this._token() !== null);
  readonly role = computed(() => this.user()?.role ?? null);

  private refreshing$: Observable<string> | null = null;

  token() {
    return this._token();
  }

  login(body: LoginRequest) {
    return this.api.login(body).pipe(
      tap(t => this._token.set(t.access_token)),
      switchMap(() => this.api.me()),
      tap(u => this.user.set(u)),
    );
  }

  /** Перечитать профиль (например, после решения по KYC). */
  reloadUser() {
    return this.api.me().pipe(tap(u => this.user.set(u)));
  }

  /** Один общий refresh на все параллельные запросы, получившие 401 */
  refresh(): Observable<string> {
    if (!this.refreshing$) {
      this.refreshing$ = this.api.refresh().pipe(
        map(t => t.access_token),
        tap(t => this._token.set(t)),
        finalize(() => (this.refreshing$ = null)),
        shareReplay(1),
      );
    }
    return this.refreshing$;
  }

  /** Вызывается при старте приложения: пробуем восстановить сессию по refresh */
  restore() {
    return this.refresh().pipe(
      switchMap(() => this.api.me()),
      tap(u => this.user.set(u)),
      catchError(() => {
        this.clear();
        return of(null);
      }),
    );
  }

  logout() {
    return this.api.logout().pipe(
      catchError(() => of(null)),
      tap(() => this.clear()),
    );
  }

  clear() {
    this._token.set(null);
    this.user.set(null);
  }

  /** Только для проверки на странице /dev/msw */
  expireTokenForTest() {
    this._token.set('expired');
  }
}