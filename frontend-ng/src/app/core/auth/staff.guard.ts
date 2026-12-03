import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from './auth.service';

export const isStaffRole = (role: string | null | undefined) => role === 'operator' || role === 'admin';

/** Клиентские разделы (счета, вклады, кредиты…) сотруднику не нужны: отправляем его в бэк-офис. */
export const clientAreaGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  return isStaffRole(auth.role()) ? inject(Router).createUrlTree(['/backoffice']) : true;
};
