// Checks the website calculator against results.json. Run: node test_site.js
const fs = require("fs"), assert = require("assert");
const js = fs.readFileSync(__dirname + "/index.html", "utf8").match(/<script>([\s\S]*)<\/script>/)[1];
const { waits, solveSite, isLong } = new Function(js + "; return { waits, solveSite, isLong };")();
const r = JSON.parse(fs.readFileSync(__dirname + "/results.json"));
for (const b of r.base) assert(Math.abs(waits(80, 32 / 60, b.c).hours / b.wait_hours_per_day - 1) < 1e-3);
for (const s of r.simulation) {   // 95th percentile against the independent simulation
  const p95 = 60 * waits(80, 32 / 60, s.c).p95, sim = s.exponential.p95_wait_min;
  console.log(`${s.c} chargers: 95% wait ${p95.toFixed(1)} min, simulation ${sim.toFixed(1)}`);
  assert(Math.abs(p95 - sim) <= Math.max(.08 * sim, .5));
}
const m = r.decision_map;
m.wait_value.forEach((v, i) => m.demand.forEach((d, j) => {
  if ((i + j) % 3 === 0) assert.strictEqual(solveSite(d, 32 / 60, v, 1e5).best, m.best[i][j]);
}));
const quiet = solveSite(20, 46 / 60, 27.15, 1e5), one = quiet.at(1);
console.log(`20 cars, 46 min: best ${quiet.best}; 1 charger waits ${(one.wait / 60).toFixed(1)} h, 95% ${(one.p95 / 60).toFixed(1)} h; suggested ${quiet.ok}`);
assert(isLong(one) && !isLong(quiet.at(quiet.ok)));
console.log("all checks passed");
