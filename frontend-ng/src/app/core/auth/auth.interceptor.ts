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
        return auth.refresh().pipe(
          switchMap(() => next(withToken(req))),
          catchError(e => {
            auth.clear();
            return throwError(() => e);
          }),
        );
      }
      return throwError(() => err);
    }),
  );
};