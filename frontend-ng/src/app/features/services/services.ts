import { Component, inject } from '@angular/core';
import { MatDialog } from '@angular/material/dialog';
import { Router } from '@angular/router';
import { TPipe } from '../../core/i18n/i18n';

interface Service {
  title: string;
  text: string;
  icon: string;
  color: string;
  /** Ссылка внутри приложения, имя диалога или null — «скоро». */
  to?: string;
  dialog?: 'calculator' | 'rates';
}

const AVAILABLE: Service[] = [
  { title: 'Курсы валют', text: 'Онлайн и наличные курсы, конвертер', icon: 'currency_exchange', color: '#34d399', dialog: 'rates' },
  { title: 'Калькулятор', text: 'Кредиты и депозиты: платёж и доход', icon: 'calculate', color: '#3b82f6', dialog: 'calculator' },
  { title: 'Переводы', text: 'Между счетами и на карту', icon: 'swap_horiz', color: '#8b5cf6', to: '/transfer' },
  { title: 'Виртуальные карты', text: 'Выпуск, заморозка, закрытие', icon: 'credit_card', color: '#22d3ee', to: '/cards' },
  { title: 'Верификация', text: 'Подтверждение личности', icon: 'verified_user', color: '#fbbf24', to: '/kyc' },
  { title: 'Вклады', text: 'Открытие, проценты по дням, закрытие', icon: 'savings', color: '#ec4899', to: '/deposits' },
  { title: 'Выписка', text: 'Все операции с остатком после каждой', icon: 'receipt', color: '#fb923c', to: '/statement' },
];

@Component({
  imports: [TPipe],
  selector: 'app-services',
  templateUrl: './services.html',
  styleUrls: ['../../shared/page-kit.scss', './services.scss'],
})
export class Services {
  private dialog = inject(MatDialog);
  private router = inject(Router);
  protected readonly available = AVAILABLE;

  async open(s: Service) {
    if (s.to) {
      this.router.navigateByUrl(s.to);
    } else if (s.dialog === 'rates') {
      const { RatesDialog } = await import('../rates/rates-dialog');
      this.dialog.open(RatesDialog, { width: '580px', maxWidth: '95vw', autoFocus: false });
    } else if (s.dialog === 'calculator') {
      const { CalculatorDialog } = await import('../calculator/calculator-dialog');
      this.dialog.open(CalculatorDialog, { width: '580px', maxWidth: '95vw', autoFocus: false });
    }
  }
}
