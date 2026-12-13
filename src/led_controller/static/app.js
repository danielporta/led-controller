// LED-Steuerung – Frontend ohne Build-Schritt.
// Relative URLs, damit die App auch hinter einem Reverse Proxy unter einem Unterpfad läuft.

const $ = (sel) => document.querySelector(sel);
const app = $(".app");

const EFFECT_LABELS = {
  colorloop: "Farbwechsel sanft",
  colorjump: "Farbsprung",
  colorstrobe: "Farbblitz",
  random: "Zufallsfarbe",
  red_fade: "Rot pulsierend", green_fade: "Grün pulsierend", blue_fade: "Blau pulsierend",
  yellow_fade: "Gelb pulsierend", cyan_fade: "Cyan pulsierend", purple_fade: "Lila pulsierend",
  white_fade: "Weiß pulsierend",
  rg_cross_fade: "Rot ↔ Grün", rb_cross_fade: "Rot ↔ Blau", gb_cross_fade: "Grün ↔ Blau",
  red_strobe: "Rot blitzend", green_strobe: "Grün blitzend", blue_strobe: "Blau blitzend",
  yellow_strobe: "Gelb blitzend", cyan_strobe: "Cyan blitzend", purple_strobe: "Lila blitzend",
  white_strobe: "Weiß blitzend",
};

const MIX_CHANNELS = ["r", "g", "b", "warm", "cold"];

const SWATCHES = [
  [255, 0, 0], [255, 96, 0], [255, 190, 0], [0, 255, 0],
  [0, 255, 200], [0, 80, 255], [140, 0, 255], [255, 0, 140],
];

let state = null;
let activeTab = "color";
let dragging = false; // während des Ziehens keine Server-Updates in die Regler schreiben

// ------------------------------------------------------------------ helpers

function hsvToRgb(h, s, v = 1) {
  const f = (n) => {
    const k = (n + h / 60) % 6;
    return v - v * s * Math.max(0, Math.min(k, 4 - k, 1));
  };
  return [f(5), f(3), f(1)].map((x) => Math.round(x * 255));
}

function rgbToHsv([r, g, b]) {
  r /= 255; g /= 255; b /= 255;
  const max = Math.max(r, g, b), d = max - Math.min(r, g, b);
  let h = 0;
  if (d) {
    if (max === r) h = ((g - b) / d) % 6;
    else if (max === g) h = (b - r) / d + 2;
    else h = (r - g) / d + 4;
  }
  return { h: (h * 60 + 360) % 360, s: max ? d / max : 0, v: max };
}

// Farbtemperatur grob als Anzeigefarbe (nur für die Vorschau)
function kelvinToCss(k) {
  const t = (k - 2700) / (6500 - 2700);
  const mix = (a, b) => Math.round(a + (b - a) * t);
  return `rgb(${mix(255, 219)} ${mix(180, 232)} ${mix(107, 255)})`;
}

// Alle fünf Kanäle grob zu einer Anzeigefarbe addieren (nur für die Vorschau)
function mixToCss({ r, g, b, warm, cold }) {
  const WARM = [255, 180, 107], COLD = [219, 232, 255];
  const sum = [r, g, b].map((c, i) => c + (warm * WARM[i] + cold * COLD[i]) / 255);
  const max = Math.max(...sum) || 1;
  return `rgb(${sum.map((c) => Math.round((c * 255) / max)).join(" ")})`;
}

// Höchstens ein Request pro Intervall, der letzte Wert wird immer gesendet.
function throttle(fn, ms = 150) {
  let last = 0, timer = null, pending = null;
  return (...args) => {
    pending = args;
    const run = () => { last = Date.now(); timer = null; fn(...pending); };
    const wait = ms - (Date.now() - last);
    if (wait <= 0) run();
    else if (!timer) timer = setTimeout(run, wait);
  };
}

let toastTimer;
function toast(msg) {
  $("#toast").textContent = msg;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("#toast").textContent = ""), 5000);
}

async function post(path, body) {
  const res = await fetch(`api/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? "Ungültige Eingabe" : data.detail;
    throw new Error(detail ?? res.statusText);
  }
  return data;
}

// Befehl senden und den zurückgegebenen Zustand anzeigen
async function api(path, body) {
  try {
    render(await post(path, body));
  } catch (err) {
    toast(err.message);
  }
}

const formatMac = (mac) => mac?.match(/.{2}/g)?.join(":") ?? "";

// ------------------------------------------------------------------ render

function render(s) {
  state = s;
  app.classList.toggle("offline", !s.available);
  const status = $("#status");
  status.className = `status ${s.available ? "ok" : "err"}`;
  $("#status-text").textContent = s.available
    ? `${s.on ? "An" : "Aus"} · ${s.host}`
    : s.host ? `${s.error === "Verbinde …" ? "Verbinde …" : "Nicht erreichbar"} (${s.host})`
    : "Kein Controller ausgewählt";
  renderCurrentDevice();
  applyChannels(s.channels ?? MIX_CHANNELS);

  const power = $("#power");
  power.disabled = !s.available;
  power.setAttribute("aria-pressed", String(!!s.on));
  if (!s.available) return;

  updatePreview();
  if (dragging) return;

  if (s.mode === "color" || s.mode === "mixed") {
    const { h, s: sat } = rgbToHsv(s.hue_rgb);
    $("#hue").value = Math.round(h);
    $("#sat").value = Math.round(sat * 100);
    $("#color-bri").value = Math.max(1, s.brightness);
  }
  if (s.mode === "white") {
    $("#kelvin").value = s.color_temp;
    $("#white-bri").value = Math.max(1, s.brightness);
  }
  for (const ch of MIX_CHANNELS) $(`#mix-${ch}`).value = s.levels[ch];
  $("#kelvin").min = s.min_temp;
  $("#kelvin").max = s.max_temp;
  $("#speed").value = s.speed || $("#speed").value;
  renderEffects();
  updateOutputs();
}

function updatePreview() {
  const s = state;
  const preview = $("#preview");
  preview.classList.toggle("on", !!(s && s.available && s.on));
  if (!s || !s.available) return;
  let color;
  if (s.mode === "white") color = kelvinToCss(s.color_temp);
  else if (s.mode === "mixed") color = mixToCss(s.levels);
  else color = `rgb(${s.hue_rgb.join(" ")})`;
  app.style.setProperty("--glow", color);
  preview.style.opacity = s.on ? 0.35 + 0.65 * (s.brightness / 100) : 1;
}

function updateOutputs() {
  const hueColor = `hsl(${$("#hue").value} 100% 50%)`;
  $("#sat").style.setProperty("--hue-color", hueColor);
  $("#color-bri-out").value = `${$("#color-bri").value} %`;
  $("#white-bri-out").value = `${$("#white-bri").value} %`;
  $("#kelvin-out").value = `${$("#kelvin").value} K`;
  $("#speed-out").value = `${$("#speed").value} %`;
  for (const ch of MIX_CHANNELS) {
    $(`#mix-${ch}-out`).value = `${Math.round($(`#mix-${ch}`).value * 100 / 255)} %`;
  }
}

let effectsRendered = "";
function renderEffects() {
  const list = state.effect_list || [];
  const key = list.join();
  const box = $("#effects");
  if (key !== effectsRendered) {
    box.replaceChildren(...list.map((name) => {
      const b = document.createElement("button");
      b.dataset.effect = name;
      b.textContent = EFFECT_LABELS[name] ?? name;
      b.addEventListener("click", () =>
        api("effect", { name, speed: +$("#speed").value, brightness: 100 }));
      return b;
    }));
    effectsRendered = key;
  }
  for (const b of box.children) {
    b.setAttribute("aria-pressed", String(b.dataset.effect === state.effect));
  }
}

// ------------------------------------------------------------------ actions

const sendColor = throttle(() => {
  const [r, g, b] = hsvToRgb(+$("#hue").value, +$("#sat").value / 100);
  api("color", { r, g, b, brightness: +$("#color-bri").value });
});

const sendWhite = throttle(() => {
  api("white", { kelvin: +$("#kelvin").value, brightness: +$("#white-bri").value });
});

const sendMix = throttle(() => {
  api("levels", Object.fromEntries(MIX_CHANNELS.map((ch) => [ch, +$(`#mix-${ch}`).value])));
});

const sendEffectSpeed = throttle(() => {
  if (state?.effect) api("effect", { name: state.effect, speed: +$("#speed").value, brightness: 100 });
}, 300);

function bindSlider(id, send) {
  const el = $(id);
  el.addEventListener("pointerdown", () => (dragging = true));
  el.addEventListener("input", () => { updateOutputs(); send(); });
  el.addEventListener("change", () => { dragging = false; send(); });
  el.addEventListener("pointerup", () => (dragging = false));
}

bindSlider("#hue", sendColor);
bindSlider("#sat", sendColor);
bindSlider("#color-bri", sendColor);
bindSlider("#kelvin", sendWhite);
bindSlider("#white-bri", sendWhite);
bindSlider("#speed", sendEffectSpeed);
for (const ch of MIX_CHANNELS) bindSlider(`#mix-${ch}`, sendMix);

$("#power").addEventListener("click", () => api("power", { on: !state?.on }));

for (const chip of document.querySelectorAll("[data-kelvin]")) {
  chip.addEventListener("click", () => {
    $("#kelvin").value = chip.dataset.kelvin;
    updateOutputs();
    sendWhite();
  });
}

$("#swatches").replaceChildren(...SWATCHES.map((rgb) => {
  const b = document.createElement("button");
  b.style.background = `rgb(${rgb.join(" ")})`;
  b.setAttribute("aria-label", `Farbe rgb(${rgb.join(", ")})`);
  b.addEventListener("click", () => {
    const { h, s } = rgbToHsv(rgb);
    $("#hue").value = Math.round(h);
    $("#sat").value = Math.round(s * 100);
    updateOutputs();
    sendColor();
  });
  return b;
}));

// Bedienelemente an die vorhandenen LEDs anpassen (z. B. Streifen ohne Kaltweiß)
function applyChannels(channels) {
  const has = (ch) => channels.includes(ch);
  const rgb = has("r") || has("g") || has("b");
  const visible = {
    color: rgb,
    white: has("warm") || has("cold"),
    mix: true,
    effect: rgb, // die eingebauten Effekte laufen über RGB
  };
  const tabs = [...document.querySelectorAll("[data-tab]")];
  for (const b of tabs) b.hidden = !visible[b.dataset.tab];
  $(".tabs").style.gridTemplateColumns = `repeat(${tabs.filter((b) => !b.hidden).length}, 1fr)`;
  const cct = has("warm") && has("cold");
  $("#kelvin-field").hidden = !cct;
  $("#kelvin-chips").hidden = !cct;
  for (const ch of MIX_CHANNELS) $(`#mix-${ch}`).closest(".field").hidden = !has(ch);
  for (const box of document.querySelectorAll("#channels input")) box.checked = has(box.value);
  if (!visible[activeTab]) selectTab(Object.keys(visible).find((t) => visible[t]));
}

for (const box of document.querySelectorAll("#channels input")) {
  box.addEventListener("change", async () => {
    const channels = [...document.querySelectorAll("#channels input:checked")].map((b) => b.value);
    if (!channels.length) {
      box.checked = true;
      toast("Mindestens ein Kanal muss aktiv sein.");
      return;
    }
    try {
      render(await post("channels", { channels }));
    } catch (err) {
      toast(err.message);
    }
  });
}

function selectTab(tab) {
  activeTab = tab;
  for (const b of document.querySelectorAll("[data-tab]")) {
    b.setAttribute("aria-selected", String(b.dataset.tab === tab));
  }
  for (const p of document.querySelectorAll("[data-panel]")) {
    p.hidden = p.dataset.panel !== tab;
  }
}
for (const b of document.querySelectorAll("[data-tab]")) {
  b.addEventListener("click", () => selectTab(b.dataset.tab));
}

// ------------------------------------------------------------------ controller

function renderCurrentDevice() {
  const el = $("#current-device");
  if (!state?.host) {
    el.textContent = "Noch kein Controller ausgewählt. Suche im Netz oder gib die IP-Adresse ein.";
    return;
  }
  const strong = document.createElement("strong");
  strong.textContent = state.host;
  const parts = [state.mac && `MAC ${formatMac(state.mac)}`, state.model].filter(Boolean);
  el.replaceChildren("Aktuell: ", strong, parts.length ? ` · ${parts.join(" · ")}` : "");
  if (!state.available && state.error && state.error !== "Verbinde …") {
    el.append(document.createElement("br"), `Fehler: ${state.error}`);
  }
}

function renderDevices(devices) {
  const list = $("#devices");
  if (!devices.length) {
    const li = document.createElement("li");
    li.className = "empty";
    li.textContent = "Keine Controller gefunden. Server und Controller müssen im selben Netzsegment sein.";
    list.replaceChildren(li);
    return;
  }
  list.replaceChildren(...devices.map((d) => {
    const li = document.createElement("li");
    const meta = document.createElement("span");
    meta.className = "meta";
    const ip = document.createElement("strong");
    ip.textContent = d.ip;
    meta.append(ip, `${formatMac(d.mac)} · ${d.module}`);
    const btn = document.createElement("button");
    btn.className = d.current ? "btn" : "btn primary";
    btn.textContent = d.current ? "Verbunden" : "Verwenden";
    btn.disabled = d.current && !!state?.available;
    btn.addEventListener("click", () => selectDevice(d.ip, d.mac));
    li.append(meta, btn);
    return li;
  }));
}

async function selectDevice(host, mac) {
  try {
    render(await post("device", mac ? { host, mac } : { host }));
    $("#devices").replaceChildren();
  } catch (err) {
    toast(err.message);
  }
}

$("#scan").addEventListener("click", async (ev) => {
  const btn = ev.currentTarget;
  btn.disabled = true;
  btn.textContent = "Suche läuft …";
  try {
    const { devices } = await post("discover", { timeout: 3 });
    renderDevices(devices);
  } catch (err) {
    toast(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Controller suchen";
  }
});

$("#manual").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const host = $("#manual-ip").value.trim();
  if (host) selectDevice(host);
});

// ------------------------------------------------------------------ live updates

function connect() {
  const es = new EventSource("api/events");
  es.onmessage = (ev) => {
    const first = state === null;
    render(JSON.parse(ev.data));
    if (first && state.available) {
      const tabForMode = { white: "white", effect: "effect", mixed: "mix" };
      selectTab(tabForMode[state.mode] ?? "color");
      applyChannels(state.channels ?? MIX_CHANNELS); // falls der Reiter ausgeblendet ist
    }
    if (first && !state.host) $("#settings").open = true;
  };
  es.onerror = () => {
    $("#status").className = "status err";
    $("#status-text").textContent = "Server nicht erreichbar – verbinde neu …";
  };
}

updateOutputs();
connect();

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("sw.js").catch(() => {});
}
