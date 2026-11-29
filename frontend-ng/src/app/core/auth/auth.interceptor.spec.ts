import { HttpErrorResponse, HttpRequest, HttpResponse } from '@angular/common/http';
import { EnvironmentInjector, runInInjectionContext } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Observable, of, throwError } from 'rxjs';
import { AuthService } from './auth.service';
import { authInterceptor } from './auth.interceptor';

function run(
  nextImpl: (r: HttpRequest<unknown>) => Observable<HttpResponse<unknown>>,
  refresh: () => Observable<string>,
) {
  const clear = vi.fn();
  const fake = { token: () => 'tok', refresh, clear };
  TestBed.configureTestingModule({ providers: [{ provide: AuthService, useValue: fake }] });
  const inj = TestBed.inject(EnvironmentInjector);
  const req = new HttpRequest('POST', '/api/v1/transfers', {});
  let error: unknown = null;
  let ok = false;
  runInInjectionContext(inj, () => authInterceptor(req, nextImpl)).subscribe({
    next: () => (ok = true),
    error: e => (error = e),
  });
  return { clear, get error() { return error; }, get ok() { return ok; } };
}

const err = (status: number) => new HttpErrorResponse({ status });

describe('authInterceptor', () => {
  it('401 -> refresh -> повтор успешен', () => {
    let calls = 0;
    const r = run(
      () => (calls++ === 0 ? throwError(() => err(401)) : of(new HttpResponse({ status: 200 }))),
      () => of('new'),
    );
    expect(r.ok).toBe(true);
    expect(r.clear).not.toHaveBeenCalled();
  });

  it('422 на повторном запросе НЕ разлогинивает', () => {
    let calls = 0;
    const r = run(
      () => (calls++ === 0 ? throwError(() => err(401)) : throwError(() => err(422))),
      () => of('new'),
    );
    expect((r.error as HttpErrorResponse).status).toBe(422);
    expect(r.clear).not.toHaveBeenCalled();
  });

  it('refresh упал -> сессия сбрасывается', () => {
    const r = run(
      () => throwError(() => err(401)),
      () => throwError(() => err(401)),
    );
    expect(r.clear).toHaveBeenCalledTimes(1);
    expect(r.error).toBeTruthy();
  });
});
