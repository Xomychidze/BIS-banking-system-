import { Component, computed, inject, output, signal } from '@angular/core';
import { Router } from '@angular/router';
import { TPipe, t } from '../../core/i18n/i18n';

/** Что можно найти: раздел сайта или диалог. keys — синонимы на трёх языках, чтобы искалось и «депозит», и «вклад». В двойных кавычках: это не текст интерфейса, i18n:check их не проверяет. */
interface Item { title: string; hint: string; icon: string; to?: string; action?: 'calculator' | 'rates'; keys: string }

const ITEMS: Item[] = [
  { title: 'Главная', hint: 'Счета и последние операции', icon: 'home', to: '/', keys: "главная счета баланс home accounts balance басты шот" },
  { title: 'Выписка', hint: 'Все операции с остатком после каждой', icon: 'receipt', to: '/statement', keys: "выписка история операции statement history transactions көшірме операция" },
  { title: 'Переводы', hint: 'Между счетами и на карту', icon: 'swap_horiz', to: '/transfer', keys: "перевод отправить деньги email карта transfer send money аударым жіберу" },
  { title: 'Карты', hint: 'Выпуск, заморозка, закрытие', icon: 'credit_card', to: '/cards', keys: "карта карты visa mastercard cvv заморозить card cards freeze карта бұғаттау" },
  { title: 'Платежи', hint: 'Мобильная связь, коммунальные услуги, интернет, налоги', icon: 'payments', to: '/payments', keys: "платежи оплата коммуналка мобильная связь интернет налоги штрафы payments pay bills utilities mobile tax төлем" },
  { title: 'Кредиты', hint: 'Подберите кредит и сразу посмотрите ежемесячный платёж и переплату.', icon: 'percent', to: '/loans', keys: "кредит кредиты ипотека автокредит займ loan loans mortgage несие ипотека" },
  { title: 'Вклады', hint: 'Открытие, проценты по дням, закрытие', icon: 'savings', to: '/deposits', keys: "вклад вклады депозит проценты накопить deposit deposits savings interest депозит салым пайыз" },
  { title: 'Инвестиции', hint: 'Акции, облигации и фонды', icon: 'trending_up', to: '/investments', keys: "инвестиции акции облигации фонды брокер invest investments stocks bonds funds инвестиция акция" },
  { title: 'Казино', hint: 'Слот «3 в ряд» и кости на демо-деньги', icon: 'casino', to: '/casino', keys: "казино слот кости игра ставка casino slot dice game bet ойын ставка" },
  { title: 'Блокчейн', hint: 'Проверка целостности и квитанции переводов', icon: 'link', to: '/chain', keys: "блокчейн цепочка блок хэш меркл blockchain chain block hash merkle блокчейн тізбек" },
  { title: 'Сервисы', hint: 'Всё, что умеет NurBank, в одном месте', icon: 'grid_view', to: '/services', keys: "сервисы услуги services tools қызмет сервис" },
  { title: 'Верификация', hint: 'Подтверждение личности', icon: 'verified_user', to: '/kyc', keys: "верификация kyc личность документ иин verification identity id document растау жсн" },
  { title: 'Настройки', hint: 'Тема, язык, уведомления', icon: 'settings', to: '/settings', keys: "настройки тема язык уведомления профиль settings theme language notifications profile баптаулар тіл" },
  { title: 'Калькулятор', hint: 'Кредиты и депозиты: платёж и доход', icon: 'calculate', action: 'calculator', keys: "калькулятор расчёт рассчитать платёж calculator calculate payment есептеу" },
  { title: 'Курсы валют', hint: 'Онлайн и наличные курсы, конвертер', icon: 'currency_exchange', action: 'rates', keys: "курс курсы валюта доллар евро обмен rates currency exchange dollar euro бағам валюта" },
];

const norm = (s: string) => s.toLowerCase().replace(/ё/g, "е").trim();

/** Поиск в шапке клиента: подсказки по разделам и сервисам, стрелки + Enter, Esc закрывает. */
@Component({
  selector: 'app-site-search',
  imports: [TPipe],
  template: `
    <div class="search" role="search">
      <span class="material-symbols-outlined">search</span>
      <input type="search" role="combobox" autocomplete="off" aria-autocomplete="list" aria-controls="site-search-list"
             [attr.aria-expanded]="open()" [attr.aria-activedescendant]="open() && results().length ? 'ss-' + active() : null"
             [placeholder]="'Поиск по продуктам и услугам…' | t" [attr.aria-label]="'Поиск по продуктам и услугам' | t"
             [value]="query()" (input)="onInput($event)" (focus)="open.set(true)" (blur)="close()" (keydown)="onKey($event)" />
    </div>
    @if (open() && query().trim()) {
      <ul class="list" id="site-search-list" role="listbox">
        @for (r of results(); track r.title; let i = $index) {
          <li role="option" [id]="'ss-' + i" [attr.aria-selected]="i === active()" [class.on]="i === active()"
              (mousedown)="$event.preventDefault(); choose(r)" (mouseenter)="active.set(i)">
            <span class="ic"><span class="material-symbols-outlined">{{ r.icon }}</span></span>
            <span class="tx"><b>{{ r.title | t }}</b><small>{{ r.hint | t }}</small></span>
            <span class="material-symbols-outlined go">arrow_forward</span>
          </li>
        } @empty {
          <li class="none">{{ 'Ничего не нашли. Попробуйте «перевод», «карта» или «вклад».' | t }}</li>
        }
      </ul>
    }`,
  styles: `
    :host { position: relative; flex: 1; max-width: 480px; margin-right: auto; }
    .search { display: flex; align-items: center; gap: 10px; height: 46px; padding: 0 18px; border-radius: 999px;
      background: var(--mat-sys-surface-container); color: var(--mat-sys-on-surface-variant);
      &:focus-within { box-shadow: 0 0 0 2px color-mix(in srgb, var(--mat-sys-primary) 55%, transparent); }
      input { flex: 1; min-width: 0; border: 0; outline: 0; background: none; font: inherit; font-size: 14px; color: var(--mat-sys-on-surface); } }
    .list { position: absolute; left: 0; right: 0; top: calc(100% + 8px); z-index: 60; margin: 0; padding: 6px; list-style: none;
      max-height: min(420px, 70vh); overflow: auto; border-radius: 16px;
      background: var(--mat-sys-surface-container-high); border: 1px solid var(--mat-sys-outline-variant);
      box-shadow: 0 16px 32px -12px rgb(0 0 0 / .5);
      li { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 12px; cursor: pointer;
        &.on { background: var(--mat-sys-surface-container); .go { opacity: 1; } } }
      .ic { flex: none; display: grid; place-items: center; width: 36px; height: 36px; border-radius: 10px;
        color: var(--mat-sys-primary); background: color-mix(in srgb, var(--mat-sys-primary) 14%, transparent);
        .material-symbols-outlined { font-size: 20px; } }
      .tx { flex: 1; min-width: 0; display: flex; flex-direction: column;
        b { font-size: 14px; font-weight: 600; color: var(--mat-sys-on-surface); }
        small { font-size: 12px; color: var(--mat-sys-on-surface-variant); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } }
      .go { font-size: 18px; color: var(--mat-sys-on-surface-variant); opacity: 0; }
      .none { cursor: default; font-size: 13px; color: var(--mat-sys-on-surface-variant); } }`,
})
export class SiteSearch {
  private router = inject(Router);
  /** Калькулятор и курсы открываются диалогом в Shell. */
  readonly dialog = output<'calculator' | 'rates'>();

  protected readonly query = signal('');
  protected readonly open = signal(false);
  protected readonly active = signal(0);

  protected readonly results = computed(() => {
    const words = norm(this.query()).split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    return ITEMS
      .map(it => {
        const title = norm(t(it.title)), hay = [title, norm(t(it.hint)), norm(it.title), norm(it.keys)].join(' ');
        if (!words.every(w => hay.includes(w))) return null;
        // выше то, что совпало с названием, и особенно с его началом
        const score = words.reduce((s, w) => s + (title.startsWith(w) ? 3 : title.includes(w) ? 2 : 1), 0);
        return { it, score };
      })
      .filter((x): x is { it: Item; score: number } => !!x)
      .sort((a, b) => b.score - a.score)
      .slice(0, 7)
      .map(x => x.it);
  });

  onInput(e: Event) {
    this.query.set((e.target as HTMLInputElement).value);
    this.active.set(0);
    this.open.set(true);
  }

  onKey(e: KeyboardEvent) {
    const n = this.results().length;
    if (e.key === 'ArrowDown' && n) { e.preventDefault(); this.open.set(true); this.active.set((this.active() + 1) % n); }
    else if (e.key === 'ArrowUp' && n) { e.preventDefault(); this.active.set((this.active() - 1 + n) % n); }
    else if (e.key === 'Enter') { e.preventDefault(); const r = this.results()[this.active()]; if (r) this.choose(r); }
    else if (e.key === 'Escape') { this.open.set(false); (e.target as HTMLInputElement).blur(); }
  }

  close() { this.open.set(false); }

  choose(it: Item) {
    this.query.set('');
    this.open.set(false);
    (document.activeElement as HTMLElement | null)?.blur();
    if (it.action) this.dialog.emit(it.action);
    else if (it.to) this.router.navigateByUrl(it.to);
  }
}
