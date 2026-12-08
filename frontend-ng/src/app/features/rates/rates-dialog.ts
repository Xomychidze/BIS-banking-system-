import { Component, computed, signal } from '@angular/core';
import { MatDialogModule } from '@angular/material/dialog';
import { TPipe, locale } from '../../core/i18n/i18n';

type Mode = 'online' | 'cash';

interface Currency {
  code: string;
  name: string;
  mid: number; // средний курс, ₸ за 1 единицу (демо)
}

/* Демо-курсы. Потом их можно заменить данными с бэкенда */
const CURRENCIES: Currency[] = [
  { code: 'USD', name: 'Доллар США', mid: 505 },
  { code: 'EUR', name: 'Евро', mid: 590 },
  { code: 'RUB', name: 'Российский рубль', mid: 6.3 },
  { code: 'CNY', name: 'Китайский юань', mid: 71 },
  { code: 'GBP', name: 'Фунт стерлингов', mid: 680 },
];

/* Наценка банка при продаже валюты клиенту: онлайн дешевле, чем за наличные */
const SPREAD: Record<Mode, number> = { online: 0.004, cash: 0.012 };

const rateFmt = new Intl.NumberFormat('ru-RU', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const getFmt = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 });

@Component({
  selector: 'app-rates-dialog',
  imports: [TPipe, MatDialogModule],
  templateUrl: './rates-dialog.html',
  styleUrl: './rates-dialog.scss',
})
export class RatesDialog {
  mode = signal<Mode>('online');
  amount = signal(100_000);

  private readonly openedAt = new Date();
  updated = computed(() => new Intl.DateTimeFormat(locale(), { dateStyle: 'medium', timeStyle: 'short' }).format(this.openedAt));

  /** насколько онлайн выгоднее наличных, % */
  saving = ((SPREAD.cash - SPREAD.online) * 100).toFixed(1).replace('.', ',');

  rows = computed(() => {
    const spread = SPREAD[this.mode()];
    const amount = Math.max(0, this.amount() || 0);
    return CURRENCIES.map(c => {
      const rate = c.mid * (1 + spread);
      return {
        code: c.code,
        name: c.name,
        rate: rateFmt.format(rate) + ' ₸',
        get: getFmt.format(amount / rate) + ' ' + c.code,
      };
    });
  });

  num(e: Event) {
    return Number((e.target as HTMLInputElement).value);
  }
}