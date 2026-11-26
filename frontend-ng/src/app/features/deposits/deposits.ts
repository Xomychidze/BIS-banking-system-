import { Component, computed, signal } from '@angular/core';
import { createToast, tenge } from '../../shared/money-ui';

interface DepositProduct {
  id: string;
  title: string;
  text: string;
  icon: string;
  color: string;
  rate: number;              // годовая ставка, %
  terms: number[];           // доступные сроки, месяцев
  topup: boolean;            // можно пополнять
  withdraw: boolean;         // можно снимать
}

/* Демо-условия. */
const PRODUCTS: DepositProduct[] = [
  { id: 'save', title: 'Сберегательный', text: 'Максимальная ставка, без снятия до конца срока', icon: 'savings', color: '#34d399',
    rate: 16.2, terms: [3, 6, 12, 24], topup: false, withdraw: false },
  { id: 'accum', title: 'Накопительный', text: 'Пополняйте когда угодно, ставка чуть ниже', icon: 'trending_up', color: '#3b82f6',
    rate: 14.8, terms: [6, 12, 24], topup: true, withdraw: false },
  { id: 'flex', title: 'Гибкий', text: 'Пополнение и частичное снятие без потери процентов', icon: 'sync_alt', color: '#8b5cf6',
    rate: 12.5, terms: [3, 6, 12], topup: true, withdraw: true },
];

@Component({
  selector: 'app-deposits',
  templateUrl: './deposits.html',
  styleUrls: ['../../shared/page-kit.scss', './deposits.scss'],
})
export class Deposits {
  protected readonly products = PRODUCTS;
  protected readonly tenge = tenge;
  protected readonly toast = createToast();
  protected readonly MIN = 50_000;
  protected readonly MAX = 50_000_000;

  productId = signal('save');
  amount = signal(1_000_000);
  term = signal(12);
  monthlyTopup = signal(0);
  capitalize = signal(true);

  product = computed(() => PRODUCTS.find(p => p.id === this.productId())!);
  amountPct = computed(() => `${((this.amount() - this.MIN) / (this.MAX - this.MIN)) * 100}%`);

  /** Помесячный расчёт: капитализация (проценты к телу) или выплата процентов отдельно. */
  result = computed(() => {
    const r = this.product().rate / 100 / 12;
    const add = this.product().topup ? this.monthlyTopup() : 0;
    let body = this.amount();
    let interest = 0;
    let invested = this.amount();
    const points: number[] = [body];
    for (let m = 1; m <= this.term(); m++) {
      const inc = body * r;
      interest += inc;
      if (this.capitalize()) body += inc;
      if (m < this.term()) { body += add; invested += add; }
      points.push(this.capitalize() ? body : body + interest);
    }
    const final = this.capitalize() ? body : body + interest;
    return { final, interest, invested, points };
  });

  /** Ломаная для графика роста (viewBox 0 0 300 100). */
  chart = computed(() => {
    const p = this.result().points;
    const min = p[0], max = p[p.length - 1] || 1;
    const span = max - min || 1;
    const pts = p.map((v, i) => `${(i / (p.length - 1)) * 300},${92 - ((v - min) / span) * 80}`);
    return { line: pts.join(' '), area: `0,100 ${pts.join(' ')} 300,100` };
  });

  /** Эффективная ставка с учётом капитализации, %. */
  effective = computed(() => {
    const r = this.product().rate / 100 / 12;
    return this.capitalize() ? (Math.pow(1 + r, 12) - 1) * 100 : this.product().rate;
  });

  choose(p: DepositProduct) {
    this.productId.set(p.id);
    if (!p.terms.includes(this.term())) this.term.set(p.terms[Math.min(1, p.terms.length - 1)]);
    if (!p.topup) this.monthlyTopup.set(0);
  }

  setAmount(e: Event) { this.amount.set(Number((e.target as HTMLInputElement).value)); }
  setTopup(e: Event) { this.monthlyTopup.set(Number((e.target as HTMLInputElement).value)); }

  pct(n: number) { return n.toFixed(1).replace('.', ',') + '%'; }

  open() {
    this.toast.show('Открытие депозита онлайн появится в следующей версии. Расчёт носит справочный характер.');
  }
}
