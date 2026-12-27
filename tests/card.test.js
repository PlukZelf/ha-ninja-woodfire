// Dashboard card: what it shows and which actions it calls.
// Runs without a browser or packages: node --test tests/card.test.js
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

let Card;
class Element {
  attachShadow() {
    this.shadowRoot = { addEventListener() {}, activeElement: null, querySelector: () => null, querySelectorAll: () => [], innerHTML: "" };
    return this.shadowRoot;
  }
  dispatchEvent(ev) { (this.events ||= []).push(ev); }
}
Object.assign(globalThis, {
  HTMLElement: Element,
  HTMLInputElement: class {},
  CustomEvent: class { constructor(type, init) { this.type = type; Object.assign(this, init); } },
  ResizeObserver: class { observe() {} disconnect() {} },
  window: { addEventListener() {}, removeEventListener() {} },
  customElements: { get() {}, define: (_name, cls) => { Card = cls; } },
});
new Function(fs.readFileSync(path.join(__dirname, "../custom_components/ninja_woodfire/frontend/ninja-woodfire-card.js"), "utf8"))();

const PRESETS = ["Off", "Manual", "Beef Rare (42 °C)", "Beef Medium (53 °C)"];

// A card with the grill's entities (named by their key) and other sensors.
function card(states, config = {}, others = {}) {
  const c = new Card();
  const calls = [];
  const all = (s) => Object.fromEntries([
    ...Object.entries({ connected: "on", ...s }).map(([k, state]) => [k, {
      state, attributes: { min: 40, max: 300, step: 5, unit_of_measurement: /temp/.test(k) ? "°C" : "", options: PRESETS },
    }]),
    ...Object.entries(others).map(([k, state]) => [k, { state, attributes: { friendly_name: `Name of ${k}`, unit_of_measurement: "°C" } }]),
  ]);
  c.setConfig(config);
  c._grill = { name: "Grill <1>", device_id: "d", entities: Object.fromEntries(Object.keys({ connected: 1, ...states }).map((k) => [k, k])) };
  const hass = (s) => ({
    themes: {},
    states: all(s),
    callWS: async (msg) => { calls.push(msg); },
    callService: async (domain, service, data) => { calls.push([service, data.entity_id, data.value ?? data.option]); },
    connection: { subscribeMessage: async () => () => {} },
  });
  c.hass = hass(states);
  return {
    c, calls,
    update: (s) => { c.hass = hass({ ...states, ...s }); },
    text: () => c._html().replace(/<[^>]+>/g, " ").replace(/\s+/g, " "),
    click: (dataset) => c._onClick({ target: { closest: (q) => (q === "button" ? { dataset, classList: { contains: () => false } } : null) } }),
  };
}
const flush = () => new Promise((resolve) => setImmediate(resolve));

test("no signal and switched off are not the same", () => {
  const gone = card({ state: "Off", connected: "off", power_on: "unavailable", oven_current_temp: "unavailable" }).text();
  assert.match(gone, /Not connected/);
  assert.match(gone, /No signal/);
  assert.doesNotMatch(gone, /Plugged in|Power on/);
  const off = card({ state: "Off", connected: "off", power_on: "unknown" }).text();
  assert.match(off, /Plugged in/);
  assert.match(off, /Power on/);
});

test("each phase shows what applies", () => {
  const idle = card({ state: "Idle", start_cook: "unknown", stop_cook: "unknown", cook_mode_select: "Bake", cook_temperature: "150", cook_time: "20" }).text();
  assert.match(idle, /Start cook/);
  assert.doesNotMatch(idle, /Stop cook/);
  for (const state of ["Igniting", "Preheating", "Add food", "Cooking", "Turn food", "Resting", "Close lid"]) {
    const cooking = card({ state, start_cook: "unknown", stop_cook: "unknown", cook_mode_select: "Bake" }).text();
    assert.match(cooking, /Stop cook/, state);
    assert.doesNotMatch(cooking, /Start cook/, state);
  }
});

test("names are escaped", () => {
  assert.match(card({ state: "Idle" }).c._html(), /Grill &lt;1&gt;/);
});

test("food presets can be hidden, a chosen one stays", () => {
  const options = (config, chosen) => [...card({ state: "Idle", probe1_plugged: "on", probe1_preset: chosen }, config).c._html()
    .matchAll(/<option value="([^"]*)"/g)].map((m) => m[1]);
  assert.deepEqual(options({}, "Off"), PRESETS);
  assert.deepEqual(options({ hide_probe_presets: true }, "Off"), ["Off", "Manual"]);
  assert.deepEqual(options({ hide_probe_presets: true }, PRESETS[3]), ["Off", "Manual", PRESETS[3]]);
});

test("quick presses add up to one command, shown at once", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { calls, click, text } = card({ state: "Cooking", cook_mode_select: "Bake", cook_temperature: "150", stop_cook: "unknown" });
  for (let i = 0; i < 3; i++) click({ step: "cook_temperature", dir: "1" });
  assert.match(text(), /Sending to the grill/);
  assert.equal(calls.length, 0);
  t.mock.timers.tick(1000);
  await flush();
  assert.deepEqual(calls, [["set_value", "cook_temperature", 165]]);
});

test("a second change waits until the grill reports the first", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { calls, click, update } = card({ state: "Cooking", cook_temperature: "150", cook_time: "60", stop_cook: "unknown" });
  click({ step: "cook_temperature", dir: "1" });
  click({ step: "cook_time", dir: "1" });
  t.mock.timers.tick(1000);
  await flush();
  assert.equal(calls.length, 1);
  update({ cook_temperature: "155" });
  await flush();
  assert.deepEqual(calls[1], ["set_value", "cook_time", 65]);
});

test("stop is sent at once and drops waiting changes", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { calls, click } = card({ state: "Cooking", cook_temperature: "150", stop_cook: "unknown" });
  click({ step: "cook_temperature", dir: "1" });
  click({ press: "stop_cook" });
  t.mock.timers.tick(20000);
  await flush();
  assert.deepEqual(calls, [["press", "stop_cook", undefined]]);
});

test("extra sensors: only with a value, or always", () => {
  const others = { "sensor.a": "61", "sensor.b": "unavailable" };
  const sensors = Object.keys(others);
  assert.doesNotMatch(card({ state: "Idle" }, {}, others).text(), /Name of/);
  assert.doesNotMatch(card({ state: "Idle" }, { sensors }, others).text(), /sensor\.b/);
  assert.match(card({ state: "Idle" }, { sensors, sensors_show: "always" }, others).text(), /sensor\.b —/);
  assert.throws(() => new Card().setConfig({ sensors: "sensor.a" }), /list/);
});

test("extra sensors: name, target, hide and forget after a day", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1e12 });
  const { c, calls, click, text } = card({ state: "Cooking", stop_cook: "unknown" }, { sensors: ["sensor.a"] }, { "sensor.a": "61" });
  c._give("sensor.a", { name: "Brisket", target: 60 });
  assert.match(text(), /Brisket.*Target reached: 60 °C/);
  click({ extraHide: "sensor.a", hide: "1" });
  assert.doesNotMatch(text(), /Brisket/);
  assert.match(text(), /1 sensor hidden/);
  t.mock.timers.tick(500);
  assert.deepEqual(calls.at(-1).value["sensor.a"], { name: "Brisket", target: 60, hidden: true, at: 1e12 });
  click({ hiddenList: "1" });
  assert.match(text(), /Brisket/);
  click({ extraHide: "sensor.a", hide: "" });
  assert.match(text(), /Target reached/);
  assert.doesNotMatch(text(), /hidden/);
  t.mock.timers.tick(24 * 60 * 60 * 1000);
  assert.match(text(), /Name of sensor\.a/);
});
