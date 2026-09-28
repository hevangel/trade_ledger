import { useI18n } from "./i18n";

export function QueryStatus({ query, empty = false }: {
  query: { isLoading: boolean; isError: boolean; refetch: () => unknown };
  empty?: boolean;
}) {
  const { t } = useI18n();
  if (query.isLoading) return <p role="status">{t("investor.loading")}</p>;
  if (query.isError) return <p role="alert">{t("investor.error")} <button onClick={() => query.refetch()}>{t("investor.retry")}</button></p>;
  return empty ? <p>{t("investor.empty")}</p> : null;
}
