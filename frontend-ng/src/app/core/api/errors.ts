import { t } from '../i18n/i18n';
import { HttpErrorResponse } from '@angular/common/http';
import type { Problem } from './models';

const MESSAGES: Record<Problem['code'], string> = {
  fx_rate_not_found: 'Курс не найден',
  not_found: 'Не найдено',
  conflict: 'Действие уже выполнено или недоступно',
  method_not_allowed: 'Действие недоступно',
  account_frozen: 'Счёт заморожен, операции приостановлены',
  account_not_empty: 'Счёт не пустой: сначала нужно вывести остаток и закрыть вклады',
  card_not_found: 'Карта не найдена',
  limit_exceeded: 'Превышен лимит',
  service_unavailable: 'Сервис временно недоступен, попробуйте позже',
  validation_error: 'Проверьте введённые данные',
  unauthorized: 'Войдите в систему',
  forbidden: 'Недостаточно прав',
  account_not_found: 'Счёт не найден',
  transfer_not_found: 'Перевод не найден',
  insufficient_funds: 'Недостаточно средств на счёте',
  currency_mismatch: 'Валюта счёта не совпадает',
  kyc_required: 'Нужно пройти проверку личности (KYC)',
  fraud_denied: 'Операция отклонена системой безопасности',
  idempotency_key_required: 'Не указан ключ идемпотентности',
  idempotency_conflict: 'Этот запрос уже выполнялся с другими данными',
  rate_limited: 'Слишком много запросов, попробуйте позже',
  internal_error: 'Что-то пошло не так, попробуйте ещё раз',
};

export function problemOf(err: unknown): Problem | null {
  if (err instanceof HttpErrorResponse && err.error && typeof err.error === 'object' && 'code' in err.error) {
    return err.error as Problem;
  }
  return null;
}

export function errorMessage(err: unknown): string {
  const p = problemOf(err);
  if (p) return MESSAGES[p.code] ? t(MESSAGES[p.code]) : p.detail ?? p.title;
  return t('Нет связи с сервером');
}