import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { HoldingRow, SnapshotTotals } from "./api";
import { usePortfolio } from "./portfolio";
import { useI18n } from "./i18n";

type OverviewData = { as_of_date: string; rows: HoldingRow[]; totals: SnapshotTotals;
  quality: { count: number; rows: { statement_id: number; account_number: string; institution_code: string; period_end: string;
    quality_flags: string[]; source_url: string; unresolved_identity_count: number;
    quarantine_count: number; unreconciled_count: number; incomplete_scope_count: number;
    incomplete_reconciliation_count: number }[] } };

export default function VerifySummary({ onReview }: { onReview: (id: number) => void }) {
  const { activeAccountIds, config } = usePortfolio();
  const { t } = useI18n();
  const [reviewSearch, setReviewSearch] = useState("");
  const params = new URLSearchParams({ account_id: activeAccountIds.join(",") });
  const query = useQuery({ enabled: !!config, queryKey: ["overview", activeAccountIds], queryFn: async () => {
    const response = await fetch(`/api/overview?${params}`);
    if (!response.ok) throw new Error(String(response.status));
    return response.json() as Promise<OverviewData>;
  }});
  const money = (value: number | null) => config?.hide_money ? "••••" : value == null ? "—" : value.toLocaleString(undefined, { maximumFractionDigits: 2 });
  if (query.isLoading) return <p role="status">{t("investor.loading")}</p>;
  if (query.isError) return <p role="alert">{t("investor.error")} <button onClick={() => query.refetch()}>{t("investor.retry")}</button></p>;
  const data = query.data;
  if (!data) return <p>{t("investor.empty")}</p>;
  const reviewRows = data.quality.rows.filter(issue =>
    `${issue.institution_code} ${issue.account_number} ${issue.period_end} ${issue.quality_flags.map(flag => t(`verify.filter.${flag}`)).join(" ")}`
      .toLowerCase().includes(reviewSearch.trim().toLowerCase()));
  return <>
    <div className="filters"><h2>{t("nav.verify")}</h2><span>{t("f.as_of")}: {data.as_of_date}</span>
      <a href={`/api/export/holdings-csv?${params}&month_end=${data.as_of_date}`}>{t("investor.holdings_csv")}</a>
      <a href={`/api/export/transactions-csv?${params}`}>{t("investor.transactions_csv")}</a>
    </div>
    <details className="card verify-summary"><summary>{t("investor.overview")}</summary>{!data.rows.length && <p>{t("investor.empty")}</p>}<div className="kv">
      {Object.entries(data.totals.coverage ?? {}).map(([currency, total]) => <div key={currency}>
        <h3>{currency} {money(total.market_value)}</h3>
        {total.market_value == null && <p>{t("investor.partial")}: {money(total.known_value)}</p>}
        <p>{t("investor.coverage")}: {total.valued_count}/{total.holding_count}</p>
        <p>{t("investor.cash")}: {money(data.rows.filter(r => r.currency === currency && r.asset_type === "cash").reduce((sum, r) => sum + (r.market_value ?? 0), 0))}</p>
        {!!total.reasons.length && <details><summary>{t("investor.details")}</summary>{total.reasons.map(reason => <p key={reason}>{reason}</p>)}</details>}
      </div>)}
    </div><p className="muted">{t("investor.cost_note")}</p><Link to="/monthly">{t("nav.monthly")}</Link>
    <details className="monthly-table-wrap"><summary>{t("investor.dates")}</summary><table><thead><tr>
      <th>{t("f.institution")}</th><th>{t("f.account")}</th><th>{t("th.symbol")}</th><th>{t("monthly.snapshot")}</th><th>{t("investor.price_date")}</th>
    </tr></thead><tbody>{data.rows.map(row => <tr key={row.holding_key}>
      <td>{row.institution_code}</td><td>{row.account_number}</td><td>{row.symbol}</td><td>{row.checkpoint_date ?? "—"}</td><td>{row.price_date ?? "—"}</td>
    </tr>)}</tbody></table></details></details>
    <details className="card verify-summary"><summary>{t("investor.quality")} ({data.quality.count})</summary><p>{t("investor.quality_note")}</p>
      {!data.quality.count && <p>{t("investor.no_issues")}</p>}
      {!!data.quality.count && <div className="filters"><input type="search" value={reviewSearch}
        aria-label={t("f.search")} placeholder={t("f.search")}
        onChange={event => setReviewSearch(event.target.value)} />
        <span role="status">{reviewRows.length} / {data.quality.count}</span></div>}
      {!!data.quality.count && !reviewRows.length && <p>{t("verify.no_statements")}</p>}
      <div className="verify-review-queue">{reviewRows.map(issue => <div className="verify-review-item" key={issue.statement_id}>
        <button onClick={() => onReview(issue.statement_id)}>{issue.institution_code} {issue.account_number} · {issue.period_end}</button> — {issue.quality_flags.map(flag => t(`verify.filter.${flag}`)).join(", ")}
        <details><summary>{t("investor.details")}</summary><p>{t("investor.unresolved")}: {issue.unresolved_identity_count + issue.quarantine_count}; {t("verify.filter.unreconciled")}: {issue.unreconciled_count}; {t("verify.filter.incomplete")}: {issue.incomplete_scope_count + issue.incomplete_reconciliation_count}</p></details>
      </div>)}</div>
    </details>
  </>;
}
