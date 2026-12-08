import { Component, computed, inject, signal } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import {
  AbstractControl,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Router, RouterLink } from '@angular/router';
import { ApiService } from '../../../core/api/api.service';
import { errorMessage, problemOf } from '../../../core/api/errors';
import { AuthBg } from '../../../shared/auth-bg/auth-bg';
import { TPipe, t } from '../../../core/i18n/i18n';

type Field = 'fullName' | 'email' | 'password';

/** ФИО: минимум два слова (фамилия и имя) */
const fullNameValidator = (c: AbstractControl): ValidationErrors | null =>
  String(c.value ?? '').trim().split(/\s+/).filter(Boolean).length >= 2 ? null : { fullName: true };

const STRENGTH = ['', 'Слабый', 'Средний', 'Надёжный'];

@Component({
  selector: 'app-register',
  imports: [TPipe, ReactiveFormsModule, RouterLink, MatFormFieldModule, MatInputModule, MatButtonModule, AuthBg],
  templateUrl: './register.html',
  styleUrl: './register.scss',
})
export class Register {
  private fb = inject(NonNullableFormBuilder);
  private api = inject(ApiService);
  private router = inject(Router);
  private snack = inject(MatSnackBar);

  form = this.fb.group({
    fullName: ['', [Validators.required, fullNameValidator]],
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(10)]],
  });

  loading = signal(false);
  formError = signal<string | null>(null);
  showPassword = signal(false);

  private pwd = toSignal(this.form.controls.password.valueChanges, { initialValue: '' });
  strength = computed(() => {
    const p = this.pwd();
    if (!p) return 0;
    let s = 0;
    if (p.length >= 10) s++;
    if (/\p{L}/u.test(p) && /\d/.test(p)) s++;
    if (/[^\p{L}\d]/u.test(p) || (/\p{Lu}/u.test(p) && /\p{Ll}/u.test(p))) s++;
    return s;
  });
  strengthLabel = computed(() => STRENGTH[this.strength()]);

  /** Текст ошибки для поля (локальная проверка или ответ сервера) */
  fieldError(name: Field): string | null {
    const c = this.form.controls[name];
    if (!c.touched || !c.errors) return null;
    const e = c.errors;
    if (e['server']) return e['server'] as string;
    if (e['required']) {
      return { fullName: 'Укажите ФИО', email: 'Укажите email', password: 'Придумайте пароль' }[name];
    }
    if (e['fullName']) return 'Введите фамилию и имя';
    if (e['email']) return 'Введите корректный email';
    if (e['minlength']) return 'Минимум 10 символов';
    return null;
  }

  submit() {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    this.loading.set(true);
    this.formError.set(null);

    const { fullName, email, password } = this.form.getRawValue();
    this.api.register({ email: email.trim(), password, full_name: fullName.trim() }).subscribe({
      next: () => {
        this.loading.set(false);
        this.snack.open(t('Аккаунт создан. Теперь войдите.'), 'OK', { duration: 5000 });
        this.router.navigateByUrl('/login');
      },
      error: (e: unknown) => {
        this.loading.set(false);
        this.handleError(e);
      },
    });
  }

  /** 422: раскладываем ошибки сервера по полям формы */
  private handleError(e: unknown) {
    const p = problemOf(e);
    if (p?.status === 422) {
      let matched = false;
      for (const item of p.errors ?? []) {
        const name: Field | null =
          item.field === 'full_name' ? 'fullName'
          : item.field === 'email' || item.field === 'password' ? item.field
          : null;
        if (name && item.message) {
          const c = this.form.controls[name];
          c.setErrors({ server: item.message });
          c.markAsTouched();
          matched = true;
        }
      }
      if (!matched) this.formError.set(p.detail ?? errorMessage(e));
      return;
    }
    this.formError.set(errorMessage(e));
  }
}