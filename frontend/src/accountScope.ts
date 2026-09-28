import { Account } from "./api";

export function accountScope(accounts: Account[], portfolio: number[], selected: string[], institutions: string[], all: boolean) {
  const available = accounts.filter(a => all || !portfolio.length || portfolio.includes(a.account_id));
  const allowedInstitutions = institutions.filter(code => available.some(a => a.institution_code === code));
  const allowed = available.filter(a => !allowedInstitutions.length || allowedInstitutions.includes(a.institution_code));
  const pruned = selected.filter(id => allowed.some(a => String(a.account_id) === id));
  return { available, institutions: allowedInstitutions, selected: pruned,
    ids: pruned.length ? pruned : allowed.length ? allowed.map(a => String(a.account_id)) : ["-1"] };
}
