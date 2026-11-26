import { Injectable, signal } from '@angular/core';

/** Светлая/тёмная тема. Одна на всё приложение: меню профиля и страница «Настройки» видят одно состояние. */
@Injectable({ providedIn: 'root' })
export class ThemeService {
  readonly dark = signal(true);

  constructor() {
    this.apply();
  }

  set(dark: boolean) {
    this.dark.set(dark);
    this.apply();
  }

  toggle() {
    this.set(!this.dark());
  }

  private apply() {
    document.documentElement.style.colorScheme = this.dark() ? 'dark' : 'light';
  }
}
