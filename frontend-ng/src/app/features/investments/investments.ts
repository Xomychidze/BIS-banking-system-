import { Component, computed, signal } from '@angular/core';
import { createToast } from '../../shared/money-ui';
import { TPipe, t } from '../../core/i18n/i18n';

type Kind = 'stocks' | 'bonds' | 'funds';

interface Instrument {
  ticker: string;
  name: string;
  kind: Kind;
  price: number;     // ₸
  change: number;    // % за день
  seed: number;      // для демо-графика
}

/* Демо-котировки: не реальные данные, только для интерфейса. */
const INSTRUMENTS: Instrument[] = [
  { ticker: 'KSPI', name: 'Kaspi.kz', kind: 'stocks', price: 48_350, change: 1.8, seed: 3 },
  { ticker: 'HSBK', name: 'Halyk Bank', kind: 'stocks', price: 268, change: -0.6, seed: 7 },
  { ticker: 'KZAP', name: 'Казатомпром', kind: 'stocks', price: 21_900, change: 2.4, seed: 11 },
  { ticker: 'KEGC', name: 'KEGOC', kind: 'stocks', price: 1_545, change: 0.3, seed: 5 },
  { ticker: 'KZTO', name: 'КазТрансОйл', kind: 'stocks', price: 905, change: -1.2, seed: 9 },
  { ticker: 'MUM072', name: 'ГЦБ Минфина РК, 7 лет', kind: 'bonds', price: 98.4, change: 0.1, seed: 2 },
  { ticker: 'MOM036', name: 'Минфин РК, 3 года', kind: 'bonds', price: 101.2, change: -0.05, seed: 4 },
  { ticker: 'NRBN', name: 'Облигации банков РК', kind: 'bonds', price: 99.7, change: 0.2, seed: 8 },
  { ticker: 'NBKZ', name: 'Фонд «Казахстан 20»', kind: 'funds', price: 12_480, change: 0.9, seed: 6 },
  { ticker: 'NBSP', name: 'Фонд на S&P 500', kind: 'funds', price: 3_215, change: 1.1, seed: 12 },
];

/** Детерминированный «график за месяц», чтобы он не прыгал при каждой перерисовке. */
function spark(seed: number, trend: number): string {
  let x = seed * 9301 + 49297;
  const pts: number[] = [];
  let v = 50;
  for (let i = 0; i < 24; i++) {
    x = (x * 9301 + 49297) % 233280;
    v += (x / 233280 - 0.5) * 12 + trend * 0.6;
    pts.push(v);
  }
  const min = Math.min(...pts), max = Math.max(...pts), span = max - min || 1;
  return pts.map((p, i) => `${(i / 23) * 100},${36 - ((p - min) / span) * 32}`).join(' ');
}

@Component({
  imports: [TPipe],
  selector: 'app-investments',
  templateUrl: './investments.html',
  styleUrls: ['../../shared/page-kit.scss', './investments.scss'],
})
export class Investments {
  protected readonly toast = createToast();
  kind = signal<Kind>('stocks');

  list = computed(() =>
    INSTRUMENTS.filter(i => i.kind === this.kind()).map(i => ({ ...i, line: spark(i.seed, Math.sign(i.change)) })),
  );

  price(i: Instrument) {
    return i.kind === 'bonds'
      ? `${i.price.toFixed(2).replace('.', ',')}%`
      : `${new Intl.NumberFormat('ru-RU').format(i.price)} ₸`;
  }

  change(n: number) {
    return `${n > 0 ? '+' : ''}${n.toFixed(2).replace('.', ',')}%`;
  }

  buy(i: Instrument) {
    this.toast.show(t('Покупка {ticker} станет доступна после открытия брокерского счёта (в следующей версии).', { ticker: i.ticker }));
  }

  openBroker() {
    this.toast.show(t('Открытие брокерского счёта появится в следующей версии.'));
  }
}
