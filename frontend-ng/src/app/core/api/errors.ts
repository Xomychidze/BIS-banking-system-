import { HttpErrorResponse } from '@angular/common/http';
import type { Problem } from './models';

const MESSAGES: Record<Problem['code'], string> = {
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
  if (p) return MESSAGES[p.code] ?? p.detail ?? p.title;
  return 'Нет связи с сервером';
}