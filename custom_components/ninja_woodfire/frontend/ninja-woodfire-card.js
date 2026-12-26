// Ninja Woodfire dashboard card.
//
// Finds the grill's entities through the integration (by their fixed keys, not
// their entity IDs) and draws its own card in the style of the integration's
// icon: light or dark, following the Home Assistant theme. Only what applies
// right now is shown.

const IDLE = ["Idle", "Done", "Lid or grill"];
const COOKING = ["Igniting", "Preheating", "Add food", "Cooking", "Turn food", "Resting", "Close lid"];
const HEATING = ["Igniting", "Preheating"];
const NO_PROBE = ["Off", "unavailable", "unknown"];

const MODE_ICONS = {
  Grill: "mdi:grill",
  Smoke: "mdi:smoke",
  Bake: "mdi:bread-slice-outline",
  Roast: "mdi:food-drumstick-outline",
  Dehydrate: "mdi:weather-windy",
  Reheat: "mdi:refresh",
};

const STATUS_STYLE = {
  Off: "neutral",
  Idle: "blue",
  Igniting: "amber",
  Preheating: "amber",
  "Add food": "orange",
  Cooking: "orange",
  "Turn food": "orange",
  Resting: "blue",
  "Lid or grill": "amber",
  "Close lid": "amber",
  Done: "blue",
};

// A change during a cook takes a few seconds to reach the grill and come back.
// Presses on − and + within SEND_DELAY become one command; the chosen value is
// shown until the grill reports it, or for at most CONFIRM_TIMEOUT.
const SEND_DELAY = 1000;
const CONFIRM_TIMEOUT = 15000;

const RING = 2 * Math.PI * 52;

const CSS = `
:host { display: block; max-width: 520px; margin: 0 auto; }
ha-card { overflow: hidden; background: var(--nw-bg); color: var(--nw-fg); border: 0;
  box-shadow: var(--nw-shadow); font-family: var(--ha-font-family-body, Inter, system-ui, sans-serif); }
.light { --nw-bg: #FFF8EE; --nw-fg: #141B26; --nw-muted: #5A6472; --nw-panel: #F4EADB;
  --nw-line: #E3D4BE; --nw-field: #FFFFFF; --nw-field-line: #8CCFEE; --nw-wood: #C2410C;
  --nw-mode-line: #EADCC6; --nw-shadow: 0 2px 10px rgba(16,24,40,0.10); }
.dark { --nw-bg: #141B26; --nw-fg: #FFF7ED; --nw-muted: #B8C0CC; --nw-panel: #1F2937;
  --nw-line: #33415A; --nw-field: #0E141D; --nw-field-line: #2E5A7A; --nw-wood: #F59E0B;
  --nw-mode-line: #2B3646; --nw-shadow: 0 4px 16px rgba(0,0,0,0.35); }
.strip { height: 6px; background: linear-gradient(180deg, #F59E0B, #EA580C); }
.body { padding: 12px 14px 14px; display: flex; flex-direction: column; gap: 10px; }
.head { display: flex; align-items: center; gap: 12px; }
.link { display: flex; align-items: center; gap: 12px; min-width: 0; flex: 1; }
.link[data-device] { cursor: pointer; }
.link[data-device]:hover .title { text-decoration: underline; }
.head img { width: 42px; height: 42px; object-fit: contain; flex: none; }
.titles { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.title { font-size: 17px; font-weight: 700; line-height: 1.2; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sub { font-size: 13px; color: var(--nw-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chip { font-size: 13px; font-weight: 600; padding: 6px 10px; border-radius: 999px; white-space: nowrap; flex: none; }
.chip.neutral { background: var(--nw-panel); color: var(--nw-fg); }
.chip.blue { background: #41BDF5; color: #0B1A26; }
.chip.amber { background: #F59E0B; color: #141B26; }
.chip.orange { background: #EA580C; color: #141B26; }
.label { font-size: 12px; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; color: var(--nw-muted); }
.group { display: flex; flex-direction: column; gap: 6px; }
.inline { flex-direction: row; align-items: center; gap: 10px; }
.inline .label { width: 88px; flex: none; }
.inline .field { flex: 1; min-width: 0; }
.hero { display: flex; align-items: center; gap: 14px; background: var(--nw-panel); border-radius: 14px; padding: 10px; }
.ring { position: relative; width: 88px; height: 88px; flex: none; }
.ring svg { transform: rotate(-90deg); }
.ring .in { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; text-align: center; }
.ring .val { font-size: 20px; font-weight: 700; line-height: 1.1; }
.ring .cap { font-size: 11px; color: var(--nw-muted); }
.stats { flex: 1; min-width: 0; display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.stat span { display: block; }
.stat .k { font-size: 12px; color: var(--nw-muted); }
.stat .v { font-size: 17px; font-weight: 600; }
.modes { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
button { font: inherit; cursor: pointer; }
button:disabled { cursor: default; opacity: 0.55; }
.mode { min-height: 40px; border-radius: 10px; border: 1px solid var(--nw-mode-line); background: var(--nw-panel);
  color: var(--nw-fg); display: flex; align-items: center; justify-content: center;
  gap: 5px; font-size: 13px; font-weight: 600; padding: 4px; }
.mode.on, .seg button.on { background: #F59E0B; border-color: #F59E0B; color: #141B26; }
.mode ha-icon { --mdc-icon-size: 18px; flex: none; }
.seg { flex: 1; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 4px; background: var(--nw-panel); border-radius: 10px; padding: 3px; }
.seg button { min-height: 34px; border-radius: 8px; border: 0; background: transparent; color: var(--nw-muted); font-size: 14px; font-weight: 700; }
.field { display: flex; align-items: center; gap: 8px; }
.step { width: 40px; height: 40px; border-radius: 10px; border: 1px solid var(--nw-line); background: var(--nw-panel);
  color: var(--nw-fg); font-size: 22px; line-height: 1; flex: none; padding: 0; }
.box { flex: 1; min-width: 0; height: 40px; box-sizing: border-box; border-radius: 10px; border: 1px solid var(--nw-field-line);
  background: var(--nw-field); display: flex; align-items: center; padding: 0 12px; gap: 6px; }
.box input { flex: 1; min-width: 0; border: 0; background: transparent; color: var(--nw-fg); font: inherit;
  font-size: 18px; font-weight: 600; text-align: center; outline: none; padding: 0; -moz-appearance: textfield; }
.box input::-webkit-outer-spin-button, .box input::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
.box .unit { font-size: 14px; color: var(--nw-muted); }
.note { font-size: 13px; color: var(--nw-muted); background: var(--nw-panel); border-radius: 10px; padding: 8px 12px; }
.wood { display: flex; align-items: center; gap: 12px; padding: 2px; }
.wood ha-icon { color: var(--nw-wood); --mdc-icon-size: 20px; }
.wood span { flex: 1; font-size: 15px; font-weight: 500; }
.wood small { font-size: 12px; font-weight: 400; color: var(--nw-muted); margin-left: 4px; }
.toggle { width: 46px; height: 28px; border-radius: 999px; border: 0; background: var(--nw-line); position: relative; padding: 0; flex: none; }
.toggle::after { content: ""; position: absolute; top: 3px; left: 3px; width: 22px; height: 22px; border-radius: 999px;
  background: #FFFFFF; box-shadow: 0 1px 3px rgba(0,0,0,0.3); transition: left 0.15s; }
.toggle.on { background: #EA580C; }
.toggle.on::after { left: 21px; }
.probe { background: var(--nw-panel); border-radius: 12px; padding: 10px; display: flex; flex-direction: column; gap: 8px; }
.probe .top { display: flex; align-items: center; gap: 8px; }
.probe .top ha-icon { color: #41BDF5; --mdc-icon-size: 18px; }
.probe .name { flex: 1; font-size: 14px; font-weight: 600; }
.probe .temp { font-size: 19px; font-weight: 700; }
.bar { height: 6px; border-radius: 999px; background: var(--nw-line); overflow: hidden; }
.bar div { height: 6px; background: #41BDF5; border-radius: 999px; }
.probe .row { display: flex; gap: 8px; }
.probe select { flex: 1; min-width: 0; height: 40px; border-radius: 10px; border: 1px solid var(--nw-line);
  background: var(--nw-field); color: var(--nw-fg); font: inherit; font-size: 13px; padding: 0 8px; }
.probe .preset { flex: 1; min-width: 0; font-size: 13px; color: var(--nw-muted); align-self: center; }
.probe .inline .label { width: 64px; }
.probe .step, .probe .box { background: var(--nw-field); }
.action { min-height: 46px; border-radius: 12px; border: 0; font-size: 16px; font-weight: 700;
  display: flex; align-items: center; justify-content: center; gap: 10px; }
.action.start { background: linear-gradient(160deg, #F59E0B, #EA580C); color: #141B26; }
.action.stop { background: #41BDF5; color: #0B1A26; }
.skip { min-height: 40px; border-radius: 10px; border: 1px solid #F59E0B; background: transparent; color: var(--nw-fg);
  font-size: 14px; font-weight: 600; display: flex; align-items: center; justify-content: center; gap: 6px; }
.skip ha-icon { color: #F59E0B; --mdc-icon-size: 18px; }
.off { display: flex; flex-direction: column; align-items: center; gap: 12px; padding: 20px 0 6px; text-align: center; }
.power { width: 104px; height: 104px; border-radius: 999px; border: 0; background: linear-gradient(160deg, #F59E0B, #EA580C);
  color: #141B26; box-shadow: 0 0 0 8px rgba(245,158,11,0.15); display: flex; align-items: center; justify-content: center; }
.power ha-icon { --mdc-icon-size: 44px; }
.off .big { font-size: 16px; font-weight: 600; }
.off .small { font-size: 13px; color: var(--nw-muted); line-height: 1.45; max-width: 280px; }
`;

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

function num(value) {
  const n = parseFloat(value);
  return Number.isFinite(n) ? n : undefined;
}

class NinjaWoodfireCard extends HTMLElement {
  constructor() {
    super();
    this._pending = {}; // key -> change chosen here, not yet reported back
    this._chain = Promise.resolve(); // changes are sent one at a time
    this.attachShadow({ mode: "open" });
    // Select the whole value when a field gets focus, so typing replaces it.
    // A mouse click would put the cursor back on mouseup, so that one mouseup
    // is cancelled.
    // On a touch screen a selection brings up the copy/share menu, so there the
    // field is emptied instead, with the old value as a grey hint; leaving it
    // empty puts the old value back.
    this.shadowRoot.addEventListener("pointerdown", (ev) => {
      this._touch = ev.pointerType === "touch" || ev.pointerType === "pen";
    });
    this.shadowRoot.addEventListener("focusin", (ev) => {
      const input = ev.target;
      if (!(input instanceof HTMLInputElement)) return;
      if (this._touch) {
        input.dataset.old = input.value;
        input.placeholder = input.value;
        input.value = "";
      } else {
        this._selectOnMouseUp = input;
        input.select();
      }
    });
    this.shadowRoot.addEventListener("focusout", (ev) => {
      const input = ev.target;
      if (input instanceof HTMLInputElement && input.value === "" && input.dataset.old !== undefined) {
        input.value = input.dataset.old;
      }
    });
    this.shadowRoot.addEventListener("mouseup", (ev) => {
      if (this._selectOnMouseUp && ev.target === this._selectOnMouseUp) {
        ev.preventDefault();
        ev.target.select();
      }
      this._selectOnMouseUp = undefined;
    });
    // Redraw postponed while a field was being edited.
    this.shadowRoot.addEventListener("focusout", () => setTimeout(() => this._render(), 0));
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this.shadowRoot.addEventListener("change", (ev) => this._onChange(ev));
    this.shadowRoot.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" && ev.target instanceof HTMLInputElement) ev.target.blur();
    });
  }

  setConfig(config) {
    this._config = config || {};
    this._grill = undefined;
    this._drawn = undefined;
    if (this._hass) this._load();
  }

  set hass(hass) {
    this._hass = hass;
    this._checkConfirmed();
    if (this._grill) this._render();
    else if (!this._loading) this._load();
  }

  disconnectedCallback() {
    // Leaving the page: send what was still waiting for more presses.
    for (const key of Object.keys(this._pending)) this._queue(key);
  }

  async _load() {
    if (!this._config || !this._hass) return;
    this._loading = true;
    try {
      const grills = await this._hass.callWS({ type: "ninja_woodfire/grills" });
      const grill = this._config.device_id
        ? grills.find((g) => g.device_id === this._config.device_id)
        : grills[0];
      if (!grill) {
        this._message(
          this._config.device_id
            ? "This Ninja Woodfire grill was not found."
            : "No Ninja Woodfire grill found. Add the integration first."
        );
        return;
      }
      this._grill = grill;
      this._render();
    } catch (err) {
      this._message(`Ninja Woodfire card: ${err.message || err}`);
    } finally {
      this._loading = false;
    }
  }

  // ------------------------------------------------------------ state helpers

  _id(key) {
    return this._grill.entities[key];
  }

  // As reported by Home Assistant.
  _raw(key) {
    const id = this._id(key);
    return id ? this._hass.states[id] : undefined;
  }

  // The same, but with a value just chosen on this card.
  _st(key) {
    const s = this._raw(key);
    const p = this._pending[key];
    return p && s && s.state !== "unavailable" ? { ...s, state: String(p.value) } : s;
  }

  _val(key) {
    return this._st(key)?.state;
  }

  _has(key) {
    const v = this._val(key);
    return v !== undefined && v !== "unavailable";
  }

  _temp(key) {
    const s = this._raw(key);
    const v = num(s?.state);
    if (v === undefined) return "—";
    return `${Math.round(v)} ${s.attributes.unit_of_measurement || ""}`.trim();
  }

  // ------------------------------------------------------------------ render

  _render() {
    if (!this._grill || !this._hass) return;
    const active = this.shadowRoot.activeElement;
    // Not while a field is being typed in or a list is open: redrawing would
    // throw away what is being typed or close the list.
    if (active && (active.tagName === "INPUT" || active.tagName === "SELECT")) return;
    const html = this._html();
    if (html === this._drawn) return;
    this._drawn = html;
    this.shadowRoot.innerHTML = `<style>${CSS}</style>${html}`;
  }

  _html() {
    const dark = Boolean(this._hass.themes?.darkMode);
    const state = this._val("state") || "Off";
    const online = this._val("connected") === "on";
    const title = this._config.title ?? this._grill.name;
    const parts = [];

    const logo = `<img src="/ninja_woodfire/brand/${dark ? "dark_icon" : "icon"}@2x.png" alt="">`;
    const chip = online ? state : this._standby() ? "Off" : "No signal";
    const open = this._grill.device_id ? ` data-device="${esc(this._grill.device_id)}" title="Open the device page"` : "";
    parts.push(`<div class="head"><div class="link"${open}>${logo}<div class="titles"><span class="title">${esc(title)}</span>
      <span class="sub">${esc(this._subtitle(state, online))}</span></div></div>
      <span class="chip ${STATUS_STYLE[chip] || "neutral"}">${esc(chip)}</span></div>`);

    if (!online) {
      parts.push(this._offline());
    } else {
      const cooking = COOKING.includes(state);
      const idle = IDLE.includes(state);
      if (cooking || state === "Done") parts.push(this._hero(state));
      if (state === "Preheating" && this._has("skip_preheat")) {
        parts.push(`<button class="skip" data-press="skip_preheat"><ha-icon icon="mdi:skip-next"></ha-icon>Skip preheat</button>`);
      }
      parts.push(this._modes());
      if (this._has("grill_level")) parts.push(this._level());
      if (this._has("cook_temperature")) parts.push(this._field("cook_temperature", "Cook temperature"));
      const probeTarget = this._probeTargetSet();
      if (probeTarget) parts.push(`<div class="note">Cooking to the probe target, no timer.</div>`);
      else if (this._has("cook_time")) parts.push(this._field("cook_time", "Cook time"));
      if (idle && this._id("woodfire")) parts.push(this._wood());
      for (const n of [1, 2]) {
        if (this._val(`probe${n}_plugged`) === "on") parts.push(this._probe(n, idle));
      }
      if (idle && this._id("start_cook")) {
        parts.push(`<button class="action start" data-press="start_cook"><ha-icon icon="mdi:play"></ha-icon>Start cook</button>`);
      }
      if (cooking && this._id("stop_cook")) {
        parts.push(`<button class="action stop" data-press="stop_cook"><ha-icon icon="mdi:stop"></ha-icon>Stop cook</button>`);
      }
    }

    return `<ha-card class="${dark ? "dark" : "light"}"><div class="strip"></div><div class="body">${parts.join("")}</div></ha-card>`;
  }

  _subtitle(state, online) {
    if (!online) return this._standby() ? "Plugged in" : "Not connected";
    if (COOKING.includes(state) && Object.keys(this._pending).length) return "Sending to the grill…";
    if (state === "Lid or grill") return "Close the lid and check the grill plate";
    if (state === "Close lid") return "Close the lid to continue";
    if (IDLE.includes(state)) return state === "Done" ? "Cook finished" : "Ready to cook";
    const bits = [this._val("cook_mode_select")];
    if (this._has("grill_level")) bits.push(this._val("grill_level"));
    else if (this._has("cook_temperature")) bits.push(this._temp("cook_temperature"));
    if (this._val("lid_open") === "on") bits.push("lid open");
    return bits.filter(Boolean).join(" · ");
  }

  // Off but still broadcasting. State is also "Off" without any signal; Power
  // On is only available while the grill is heard.
  _standby() {
    return this._val("state") === "Off" && this._has("power_on");
  }

  _offline() {
    if (this._standby()) {
      return `<div class="off"><button class="power" data-press="power_on" aria-label="Power on">
        <ha-icon icon="mdi:power"></ha-icon></button><span class="big">Power on</span>
        <span class="small">The grill is off but plugged in. Switching it on does not start a cook.</span></div>`;
    }
    return `<div class="off"><span class="small">The grill is unplugged or out of Bluetooth range.</span></div>`;
  }

  _probeTargetSet() {
    return [1, 2].some((n) => this._val(`probe${n}_plugged`) === "on"
      && !NO_PROBE.includes(this._val(`probe${n}_preset`) ?? "Off"));
  }

  _hero(state) {
    let pct = 0;
    let value = "";
    let caption = "";
    let color = "#F59E0B";
    const stats = [["Grill", this._temp("oven_current_temp")]];
    const target = this._has("grill_level") ? this._raw("grill_level").state : this._temp("cook_temperature");

    const probe = [1, 2].find((n) => this._val(`probe${n}_plugged`) === "on"
      && !NO_PROBE.includes(this._val(`probe${n}_preset`) ?? "Off"));

    if (HEATING.includes(state)) {
      pct = (num(this._val("preheat_progress")) ?? 0) / 100;
      value = `${Math.round(pct * 100)}%`;
      caption = state === "Igniting" ? "igniting" : "preheating";
      stats.push(["Target", target]);
    } else if (state === "Add food") {
      pct = 1;
      value = "Ready";
      caption = "add food";
      stats.push(["Target", target]);
    } else if (state === "Close lid") {
      value = "Lid";
      caption = "close lid";
      stats.push(["Target", target]);
    } else if (state === "Resting") {
      pct = 1;
      value = "Rest";
      caption = "resting";
      color = "#41BDF5";
    } else if (state === "Done") {
      pct = 1;
      value = "Done";
      caption = "cook finished";
      color = "#41BDF5";
    } else if (probe) {
      const now = num(this._val(`probe${probe}_temp`));
      const goal = num(this._val(`probe${probe}_target_temp`));
      pct = now !== undefined && goal ? now / goal : 0;
      value = this._temp(`probe${probe}_temp`);
      caption = goal ? `to ${this._temp(`probe${probe}_target_temp`)}` : "probe";
      color = "#41BDF5";
      stats.push(["Target", target]);
    } else {
      // Time Remaining in minutes, whatever unit the user picked for it.
      const raw = num(this._val("time_left"));
      const unit = this._st("time_left")?.attributes.unit_of_measurement;
      const factor = { s: 1 / 60, h: 60, d: 1440 }[unit] ?? 1;
      const left = raw === undefined ? undefined : raw * factor;
      const total = num(this._raw("cook_time")?.state);
      pct = left !== undefined && total ? left / total : 0;
      if (left === undefined) value = "—";
      else if (left >= 60) value = `${Math.floor(left / 60)}:${String(Math.round(left % 60)).padStart(2, "0")}`;
      else value = `${Math.round(left)}`;
      caption = left !== undefined && left >= 60 ? "h left" : "min left";
      stats.push(["Target", target]);
    }
    if (state === "Turn food") caption = "turn food";
    pct = Math.max(0, Math.min(1, pct));

    const statHtml = stats.map(([k, v]) => `<div class="stat"><span class="k">${esc(k)}</span><span class="v">${esc(v)}</span></div>`).join("");
    return `<div class="hero"><div class="ring"><svg width="88" height="88" viewBox="0 0 124 124" aria-hidden="true">
      <circle cx="62" cy="62" r="52" fill="none" stroke="var(--nw-line)" stroke-width="10"></circle>
      <circle cx="62" cy="62" r="52" fill="none" stroke="${color}" stroke-width="10" stroke-linecap="round"
        stroke-dasharray="${RING.toFixed(1)}" stroke-dashoffset="${(RING * (1 - pct)).toFixed(1)}"></circle></svg>
      <div class="in"><span class="val">${esc(value)}</span><span class="cap">${esc(caption)}</span></div></div>
      <div class="stats">${statHtml}</div></div>`;
  }

  _modes() {
    const s = this._st("cook_mode_select");
    if (!s || s.state === "unavailable") return "";
    const buttons = (s.attributes.options || []).map((mode) => `<button class="mode${mode === s.state ? " on" : ""}"
      data-select="cook_mode_select" data-option="${esc(mode)}" aria-pressed="${mode === s.state}">
      <ha-icon icon="${MODE_ICONS[mode] || "mdi:fire"}"></ha-icon><span>${esc(mode)}</span></button>`).join("");
    return `<div class="group"><span class="label">Cook mode</span><div class="modes">${buttons}</div></div>`;
  }

  _level() {
    const s = this._st("grill_level");
    const buttons = (s.attributes.options || []).map((lvl) => `<button class="${lvl === s.state ? "on" : ""}"
      data-select="grill_level" data-option="${esc(lvl)}" aria-pressed="${lvl === s.state}">${esc(lvl)}</button>`).join("");
    return `<div class="group inline"><span class="label">Grill level</span><div class="seg">${buttons}</div></div>`;
  }

  _input(key, label) {
    const s = this._st(key);
    const a = s.attributes;
    const v = num(s.state);
    return `<div class="box"><input type="number" inputmode="decimal" data-number="${key}" aria-label="${esc(label)}"
      min="${esc(a.min)}" max="${esc(a.max)}" step="${esc(a.step)}" value="${v === undefined ? "" : Math.round(v * 10) / 10}">
      <span class="unit">${esc(a.unit_of_measurement || "")}</span></div>`;
  }

  _field(key, label, name = label) {
    return `<div class="group inline"><span class="label">${esc(label)}</span><div class="field">
      <button class="step" data-step="${key}" data-dir="-1" aria-label="Lower ${esc(name)}">−</button>
      ${this._input(key, name)}
      <button class="step" data-step="${key}" data-dir="1" aria-label="Higher ${esc(name)}">+</button></div></div>`;
  }

  _wood() {
    // Smoke always uses woodfire: shown on, and it cannot be switched off.
    const always = this._val("cook_mode_select") === "Smoke";
    const on = always || this._val("woodfire") === "on";
    return `<div class="wood"><ha-icon icon="mdi:fire"></ha-icon><span>Woodfire${always ? ' <small>always on for Smoke</small>' : ""}</span>
      <button class="toggle${on ? " on" : ""}" data-toggle="woodfire" role="switch" aria-checked="${on}" aria-label="Woodfire"${always ? " disabled" : ""}></button></div>`;
  }

  _probe(n, idle) {
    const preset = this._st(`probe${n}_preset`);
    const now = num(this._val(`probe${n}_temp`));
    const goal = num(this._val(`probe${n}_target_temp`));
    const hasGoal = preset && !NO_PROBE.includes(preset.state);
    const pct = hasGoal && now !== undefined && goal ? Math.max(0, Math.min(1, now / goal)) : 0;
    let choose = "";
    if (preset && preset.state !== "unavailable") {
      if (idle) {
        const opts = (preset.attributes.options || []).map((o) => `<option value="${esc(o)}"${o === preset.state ? " selected" : ""}>${esc(o)}</option>`).join("");
        choose = `<select data-select-list="probe${n}_preset" aria-label="Probe ${n} preset">${opts}</select>`;
      } else {
        choose = `<span class="preset">${esc(preset.state === "Off" ? "No target" : preset.state)}</span>`;
      }
    }
    const target = preset?.state === "Manual" && this._has(`probe${n}_target_temp`)
      ? this._field(`probe${n}_target_temp`, "Target", `Probe ${n} target`) : "";
    return `<div class="probe"><div class="top"><ha-icon icon="mdi:thermometer-probe"></ha-icon>
      <span class="name">Probe ${n}</span><span class="temp">${esc(this._temp(`probe${n}_temp`))}</span></div>
      ${hasGoal ? `<div class="bar"><div style="width:${Math.round(pct * 100)}%"></div></div>` : ""}
      ${choose ? `<div class="row">${choose}</div>` : ""}${target}</div>`;
  }

  // ----------------------------------------------------------------- actions

  async _call(domain, service, key, data = {}) {
    try {
      await this._hass.callService(domain, service, { entity_id: this._id(key), ...data });
      return true;
    } catch (err) {
      this.dispatchEvent(new CustomEvent("hass-notification", {
        detail: { message: err.message || String(err) }, bubbles: true, composed: true,
      }));
      this._drawn = undefined;
      this._render();
      return false;
    }
  }

  // Show a chosen value now and send it after `delay` ms without a new choice.
  _set(domain, service, key, field, value, delay = 0) {
    clearTimeout(this._pending[key]?.timer);
    const change = { domain, service, field, value };
    this._pending[key] = change;
    if (delay) change.timer = setTimeout(() => this._queue(key), delay);
    else this._queue(key);
    this._render();
  }

  _queue(key) {
    const change = this._pending[key];
    if (!change || change.queued) return;
    clearTimeout(change.timer);
    change.queued = true;
    this._chain = this._chain.then(() => this._send(key, change));
  }

  // Every command carries all settings of the cook, so the next change waits
  // until the grill reports this one; otherwise it would undo it.
  async _send(key, change) {
    if (this._pending[key] !== change) return; // replaced or cancelled
    const { domain, service, field, value } = change;
    if (await this._call(domain, service, key, { [field]: value })) {
      await new Promise((resolve) => {
        const timer = setTimeout(resolve, CONFIRM_TIMEOUT);
        this._waiting = { key, value, done: () => { clearTimeout(timer); resolve(); } };
        this._checkConfirmed();
      });
      this._waiting = undefined;
    }
    if (this._pending[key] === change) delete this._pending[key];
    this._render();
  }

  _checkConfirmed() {
    const w = this._waiting;
    if (!w) return;
    const s = this._raw(w.key);
    // In °F the grill's own steps can differ slightly from the chosen value.
    const same = typeof w.value === "number"
      ? Math.abs((num(s?.state) ?? Infinity) - w.value) < (num(s?.attributes.step) || 1)
      : s?.state === w.value;
    if (same) w.done();
  }

  _press(key) {
    if (key === "stop_cook") {
      // Straight away, and nothing that was still waiting may follow it.
      for (const p of Object.values(this._pending)) clearTimeout(p.timer);
      this._pending = {};
      this._waiting?.done();
      this._call("button", "press", key);
      return;
    }
    // After the changes made just before it.
    for (const k of Object.keys(this._pending)) this._queue(k);
    this._chain = this._chain.then(() => this._call("button", "press", key));
  }

  _onClick(ev) {
    const link = ev.target.closest("[data-device]");
    if (link) {
      history.pushState(null, "", `/config/devices/device/${link.dataset.device}`);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
      return;
    }
    const el = ev.target.closest("button");
    if (!el) return;
    const d = el.dataset;
    if (d.press) this._press(d.press);
    else if (d.select) this._set("select", "select_option", d.select, "option", d.option);
    else if (d.toggle) this._call("switch", el.classList.contains("on") ? "turn_off" : "turn_on", d.toggle);
    else if (d.step) {
      const s = this._st(d.step);
      const step = num(s.attributes.step) || 1;
      let v = (num(s.state) ?? num(s.attributes.min) ?? 0) + step * Number(d.dir);
      v = Math.max(num(s.attributes.min) ?? v, Math.min(num(s.attributes.max) ?? v, v));
      const cooking = COOKING.includes(this._val("state"));
      this._set("number", "set_value", d.step, "value", v, cooking ? SEND_DELAY : 0);
    }
  }

  _onChange(ev) {
    const el = ev.target;
    if (el.dataset.number) {
      const v = num(el.value);
      if (v !== undefined) this._set("number", "set_value", el.dataset.number, "value", v);
    } else if (el.dataset.selectList) {
      // Let go of the list, so the card can redraw (target field, cook time).
      el.blur();
      this._call("select", "select_option", el.dataset.selectList, { option: el.value });
    }
  }

  _message(text) {
    this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card class="light"><div class="body">${esc(text)}</div></ha-card>`;
  }

  getCardSize() {
    return 8;
  }

  static getStubConfig() {
    return {};
  }
}

if (!customElements.get("ninja-woodfire-card")) {
  customElements.define("ninja-woodfire-card", NinjaWoodfireCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "ninja-woodfire-card",
    name: "Ninja Woodfire",
    description: "Status and controls of the grill, in the style of its icon. Only what applies right now is shown.",
  });
}
