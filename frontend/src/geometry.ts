/** Corners of a pointy-top hexagon, for an SVG polygon. */
export function points(cx: number, cy: number, r: number): string {
  const w = 0.866 * r;
  return [
    [cx, cy - r],
    [cx + w, cy - r / 2],
    [cx + w, cy + r / 2],
    [cx, cy + r],
    [cx - w, cy + r / 2],
    [cx - w, cy - r / 2],
  ]
    .map(([x, y]) => `${x!.toFixed(2)},${y!.toFixed(2)}`)
    .join(' ');
}
