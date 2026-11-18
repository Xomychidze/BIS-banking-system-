import { Component, computed, signal } from '@angular/core';
import { MatDialogModule } from '@angular/material/dialog';

type Mode = 'deposit' | 'loan';
type LoanType = 'annuity' | 'diff';

const clamp = (v: number, min: number, max: number) =>
  Math.min(max, Math.max(min, Number.isFinite(v) ? v : min));
const nf = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 });
const plural = (n: number, f: [string, string, string]) => {
  const a = n % 100, b = n % 10;
  return a > 10 && a < 20 ? f[2] : b === 1 ? f[0] : b > 1 && b < 5 ? f[1] : f[2];
};

@Component({
  selector: 'app-calculator-dialog',
  imports: [MatDialogModule],
  templateUrl: './calculator-dialog.html',
  styleUrl: './calculator-dialog.scss',
})
export class CalculatorDialog {
  mode = signal<Mode>('deposit');

  // --- депозит ---
  dAmount = signal(1_000_000);
  dMonths = signal(12);
  dRate = signal(14);
  dCapital = signal(true);
  dTopUp = signal(0);

  // --- кредит ---
  lAmount = signal(2_000_000);
  lMonths = signal(24);
  lRate = signal(18);
  lType = signal<LoanType>('annuity');

  deposit = computed(() => {
    const n = Math.round(clamp(this.dMonths(), 1, 360));
    const i = clamp(this.dRate(), 0, 100) / 100 / 12;
    const topUp = clamp(this.dTopUp(), 0, 1e12);
    let principal = clamp(this.dAmount(), 0, 1e12);
    let interest = 0;
    for (let m = 1; m <= n; m++) {
      interest += (principal + (this.dCapital() ? interest : 0)) * i;
      if (m < n) principal += topUp;           // пополнение в конце месяца
    }
    const total = principal + interest;
    return { invested: principal, interest, total, share: total > 0 ? (interest / total) * 100 : 0 };
  });

  loan = computed(() => {
    const p = clamp(this.lAmount(), 0, 1e12);
    const n = Math.round(clamp(this.lMonths(), 1, 360));
    const i = clamp(this.lRate(), 0, 100) / 100 / 12;

    if (this.lType() === 'annuity') {
      const pay = i === 0 ? p / n : (p * i) / (1 - Math.pow(1 + i, -n));
      const total = pay * n;
      return { first: pay, last: pay, total, overpay: total - p, share: total > 0 ? ((total - p) / total) * 100 : 0 };
    }
    const base = p / n;
    const overpay = (p * i * (n + 1)) / 2;
    const total = p + overpay;
    return { first: base + p * i, last: base * (1 + i), total, overpay, share: total > 0 ? (overpay / total) * 100 : 0 };
  });

  num(e: Event) { return Number((e.target as HTMLInputElement).value); }
  checked(e: Event) { return (e.target as HTMLInputElement).checked; }
  money(v: number) { return nf.format(Math.round(v)) + ' ₸'; }

  term(n: number) {
    const m = Math.round(n), y = Math.floor(m / 12), r = m % 12;
    const parts = [
      y ? `${y} ${plural(y, ['год', 'года', 'лет'])}` : '',
      r ? `${r} мес.` : '',
    ].filter(Boolean);
    return parts.join(' ') || '0 мес.';
  }
}