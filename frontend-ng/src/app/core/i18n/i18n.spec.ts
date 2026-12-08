import { EN } from './en';
import { KK } from './kk';
import { plural, setLang, t } from './i18n';

describe('i18n', () => {
  it('ru: возвращает исходный текст и подставляет параметры', () => {
    setLang('ru');
    expect(t('Переводы')).toBe('Переводы');
    expect(t('Минимальная ставка {sum}', { sum: '100 ₸' })).toBe('Минимальная ставка 100 ₸');
    expect(plural(1, ['день', 'дня', 'дней'])).toBe('день');
    expect(plural(3, ['день', 'дня', 'дней'])).toBe('дня');
    expect(plural(11, ['день', 'дня', 'дней'])).toBe('дней');
  });

  it('en и kk: переводят, неизвестный ключ остаётся как есть', async () => {
    setLang('en');
    await vi.waitFor(() => expect(t('Переводы')).toBe('Transfers'));
    expect(t('Минимальная ставка {sum}', { sum: '100 ₸' })).toBe('Minimum bet 100 ₸');
    expect(t('Такого ключа нет')).toBe('Такого ключа нет');
    expect(plural(1, ['день', 'дня', 'дней'])).toBe('day');
    expect(plural(5, ['день', 'дня', 'дней'])).toBe('days');

    setLang('kk');
    await vi.waitFor(() => expect(t('Переводы')).toBe('Аударымдар'));
    setLang('ru');
  });

  it('у словарей одинаковые ключи и совпадают плейсхолдеры', () => {
    expect(Object.keys(KK).sort()).toEqual(Object.keys(EN).sort());
    const ph = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join();
    for (const k of Object.keys(EN)) {
      expect(ph(EN[k]), k).toBe(ph(k));
      expect(ph(KK[k]), k).toBe(ph(k));
    }
  });
});
