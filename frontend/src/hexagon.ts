import { colorForPower, inkOn, shade } from './colors.ts';
import { splitPower } from './format.ts';
import { points } from './geometry.ts';

// A painted tile like the logo and the map: diagonal gradient, rounded corners
// from a same-paint stroke, a lit upper edge.

export function hexagon(watts: number | null, lang: string, dark: boolean): string {
  const color = colorForPower(watts, dark);
  const label = watts === null ? { number: '–', unit: '' } : splitPower(watts, lang);
  const ink = inkOn(color);
  // The gradient id is safe to repeat: each card has its own shadow root.
  return `<svg class="hex" viewBox="0 0 104 116" aria-hidden="true">
    <defs><linearGradient id="body" x1="0.3" y1="0" x2="0.7" y2="1">
      <stop offset="0" stop-color="${shade(color, 0.14)}"/>
      <stop offset="0.5" stop-color="${shade(color, 0)}"/>
      <stop offset="1" stop-color="${shade(color, -0.16)}"/>
    </linearGradient></defs>
    <polygon points="${points(52, 58, 50)}" fill="url(#body)" stroke="url(#body)" stroke-width="10" stroke-linejoin="round"/>
    <polyline points="17,38 52,18 87,38" transform="translate(0 -4)" fill="none" stroke="#fff" stroke-opacity="0.4" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
    <text x="52" y="64" text-anchor="middle" fill="${ink}" font-size="${label.number.length > 5 ? 21 : 25}" font-weight="700">${label.number}</text>
    <text x="52" y="82" text-anchor="middle" fill="${ink}" font-size="13" opacity="0.8">${label.unit}</text>
  </svg>`;
}
