import { describe, expect, it } from 'vitest';
import { formatCardNumber, luhnValid } from './card-number';

describe('card-number', () => {
  it('форматирует группами по 4', () => {
    expect(formatCardNumber('4048003098066814')).toBe('4048 0030 9806 6814');
    expect(formatCardNumber('40480')).toBe('4048 0');
  });
  it('Luhn', () => {
    expect(luhnValid('4048 0030 9806 6814')).toBe(true);
    expect(luhnValid('4048 0030 9806 6815')).toBe(false);
    expect(luhnValid('1234')).toBe(false);
  });
});
