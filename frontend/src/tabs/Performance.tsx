import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import Plot from "react-plotly.js";
import { api } from "../api";
import { usePortfolio } from "../portfolio";
import { SmartSelect } from "../SmartSelect";
import { plotlyTheme } from "../theme";
import { useI18n } from "../i18n";
import { accountScope } from "../accountScope";
import { accountValueChange as rebase } from "../valuation";

type Period = "1d" | "1w" | "1m" | "3m" | "6m" | "1y" | "3y" | "5y" | "10y" | "max" | "custom";
const PERIODS: Period[] = ["1d", "1w", "1m", "3m", "6m", "1y", "3y", "5y", "10y", "max", "custom"];

function isoDaysAgo(days: number) {
  const d = new Date(); d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}
function todayISO() { return new Date().toISOString().slice(0, 10); }
function interpolate(text: string, values: Record<string, string>): string {
  return Object.entries(values).reduce(
    (result, [key, value]) => result.replaceAll(`{${key}}`, value),
    text,
  );
}
function periodStart(p: Period): string {
  switch (p) {
    case "1d": return isoDaysAgo(1);
    case "1w": return isoDaysAgo(7);
    case "1m": return isoDaysAgo(30);
    case "3m": return isoDaysAgo(90);
    case "6m": return isoDaysAgo(180);
    case "1y": return isoDaysAgo(365);
    case "3y": return isoDaysAgo(365 * 3);
    case "5y": return isoDaysAgo(365 * 5);
    case "10y": return isoDaysAgo(365 * 10);
    default: return "";
  }
}

export default function Performance() {
  const { activeAccountIds, accounts, config } = usePortfolio();
  const { t } = useI18n();
  const hideMoney = !!config?.hide_money;

  const [period, setPeriod] = useState<Period>("1y");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [institutions, setInstitutions] = useState<string[]>([]);
  const [accountIds, setAccountIds] = useState<string[]>([]);
  const [showCcy, setShowCcy] = useState<"both" | "CAD" | "USD">("both");
  const [normalize, setNormalize] = useState(false);  // show % rebased to start
  const [allAccounts, setAllAccounts] = useState(false);
  const scope = accountScope(accounts, activeAccountIds, accountIds, institutions, allAccounts);
  useEffect(() => {
    setAccountIds(scope.selected);
    setInstitutions(scope.institutions);
  }, [JSON.stringify(scope.selected), JSON.stringify(scope.institutions)]);

  const totalQ = useQuery({
    enabled: !!config,
    queryKey: ["perfTotal", scope.ids],
    queryFn: () => api.perfTotal({
      account_id: scope.ids,
    }),
  });
  const cashQ = useQuery({
    enabled: !!config,
    queryKey: ["perfCash", scope.ids],
    queryFn: () => api.perfCash({
      account_id: scope.ids,
    }),
  });
  const acctsQ = useQuery({ queryKey: ["accounts"], queryFn: api.accounts });

  const instOpts = useMemo(() => Array.from(new Set(
    scope.available.map((a) => a.institution_code)
  )).sort().map((c) => ({ value: c, label: c })),
  [acctsQ.data, activeAccountIds, allAccounts]);
  const acctOpts = useMemo(() =>
    scope.available.map((a) => ({
      value: String(a.account_id),
      label: `${a.institution_code} • ${a.account_number}`,
      hint: a.base_currency,
    })),
  [acctsQ.data, activeAccountIds, allAccounts]);

  const start = period === "custom" ? customStart : periodStart(period);
  const end = period === "custom" ? customEnd : "";

  const totalRows = totalQ.data?.rows ?? [];
  const cashRows = cashQ.data?.rows ?? [];
  const chartEnd = end || todayISO();
  const chartStart = start || totalRows[0]?.as_of_date || cashRows[0]?.as_of_date || chartEnd;

  const filteredTotal = useMemo(() => {
    return totalRows.filter((r) => {
      if (start && r.as_of_date < start) return false;
      if (end && r.as_of_date > end) return false;
      if (showCcy !== "both" && r.currency !== showCcy) return false;
      return true;
    });
  }, [totalRows, start, end, showCcy]);

  const seriesByCcy = useMemo(() => {
    const m = new Map<string, { x: string[]; y: (number | null)[] }>();
    for (const r of filteredTotal) {
      const s = m.get(r.currency) || { x: [], y: [] };
      s.x.push(r.as_of_date);
      s.y.push(r.market_value);
      m.set(r.currency, s);
    }
    return m;
  }, [filteredTotal]);

  const filteredCash = useMemo(() => {
    return cashRows.filter((r) => {
      if (start && r.as_of_date < start) return false;
      if (end && r.as_of_date > end) return false;
      if (showCcy !== "both" && r.currency !== showCcy) return false;
      return true;
    });
  }, [cashRows, start, end, showCcy]);

  const cashSeriesByCcy = useMemo(() => {
    const byKey = new Map<string, number>();
    for (const row of filteredCash) {
      const key = `${row.currency}::${row.as_of_date}`;
      byKey.set(key, (byKey.get(key) || 0) + (row.closing_balance || 0));
    }
    const out = new Map<string, { x: string[]; y: number[] }>();
    for (const [key, value] of Array.from(byKey.entries()).sort()) {
      const [currency, asOfDate] = key.split("::");
      const series = out.get(currency) || { x: [], y: [] };
      series.x.push(asOfDate);
      series.y.push(value);
      out.set(currency, series);
    }
    return out;
  }, [filteredCash]);

  const fxPairs = (totalQ.data?.usd_cad ?? []) as [string, number][];
  const combinedSeries = useMemo(() => {
    if (fxPairs.length === 0 || showCcy !== "both") return null;
    const byDate = new Map<string, { cad: number; usd: number; complete: boolean }>();
    for (const r of filteredTotal) {
      const entry = byDate.get(r.as_of_date) || { cad: 0, usd: 0, complete: true };
      if (r.market_value == null || !["CAD", "USD"].includes(r.currency)) entry.complete = false;
      if (r.currency === "USD") entry.usd += r.market_value ?? 0;
      else if (r.currency === "CAD") entry.cad += r.market_value ?? 0;
      byDate.set(r.as_of_date, entry);
    }
    const x: string[] = [];
    const y: (number | null)[] = [];
    for (const [iso, entry] of Array.from(byDate.entries()).sort(([a], [b]) => a.localeCompare(b))) {
      let rate: number | null = null;
      for (const [d, r] of fxPairs) {
        if (d <= iso) rate = r;
        else break;
      }
      x.push(iso);
      y.push(rate == null || !entry.complete ? null : entry.cad + entry.usd * rate);
    }
    return x.length ? { x, y } : null;
  }, [filteredTotal, fxPairs, showCcy]);

  const effectiveNormalize = normalize || hideMoney;
  const lastFx = fxPairs.filter(([d]) => d <= (filteredTotal.at(-1)?.as_of_date || chartEnd)).at(-1);
  const latestTotals = filteredTotal.filter(r => r.as_of_date === filteredTotal.at(-1)?.as_of_date);

  const theme = plotlyTheme();


  return (
    <>
      <div className="filters">
        <label><input type="checkbox" checked={allAccounts} onChange={e => setAllAccounts(e.target.checked)} />{t("investor.all_accounts")}</label>
        {PERIODS.map((p) => (
          <button key={p} className={p === period ? "active" : ""}
                  onClick={() => setPeriod(p)}>{t(`period.${p}`)}</button>
        ))}
        {period === "custom" && (
          <>
            <input type="date" value={customStart} onChange={(e) => setCustomStart(e.target.value)} />
            <input type="date" value={customEnd} onChange={(e) => setCustomEnd(e.target.value)} />
          </>
        )}
        <SmartSelect label={t("f.institution")} options={instOpts} value={institutions} onChange={setInstitutions} />
        <SmartSelect label={t("f.account")} options={acctOpts} value={accountIds} onChange={setAccountIds} />
        <span className="segmented-control" role="group" aria-label="Currency filter">
          {(["both", "CAD", "USD"] as const).map((ccy) => (
            <button key={ccy} className={showCcy === ccy ? "active" : ""}
                    onClick={() => setShowCcy(ccy)}>
              {ccy === "both" ? "Both" : ccy}
            </button>
          ))}
        </span>
        <label>
          <input type="checkbox" checked={normalize || hideMoney}
                 disabled={hideMoney}
                 onChange={(e) => setNormalize(e.target.checked)} />
          &nbsp;{t("investor.value_change")}
        </label>
      </div>

      <div className="card">
        {totalQ.isLoading && <p role="status">{t("investor.loading")}</p>}
        {totalQ.isError && <p role="alert">{t("investor.error")}</p>}
        {!totalQ.isLoading && !totalQ.isError && !filteredTotal.length && <p>{t("investor.empty")}</p>}
        <p className="muted">{t("investor.performance_note")}</p>
        <div className="kv">{latestTotals.map(row => <span key={row.currency}>
          <strong>{row.currency} · {row.as_of_date}</strong>: {row.market_value == null ? t("investor.partial") : t("th.market_value")} {hideMoney ? "••••" : (row.market_value ?? row.known_value).toLocaleString(undefined, {maximumFractionDigits: 2})}
          {" · "}{t("investor.coverage")}: {row.valued_count}/{row.holding_count}
          {!!row.reasons.length && <details><summary>{t("investor.details")}</summary>{row.reasons.join(", ")}</details>}
        </span>)}</div>
        <h3>{effectiveNormalize ? t("investor.value_change") : t("performance.native_value")}</h3>
        <Plot
          data={[
            ...Array.from(seriesByCcy.entries()).map(([ccy, s]) => ({
              type: "scatter" as const, name: ccy,
              x: s.x,
              y: effectiveNormalize ? rebase(s.y) : s.y,
              mode: s.x.length <= 2 ? "lines+markers" : "lines",
              line: { width: 2 },
            })),
            ...(combinedSeries ? [{
              type: "scatter" as const,
              name: t("performance.combined_cad"),
              x: combinedSeries.x,
              y: effectiveNormalize ? rebase(combinedSeries.y) : combinedSeries.y,
              mode: "lines" as const,
              line: { width: 2, dash: "dot" as const },
            }] : []),
          ]}
          layout={{
            paper_bgcolor: theme.paper_bgcolor, plot_bgcolor: theme.plot_bgcolor,
            font: theme.font, margin: { t: 10, r: 10, b: 40, l: 60 },
            xaxis: { gridcolor: theme.xaxis_gridcolor, title: "Date", range: [chartStart, chartEnd] },
            yaxis: {
              gridcolor: theme.yaxis_gridcolor,
              title: effectiveNormalize ? t("investor.value_change") : t("th.market_value"),
              ticksuffix: effectiveNormalize ? "%" : "",
            },
            height: 380,
            hovermode: "x unified",
          }}
          style={{ width: "100%" }}
          useResizeHandler
        />
        <p className="muted" style={{ marginBottom: 0 }}>
          {interpolate(t("performance.forward_fill_note"), {
            days: String(totalQ.data?.forward_fill_max_days ?? 90),
          })}
        </p>
        {lastFx && (
          <p className="muted" style={{ marginBottom: 0 }}>
            {interpolate(t("performance.fx_note"), {
              rate: lastFx[1].toFixed(4),
              date: lastFx[0],
            })}
          </p>
        )}
      </div>

      {!hideMoney && (
        <div className="card">
          <h3>Cash by currency</h3>
          <Plot
            data={Array.from(cashSeriesByCcy.entries()).map(([ccy, s]) => ({
              type: "scatter", mode: s.x.length <= 2 ? "lines+markers" : "lines", name: ccy,
              x: s.x, y: s.y,
            }))}
            layout={{
              paper_bgcolor: theme.paper_bgcolor, plot_bgcolor: theme.plot_bgcolor,
              font: theme.font, margin: { t: 10, r: 10, b: 40, l: 60 },
              xaxis: { gridcolor: theme.xaxis_gridcolor, range: [chartStart, chartEnd] },
              yaxis: { gridcolor: theme.yaxis_gridcolor },
              height: 320,
            }}
            style={{ width: "100%" }}
            useResizeHandler
          />
        </div>
      )}
    </>
  );
}
