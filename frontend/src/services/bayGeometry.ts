export type Point = [number, number]

/** Divide a row outlined by 4 corners into equal bays. Uses a perspective transform, so distant bays come out smaller. */
export function splitRow(corners: Point[], count: number): Point[][] {
  const [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = corners
  const dx1 = x1 - x2, dx2 = x3 - x2, sx = x0 - x1 + x2 - x3
  const dy1 = y1 - y2, dy2 = y3 - y2, sy = y0 - y1 + y2 - y3
  const d = dx1 * dy2 - dx2 * dy1
  let g = d ? (sx * dy2 - dx2 * sy) / d : 0, h = d ? (dx1 * sy - sx * dy1) / d : 0
  // Corners that do not form a proper four-sided shape: fall back to straight division.
  if (1 + g <= .05 || 1 + h <= .05 || 1 + g + h <= .05) { g = 0; h = 0 }
  const straight = !g && !h
  const at = (u: number, v: number): Point => {
    if (straight) return [(1 - v) * (x0 + u * (x1 - x0)) + v * (x3 + u * (x2 - x3)), (1 - v) * (y0 + u * (y1 - y0)) + v * (y3 + u * (y2 - y3))]
    const w = g * u + h * v + 1
    return [((x1 - x0 + g * x1) * u + (x3 - x0 + h * x3) * v + x0) / w, ((y1 - y0 + g * y1) * u + (y3 - y0 + h * y3) * v + y0) / w]
  }
  return Array.from({ length: count }, (_, i) => [at(i / count, 0), at((i + 1) / count, 0), at((i + 1) / count, 1), at(i / count, 1)])
}
