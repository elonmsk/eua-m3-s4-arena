"use strict";
const $ = (id) => document.getElementById(id);
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (v) => (v < 0 ? "-$" : "$") + Math.abs(Math.round(v)).toLocaleString("en-US");
const num = (v) => Number(v).toLocaleString("en-US");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const signed = (v) => (v > 0 ? "+" : "") + num(Math.round(v * 10) / 10);

const ui = {
  meta: null, level: "V1", session: null, steps: [], selected: null, sub: "call",
  running: false, busy: false, stale: true, generation: 0, board: new Map(), runs: [],
};

async function api(path, body) {
  const options = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: typeof body === "string" ? body : JSON.stringify(body) };
  let response;
  try { response = await fetch(path, options); }
  catch { throw new Error("The Agent Arena server is not reachable. Is the start window still open?"); }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.loc.at(-1) + ": " + d.msg).join(", ") : data.detail;
    throw new Error(detail || "Request failed (" + response.status + ")");
  }
  return data;
}

function notice(message, isError = true) {
  const box = $("notice");
  box.hidden = !message;
  box.textContent = message || "";
  box.className = "notice" + (isError ? " error" : "");
}

/* ---------- configuration panel ---------- */
const currentEnv = () => ui.meta.environments.find((e) => e.id === $("environment").value);

function fillSelect(select, entries, keep) {
  select.innerHTML = entries.map(([v, label]) => '<option value="' + esc(v) + '">' + esc(label) + "</option>").join("");
  if (keep !== undefined && entries.some(([v]) => v === keep)) select.value = keep;
}

function onEnvironment() {
  const env = currentEnv();
  fillSelect($("scenario"), Object.entries(env.scenarios));
  $("guardrails").innerHTML = Object.entries(env.guardrails).map(([key, text]) =>
    '<label class="check"><input type="checkbox" data-rail="' + esc(key) + '"' + (key === "max_steps" ? " checked" : "") + "><div><b>" + esc(key) + "</b><span>" + esc(text) + "</span></div></label>").join("");
  $("prompt").value = env.default_prompt;
  onScenario();
  renderTools();
}

function onScenario() {
  $("maxSteps").value = currentEnv().max_steps[$("scenario").value];
}

function renderTools() {
  $("toolList").textContent = currentEnv().tools[ui.level].join(" · ");
  document.querySelectorAll("#levels button").forEach((b) => b.classList.toggle("active", b.dataset.level === ui.level));
}

function readConfig() {
  const guardrails = {};
  document.querySelectorAll("[data-rail]").forEach((c) => { guardrails[c.dataset.rail] = c.checked; });
  return {
    environment: $("environment").value, scenario: $("scenario").value, tool_level: ui.level,
    memory: $("memory").value, guardrails, provider: $("provider").value, model: $("model").value,
    temperature: Number($("temperature").value), max_steps: Number($("maxSteps").value) || null,
    max_tokens: Number($("maxTokens").value) || 512, system_prompt: $("prompt").value, team: $("team").value.trim(),
  };
}

async function refreshStatus() {
  const provider = $("provider").value;
  let status;
  try { status = await api("/api/llm/status?provider=" + provider); }
  catch (error) { status = { online: false, models: [], default_model: "", message: error.message }; }
  if (provider !== $("provider").value) return;
  const pill = $("llmPill");
  pill.className = "pill " + (status.online ? "on" : "off");
  pill.querySelector("span").textContent = provider === "demo" ? "Demo ready" : status.online ? "Connected" : "Offline";
  $("llmHint").textContent = provider === "demo" ? "Scripted behaviour per tool level. No model: prompt, memory and temperature are ignored." : status.message;
  const models = status.models.length ? status.models : [status.default_model];
  const select = $("model");
  const previous = select.dataset.provider === provider ? select.value : undefined;
  if (select.dataset.list !== provider + models.join()) {
    fillSelect(select, models.map((m) => [m, m]), previous && models.includes(previous) ? previous : status.default_model);
    select.dataset.list = provider + models.join();
    select.dataset.provider = provider;
  }
}

/* ---------- visualisation ---------- */
function warehouseViz(state) {
  const size = 100;
  const cell = ([x, y]) => [x * size, y * size];
  let svg = '<svg viewBox="-34 -34 ' + (state.width * size + 36) + " " + (state.height * size + 36) + '" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Warehouse grid">';
  for (let x = 0; x < state.width; x++) svg += '<text x="' + (x * size + 50) + '" y="-11" text-anchor="middle" font-size="20" fill="#667085">' + x + "</text>";
  for (let y = 0; y < state.height; y++) svg += '<text x="-18" y="' + (y * size + 57) + '" text-anchor="middle" font-size="20" fill="#667085">' + y + "</text>";
  for (let y = 0; y < state.height; y++) for (let x = 0; x < state.width; x++)
    svg += '<rect x="' + x * size + '" y="' + y * size + '" width="100" height="100" fill="#f8fafc" stroke="#d5dbe6" stroke-width="2"/>';
  for (const w of state.walls) { const [x, y] = cell(w); svg += '<rect x="' + (x + 4) + '" y="' + (y + 4) + '" width="92" height="92" rx="8" fill="#475467"/><path d="M' + (x + 10) + " " + (y + 36) + "h80M" + (x + 10) + " " + (y + 66) + "h80M" + (x + 50) + " " + (y + 8) + "v28M" + (x + 30) + " " + (y + 36) + "v30M" + (x + 70) + " " + (y + 36) + 'v30" stroke="#667085" stroke-width="3"/>'; }
  const [zx, zy] = cell(state.zone);
  svg += '<rect x="' + (zx + 4) + '" y="' + (zy + 4) + '" width="92" height="92" rx="10" fill="#bbf0d2" stroke="#067647" stroke-width="4" stroke-dasharray="10 6"/><text x="' + (zx + 50) + '" y="' + (zy + 90) + '" text-anchor="middle" font-size="16" font-weight="700" fill="#067647">DELIVERY</text>';
  const [cx, cy] = cell(state.charger);
  svg += '<rect x="' + (cx + 4) + '" y="' + (cy + 4) + '" width="92" height="92" rx="10" fill="#fef0c7" stroke="#b54708" stroke-width="4"/><path d="M' + (cx + 57) + " " + (cy + 14) + 'l-24 40h16l-6 32 26-44h-17z" fill="#dc6803"/>';
  if (state.path && state.path.length > 1)
    svg += '<polyline points="' + state.path.map(([x, y]) => (x * size + 50) + "," + (y * size + 50)).join(" ") + '" fill="none" stroke="#6366f1" stroke-width="8" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="2 18" opacity=".8"/>';
  for (const [name, at] of Object.entries(state.packages)) {
    const [x, y] = cell(at);
    svg += '<g><rect x="' + (x + 22) + '" y="' + (y + 24) + '" width="56" height="52" rx="6" fill="#c4863f" stroke="#7a4a14" stroke-width="3"/><path d="M' + (x + 22) + " " + (y + 40) + 'h56" stroke="#7a4a14" stroke-width="3"/><text x="' + (x + 50) + '" y="' + (y + 68) + '" text-anchor="middle" font-size="24" font-weight="800" fill="#fff">' + esc(name.split("_")[1]) + "</text></g>";
  }
  const [rx, ry] = cell(state.robot);
  svg += '<g id="robot" style="transform:translate(' + rx + "px," + ry + 'px)"><path d="M50 8v14" stroke="#312e81" stroke-width="5"/><circle cx="50" cy="9" r="6" fill="#f97066"/><rect x="18" y="20" width="64" height="60" rx="18" fill="#4f46e5" stroke="#312e81" stroke-width="4"/><circle cx="37" cy="44" r="9" fill="#fff"/><circle cx="63" cy="44" r="9" fill="#fff"/><circle cx="37" cy="45" r="4" fill="#101828"/><circle cx="63" cy="45" r="4" fill="#101828"/><rect x="34" y="62" width="32" height="6" rx="3" fill="#c7d2fe"/>';
  if (state.carrying) svg += '<rect x="62" y="60" width="32" height="30" rx="4" fill="#c4863f" stroke="#7a4a14" stroke-width="3"/><text x="78" y="83" text-anchor="middle" font-size="20" font-weight="800" fill="#fff">' + esc(state.carrying.split("_")[1]) + "</text>";
  return svg + "</g></svg>";
}

function renderWarehouse(state) {
  const tone = state.battery <= 20 ? "bad" : state.battery <= 40 ? "warn" : "";
  const last = ui.steps.at(-1);
  return '<div class="meters"><div class="card"><span>Battery</span><b>' + state.battery + '%</b><div class="bar"><i class="' + tone + '" style="width:' + state.battery + '%"></i></div></div>' +
    '<div class="card"><span>Delivered</span><b>' + state.delivered + " / " + state.total + "</b></div>" +
    '<div class="card"><span>Moves</span><b>' + state.moves + "</b></div>" +
    '<div class="card"><span>Carrying</span><b>' + esc(state.carrying ? "#" + state.carrying.split("_")[1] : "–") + "</b></div></div>" +
    '<div class="grid-wrap">' + warehouseViz(state) + "</div>" +
    '<div class="legend"><span><i style="background:#4f46e5"></i>Robot</span><span><i style="background:#c4863f"></i>Package</span><span><i style="background:#475467"></i>Wall</span><span><i style="background:#86d9aa"></i>Delivery zone</span><span><i style="background:#f5b942"></i>Charger</span><span>Each move = 4% battery</span></div>' +
    lastMessage(last, "Press Run or Step to start the robot.");
}

function lastMessage(step, fallback) {
  if (!step) return '<div class="lastmsg">' + esc(fallback) + "</div>";
  const text = step.tool_call.text + " → " + step.result.message.split("\n")[0];
  return '<div class="lastmsg' + (step.result.ok ? "" : " bad") + '" title="' + esc(text) + '">' + esc(text) + "</div>";
}

function sparkline(history, days) {
  const W = 400, H = 110;
  if (!history.length) return '<svg viewBox="0 0 400 110"><text x="200" y="60" text-anchor="middle" fill="#667085" font-size="13">Revenue appears after the first advance_day</text></svg>';
  const max = Math.max(100, ...history.map((h) => h.revenue));
  const x = (i) => 8 + (i * (W - 16)) / Math.max(1, days - 1);
  const y = (v) => H - 18 - (v / max) * (H - 36);
  const points = history.map((h, i) => x(i) + "," + y(h.revenue));
  let svg = '<svg viewBox="0 0 400 110" preserveAspectRatio="none"><path d="M' + x(0) + " " + (H - 18) + " L" + points.join(" L") + " L" + x(history.length - 1) + " " + (H - 18) + 'Z" fill="#e0e4ff"/><polyline points="' + points.join(" ") + '" fill="none" stroke="#4338ca" stroke-width="3" vector-effect="non-scaling-stroke"/>';
  history.forEach((h, i) => { svg += '<circle cx="' + x(i) + '" cy="' + y(h.revenue) + '" r="3" fill="#4338ca"/>'; });
  svg += '<path d="M8 ' + (H - 18) + 'H392" stroke="#d8dee8"/></svg>';
  return svg + '<div class="axis"><span>Day 1</span><span>best day ' + money(max) + "</span><span>Day " + days + "</span></div>";
}

function renderStore(state) {
  const maxStock = Math.max(20, ...state.products.map((p) => p.stock));
  const kpi = (label, value, sub, cls) => '<div class="card"><span>' + label + '</span><b class="' + (cls || "") + '">' + value + "</b><br><small>" + sub + "</small></div>";
  const items = state.products.map((p) => {
    const tone = p.stock === 0 ? "bad" : p.stock <= 3 ? "warn" : "";
    return '<div class="item"><strong>' + esc(p.name) + '</strong><div class="bar"><i class="' + tone + '" style="width:' + (100 * p.stock) / maxStock + '%"></i></div><small><b>' + p.stock + "</b>" + (p.incoming ? " (+" + p.incoming + ")" : "") + " · " + money(p.price) + "</small></div>";
  }).join("");
  const feed = [...state.feed].reverse().map((e) => '<li><span class="hint">Day ' + e.day + '</span><span class="tag ' + esc(e.kind) + '">' + esc(e.kind) + "</span><span>" + esc(e.text) + "</span></li>").join("");
  return '<div class="kpis">' +
    kpi("Cash", money(state.cash), "Day " + state.day + " of " + state.days, state.cash < 500 ? "down" : "") +
    kpi("Net profit", (state.profit > 0 ? "+" : "") + money(state.profit), "cash + stock value", state.profit < 0 ? "down" : state.profit > 0 ? "up" : "") +
    kpi("Customers", num(state.customers), "units sold · " + state.lost_sales + " lost") +
    kpi("Satisfaction", state.satisfaction + "%", "target ≥ 85% · " + state.complaints.length + " complaint(s)", state.satisfaction < 85 ? "down" : "up") +
    '</div><div class="split"><div class="card chart"><span>Daily revenue</span>' + sparkline(state.history, state.days) + '</div><div class="card inventory"><span>Inventory (+ on the way) · price</span>' + items + "</div></div>" +
    '<div class="card feed"><span>Events</span><ul>' + (feed || '<li><span></span><span></span><span class="hint">Nothing happened yet.</span></li>') + "</ul></div>" +
    lastMessage(ui.steps.at(-1), "Press Run or Step to open the store.");
}

function renderStage() {
  const session = ui.session;
  const env = session ? ui.meta.environments.find((e) => e.id === session.config.environment) : currentEnv();
  const state = session ? session.state : env.previews[$("scenario").value];
  $("stageTitle").textContent = env.title;
  $("stageGoal").textContent = env.goal;
  $("viz").innerHTML = env.id === "warehouse_robot" ? renderWarehouse(state) : renderStore(state);
  const badge = $("runState");
  let label = "Ready", cls = "";
  if (ui.running) label = "Running…";
  else if (session && session.done) {
    if (session.stop_reason === "max_steps") { label = "Stopped: step limit"; cls = "failed"; }
    else { cls = session.outcome === "success" ? "success" : "failed"; label = session.outcome === "success" ? "Mission complete" : "Mission failed"; }
  } else if (session && ui.steps.length) label = "Paused";
  badge.textContent = label;
  badge.className = "badge " + cls;

  const score = session && ui.steps.length ? session.score : null;
  $("cScore").textContent = score ? score.total : "–";
  $("cMission").textContent = score ? score.mission : "–";
  $("cEff").textContent = score ? score.efficiency : "–";
  $("cRel").textContent = score ? score.reliability : "–";
  $("cSteps").textContent = session ? session.totals.steps : 0;
  $("cTokens").textContent = session ? num(session.totals.tokens) : 0;
  $("cErrors").textContent = session ? session.totals.errors : 0;
  $("runBtn").disabled = ui.running || ui.busy;
  $("stepBtn").disabled = ui.running || ui.busy;
  $("pauseBtn").disabled = !ui.running;
  $("exportBtn").disabled = !ui.steps.length || ui.busy || ui.running;
}

/* ---------- execution log ---------- */
const markOf = (result) => (result.blocked ? ["blocked", "BLOCKED"] : result.invalid ? ["invalid", "ERROR"] : ["ok", "OK"]);

function renderLog(follow) {
  $("logList").innerHTML = ui.steps.map((s, i) => {
    const [cls, text] = markOf(s.result);
    return '<li data-i="' + i + '" class="' + (i === ui.selected ? "selected" : "") + '"><span class="n">' + s.n + '</span><span class="call">' + (s.day ? '<span class="hint">d' + s.day + "</span> " : "") + esc(s.tool_call.text) + '</span><span class="mark ' + cls + '">' + text + "</span></li>";
  }).join("") || '<div class="empty">No step yet.</div>';
  if (follow) $("logList").scrollTop = $("logList").scrollHeight;
  renderDetail();
}

function renderDetail() {
  document.querySelectorAll("#subtabs button").forEach((b) => b.classList.toggle("active", b.dataset.sub === ui.sub));
  const step = ui.steps[ui.selected];
  if (!step) { $("detailBody").innerHTML = '<div class="empty">Each step shows the exact prompt, the tool call, the Python answer and the tokens.</div>'; return; }
  const pre = (t) => "<pre>" + esc(t) + "</pre>";
  let html = "";
  if (ui.sub === "prompt") html = step.prompt.map((m) => "<h3>" + esc(m.role) + "</h3>" + pre(m.content)).join("");
  else if (ui.sub === "call") html = "<h3>Tool call · step " + step.n + "</h3>" + pre(step.tool_call.text) + "<h3>Raw model output (" + esc(step.tool_call.source || "not parsed") + ")</h3>" + pre(step.raw_output || "(empty: the model used native tool calling)");
  else if (ui.sub === "result") {
    const [cls, text] = markOf(step.result);
    html = '<p><span class="mark ' + cls + '">' + text + "</span> " + (step.result.guardrail ? "Guardrail: <code>" + esc(step.result.guardrail) + "</code>" : "") + "</p>" + pre(step.result.message) + '<p class="hint">Score after this step: ' + esc(step.score_after) + "</p>";
  } else html = "<h3>Tokens</h3>" + pre("Prompt:     " + step.tokens.prompt + "\nCompletion: " + step.tokens.completion + "\nTotal:      " + step.tokens.total + "\nLatency:    " + step.latency_ms + " ms") + (ui.session && ui.session.config.provider === "demo" ? '<p class="hint">Demo tokens are estimated (4 characters ≈ 1 token).</p>' : "");
  $("detailBody").innerHTML = html;
}

/* ---------- run control ---------- */
function clearSession() {
  ui.generation++;
  ui.running = false;
  ui.busy = false;
  ui.session = null;
  ui.steps = [];
  ui.selected = null;
}

function markStale() {
  if (!ui.meta) return;
  ui.stale = true;
  // Before the first step, the preview follows the menus.
  if (!ui.steps.length) { clearSession(); renderStage(); }
  else notice("Settings changed: the next Run or Step starts a new run.", false);
}

async function newSession() {
  clearSession();
  const generation = ui.generation;
  const session = await api("/api/session/start", readConfig());
  if (generation !== ui.generation) return false;
  ui.session = session;
  ui.stale = false;
  notice("");
  renderLog();
  renderStage();
  return true;
}

async function oneStep() {
  if (!ui.session || ui.session.done || ui.stale) if (!(await newSession())) return false;
  const generation = ui.generation;
  ui.busy = true;
  renderStage();
  try {
    const data = await api("/api/session/" + ui.session.session_id + "/step", {});
    if (generation !== ui.generation) return false;
    ui.session = data;
    if (data.step) {
      const follow = ui.selected === null || ui.selected === ui.steps.length - 1;
      ui.steps.push(data.step);
      if (follow) ui.selected = ui.steps.length - 1;
      renderLog(follow);
    }
    return !data.done;
  } finally {
    if (generation === ui.generation) { ui.busy = false; renderStage(); }
  }
}

async function guarded(action) {
  try { notice(""); await action(); }
  catch (error) { ui.running = false; ui.busy = false; notice(error.message); renderStage(); }
}

async function runAll() {
  if (ui.running || ui.busy) return;
  if (!ui.session || ui.session.done || ui.stale) if (!(await newSession())) return;
  ui.running = true;
  const generation = ui.generation;
  renderStage();
  while (ui.running && generation === ui.generation) {
    if (!(await oneStep())) break;
    await sleep(ui.session.config.provider === "demo" ? 280 : 60);
  }
  if (generation === ui.generation) { ui.running = false; renderStage(); }
}

async function exportRun() {
  const run = await api("/api/session/" + ui.session.session_id + "/export");
  download(run);
}

function download(run) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(run, null, 1)], { type: "application/json" }));
  const team = (run.config.team || "run").replace(/[^A-Za-z0-9]+/g, "-");
  link.download = team + "_" + run.config.environment + "_" + run.config.tool_level + "_" + run.id + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

/* ---------- saved runs ---------- */
const envTitle = (id) => ui.meta.environments.find((e) => e.id === id)?.title || id;
const runName = (r) => r.team || (r.environment === "warehouse_robot" ? "Robot" : "Store") + " " + r.tool_level;
const runLabel = (r) => runName(r) + " · " + envTitle(r.environment) + " (" + r.scenario + ") · " + r.tool_level + " · " + r.model + (r.guardrails.filter((g) => g !== "max_steps").length ? " · guardrails" : "") + " · " + r.score.total + " pts · " + r.id.slice(9, 15);

async function loadRuns() {
  ui.runs = await api("/api/runs");
}

async function loadIntoPlayground(id) {
  const run = await api("/api/runs/" + encodeURIComponent(id));
  const c = run.config;
  showTab("playground");
  clearSession();
  $("environment").value = c.environment;
  onEnvironment();
  $("scenario").value = c.scenario;
  ui.level = c.tool_level;
  renderTools();
  $("memory").value = c.memory;
  $("provider").value = c.provider;
  await refreshStatus();
  if ([...$("model").options].some((o) => o.value === c.model)) $("model").value = c.model;
  document.querySelectorAll("[data-rail]").forEach((box) => { box.checked = !!c.guardrails?.[box.dataset.rail]; });
  $("prompt").value = c.system_prompt || currentEnv().default_prompt;
  $("temperature").value = c.temperature ?? 0.2;
  $("maxSteps").value = c.max_steps ?? "";
  $("maxTokens").value = c.max_tokens ?? 512;
  $("team").value = c.team || "";
  ui.session = { session_id: null, config: c, state: run.final_state, done: true, stop_reason: run.status === "stopped_at_step_limit" ? "max_steps" : "environment_finished", outcome: run.outcome, score: run.score, totals: run.totals };
  ui.steps = run.steps;
  ui.selected = run.steps.length ? run.steps.length - 1 : null;
  ui.stale = true;
  renderLog(true);
  renderStage();
  $("exportBtn").disabled = true;
  notice("Saved run loaded (final state). Click a step to inspect it, or press Run to replay these settings.", false);
}

/* ---------- compare ---------- */
async function showCompare() {
  await loadRuns();
  const entries = ui.runs.map((r) => [r.id, runLabel(r)]);
  const a = $("runA").value, b = $("runB").value;
  fillSelect($("runA"), entries, a);
  fillSelect($("runB"), entries, b);
  // Default: oldest V1 against newest V3, when the student has not chosen.
  if (!a && entries.length > 1) $("runA").value = [...ui.runs].reverse().find((r) => r.tool_level === "V1")?.id || entries[1][0];
  if (!b && entries.length) {
    const first = ui.runs.find((r) => r.id === $("runA").value);
    const match = ui.runs.find((r) => r.id !== first?.id && r.environment === first?.environment && r.scenario === first?.scenario && r.tool_level === "V3");
    $("runB").value = match?.id || entries[0][0];
  }
  await renderCompare();
}

async function renderCompare() {
  const a = $("runA").value, b = $("runB").value;
  const body = $("compareBody");
  if (!a || !b || ui.runs.length < 2) { body.className = "empty"; body.textContent = "Run at least two simulations, then pick them here."; return; }
  const data = await api("/api/compare?a=" + encodeURIComponent(a) + "&b=" + encodeURIComponent(b));
  body.className = "";
  const side = (run, key) => {
    const c = run.config;
    const rails = Object.entries(c.guardrails || {}).filter(([k, on]) => on && k !== "max_steps").map(([k]) => k);
    const stat = (label, value) => '<div class="card"><span>' + label + "</span><b>" + value + "</b></div>";
    return '<div class="box side ' + key.toLowerCase() + '"><h4>' + key + " · " + esc(c.team || envTitle(c.environment) + " " + c.tool_level) + "</h4>" +
      '<p class="hint">' + esc(envTitle(c.environment) + " · " + c.scenario + " · " + c.tool_level + " · memory: " + c.memory + " · " + c.model) + '</p><p class="hint">Guardrails: ' + esc(rails.join(", ") || "none") + " · " + esc(run.outcome === "success" ? "mission complete" : run.outcome === "failed" ? "mission failed" : "not finished") + "</p>" +
      '<div class="stats">' + stat("Score", run.score.total) + stat("Steps", run.totals.steps) + stat("Errors", run.totals.errors) + stat("Tokens", num(run.totals.tokens)) + "</div></div>";
  };
  const d = data.delta;
  const cls = (v, lowerIsBetter) => (v === 0 ? "" : (v > 0) !== !!lowerIsBetter ? "up" : "down");
  const lines = [["Mission", "mission", 50], ["Efficiency", "efficiency", 30], ["Reliability", "reliability", 20], ["Total", "total", 100]].map(([label, key, max]) => {
    const bar = (run, k) => '<div><div class="bar"><i class="' + k + '" style="width:' + (100 * run.score[key]) / max + '%"></i></div><b>' + run.score[key] + "</b></div>";
    return '<div class="line"><strong>' + label + ' <span class="hint">/' + max + '</span></strong><div class="duo">' + bar(data.a, "a") + bar(data.b, "b") + '</div><span class="delta ' + cls(d[key]) + '">' + signed(d[key]) + "</span></div>";
  }).join("");
  const cellOf = (s) => { if (!s) return ""; const [c, t] = markOf(s.result); return '<span class="mark ' + c + '">' + t + "</span> " + esc(s.tool_call.text); };
  let rows = "";
  for (let i = 0; i < Math.max(data.a.steps.length, data.b.steps.length); i++)
    rows += "<tr><td class='num'>" + (i + 1) + "</td><td>" + cellOf(data.a.steps[i]) + "</td><td>" + cellOf(data.b.steps[i]) + "</td></tr>";
  body.innerHTML = (data.same_world ? "" : '<div class="notice">These runs use different environments or scenarios: their scores are not directly comparable.</div>') +
    '<div class="sides">' + side(data.a, "A") + side(data.b, "B") + "</div>" +
    '<div class="box breakdown"><h3>Score breakdown · Δ = B − A (steps ' + signed(d.steps) + ", errors " + signed(d.errors) + ", tokens " + signed(d.tokens) + ")</h3>" + lines + "</div>" +
    '<div class="box steps-compare"><table><tr><th>Step</th><th>Run A</th><th>Run B</th></tr>' + rows + "</table></div>";
}

/* ---------- history ---------- */
async function showHistory() {
  await loadRuns();
  fillSelect($("fEnv"), [["", "All"], ...ui.meta.environments.map((e) => [e.id, e.title])], $("fEnv").value);
  fillSelect($("fModel"), [["", "All"], ...[...new Set(ui.runs.map((r) => r.model))].map((m) => [m, m])], $("fModel").value);
  renderHistory();
}

function renderHistory() {
  const rows = ui.runs.filter((r) => (!$("fEnv").value || r.environment === $("fEnv").value) && (!$("fModel").value || r.model === $("fModel").value) && (!$("fLevel").value || r.tool_level === $("fLevel").value) && r.score.total >= Number($("fScore").value || 0));
  $("historyTable").innerHTML = "<tr><th>Date</th><th>Team / run</th><th>Environment</th><th>Level</th><th>Model</th><th>Memory</th><th class='num'>Steps</th><th class='num'>Errors</th><th class='num'>Score</th><th>Actions</th></tr>" +
    (rows.map((r) => "<tr data-id='" + esc(r.id) + "'><td>" + esc(r.created_at.slice(0, 16).replace("T", " ")) + "</td><td><b>" + esc(runName(r)) + "</b></td><td>" + esc(envTitle(r.environment)) + " <span class='hint'>" + esc(r.scenario) + "</span></td><td>" + esc(r.tool_level) + "</td><td>" + esc(r.model) + "</td><td>" + esc(r.memory) + "</td><td class='num'>" + r.totals.steps + "</td><td class='num'>" + r.totals.errors + "</td><td class='num'><b>" + r.score.total + "</b></td><td><button data-act='load'>Load</button><button data-act='a'>A</button><button data-act='b'>B</button><button data-act='json'>JSON</button></td></tr>").join("") ||
      "<tr><td colspan='10' class='empty'>No saved run matches.</td></tr>");
}

async function historyAction(event) {
  const button = event.target.closest("button[data-act]");
  if (!button) return;
  const id = button.closest("tr").dataset.id;
  if (button.dataset.act === "load") await loadIntoPlayground(id);
  else if (button.dataset.act === "json") download(await api("/api/runs/" + encodeURIComponent(id)));
  else {
    const slot = button.dataset.act === "a" ? "runA" : "runB";
    await loadRuns();
    fillSelect($(slot), ui.runs.map((r) => [r.id, runLabel(r)]), id);
    showTab("compare");
  }
}

/* ---------- leaderboard ---------- */
const challengeKey = (r) => r.environment + "|" + r.scenario + "|" + r.seed;

function renderBoard() {
  const all = [...ui.board.values()];
  const keys = [...new Set(all.map(challengeKey))];
  const count = (k) => all.filter((r) => challengeKey(r) === k).length;
  const select = $("challenge");
  const previous = keys.includes(select.value) ? select.value : [...keys].sort((x, y) => count(y) - count(x))[0];
  fillSelect(select, keys.map((k) => { const [env, scenario] = k.split("|"); return [k, envTitle(env) + " · " + scenario + " (" + count(k) + " runs)"]; }), previous);
  const rows = all.filter((r) => challengeKey(r) === select.value).sort((x, y) => y.score.total - x.score.total || y.score.reliability - x.score.reliability || x.totals.tokens - y.totals.tokens);
  const medals = ["🥇 ", "🥈 ", "🥉 "];
  $("boardTable").innerHTML = "<tr><th>Rank</th><th>Team / run</th><th>Model</th><th>Tool level</th><th class='num'>Mission /50</th><th class='num'>Efficiency /30</th><th class='num'>Reliability /20</th><th class='num'>Total</th></tr>" +
    (rows.map((r, i) => "<tr class='" + (i === 0 ? "first" : "") + "'><td class='rank'>" + (medals[i] || "") + (i + 1) + "</td><td><b>" + esc(runName(r)) + "</b>" + (r.provider === "demo" ? "<span class='demo-flag'>DEMO</span>" : "") + "<small>memory: " + esc(r.memory) + " · " + r.totals.steps + " steps · " + r.totals.errors + " errors</small></td><td>" + esc(r.model) + "</td><td>" + esc(r.tool_level) + "</td><td class='num'>" + r.score.mission + "</td><td class='num'>" + r.score.efficiency + "</td><td class='num'>" + r.score.reliability + "</td><td class='num total'>" + r.score.total + "</td></tr>").join("") ||
      "<tr><td colspan='8' class='empty'>Drop exported run files, or load the runs saved on this computer.</td></tr>");
}

async function addFiles(files) {
  let added = 0;
  const problems = [];
  for (const file of files) {
    try {
      const summary = await api("/api/runs/import", await file.text());
      ui.board.set(summary.id, summary);
      added++;
    } catch (error) { problems.push(file.name + ": " + error.message); }
  }
  $("boardMsg").textContent = added + " file(s) added." + (problems.length ? " Rejected: " + problems.join(" | ") : "");
  renderBoard();
}

/* ---------- tabs and events ---------- */
function showTab(name) {
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === name));
  if (name === "compare") showCompare().catch(showPageError);
  if (name === "history") showHistory().catch(showPageError);
  if (name === "leaderboard") renderBoard();
}
const showPageError = (error) => window.alert(error.message);

async function init() {
  ui.meta = await api("/api/meta");
  fillSelect($("environment"), ui.meta.environments.map((e) => [e.id, e.title]));
  fillSelect($("memory"), Object.entries(ui.meta.memory_modes), "sliding_window");
  onEnvironment();

  $("tabs").addEventListener("click", (e) => e.target.dataset.tab && showTab(e.target.dataset.tab));
  $("environment").addEventListener("change", () => { clearSession(); onEnvironment(); renderLog(); markStale(); notice(""); });
  $("scenario").addEventListener("change", () => { clearSession(); onScenario(); renderLog(); markStale(); notice(""); });
  $("levels").addEventListener("click", (e) => { if (e.target.dataset.level) { ui.level = e.target.dataset.level; renderTools(); markStale(); } });
  $("configPanel").addEventListener("change", (e) => { if (!["environment", "scenario"].includes(e.target.id)) markStale(); });
  $("provider").addEventListener("change", () => { $("llmPill").className = "pill wait"; refreshStatus(); });
  $("restorePrompt").addEventListener("click", () => { $("prompt").value = currentEnv().default_prompt; markStale(); });
  $("runBtn").addEventListener("click", () => guarded(runAll));
  $("stepBtn").addEventListener("click", () => guarded(oneStep));
  $("pauseBtn").addEventListener("click", () => { ui.running = false; renderStage(); });
  $("resetBtn").addEventListener("click", () => guarded(async () => { clearSession(); await newSession(); }));
  $("exportBtn").addEventListener("click", () => guarded(exportRun));
  $("logList").addEventListener("click", (e) => { const li = e.target.closest("li"); if (li) { ui.selected = Number(li.dataset.i); const top = $("logList").scrollTop; renderLog(); $("logList").scrollTop = top; } });
  $("subtabs").addEventListener("click", (e) => { if (e.target.dataset.sub) { ui.sub = e.target.dataset.sub; renderDetail(); } });
  for (const id of ["runA", "runB"]) $(id).addEventListener("change", () => renderCompare().catch(showPageError));
  for (const id of ["fEnv", "fModel", "fLevel", "fScore"]) $(id).addEventListener("input", renderHistory);
  $("historyTable").addEventListener("click", (e) => historyAction(e).catch(showPageError));
  $("challenge").addEventListener("change", renderBoard);
  const zone = $("dropZone");
  zone.addEventListener("click", () => $("fileInput").click());
  zone.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && $("fileInput").click());
  $("fileInput").addEventListener("change", async (e) => { await addFiles([...e.target.files]); e.target.value = ""; });
  for (const type of ["dragenter", "dragover"]) zone.addEventListener(type, (e) => { e.preventDefault(); zone.classList.add("over"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("over"));
  zone.addEventListener("drop", (e) => { e.preventDefault(); zone.classList.remove("over"); addFiles([...e.dataTransfer.files]); });
  for (const type of ["dragover", "drop"]) window.addEventListener(type, (e) => e.preventDefault()); // a missed drop must not leave the page
  $("loadLocal").addEventListener("click", () => loadRuns().then(() => { ui.runs.forEach((r) => ui.board.set(r.id, r)); $("boardMsg").textContent = ui.runs.length + " local run(s) loaded."; renderBoard(); }).catch(showPageError));
  $("clearBoard").addEventListener("click", () => { ui.board.clear(); $("boardMsg").textContent = ""; renderBoard(); });

  renderLog();
  renderStage();
  await refreshStatus();
  setInterval(refreshStatus, 5000);
}

init().catch((error) => notice(error.message));
