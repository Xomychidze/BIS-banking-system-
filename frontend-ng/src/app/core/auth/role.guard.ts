import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import type { User } from '../api/models';
import { AuthService } from './auth.service';

export const roleGuard = (roles: User['role'][]): CanActivateFn => () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (!auth.isAuthenticated()) return router.createUrlTree(['/login']);
  const role = auth.role();
  return role && roles.includes(role) ? true : router.createUrlTree(['/']);
};