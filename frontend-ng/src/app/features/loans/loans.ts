import { Component, computed, signal } from '@angular/core';
import { createToast, groupDigits, tenge } from '../../shared/money-ui';
import { TPipe, plural, t } from '../../core/i18n/i18n';

interface LoanProduct {
  id: string;
  title: string;
  text: string;
  icon: string;
  color: string;
  rate: number;          // годовая ставка, %
  min: number; max: number;           // сумма, ₸
  termMin: number; termMax: number;   // срок, месяцев
}

/* Демо-условия. Реальные ставки придут с бэкенда, когда появится кредитный модуль. */
const PRODUCTS: LoanProduct[] = [
  { id: 'cash', title: 'Кредит наличными', text: 'На любые цели, без залога и поручителей', icon: 'payments', color: '#34d399',
    rate: 21.9, min: 100_000, max: 7_000_000, termMin: 6, termMax: 60 },
  { id: 'auto', title: 'Автокредит', text: 'Новые и подержанные авто, взнос от 20%', icon: 'directions_car', color: '#3b82f6',
    rate: 14.5, min: 1_000_000, max: 30_000_000, termMin: 12, termMax: 84 },
  { id: 'mortgage', title: 'Ипотека', text: 'Квартира в новостройке или на вторичке', icon: 'house', color: '#8b5cf6',
    rate: 11.5, min: 5_000_000, max: 100_000_000, termMin: 36, termMax: 300 },
  { id: 'refi', title: 'Рефинансирование', text: 'Объедините кредиты других банков в один', icon: 'autorenew', color: '#fbbf24',
    rate: 18.9, min: 300_000, max: 10_000_000, termMin: 12, termMax: 60 },
];

@Component({
  imports: [TPipe],
  selector: 'app-loans',
  templateUrl: './loans.html',
  styleUrls: ['../../shared/page-kit.scss', './loans.scss'],
})
export class Loans {
  protected readonly products = PRODUCTS;
  protected readonly tenge = tenge;
  protected readonly group = groupDigits;
  protected readonly toast = createToast();

  productId = signal('cash');
  amount = signal(1_500_000);
  term = signal(24);

  product = computed(() => PRODUCTS.find(p => p.id === this.productId())!);

  /** Аннуитетный платёж: S · r / (1 − (1 + r)^−n), r — месячная ставка. */
  monthly = computed(() => {
    const r = this.product().rate / 100 / 12;
    const n = this.term();
    return (this.amount() * r) / (1 - Math.pow(1 + r, -n));
  });
  total = computed(() => this.monthly() * this.term());
  overpay = computed(() => this.total() - this.amount());
  /** Доля тела кредита в общей сумме выплат — для полоски. */
  bodyShare = computed(() => Math.round((this.amount() / this.total()) * 100));

  amountPct = computed(() => this.pct(this.amount(), this.product().min, this.product().max));
  termPct = computed(() => this.pct(this.term(), this.product().termMin, this.product().termMax));

  choose(p: LoanProduct) {
    this.productId.set(p.id);
    this.amount.set(Math.min(Math.max(this.amount(), p.min), p.max));
    this.term.set(Math.min(Math.max(this.term(), p.termMin), p.termMax));
  }

  setAmount(e: Event) { this.amount.set(Number((e.target as HTMLInputElement).value)); }
  setTerm(e: Event) { this.term.set(Number((e.target as HTMLInputElement).value)); }

  termLabel(m: number) {
    const y = Math.floor(m / 12), r = m % 12;
    if (!y) return t('{m} мес.', { m });
    return r ? t('{y} г. {r} мес.', { y, r }) : `${y} ${plural(y, ['год', 'года', 'лет'])}`;
  }

  apply() {
    this.toast.show(t('Онлайн-заявка на кредит появится в следующей версии. Расчёт выше носит справочный характер.'));
  }

  private pct(v: number, min: number, max: number) {
    return `${((v - min) / (max - min)) * 100}%`;
  }
}
