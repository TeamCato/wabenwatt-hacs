const NBSP = '\u00a0';
const PREFIXES: Record<string, number> = { m: 1e-3, '': 1, k: 1e3, M: 1e6, G: 1e9, T: 1e12 };

/** A state in W or Wh, whatever unit the user picked for the entity. */
export function toBase(state: string, unit: unknown, base: 'W' | 'Wh'): number | null {
  const value = state.trim() === '' ? NaN : Number(state);
  if (!Number.isFinite(value) || typeof unit !== 'string' || !unit.endsWith(base)) return null;
  const factor = PREFIXES[unit.slice(0, -base.length)];
  return factor === undefined ? null : value * factor;
}

function scaled(value: number, base: string, digits: readonly [number, number], lang: string) {
  const [factor, prefix] =
    value >= 1e9 ? [1e9, 'G'] : value >= 1e6 ? [1e6, 'M'] : value >= 1e3 ? [1e3, 'k'] : [1, ''];
  const n = factor === 1 ? 0 : factor === 1e3 ? digits[0] : digits[1];
  const number = (value / factor!).toLocaleString(lang, {
    minimumFractionDigits: n,
    maximumFractionDigits: n,
  });
  return { number, unit: `${prefix}${base}` };
}

export const splitPower = (watts: number, lang: string) => scaled(watts, 'W', [2, 2], lang);

export function formatPower(watts: number | null, lang: string): string {
  if (watts === null) return '–';
  const { number, unit } = splitPower(watts, lang);
  return `${number}${NBSP}${unit}`;
}

export function formatEnergy(wh: number | null, lang: string): string {
  if (wh === null) return '–';
  const { number, unit } = scaled(wh, 'Wh', [1, 2], lang);
  return `${number}${NBSP}${unit}`;
}

export function formatCount(count: number | null, lang: string): string {
  return count === null ? '–' : count.toLocaleString(lang);
}

export function countryName(code: string, lang: string): string {
  try {
    return new Intl.DisplayNames([lang], { type: 'region' }).of(code) ?? code;
  } catch {
    return code;
  }
}

const ESCAPES: Record<string, string> = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
};
export const escapeHtml = (text: string) => text.replace(/[&<>"']/g, (c) => ESCAPES[c]!);
