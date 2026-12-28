// The standard starting layout of one side, in its own pip numbers: 26 counts, as the
// clip data holds them (0 borne off, 1 to 24 the points, 25 the bar).
export function startingCounts(): number[] {
  const layout: Record<number, number> = { 24: 2, 13: 5, 8: 3, 6: 5 };
  return Array.from({ length: 26 }, (_, pip) => layout[pip] ?? 0);
}
