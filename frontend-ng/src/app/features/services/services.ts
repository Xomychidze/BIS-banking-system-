import { Component, inject } from '@angular/core';
import { MatDialog } from '@angular/material/dialog';
import { Router } from '@angular/router';
import { createToast } from '../../shared/money-ui';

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
  { title: 'Депозиты', text: 'Подбор вклада и расчёт дохода', icon: 'savings', color: '#ec4899', to: '/deposits' },
];

const SOON: Service[] = [
  { title: 'Кешбэк', text: 'Возврат до 10% в любимых категориях', icon: 'redeem', color: '#fb923c' },
  { title: 'Страхование', text: 'Авто, путешествия, имущество', icon: 'health_and_safety', color: '#34d399' },
  { title: 'Госуслуги', text: 'Справки, налоги и штрафы', icon: 'account_balance', color: '#3b82f6' },
  { title: 'Путешествия', text: 'Авиа и ж/д билеты, отели', icon: 'flight', color: '#22d3ee' },
  { title: 'Копилка', text: 'Откладывайте сдачу с покупок', icon: 'savings', color: '#ec4899' },
  { title: 'Аналитика расходов', text: 'Куда уходят деньги каждый месяц', icon: 'donut_large', color: '#8b5cf6' },
];

@Component({
  selector: 'app-services',
  templateUrl: './services.html',
  styleUrls: ['../../shared/page-kit.scss', './services.scss'],
})
export class Services {
  private dialog = inject(MatDialog);
  private router = inject(Router);
  protected readonly available = AVAILABLE;
  protected readonly soon = SOON;
  protected readonly toast = createToast();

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

  notify(s: Service) {
    this.toast.show(`«${s.title}» появится в следующих версиях NurBank.`);
  }
}
