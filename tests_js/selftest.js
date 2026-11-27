/*
 * Node parity/self-test for static/timeline.js (the exact code the page runs).
 * Run: node tests_js/selftest.js
 */
"use strict";

const assert = require("assert");
const Timeline = require("../static/timeline.js");

const scenario = {
  lights: [
    {
      id: "front-a",
      name: "面光 A",
      auto: [
        { t: 0, target: 100, duration: 1000 },
        { t: 2000, target: 0, duration: 1000 },
        { t: 5000, target: 60, duration: 1000 }
      ],
      manual: [
        { t: 1000, kind: "takeover", target: 20, duration: 1000 },
        { t: 2000, kind: "release", duration: 2000 },
        { t: 3000, kind: "takeover", target: 80, duration: 1000 },
        { t: 4000, kind: "release", duration: 1000 }
      ]
    },
    {
      id: "top-b",
      name: "顶光 B",
      auto: [
        { t: 0, target: 80, duration: 2000 },
        { t: 4000, target: 30, duration: 2000 }
      ],
      manual: [
        { t: 2500, kind: "takeover", target: 10, duration: 500 },
        { t: 3500, kind: "release", duration: 1000 }
      ]
    }
  ]
};

const result = Timeline.simulate(scenario);
assert.strictEqual(result.ok, true, JSON.stringify(result.errors, null, 2));
const front = result.lights.find((l) => l.id === "front-a");
const top = result.lights.find((l) => l.id === "top-b");

function approx(actual, expected, eps = 1e-9) {
  assert.ok(Math.abs(actual - expected) <= eps, `expected ~${expected}, got ${actual}`);
}

// Headline checkpoints.
const checkpoints = [
  [0, 0], [500, 50], [1000, 100], [1500, 60], [2000, 20],
  [2500, 27.5], [2750, 21.875], [3000, 10], [3250, 27.5],
  [3500, 45], [4000, 80], [4500, 40], [5000, 0],
  [5500, 30], [6000, 60], [7500, 60]
];
for (const [t, want] of checkpoints) {
  approx(Timeline.brightnessAt(front, t), want);
}
console.log("ok  headline front-a checkpoints:", checkpoints.length);

// States.
assert.strictEqual(Timeline.stateAt(front, 500), "auto");
assert.strictEqual(Timeline.stateAt(front, 1200), "manual_fade");
assert.strictEqual(Timeline.stateAt(front, 2200), "releasing");
assert.strictEqual(Timeline.stateAt(front, 3000), "manual_fade");
assert.strictEqual(Timeline.stateAt(front, 4200), "releasing");
assert.strictEqual(Timeline.stateAt(front, 5000), "auto");
console.log("ok  state badges");

// Second light.
approx(Timeline.brightnessAt(top, 2750), 45);
approx(Timeline.brightnessAt(top, 4000), 45);
approx(Timeline.brightnessAt(top, 4250), 57.8125);
approx(Timeline.brightnessAt(top, 4500), 67.5);
console.log("ok  top-b independence + moving-auto blend");

// Determinism: back-and-forth scrub gives identical values.
const seq = [0, 9999, 2500, 12, 3000, 2500, 500, 3000, 0, 6000, 2500];
const a = seq.map((t) => Timeline.brightnessAt(front, t));
const b = seq.map((t) => Timeline.brightnessAt(front, t));
assert.deepStrictEqual(a, b);
console.log("ok  back-and-forth determinism");

// Validation: release without takeover.
const bad1 = Timeline.simulate({ lights: [{ id: "x", manual: [{ t: 100, kind: "release", duration: 500 }] }] });
assert.strictEqual(bad1.ok, false);
assert.ok(bad1.errors.some((e) => e.message.includes("不在手动控制状态")));

// Duplicate constraints.
const dup = Timeline.simulate({
  lights: [{
    id: "x",
    auto: [
      { t: 10, target: 1, duration: 5 },
      { t: 10, target: 2, duration: 5 }
    ],
    manual: [
      { t: 20, kind: "takeover", target: 1, duration: 5 },
      { t: 20, kind: "release", duration: 5 }
    ]
  }]
});
assert.ok(dup.errors.some((e) => e.message.includes("同一时刻最多一条自动指令")));
assert.ok(dup.errors.some((e) => e.message.includes("同一时刻最多一条手动动作")));

// Field validation.
const fields = Timeline.simulate({ lights: [{ id: "x", auto: [{ t: -1, target: 1, duration: 5 }] }] });
assert.strictEqual(fields.ok, false);
const dur = Timeline.simulate({ lights: [{ id: "x", auto: [{ t: 0, target: 1, duration: 0 }] }] });
assert.strictEqual(dur.ok, false);
const bright = Timeline.simulate({ lights: [{ id: "x", auto: [{ t: 0, target: 101, duration: 5 }] }] });
assert.strictEqual(bright.ok, false);
console.log("ok  validation rules");

// Order independence.
const shuffled = JSON.parse(JSON.stringify(scenario));
shuffled.lights[0].auto.reverse();
shuffled.lights[0].manual.reverse();
const r2 = Timeline.simulate(shuffled);
for (let t = 0; t <= 8000; t += 137) {
  approx(Timeline.brightnessAt(r2.lights[0], t), Timeline.brightnessAt(front, t));
}
console.log("ok  entry-order independence");

// ---------------------------------------------------------------- chart
// A polyline through the series vertices, exactly how the SVG path is drawn.
function interp(pts, t) {
  if (!pts.length) return 0;
  if (t <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) {
    if (t <= pts[i][0]) {
      const [t0, b0] = pts[i - 1];
      const [t1, b1] = pts[i];
      const r = t1 === t0 ? 0 : (t - t0) / (t1 - t0);
      return b0 + (b1 - b0) * r;
    }
  }
  return pts[pts.length - 1][1];
}
function chartError(light, horizon, limit) {
  const s = Timeline.chartSeries(light, horizon, { maxError: 0.1 });
  let eActual = 0, eAuto = 0, atA = 0, atAuto = 0;
  const end = limit === undefined ? horizon : Math.min(limit, horizon);
  for (let t = 0; t <= end; t += 1) {
    const da = Math.abs(interp(s.actual, t) - Timeline.brightnessAt(light, t));
    const db = Math.abs(interp(s.auto, t) - Timeline.autoBrightnessAt(light, t));
    if (da > eActual) { eActual = da; atA = t; }
    if (db > eAuto) { eAuto = db; atAuto = t; }
  }
  return { series: s, eActual, eAuto, atA, atAuto };
}

// (a) A short 100ms fade in one light must keep its vertices when another
// light's long command stretches the shared horizon to 62s.  The old fixed
// sampling (520 points) missed the spike entirely (error ~28 points).
const stretched = Timeline.simulate({
  lights: [
    {
      id: "short", auto: [
        { t: 1000, target: 100, duration: 100 },
        { t: 1200, target: 0, duration: 100 }
      ]
    },
    { id: "long", auto: [{ t: 0, target: 20, duration: 60000 }] }
  ]
});
assert.strictEqual(stretched.horizon, 62000);
const shortLight = stretched.lights.find((l) => l.id === "short");
const shortChart = chartError(shortLight, stretched.horizon, 5000);
assert.ok(shortChart.eActual <= 0.5, "actual short-fade error " + shortChart.eActual);
assert.ok(shortChart.eAuto <= 0.5, "auto short-fade error " + shortChart.eAuto);
for (const vertex of [1000, 1100, 1200, 1300]) {
  assert.ok(shortChart.series.auto.some((p) => Math.abs(p[0] - vertex) < 1e-6),
    "auto chart missing vertex " + vertex);
  assert.ok(shortChart.series.actual.some((p) => Math.abs(p[0] - vertex) < 1e-6),
    "actual chart missing vertex " + vertex);
}
approx(interp(shortChart.series.actual, 1050), 50);
approx(interp(shortChart.series.actual, 1100), 100);
console.log("ok  chart keeps short fades under a stretched shared horizon");

// (b) A release whose start and end brightness coincide still has an
// interior hump; a naive "draw only the endpoints" line would be flat.
const hump = Timeline.simulate({
  lights: [{
    id: "x",
    auto: [
      { t: 0, target: 100, duration: 2000 },
      { t: 2000, target: 0, duration: 2000 }
    ],
    manual: [
      { t: 0, kind: "takeover", target: 50, duration: 1 },
      { t: 1000, kind: "release", duration: 2000 }
    ]
  }]
});
const humpLight = hump.lights[0];
assert.strictEqual(Timeline.brightnessAt(humpLight, 1000), 50);
assert.strictEqual(Timeline.brightnessAt(humpLight, 3000), 50); // equal endpoints
const humpChart = chartError(humpLight, hump.horizon);
assert.ok(humpChart.eActual <= 0.5, "hump error " + humpChart.eActual);
assert.ok(humpChart.series.actual.length > 2, "release hump needs interior vertices");
const peak = Math.max.apply(null, humpChart.series.actual.map((p) => p[1]));
assert.ok(peak > 70, "peak should reach ~75, got " + peak);
console.log("ok  chart draws the release hump when endpoints match");

// (c) Same requirement for the headline blend + re-takeover example, and for
// a long release crossing several auto ramps.
for (const light of result.lights) {
  const c = chartError(light, result.horizon);
  assert.ok(c.eActual <= 0.5 && c.eAuto <= 0.5,
    light.id + " chart error " + c.eActual + "/" + c.eAuto);
}
const stress = Timeline.simulate({
  lights: [{
    id: "z",
    auto: [0, 1000, 2000, 3000, 4000, 5000].map((t, i) => (
      { t, target: i % 2 ? 0 : 100, duration: 1000 })),
    manual: [
      { t: 0, kind: "takeover", target: 100, duration: 1 },
      { t: 2500, kind: "release", duration: 5000 }
    ]
  }]
});
const sc = chartError(stress.lights[0], stress.horizon);
assert.ok(sc.eActual <= 0.5 && sc.eAuto <= 0.5, "stress chart error " + sc.eActual);
console.log("ok  chart error <= 0.5pt against engine values");

console.log("\nALL JS SELF-TESTS PASSED");
