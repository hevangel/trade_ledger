import assert from "node:assert/strict";
import { before, after, test } from "node:test";
import { createServer } from "vite";
let vite, accountScope;
before(async () => {
  vite = await createServer({ appType: "custom", logLevel: "silent", server: { middlewareMode: true } });
  ({ accountScope } = await vite.ssrLoadModule("/src/accountScope.ts"));
});
after(async () => { await vite?.close(); });
const accounts = [{ account_id: 1, institution_code: "A" }, { account_id: 2, institution_code: "B" }];
test("portfolio changes cannot leak a formerly selected account for one render", () => {
  assert.deepEqual(accountScope(accounts, [1], ["2"], ["B"], false).ids, ["1"]);
});
test("explicit all-accounts override restores access and respects selections", () => {
  assert.deepEqual(accountScope(accounts, [1], ["2"], [], true).ids, ["2"]);
  assert.deepEqual(accountScope(accounts, [1], [], [], true).ids, ["1", "2"]);
});
test("empty or missing portfolio accounts never becomes unrestricted scope", () => {
  assert.deepEqual(accountScope(accounts, [999], [], [], false).ids, ["-1"]);
});
