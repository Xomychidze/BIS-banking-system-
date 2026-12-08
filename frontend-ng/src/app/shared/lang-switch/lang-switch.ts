import { Component, computed, signal } from '@angular/core';
import { LANGS, Lang, TPipe, lang, setLang } from '../../core/i18n/i18n';

/** Переключатель языка: кнопка с кодом языка и выпадающий список. */
@Component({
  selector: 'app-lang-switch',
  imports: [TPipe],
  template: `
    <button type="button" class="btn" (click)="open.set(!open())" [attr.aria-expanded]="open()"
            [attr.aria-label]="'Язык интерфейса' | t">
      <span class="material-symbols-outlined">language</span><b>{{ current().short }}</b>
    </button>
    @if (open()) {
      <div class="overlay" (click)="open.set(false)"></div>
      <ul class="menu" role="listbox" [attr.aria-label]="'Язык интерфейса' | t">
        @for (l of langs; track l.id) {
          <li role="option" [attr.aria-selected]="l.id === lang()">
            <button type="button" [class.on]="l.id === lang()" (click)="pick(l.id)" [attr.lang]="l.id">
              <span>{{ l.label }}</span><small>{{ l.short }}</small>
              @if (l.id === lang()) { <span class="material-symbols-outlined">check</span> }
            </button>
          </li>
        }
      </ul>
    }`,
  styles: `
    :host { position: relative; display: inline-block; }
    .btn { display: inline-flex; align-items: center; gap: 6px; height: 44px; padding: 0 14px; border-radius: 999px; cursor: pointer;
      border: 1px solid var(--mat-sys-outline-variant); background: var(--mat-sys-surface-container); color: var(--mat-sys-on-surface);
      font: inherit; font-size: 13px; transition: background .15s;
      .material-symbols-outlined { font-size: 20px; color: var(--mat-sys-on-surface-variant); }
      b { font-weight: 600; letter-spacing: .02em; }
      &:hover { background: var(--mat-sys-surface-container-high); } }
    .overlay { position: fixed; inset: 0; z-index: 49; }
    .menu { position: absolute; right: 0; top: calc(100% + 8px); z-index: 50; min-width: 180px; margin: 0; padding: 6px; list-style: none;
      border-radius: 16px; background: var(--mat-sys-surface-container-high); border: 1px solid var(--mat-sys-outline-variant);
      box-shadow: 0 16px 32px -12px rgb(0 0 0 / .5);
      button { display: flex; align-items: center; gap: 10px; width: 100%; padding: 10px 12px; border: 0; border-radius: 10px;
        background: transparent; color: inherit; font: inherit; font-size: 14px; cursor: pointer; text-align: left;
        span:first-child { flex: 1; }
        small { font-size: 11px; color: var(--mat-sys-on-surface-variant); }
        .material-symbols-outlined { font-size: 18px; color: var(--mat-sys-primary); }
        &:hover { background: var(--mat-sys-surface-container); }
        &.on { font-weight: 600; } } }
    @media (max-width: 700px) { .btn { height: 40px; padding: 0 10px; } .btn b { display: none; } }`,
})
export class LangSwitch {
  protected readonly langs = LANGS;
  protected readonly lang = lang;
  protected readonly current = computed(() => LANGS.find(l => l.id === lang())!);
  protected readonly open = signal(false);

  pick(l: Lang) {
    setLang(l);
    this.open.set(false);
  }
}
