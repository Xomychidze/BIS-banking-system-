import { describe, expect, it } from 'vitest';
import { parseMoney } from './parse-money';

describe('parseMoney', () => {
  it('целые и дробные суммы', () => {
    expect(parseMoney('10')).toBe(1000);
    expect(parseMoney('1 500,50')).toBe(150050);
    expect(parseMoney('1500.5')).toBe(150050);
    expect(parseMoney('0,05')).toBe(5);
  });
  it('нет ошибки float: 0.1 + 0.2 стиль', () => {
    expect(parseMoney('19,99')).toBe(1999);
    expect(parseMoney('1,15')).toBe(115);
  });
  it('мусор даёт null', () => {
    for (const bad of ['', 'abc', '-5', '1,234', '1,2,3', '1e5', '1 000 000 000 000 000'])
      expect(parseMoney(bad), bad).toBeNull();
  });
});
