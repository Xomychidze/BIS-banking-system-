import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ApiService } from '../../core/api/api.service';
import type { Account } from '../../core/api/models';
import { formatMoney } from '../../shared/format-money';
import { createToast, groupDigits } from '../../shared/money-ui';
import { parseMoney } from '../../shared/parse-money';
import { TPipe, t } from '../../core/i18n/i18n';

interface Category {
  id: string;
  title: string;
  icon: string;
  color: string;
  providers: string[];
  field: { label: string; placeholder: string; numeric: boolean };
}

const CATEGORIES: Category[] = [
  { id: 'mobile', title: 'Мобильная связь', icon: 'smartphone', color: '#34d399',
    providers: ['Beeline', 'Kcell', 'Activ', 'Tele2', 'Altel'],
    field: { label: 'Номер телефона', placeholder: '+7 700 000 00 00', numeric: true } },
  { id: 'utilities', title: 'Коммунальные услуги', icon: 'home', color: '#fbbf24',
    providers: ['Алматы Энергосбыт', 'Алматы Су', 'АлматыГаз', 'Астана-РЭК', 'ЕРЦ'],
    field: { label: 'Лицевой счёт', placeholder: '0000000000', numeric: true } },
  { id: 'internet', title: 'Интернет и ТВ', icon: 'wifi', color: '#3b82f6',
    providers: ['Казахтелеком', 'Beeline Home', 'Alma TV', 'ID TV'],
    field: { label: 'Номер договора', placeholder: '0000000000', numeric: false } },
  { id: 'taxes', title: 'Налоги и штрафы', icon: 'account_balance', color: '#f87171',
    providers: ['Налог на имущество', 'Налог на транспорт', 'Штрафы ПДД', 'Земельный налог'],
    field: { label: 'ИИН плательщика', placeholder: '000000000000', numeric: true } },
  { id: 'education', title: 'Образование', icon: 'school', color: '#8b5cf6',
    providers: ['Детский сад', 'Школа', 'Университет', 'Курсы'],
    field: { label: 'Номер договора / ИИН ученика', placeholder: '000000000000', numeric: false } },
  { id: 'transport', title: 'Транспорт', icon: 'directions_bus', color: '#22d3ee',
    providers: ['Онай', 'Астана LRT', 'Парковка', 'Платные дороги'],
    field: { label: 'Номер карты / авто', placeholder: '000 AAA 02', numeric: false } },
  { id: 'games', title: 'Игры и сервисы', icon: 'sports_esports', color: '#ec4899',
    providers: ['Steam', 'PlayStation Store', 'Яндекс Плюс', 'Spotify'],
    field: { label: 'Логин / email', placeholder: 'user@mail.com', numeric: false } },
  { id: 'charity', title: 'Благотворительность', icon: 'volunteer_activism', color: '#fb923c',
    providers: ['Фонд «Мейірім»', 'Дом мамы', 'Помощь животным'],
    field: { label: 'Ваше имя (необязательно)', placeholder: 'Аноним', numeric: false } },
];

@Component({
  selector: 'app-payments',
  imports: [TPipe, FormsModule, RouterLink],
  templateUrl: './payments.html',
  styleUrls: ['../../shared/page-kit.scss', './payments.scss'],
})
export class Payments implements OnInit {
  private api = inject(ApiService);
  protected readonly categories = CATEGORIES;
  protected readonly formatMoney = formatMoney;
  protected readonly toast = createToast();

  accounts = signal<Account[]>([]);
  catId = signal<string>('mobile');
  provider = signal('');
  requisite = signal('');
  amountText = signal('');
  fromId = signal('');

  cat = computed(() => CATEGORIES.find(c => c.id === this.catId())!);
  active = computed(() => this.accounts().filter(a => a.status === 'active' && a.currency === 'KZT'));
  minor = computed(() => parseMoney(this.amountText()));
  ready = computed(() => !!this.provider() && !!this.requisite().trim() && !!this.minor() && !!this.fromId());
  protected readonly quick = [1_000, 2_000, 5_000, 10_000];
  protected readonly group = groupDigits;

  ngOnInit() {
    this.api.accounts().subscribe({
      next: a => {
        this.accounts.set(a);
        this.fromId.set(this.active()[0]?.id ?? '');
      },
      error: () => undefined,
    });
    this.choose('mobile');
  }

  choose(id: string) {
    this.catId.set(id);
    this.provider.set(this.cat().providers[0]);
    this.requisite.set('');
  }

  pay() {
    if (!this.ready()) return;
    this.toast.show(t('Оплата услуг появится в следующей версии. Сейчас можно сделать перевод на карту.'));
  }
}
