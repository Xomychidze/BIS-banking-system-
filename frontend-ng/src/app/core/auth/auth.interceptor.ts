import { HttpErrorResponse, HttpInterceptorFn, HttpRequest } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, switchMap, throwError } from 'rxjs';
import { AuthService } from './auth.service';

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const isAuthCall = req.url.includes('/auth/login') || req.url.includes('/auth/refresh');

  const withToken = (r: HttpRequest<unknown>) => {
    const t = auth.token();
    return t && !isAuthCall ? r.clone({ setHeaders: { Authorization: `Bearer ${t}` } }) : r;
  };

  return next(withToken(req)).pipe(
    catchError(err => {
      if (err instanceof HttpErrorResponse && err.status === 401 && !isAuthCall) {
        // Сессию сбрасываем ТОЛЬКО если не удался сам refresh.
        // Ошибка повторного запроса (422, 404 и т.д.) — обычная ошибка бизнес-логики.
        return auth.refresh().pipe(
          catchError(e => {
            auth.clear();
            return throwError(() => e);
          }),
          switchMap(() => next(withToken(req))),
        );
      }
      return throwError(() => err);
    }),
  );
};