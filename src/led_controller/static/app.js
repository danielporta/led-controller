// LED Control – frontend without a build step.
// Relative URLs, so the app also works behind a reverse proxy under a sub-path.

const $ = (sel) => document.querySelector(sel);
const app = $(".app");

// ------------------------------------------------------------------ i18n
// English is the default; German is used when the browser prefers it.
// Static texts carry data-i18n (text), data-i18n-aria and data-i18n-placeholder.

const STRINGS = {
  en: {
    title: "LED Control",
    connecting: "Connecting …",
    power: "On/off",
    "tab.color": "Color", "tab.white": "White", "tab.mix": "Mix", "tab.effect": "Effects",
    hue: "Hue", saturation: "Saturation", brightness: "Brightness",
    colorTemp: "Color temperature", warmWhite: "Warm white", neutral: "Neutral", daylight: "Daylight",
    "ch.r": "Red", "ch.g": "Green", "ch.b": "Blue", "ch.warm": "Warm white", "ch.cold": "Cold white",
    mixHint: "Each channel on its own, color and white at the same time.",
    speed: "Speed",
    controller: "Controller",
    scan: "Find controllers",
    scanning: "Searching …",
    channels: "LEDs on the strip",
    ipPlaceholder: "IP address, e.g. 192.168.178.50",
    ipAddress: "IP address",
    connect: "Connect",
    on: "On", off: "Off",
    unreachable: "Unreachable",
    noDevice: "No controller selected",
    serverDown: "Server unreachable – reconnecting …",
    invalidInput: "Invalid input",
    controllerUnavailable: "Controller unavailable",
    plug: "Smart plug",
    plugOff: "Smart plug off",
    plugUnavailable: "Smart plug unavailable",
    temperature: "Temperature",
    plugSection: "Smart plug (FRITZ!Box)",
    fritzUrl: "FRITZ!Box address",
    fritzUser: "User",
    fritzPassword: "Password",
    passwordSaved: "Password saved – leave empty to keep it",
    listPlugs: "Find plugs",
    searchingPlugs: "Querying …",
    noPlug: "No smart plug",
    noPlugHint: "No smart plug selected. Log in with a FRITZ!Box user that has the Smart Home permission and find the plugs.",
    noPlugsFound: "No switchable plugs found.",
    notPresent: "not reachable",
    loginFailed: "Login failed – check user and password",
    fritzUnreachable: "FRITZ!Box unreachable",
    oneChannel: "At least one channel must be enabled.",
    noDeviceHint: "No controller selected yet. Search the network or enter the IP address.",
    current: "Current: ",
    error: "Error: ",
    noneFound: "No controllers found. Server and controller must be on the same network segment.",
    connected: "Connected",
    use: "Use",
    swatch: "Color",
    effects: {
      colorloop: "Smooth color cycle", colorjump: "Color jump", colorstrobe: "Color strobe",
      random: "Random color",
      red_fade: "Red pulse", green_fade: "Green pulse", blue_fade: "Blue pulse",
      yellow_fade: "Yellow pulse", cyan_fade: "Cyan pulse", purple_fade: "Purple pulse",
      white_fade: "White pulse",
      rg_cross_fade: "Red ↔ Green", rb_cross_fade: "Red ↔ Blue", gb_cross_fade: "Green ↔ Blue",
      red_strobe: "Red strobe", green_strobe: "Green strobe", blue_strobe: "Blue strobe",
      yellow_strobe: "Yellow strobe", cyan_strobe: "Cyan strobe", purple_strobe: "Purple strobe",
      white_strobe: "White strobe",
    },
  },
  de: {
    title: "LED-Steuerung",
    connecting: "Verbinde …",
    power: "Ein/Aus",
    "tab.color": "Farbe", "tab.white": "Weiß", "tab.mix": "Mischen", "tab.effect": "Effekte",
    hue: "Farbton", saturation: "Sättigung", brightness: "Helligkeit",
    colorTemp: "Farbtemperatur", warmWhite: "Warmweiß", neutral: "Neutral", daylight: "Tageslicht",
    "ch.r": "Rot", "ch.g": "Grün", "ch.b": "Blau", "ch.warm": "Warmweiß", "ch.cold": "Kaltweiß",
    mixHint: "Jeder Kanal einzeln, auch Farbe und Weiß gleichzeitig.",
    speed: "Geschwindigkeit",
    controller: "Controller",
    scan: "Controller suchen",
    scanning: "Suche läuft …",
    channels: "LEDs am Streifen",
    ipPlaceholder: "IP-Adresse, z. B. 192.168.178.50",
    ipAddress: "IP-Adresse",
    connect: "Verbinden",
    on: "An", off: "Aus",
    unreachable: "Nicht erreichbar",
    noDevice: "Kein Controller ausgewählt",
    serverDown: "Server nicht erreichbar – verbinde neu …",
    invalidInput: "Ungültige Eingabe",
    controllerUnavailable: "Controller nicht erreichbar",
    plug: "Steckdose",
    plugOff: "Steckdose aus",
    plugUnavailable: "Steckdose nicht erreichbar",
    temperature: "Temperatur",
    plugSection: "Steckdose (FRITZ!Box)",
    fritzUrl: "Adresse der FRITZ!Box",
    fritzUser: "Benutzer",
    fritzPassword: "Kennwort",
    passwordSaved: "Kennwort gespeichert – leer lassen, um es zu behalten",
    listPlugs: "Steckdosen abfragen",
    searchingPlugs: "Frage ab …",
    noPlug: "Keine Steckdose",
    noPlugHint: "Keine Steckdose ausgewählt. Melde dich mit einem FRITZ!Box-Benutzer mit Smart-Home-Recht an und frage die Steckdosen ab.",
    noPlugsFound: "Keine schaltbaren Steckdosen gefunden.",
    notPresent: "nicht erreichbar",
    loginFailed: "Anmeldung fehlgeschlagen – Benutzer und Kennwort prüfen",
    fritzUnreachable: "FRITZ!Box nicht erreichbar",
    oneChannel: "Mindestens ein Kanal muss aktiv sein.",
    noDeviceHint: "Noch kein Controller ausgewählt. Suche im Netz oder gib die IP-Adresse ein.",
    current: "Aktuell: ",
    error: "Fehler: ",
    noneFound: "Keine Controller gefunden. Server und Controller müssen im selben Netzsegment sein.",
    connected: "Verbunden",
    use: "Verwenden",
    swatch: "Farbe",
    effects: {
      colorloop: "Farbwechsel sanft", colorjump: "Farbsprung", colorstrobe: "Farbblitz",
      random: "Zufallsfarbe",
      red_fade: "Rot pulsierend", green_fade: "Grün pulsierend", blue_fade: "Blau pulsierend",
      yellow_fade: "Gelb pulsierend", cyan_fade: "Cyan pulsierend", purple_fade: "Lila pulsierend",
      white_fade: "Weiß pulsierend",
      rg_cross_fade: "Rot ↔ Grün", rb_cross_fade: "Rot ↔ Blau", gb_cross_fade: "Grün ↔ Blau",
      red_strobe: "Rot blitzend", green_strobe: "Grün blitzend", blue_strobe: "Blau blitzend",
      yellow_strobe: "Gelb blitzend", cyan_strobe: "Cyan blitzend", purple_strobe: "Lila blitzend",
      white_strobe: "Weiß blitzend",
    },
  },
};

const LANG = (navigator.languages ?? [navigator.language])
  .map((l) => l?.slice(0, 2).toLowerCase())
  .find((l) => l in STRINGS) ?? "en";
const T = STRINGS[LANG];
const t = (key) => T[key] ?? STRINGS.en[key] ?? key;

function translatePage() {
  document.documentElement.lang = LANG;
  document.title = t("title");
  for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  for (const el of document.querySelectorAll("[data-i18n-aria]")) el.setAttribute("aria-label", t(el.dataset.i18nAria));
  for (const el of document.querySelectorAll("[data-i18n-placeholder]")) el.placeholder = t(el.dataset.i18nPlaceholder);
}

const MIX_CHANNELS = ["r", "g", "b", "warm", "cold"];

const SWATCHES = [
  [255, 0, 0], [255, 96, 0], [255, 190, 0], [0, 255, 0],
  [0, 255, 200], [0, 80, 255], [140, 0, 255], [255, 0, 140],
];

let state = null;
let activeTab = "color";
let dragging = false; // while dragging, do not write server updates into the sliders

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

// Rough display color for a color temperature (preview only)
function kelvinToCss(k) {
  const t = (k - 2700) / (6500 - 2700);
  const mix = (a, b) => Math.round(a + (b - a) * t);
  return `rgb(${mix(255, 219)} ${mix(180, 232)} ${mix(107, 255)})`;
}

// Roughly add all five channels up to one display color (preview only)
function mixToCss({ r, g, b, warm, cold }) {
  const WARM = [255, 180, 107], COLD = [219, 232, 255];
  const sum = [r, g, b].map((c, i) => c + (warm * WARM[i] + cold * COLD[i]) / 255);
  const max = Math.max(...sum) || 1;
  return `rgb(${sum.map((c) => Math.round((c * 255) / max)).join(" ")})`;
}

// At most one request per interval; the last value is always sent.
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

async function post(path, body, unavailable = "controllerUnavailable") {
  const res = await fetch(`api/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) {
    // Server messages are English; show the common cases in the UI language.
    const detail = res.status === 422 ? t("invalidInput")
      : res.status === 401 ? t("loginFailed")
      : res.status === 503 ? t(unavailable)
      : data.detail;
    throw new Error(detail ?? res.statusText);
  }
  return data;
}

// Send a command and show the returned state
async function api(path, body, unavailable) {
  try {
    render(await post(path, body, unavailable));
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
    ? `${s.on ? t("on") : t("off")} · ${s.host}`
    : s.error_code === "plug_off" ? t("plugOff")
    : s.host ? `${s.error_code === "connecting" ? t("connecting") : t("unreachable")} (${s.host})`
    : t("noDevice");
  renderCurrentDevice();
  applyChannels(s.channels ?? MIX_CHANNELS);

  renderPlug(s.plug);
  renderFritzCurrent();
  const power = $("#power");
  power.disabled = !s.available && s.error_code !== "plug_off"; // plug off: power turns it on
  power.setAttribute("aria-pressed", String(!!(s.available && s.on)));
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

// FRITZ!DECT plug in front of the controller (only shown when configured)
const formatTemp = new Intl.NumberFormat(LANG, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

function renderPlug(plug) {
  const btn = $("#plug");
  const temp = $("#temp");
  btn.hidden = !plug;
  temp.hidden = typeof plug?.temperature !== "number";
  if (!temp.hidden) {
    temp.textContent = `· ${formatTemp.format(plug.temperature)} °C`;
    temp.title = plug.name ? `${t("temperature")} (${plug.name})` : t("temperature");
  }
  if (!plug) return;
  btn.setAttribute("aria-pressed", String(plug.on === true));
  btn.classList.toggle("err", !plug.available);
  const label = plug.available ? `${t("plug")}: ${plug.on ? t("on") : t("off")}` : t("plugUnavailable");
  btn.title = plug.name ? `${label} (${plug.name})` : label;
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
      b.textContent = T.effects[name] ?? STRINGS.en.effects[name] ?? name;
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

// With the smart plug off, the server switches it on and then the light.
$("#power").addEventListener("click", () => {
  const plugOff = state?.error_code === "plug_off";
  api("power", { on: plugOff || !state?.on }, plugOff ? "plugUnavailable" : undefined);
});
$("#plug").addEventListener("click", () =>
  api("plug", { on: state?.plug?.on !== true }, "plugUnavailable"));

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
  b.setAttribute("aria-label", `${t("swatch")} rgb(${rgb.join(", ")})`);
  b.addEventListener("click", () => {
    const { h, s } = rgbToHsv(rgb);
    $("#hue").value = Math.round(h);
    $("#sat").value = Math.round(s * 100);
    updateOutputs();
    sendColor();
  });
  return b;
}));

// Adapt the controls to the LEDs present (e.g. a strip without cold white)
function applyChannels(channels) {
  const has = (ch) => channels.includes(ch);
  const rgb = has("r") || has("g") || has("b");
  const visible = {
    color: rgb,
    white: has("warm") || has("cold"),
    mix: true,
    effect: rgb, // the built-in effects run on RGB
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
      toast(t("oneChannel"));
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
    el.textContent = t("noDeviceHint");
    return;
  }
  const strong = document.createElement("strong");
  strong.textContent = state.host;
  const parts = [state.mac && `MAC ${formatMac(state.mac)}`, state.model].filter(Boolean);
  el.replaceChildren(t("current"), strong, parts.length ? ` · ${parts.join(" · ")}` : "");
  if (!state.available && state.error && state.error_code === "unreachable") {
    el.append(document.createElement("br"), `${t("error")}${state.error}`);
  }
}

function renderDevices(devices) {
  const list = $("#devices");
  if (!devices.length) {
    const li = document.createElement("li");
    li.className = "empty";
    li.textContent = t("noneFound");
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
    btn.textContent = d.current ? t("connected") : t("use");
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
  btn.textContent = t("scanning");
  try {
    const { devices } = await post("discover", { timeout: 3 });
    renderDevices(devices);
  } catch (err) {
    toast(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = t("scan");
  }
});

$("#manual").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const host = $("#manual-ip").value.trim();
  if (host) selectDevice(host);
});

// ------------------------------------------------------------------ smart plug settings

let fritz = null; // {url, user, password_set, ain}; the password never comes back

function fritzLogin() {
  return {
    url: $("#fritz-url").value.trim() || "http://fritz.box",
    user: $("#fritz-user").value.trim(),
    password: $("#fritz-password").value,
  };
}

function renderFritz(cfg) {
  fritz = cfg;
  $("#fritz-url").value = cfg.url;
  $("#fritz-user").value = cfg.user;
  $("#fritz-password").value = "";
  $("#fritz-password").placeholder = cfg.password_set ? t("passwordSaved") : t("fritzPassword");
  $("#no-plug").hidden = !cfg.ain;
  renderFritzCurrent();
}

function renderFritzCurrent() {
  const el = $("#fritz-current");
  if (!fritz) return;
  if (!fritz.ain) {
    el.textContent = t("noPlugHint");
    return;
  }
  const strong = document.createElement("strong");
  strong.textContent = state?.plug?.name || fritz.ain;
  el.replaceChildren(t("current"), strong, state?.plug?.error ? ` · ${t("plugUnavailable")}` : "");
}

function renderPlugs(plugs) {
  const list = $("#plugs");
  if (!plugs.length) {
    const li = document.createElement("li");
    li.className = "empty";
    li.textContent = t("noPlugsFound");
    list.replaceChildren(li);
    return;
  }
  list.replaceChildren(...plugs.map((p) => {
    const li = document.createElement("li");
    const meta = document.createElement("span");
    meta.className = "meta";
    const name = document.createElement("strong");
    name.textContent = p.name;
    const info = [
      p.product,
      !p.present ? t("notPresent") : p.on === null ? null : p.on ? t("on") : t("off"),
      typeof p.temperature === "number" ? `${formatTemp.format(p.temperature)} °C` : null,
    ].filter(Boolean);
    meta.append(name, info.join(" · "));
    const current = p.ain === fritz?.ain;
    const btn = document.createElement("button");
    btn.className = current ? "btn" : "btn primary";
    btn.textContent = current ? t("connected") : t("use");
    btn.disabled = current;
    btn.addEventListener("click", () => saveFritz(p.ain));
    li.append(meta, btn);
    return li;
  }));
}

async function saveFritz(ain) {
  try {
    renderFritz(await post("fritz", { ...fritzLogin(), ain }, "fritzUnreachable"));
    $("#plugs").replaceChildren();
  } catch (err) {
    toast(err.message);
  }
}

$("#fritz-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const btn = ev.currentTarget.querySelector("button");
  btn.disabled = true;
  btn.textContent = t("searchingPlugs");
  try {
    const { plugs } = await post("fritz/plugs", fritzLogin(), "fritzUnreachable");
    renderPlugs(plugs);
  } catch (err) {
    toast(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = t("listPlugs");
  }
});

$("#no-plug").addEventListener("click", () => saveFritz(null));

fetch("api/fritz").then((res) => res.json()).then(renderFritz).catch(() => {});

// ------------------------------------------------------------------ live updates

function connect() {
  const es = new EventSource("api/events");
  es.onmessage = (ev) => {
    const first = state === null;
    render(JSON.parse(ev.data));
    if (first && state.available) {
      const tabForMode = { white: "white", effect: "effect", mixed: "mix" };
      selectTab(tabForMode[state.mode] ?? "color");
      applyChannels(state.channels ?? MIX_CHANNELS); // in case that tab is hidden
    }
    if (first && !state.host) $("#settings").open = true;
  };
  es.onerror = () => {
    $("#status").className = "status err";
    $("#status-text").textContent = t("serverDown");
  };
}

translatePage();
updateOutputs();
connect();

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("sw.js").catch(() => {});
}
