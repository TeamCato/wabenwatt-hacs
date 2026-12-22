import { shade, type RGB } from './colors.ts';
import { points } from './geometry.ts';

// The hexagon flower of wabenwatt.de (packages/shared/src/logo-mark.ts there).

const PAINTED = {
  amber: [238, 172, 23],
  yellow: [244, 207, 62],
  green: [130, 198, 124],
  orange: [227, 141, 11],
} as const satisfies Record<string, RGB>;
type Paint = keyof typeof PAINTED;

const PETALS: readonly Paint[] = ['green', 'yellow', 'amber', 'green', 'amber', 'yellow'];
const TILES: { cx: number; cy: number; paint: Paint }[] = [
  ...PETALS.map((paint, i) => {
    const angle = ((30 + 60 * i) * Math.PI) / 180;
    return { cx: 16 + 10.5 * Math.cos(angle), cy: 16 + 10.5 * Math.sin(angle), paint };
  }),
  { cx: 16, cy: 16, paint: 'orange' },
];

const gradients = Object.entries(PAINTED)
  .map(
    ([name, color]) =>
      `<linearGradient id="logo-${name}" x1="0.3" y1="0" x2="0.7" y2="1"><stop offset="0" stop-color="${shade(color, 0.14)}"/><stop offset="0.5" stop-color="${shade(color, 0)}"/><stop offset="1" stop-color="${shade(color, -0.16)}"/></linearGradient>`,
  )
  .join('');

function tile({ cx, cy, paint }: (typeof TILES)[number]): string {
  const w = 3.9 * 0.866;
  const edge = `${cx - w},${cy - 1.95} ${cx},${cy - 3.9} ${cx + w},${cy - 1.95}`;
  const fill = `url(#logo-${paint})`;
  return `<polygon points="${points(cx, cy, 4.45)}" fill="${fill}" stroke="${fill}" stroke-width="1.1" stroke-linejoin="round"/><polyline points="${edge}" fill="none" stroke="#fff" stroke-opacity="0.35" stroke-width="0.45" stroke-linecap="round" stroke-linejoin="round"/>`;
}

export const LOGO = `<svg class="logo" viewBox="0 0 32 32" aria-hidden="true"><defs>${gradients}</defs>${TILES.map(tile).join('')}</svg>`;
