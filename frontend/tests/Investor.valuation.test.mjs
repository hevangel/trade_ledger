import assert from "node:assert/strict";
import { before, after, test } from "node:test";
import { createServer } from "vite";
let vite, combinedFrom, accountValueChange;
before(async () => {
  vite = await createServer({ appType: "custom", logLevel: "silent", server: { middlewareMode: true } });
  ({ combinedFrom, accountValueChange } = await vite.ssrLoadModule("/src/valuation.ts"));
});
after(async () => { await vite?.close(); });
test("null or missing FX never drops a native currency from combined totals", () => {
  assert.deepEqual(combinedFrom({CAD:100,USD:-20}, {usd_cad:null,cad_usd:null}), {});
  assert.deepEqual(combinedFrom({CAD:100,USD:20}), {});
  assert.deepEqual(combinedFrom({CAD:100}, {usd_cad:null,cad_usd:null}), {CAD:100});
  assert.deepEqual(combinedFrom({CAD:100,USD:-20}, {usd_cad:1.25,cad_usd:0.8}), {CAD:75,USD:60});
});
test("value-change gaps persist and unknown or zero bases never manufacture returns", () => {
  const result = accountValueChange([100,null,110]);
  assert.deepEqual(result.slice(0,2), [0,null]);
  assert.ok(Math.abs(result[2]-10)<1e-9);
  assert.deepEqual(accountValueChange([null,100]), [null,null]);
  assert.deepEqual(accountValueChange([0,100]), [null,null]);
});
