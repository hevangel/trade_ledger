export function combinedFrom(native: Record<string, number>, fx?: { usd_cad?: number | null; cad_usd?: number | null }) {
  const totals: { CAD?: number; USD?: number } = {};
  if (!Object.keys(native).length || Object.keys(native).some(currency => !["CAD", "USD"].includes(currency))) return totals;
  const cad = native.CAD ?? 0;
  const usd = native.USD ?? 0;
  if (usd === 0) totals.CAD = cad;
  else if (fx?.usd_cad != null && fx.usd_cad > 0) totals.CAD = cad + usd * fx.usd_cad;
  if (cad === 0) totals.USD = usd;
  else if (fx?.cad_usd != null && fx.cad_usd > 0) totals.USD = usd + cad * fx.cad_usd;
  return totals;
}

export function accountValueChange(values: (number | null)[]): (number | null)[] {
  const base = values[0];
  return values.map(value => value == null || base == null || base === 0 ? null : (value / base - 1) * 100);
}
