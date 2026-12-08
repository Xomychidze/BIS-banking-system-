import { Component, inject, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { AuthBg } from '../../../shared/auth-bg/auth-bg';
import { errorMessage, problemOf } from '../../../core/api/errors';
import { AuthService } from '../../../core/auth/auth.service';
import { Router, RouterLink } from '@angular/router';
import { TPipe } from '../../../core/i18n/i18n';

@Component({
  selector: 'app-login',
  imports: [TPipe, ReactiveFormsModule, RouterLink, AuthBg],
  templateUrl: './login.html',
  styleUrl: './login.scss',
})
export class Login {
  private fb = inject(NonNullableFormBuilder);
  private auth = inject(AuthService);
  private router = inject(Router);

  form = this.fb.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required]],
  });
  loading = signal(false);
  error = signal<string | null>(null);
  showPassword = signal(false);
  google() {
    this.error.set('Вход через Google недоступен в демо-версии.');
  }

  submit() {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    this.loading.set(true);
    this.error.set(null);
    this.auth.login(this.form.getRawValue()).subscribe({
      next: u => {
        this.loading.set(false);
        this.router.navigateByUrl(u.role === 'client' ? '/' : '/backoffice');
      },
      error: e => {
        this.loading.set(false);
        this.error.set(problemOf(e)?.code === 'unauthorized' ? 'Неверный email или пароль' : errorMessage(e));
      },
    });
  }
}