// NutriCare AI web client — vanilla JS, hash routing, talks to the FastAPI backend on the same origin.
"use strict";

/* =========================================================== utilities */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pad = (n) => String(n).padStart(2, "0");
const isoDate = (d = new Date()) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const fmtDay = (iso, opts = { weekday: "short", day: "numeric", month: "short" }) => new Date(iso + "T00:00").toLocaleDateString(undefined, opts);
const titleCase = (s) => String(s).replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

const ICONS = {
  dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  plan: '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M3 9h18M8 2v4M16 2v4"/>',
  cart: '<path d="M3 4h2l2.4 11.2a2 2 0 0 0 2 1.6h7.7a2 2 0 0 0 2-1.5L21 8H6.2"/><circle cx="10" cy="20.5" r="1"/><circle cx="18" cy="20.5" r="1"/>',
  log: '<path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  learn: '<path d="M4 19.5V5a2 2 0 0 1 2-2h14v16H6a2 2 0 0 0-2 2Zm0 0A2 2 0 0 0 6 22h14"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6Z"/>',
  users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6 6 0 0 1 3.5 6"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  drop: '<path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11Z"/>',
  leaf: '<path d="M5 19c0-8 6-13 15-14-1 9-6 15-14 15M5 19l7-7"/>',
  utensils: '<path d="M7 3v8M4 3v5a3 3 0 0 0 6 0V3M7 11v10M17 3c-2 2-3 4.5-3 8h3v10"/>',
  activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  alert: '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  clipboard: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1M9 10h6M9 14h6"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m10.8 12.2 9.2-9.2M17 6l3 3M15 8l2 2"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M2 12h3M19 12h3M4.9 19.1 7 17M17 7l2.1-2.1"/>',
  docs: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9Z"/><path d="M14 3v6h6M8 13h8M8 17h5"/>',
};
const icon = (name, size = 18) => `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;

let token = localStorage.getItem("nc_token");
let me = null;
let notice = null;

async function api(path, opts = {}) {
  const res = await fetch(path, {
    ...opts,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (res.status === 401 && token && !path.startsWith("/auth/")) { signOutLocal("Your session has ended. Please sign in again."); throw new Error("Your session has ended. Please sign in again."); }
  if (!res.ok) {
    const d = data?.detail;
    const msg = typeof d === "string" ? d : d?.message || (Array.isArray(d) ? d.map((x) => x.msg.replace(/^Value error, /, "")).join("; ") : d ? JSON.stringify(d) : `Request failed (${res.status})`);
    const err = new Error(msg); err.status = res.status; err.detail = d; throw err;
  }
  return data;
}

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), 3200);
}

function showSafety(s) {
  const el = $("#safety");
  if (!s) { el.hidden = true; return; }
  el.innerHTML = `${icon("alert", 22)}<div><strong>${s.category === "allergy_conflict" ? "Allergy check" : "Your safety matters"}</strong><div>${esc(s.message)}</div></div><button class="btn sm" id="safety-close">Dismiss</button>`;
  el.hidden = false;
  $("#safety-close").onclick = () => (el.hidden = true);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function setToken(t) { token = t; if (t) localStorage.setItem("nc_token", t); else localStorage.removeItem("nc_token"); }
function signOutLocal(msg) { setToken(null); me = null; location.hash = msg ? `#/login?ended=${encodeURIComponent(msg)}` : "#/login"; }

/* =========================================================== auth pages */
async function getNotice() { return notice || (notice = await api("/onboarding/notice")); }
const hashParams = () => new URLSearchParams(location.hash.split("?")[1] || "");

function authFrame(switchHtml) {
  $("#auth-switch").innerHTML = switchHtml;
}

function renderLogin() {
  const qp = hashParams();
  authFrame(`New to NutriCare AI? <a href="#/register">Create an account</a>`);
  document.title = "Sign in · NutriCare AI";
  $("#auth-card").className = "auth-card";
  $("#auth-card").innerHTML = `
    <span class="eyebrow">Sign in</span>
    <h2>Welcome back</h2>
    <p class="lead">Patients, caregivers, clinicians, curators and administrators all sign in here. You'll see the tools your role allows.</p>
    ${qp.get("registered") ? `<div class="alert ok" role="status">${icon("check")}<div><strong>Your account is ready</strong>Sign in with the email and password you just created.</div></div>` : ""}
    ${qp.get("ended") ? `<div class="alert info" role="status">${icon("info")}<div>${esc(qp.get("ended"))}</div></div>` : ""}
    <form id="login-form" class="form-grid" novalidate>
      <label class="field">Email<input name="email" type="email" autocomplete="email" required value="${esc(qp.get("email") || "")}"></label>
      <label class="field">Password
        <div class="pw-wrap"><input name="password" type="password" autocomplete="current-password" required>
        <button type="button" class="btn ghost sm pw-toggle">Show</button></div></label>
      <div class="err" id="login-err" role="alert"></div>
      <button class="btn primary block">Sign in</button>
    </form>
    <div class="divider">Integrations and API clients</div>
    <details class="limits"><summary>Sign in with a staff API token</summary>
      <form id="token-form" class="row" style="margin-top:.75rem">
        <input name="token" class="grow" placeholder="nc_…" autocomplete="off" aria-label="Access token">
        <button class="btn">Continue</button>
      </form>
    </details>`;
  bindPwToggles();
  const f = $("#login-form");
  (f.email.value ? f.password : f.email).focus();
  f.onsubmit = async (e) => {
    e.preventDefault();
    const btn = $("button.primary", f);
    $("#login-err").textContent = "";
    if (!f.email.value || !f.password.value) { $("#login-err").textContent = "Enter your email and password."; return; }
    btn.disabled = true; btn.textContent = "Signing in…";
    try {
      const r = await api("/auth/login", { method: "POST", body: { email: f.email.value, password: f.password.value } });
      setToken(r.token); await enterApp();
      toast(`Welcome back, ${r.display_name.split(" ")[0]}`);
    } catch (err) { $("#login-err").textContent = err.message; } finally { btn.disabled = false; btn.textContent = "Sign in"; }
  };
  $("#token-form").onsubmit = async (e) => {
    e.preventDefault();
    setToken(e.target.token.value.trim());
    try { await enterApp(); } catch { setToken(null); $("#login-err").textContent = "That access token isn't valid."; }
  };
}

function scorePassword(p) {
  let s = 0;
  if (p.length >= 8) s++;
  if (p.length >= 12) s++;
  if (/[a-z]/.test(p) && /[A-Z]/.test(p)) s++;
  if (/\d/.test(p) && /[^A-Za-z0-9]/.test(p)) s++;
  if (p.length >= 8 && (/^\d+$/.test(p) || /^[A-Za-z]+$/.test(p))) s = Math.min(s, 1);
  return p ? Math.max(1, s) : 0;
}

function strengthField(name, label, auto = "new-password") {
  return `<label class="field">${label}
    <div class="pw-wrap"><input name="${name}" type="password" autocomplete="${auto}" required minlength="8">
    <button type="button" class="btn ghost sm pw-toggle">Show</button></div>
    <div class="strength" data-for="${name}" data-score="0"><i></i><i></i><i></i><i></i></div>
    <span class="hint" data-label-for="${name}">At least 8 characters, mixing letters with numbers or symbols.</span></label>`;
}
function bindStrength(form, name) {
  const labels = ["", "Weak", "Fair", "Good", "Strong"];
  const sync = () => {
    const sc = scorePassword(form[name].value);
    $(`[data-for=${name}]`, form).dataset.score = sc;
    $(`[data-label-for=${name}]`, form).textContent = sc ? `Strength: ${labels[sc]}` : "At least 8 characters, mixing letters with numbers or symbols.";
  };
  form[name].addEventListener("input", sync);
}

async function renderRegister() {
  const n = await getNotice();
  const optional = ["health_context", "food_logs", "clinician_sharing", "caregiver_sharing"].filter((s) => n.consent_scopes[s]);
  const recommended = new Set(["health_context", "food_logs"]);
  authFrame(`Already have an account? <a href="#/login">Sign in</a>`);
  document.title = "Create account · NutriCare AI";
  $("#auth-card").className = "auth-card wide";
  $("#auth-card").innerHTML = `
    <span class="eyebrow">Create a patient account</span>
    <h2>Start eating well with confidence</h2>
    <p class="lead">Create your account, then sign in to set up your eating preferences. Clinician, caregiver and staff accounts are created by your organisation's administrator.</p>
    <form id="reg-form" class="reg-grid" novalidate>
      <div class="form-grid">
        <h3 class="form-section">1. Your details</h3>
        <label class="field">Full name<input name="name" autocomplete="name" required maxlength="120" placeholder="e.g. Ayesha Khan"></label>
        <label class="field">Email<input name="email" type="email" autocomplete="email" required placeholder="you@example.com"></label>
        <div class="two">
          ${strengthField("password", "Password")}
          <label class="field">Confirm password<input name="confirm" type="password" autocomplete="new-password" required></label>
        </div>
        <details class="limits"><summary>What NutriCare AI can and can't do</summary><ul>${n.product_limits.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>
      </div>
      <div class="form-grid">
        <h3 class="form-section">2. Your agreement</h3>
        <div class="consent-box">
          ${["terms_and_limits", "profile_processing"].map((s) => `<label class="check"><input type="checkbox" data-scope="${s}" data-req="1"><span>${esc(n.consent_scopes[s])} <em>Required</em></span></label>`).join("")}
          <h4>Optional, change any time</h4>
          ${optional.map((s) => `<label class="check"><input type="checkbox" data-scope="${s}" ${recommended.has(s) ? "checked" : ""}><span>${esc(n.consent_scopes[s])}${recommended.has(s) ? " <em>Recommended</em>" : ""}</span></label>`).join("")}
          <details class="limits"><summary>How we handle your data</summary><ul>${n.privacy.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>
        </div>
        <div class="err" id="reg-err" role="alert"></div>
        <button class="btn primary block" id="reg-btn" disabled>Create account</button>
        <p class="hint" style="margin:0">Your password is stored as a salted hash. After 5 wrong attempts, sign-in pauses for 15 minutes to protect your account.</p>
      </div>
    </form>`;
  bindPwToggles();
  const f = $("#reg-form");
  bindStrength(f, "password");
  const sync = () => { $("#reg-btn").disabled = !$$("[data-req]", f).every((c) => c.checked); };
  f.addEventListener("change", sync);
  f.addEventListener("input", sync);
  f.name.focus();
  f.onsubmit = async (e) => {
    e.preventDefault();
    const err = $("#reg-err");
    err.textContent = "";
    if (!f.name.value.trim()) return (err.textContent = "Please enter your name.");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(f.email.value.trim())) return (err.textContent = "Please enter a valid email address.");
    if (f.password.value.length < 8) return (err.textContent = "Password must be at least 8 characters.");
    if (scorePassword(f.password.value) < 2) return (err.textContent = "Please choose a stronger password: mix letters with numbers or symbols.");
    if (f.password.value !== f.confirm.value) return (err.textContent = "Passwords don't match.");
    const consents = $$("[data-scope]", f).filter((c) => c.checked).map((c) => c.dataset.scope);
    const btn = $("#reg-btn");
    btn.disabled = true; btn.textContent = "Creating account…";
    try {
      const r = await api("/auth/register", { method: "POST", body: { display_name: f.name.value.trim(), email: f.email.value.trim(), password: f.password.value, consents } });
      location.hash = `#/login?registered=1&email=${encodeURIComponent(r.email)}`;
    } catch (ex) { err.textContent = ex.message; btn.disabled = false; btn.textContent = "Create account"; }
  };
}

function bindPwToggles() {
  $$(".pw-toggle").forEach((b) => (b.onclick = () => {
    const i = b.previousElementSibling; const show = i.type === "password";
    i.type = show ? "text" : "password"; b.textContent = show ? "Hide" : "Show";
  }));
}

/* =========================================================== app shell, permission-based */
const can = (...perms) => !!me && perms.some((p) => me.permissions.includes(p));

// Each route lists the permissions that unlock it (any of). The server enforces the same rules on every API call.
const ROUTES = {
  dashboard: { label: "Dashboard", icon: "dashboard", section: "My nutrition", perms: ["self:manage"], render: () => renderDashboard() },
  plan: { label: "Meal plan", icon: "plan", section: "My nutrition", perms: ["self:manage"], render: () => renderPlan() },
  shopping: { label: "Shopping list", icon: "cart", section: "My nutrition", perms: ["self:manage"], render: () => renderShopping() },
  log: { label: "Log & progress", icon: "log", section: "My nutrition", perms: ["self:manage"], render: () => renderLog() },
  learn: { label: "Learn", icon: "learn", section: "My nutrition", perms: ["self:manage"], render: () => renderLearn() },
  "care-team": { label: "Care team", icon: "users", section: "My nutrition", perms: ["self:manage"], render: () => renderCareTeam() },
  profile: { label: "Profile & privacy", icon: "user", section: "My nutrition", perms: ["self:manage"], render: () => renderProfile(false) },
  setup: { perms: ["self:manage"], render: () => renderProfile(true), parent: "profile" },
  clinical: { label: "Clinical overview", icon: "shield", section: "Clinical", perms: ["patients:clinical", "safety:review"], render: () => renderClinician() },
  caregiving: { label: "My patients", icon: "users", section: "Caregiving", perms: ["patients:meal_planning"], render: () => renderCaregiver() },
  catalog: { label: "Food catalog", icon: "learn", section: "Catalog", perms: ["catalog:write", "catalog:approve"], render: () => renderCatalog() },
  admin: { label: "Admin overview", icon: "dashboard", section: "Administration", perms: ["metrics:read"], render: () => renderAdminOverview() },
  users: { label: "Users & roles", icon: "users", section: "Administration", perms: ["users:manage"], render: () => renderUsers() },
  audit: { label: "Audit log", icon: "clipboard", section: "Administration", perms: ["audit:read"], render: () => renderAudit() },
  roles: { label: "Permissions", icon: "key", section: "Administration", perms: ["users:manage"], render: () => renderRoles() },
  settings: { label: "Account & security", icon: "settings", section: "Account", perms: [], render: () => renderSettings() },
};
const allowed = (name) => { const r = ROUTES[name]; return !!r && (!r.perms.length || can(...r.perms)); };
const homeRoute = () => Object.keys(ROUTES).find((k) => ROUTES[k].label && allowed(k)) || "settings";

async function enterApp(target) {
  me = await api("/me");
  $("#auth-shell").hidden = true;
  $("#app-shell").hidden = false;
  $("#side-name").textContent = me.display_name;
  $("#side-role").textContent = me.role === "user" ? "Personal account" : me.role_label;
  $("#avatar").textContent = me.display_name.split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  let html = "", section = "";
  for (const [name, r] of Object.entries(ROUTES)) {
    if (!r.label || !allowed(name)) continue;
    if (r.section !== section) { section = r.section; html += `<div class="nav-section">${esc(section)}</div>`; }
    html += `<a class="nav-item" href="#/${name}" data-route="${name}">${icon(r.icon)}<span>${esc(r.label)}</span></a>`;
  }
  if (me.role !== "user") html += `<a class="nav-item" href="/docs" target="_blank" rel="noopener">${icon("docs")}<span>API reference</span></a>`;
  $("#side-nav").innerHTML = html;
  const current = location.hash.replace(/^#\//, "").split("?")[0];
  const dest = target || (me.role === "user" && !me.has_profile ? "#/setup" : current && !["login", "register"].includes(current) ? location.hash : `#/${homeRoute()}`);
  if (location.hash === dest) route(); else location.hash = dest;
}

function setPage(title, sub = "", actions = "") {
  $("#page-title").textContent = title;
  $("#page-sub").textContent = sub;
  $("#top-actions").innerHTML = actions;
  document.title = `${title} · NutriCare AI`;
}

function renderForbidden(name) {
  setPage("Access restricted", "");
  const need = ROUTES[name]?.perms || [];
  $("#content").innerHTML = `<section class="card forbidden">${icon("lock", 28)}
    <h2>You don't have permission to view this page</h2>
    <p class="muted">Your role (${esc(me.role_label)}) doesn't include ${need.length ? `the <code>${need.map(esc).join("</code> or <code>")}</code> permission` : "access to this page"}. This attempt is recorded in the audit log. If you need access, ask your administrator.</p>
    <a class="btn primary" href="#/${homeRoute()}">Go to my workspace</a></section>`;
}

async function route() {
  const r = location.hash.replace(/^#\//, "").split("?")[0];
  if (!token) {
    $("#app-shell").hidden = true; $("#auth-shell").hidden = false;
    if (r === "register") await renderRegister(); else { if (r !== "login") location.hash = "#/login"; renderLogin(); }
    return;
  }
  if (!me) return enterApp();
  if (!r || r === "login" || r === "register") { location.hash = `#/${homeRoute()}`; return; }
  $("#sidebar").classList.remove("open");
  $$(".nav-item").forEach((a) => a.classList.toggle("active", !!a.dataset.route && (a.dataset.route === r || a.dataset.route === ROUTES[r]?.parent)));
  $("#safety").hidden = true;
  const content = $("#content");
  content.innerHTML = '<div class="skeleton"></div><div class="skeleton"></div>';
  if (!ROUTES[r]) { location.hash = `#/${homeRoute()}`; return; }
  if (!allowed(r)) { renderForbidden(r); return; }
  try {
    await ROUTES[r].render();
  } catch (e) {
    if (e.status === 403) { renderForbidden(r); return; }
    content.innerHTML = `<div class="card"><div class="alert crit">${icon("alert")}<div><strong>Something went wrong</strong>${esc(e.message)}</div></div></div>`;
  }
}

/* =========================================================== shared bits */
const NUTRIENTS = [["kcal", "Energy", "kcal"], ["protein_g", "Protein", "g"], ["fiber_g", "Fiber", "g"], ["sodium_mg", "Sodium", "mg"], ["carbs_g", "Carbohydrate", "g"]];
const facts = (n, keys = ["kcal", "protein_g", "carbs_g", "fiber_g", "sodium_mg"]) =>
  n ? `<div class="facts">${keys.filter((k) => k in n).map((k) => { const d = NUTRIENTS.find((x) => x[0] === k); return `<span>≈ ${n[k]} ${d ? d[2] : ""} ${d ? d[1].toLowerCase() : k}</span>`; }).join("")}</div>` : "";
const SEVERITY = { critical: ["critical", "⛔", "Critical"], high: ["high", "▲", "High"], medium: ["medium", "●", "Medium"], low: ["low", "○", "Low"] };
const sevChip = (s) => { const [c, i, l] = SEVERITY[s] || SEVERITY.low; return `<span class="chip ${c}"><span aria-hidden="true">${i}</span>${l}</span>`; };
const emptyState = (msg, action = "") => `<div class="empty">${esc(msg)}${action ? `<div style="margin-top:.75rem">${action}</div>` : ""}</div>`;
const alertBox = (kind, title, body, ic = kind === "warn" ? "alert" : "info") => `<div class="alert ${kind}">${icon(ic)}<div>${title ? `<strong>${esc(title)}</strong>` : ""}${esc(body)}</div></div>`;

async function getPlan() { try { return await api("/plans/current"); } catch (e) { if (e.status === 404) return null; throw e; } }
async function safe(p, fallback = null) { try { return await p; } catch { return fallback; } }

async function logRecipe(meal) {
  const r = await api("/logs/meal", { method: "POST", body: { items: [{ recipe_id: meal.recipe_id, servings: meal.portion_factor }], meal_slot: meal.slot } });
  if (r.safety) showSafety(r.safety); else toast(`Logged ${meal.slot}: ${meal.name}`);
  return r;
}

/* =========================================================== patient dashboard */
async function renderDashboard() {
  const hour = new Date().getHours();
  const greet = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  setPage(`${greet}, ${me.display_name.split(" ")[0]}`, new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" }),
    `<a class="btn" href="#/plan">${icon("plan", 16)} View plan</a><a class="btn primary" href="#/log">${icon("plus", 16)} Log a meal</a>`);
  const today = isoDate();
  const logsOn = !!me.consents.food_logs;
  const [plan, prog, fb, logs, events] = await Promise.all([
    getPlan(),
    logsOn ? safe(api("/progress?days=7")) : null,
    logsOn ? safe(api("/feedback/today")) : null,
    logsOn ? safe(api(`/logs?start=${today}&end=${today}`), []) : [],
    safe(api("/me/safety-events"), []),
  ]);
  const day = plan?.plan.days.find((d) => d.date === today);
  const mealLogs = (logs || []).filter((l) => l.kind === "meal");
  const loggedSlots = new Set(mealLogs.map((l) => l.meal_slot));
  const todayProg = prog?.days.at(-1);
  const water = todayProg?.water_glasses ?? 0;
  const veg = todayProg?.vegetable_servings_estimate ?? 0;
  const planned = day?.meals.length ?? 0;

  // ---- alerts
  const recentSupport = events.filter((e) => e.status === "open" && (Date.now() - new Date(e.created_at)) < 3 * 864e5 && e.category !== "symptom_report").slice(0, 1);
  const alerts = [
    ...recentSupport.map((e) => alertBox("info", "A message for you", e.response)),
    ...(plan?.plan.notices || []).slice(0, 2).map((n) => alertBox("warn", "", n.message)),
    ...(!logsOn ? [`<div class="alert info">${icon("info")}<div><strong>Meal logging is off</strong>Turn it on to track meals, water and progress. <button class="btn sm" id="enable-logs" style="margin-left:.5rem">Turn on logging</button></div></div>`] : []),
  ];

  // ---- KPI tiles
  const kpis = `
  <section class="kpis" aria-label="Today at a glance">
    <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("utensils", 16)}</span>Meals today</div>
      <div class="value">${mealLogs.length}<small>${planned ? ` of ${planned} planned` : " logged"}</small></div>
      <div class="sub">${planned ? `${[...loggedSlots].filter((s) => day.meals.some((m) => m.slot === s)).length} plan meals done` : "No plan for today"}</div></div>
    <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("leaf", 16)}</span>Vegetables today</div>
      <div class="value">≈ ${veg}<small> servings</small></div><div class="sub">Estimated from what you logged</div></div>
    <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("drop", 16)}</span>Water today</div>
      <div class="value">${water}<small> glasses</small></div>
      <div class="sub"><span>Tap to add a glass</span>${logsOn ? `<button class="btn sm" id="water-plus" aria-label="Add one glass of water">${icon("plus", 14)} 1</button>` : ""}</div></div>
    <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("activity", 16)}</span>This week</div>
      <div class="value">${prog ? prog.summary.days_with_logs : 0}<small> of 7 days logged</small></div>
      <div class="sub">${prog?.summary.average_adherence_estimate != null ? `Plan followed ≈ ${Math.round(prog.summary.average_adherence_estimate * 100)}%` : "Plan adherence appears once you log"}</div></div>
  </section>`;

  // ---- today's meals
  const mealsCard = `
  <section class="card">
    <div class="card-head"><div><h2>Today's meals</h2><p>${day ? "From your current plan. Mark meals as you eat them." : "Nothing planned for today."}</p></div>
      ${plan ? `<a class="btn sm" href="#/plan">Full week</a>` : ""}</div>
    ${day ? day.meals.map((m, i) => `
      <div class="meal-row">
        <span class="slot-tag">${esc(m.slot)}</span>
        <div><h3>${esc(m.name)}</h3><p>${m.prep_minutes} min · ${esc(m.portion_note)}${m.cost_estimate != null ? ` · ≈ PKR ${m.cost_estimate}` : ""}</p></div>
        ${loggedSlots.has(m.slot) ? `<span class="done-pill">${icon("check", 14)} Logged</span>` : logsOn ? `<button class="btn sm" data-eat="${i}">Mark eaten</button>` : ""}
      </div>`).join("") : emptyState(plan ? "Your plan doesn't cover today. Make a new 7-day plan." : "You don't have a meal plan yet.", `<button class="btn primary" id="make-plan">Make my 7-day plan</button>`)}
  </section>`;

  // ---- nutrient meters: logged today vs planned for today
  const loggedTotals = {};
  mealLogs.forEach((l) => Object.entries(l.nutrients_estimate || {}).forEach(([k, v]) => (loggedTotals[k] = (loggedTotals[k] || 0) + v)));
  const sodiumLimit = plan?.plan.hard_constraints?.per_day_max?.sodium_mg?.value;
  const meterKeys = NUTRIENTS.filter(([k]) => k !== "carbs_g" && (day ? k in day.totals_estimate : k in loggedTotals || k !== "kcal"));
  const meters = `
  <section class="card">
    <div class="card-head"><div><h2>Today so far vs your plan</h2><p>Estimates from logged meals. The marker shows today's planned amount.</p></div></div>
    ${!logsOn ? emptyState("Turn on meal logging to see this.") : `<div class="meters">${meterKeys.map(([k, label, unit]) => {
      const got = Math.round(loggedTotals[k] || 0);
      const target = day?.totals_estimate[k];
      const scale = target ? target * 1.5 : Math.max(got, 1);
      const w = Math.min(got / scale, 1) * 100;
      const tick = target ? (target / scale) * 100 : null;
      return `<div><div class="meter-top"><span>${label}</span><span>≈ ${got}${target ? ` / ${target}` : ""} ${unit}</span></div>
        <div class="meter-track" role="img" aria-label="${label}: about ${got} ${unit}${target ? ` of ${target} planned` : ""}">
          <div class="meter-fill" style="width:${w}%"></div>${tick != null ? `<div class="meter-tick" style="left:calc(${tick}% - 1px)"></div>` : ""}</div>
        ${k === "sodium_mg" && sodiumLimit ? `<div class="meter-note">Care-plan limit: ${sodiumLimit} mg per day</div>` : ""}</div>`;
    }).join("")}</div>`}
  </section>`;

  // ---- weekly chart + nudges
  const weekCard = `
  <section class="card">
    <div class="card-head"><div><h2>Meals logged, last 7 days</h2><p>Hover a day for details. Days without logs are marked.</p></div>
      <div class="seg" role="tablist"><button class="on" data-v="chart">Chart</button><button data-v="table">Table</button></div></div>
    <div id="week-body">${prog ? "" : emptyState(logsOn ? "No data yet." : "Turn on meal logging to see your week.")}</div>
  </section>`;
  const nudges = `
  <section class="card">
    <div class="card-head"><div><h2>Gentle nudges</h2><p>Small ideas based on today.</p></div></div>
    ${fb?.messages?.length ? `<ul class="nudges">${fb.messages.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>` : emptyState("Log a meal to get suggestions.")}
    ${logsOn ? `<form id="quick-log" class="row" style="margin-top:1rem">
      <select name="slot" aria-label="Meal" style="width:auto">${["breakfast", "lunch", "dinner", "snack"].map((s) => `<option value="${s}" ${defaultSlot() === s ? "selected" : ""}>${titleCase(s)}</option>`).join("")}</select>
      <input name="text" class="grow" placeholder="Quick log: e.g. 2 roti and chana" aria-label="What did you eat?">
      <button class="btn primary">Log</button></form>` : ""}
  </section>`;

  $("#content").innerHTML = `${alerts.length ? `<div style="display:grid;gap:.75rem">${alerts.join("")}</div>` : ""}${kpis}
    <div class="grid-2">${mealsCard}${meters}</div><div class="grid-2">${weekCard}${nudges}</div>`;

  if (prog) {
    const renderWeek = (v) => ($("#week-body").innerHTML = v === "chart" ? weekChart(prog.days) : weekTable(prog.days), v === "chart" && bindChart());
    renderWeek("chart");
    $$(".seg button").forEach((b) => (b.onclick = () => { $$(".seg button").forEach((x) => x.classList.toggle("on", x === b)); renderWeek(b.dataset.v); }));
  }
  $$("[data-eat]").forEach((b) => (b.onclick = async () => { b.disabled = true; try { await logRecipe(day.meals[+b.dataset.eat]); renderDashboard(); } catch (e) { toast(e.message); b.disabled = false; } }));
  $("#water-plus")?.addEventListener("click", async () => { await api("/logs/habit", { method: "POST", body: { habit_type: "water_glasses", value: 1 } }); toast("Added a glass of water"); renderDashboard(); });
  $("#make-plan")?.addEventListener("click", async (e) => { e.target.disabled = true; try { await api("/plans/generate", { method: "POST", body: { days: 7 } }); toast("Your 7-day plan is ready"); renderDashboard(); } catch (ex) { toast(ex.message); e.target.disabled = false; } });
  $("#enable-logs")?.addEventListener("click", async () => { await api("/me/consents/food_logs", { method: "PUT", body: { granted: true } }); me = await api("/me"); renderDashboard(); });
  $("#quick-log")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = e.target.text.value.trim(); if (!text) return;
    try {
      const r = await api("/logs/meal", { method: "POST", body: { text, meal_slot: e.target.slot.value } });
      await renderDashboard();
      if (r.safety) showSafety(r.safety); else toast(r.needs_confirmation ? "Logged. Some items were estimated; check them in Log & progress." : "Meal logged");
    } catch (ex) { toast(ex.message); }
  });
}

function defaultSlot() { const h = new Date().getHours(); return h < 11 ? "breakfast" : h < 16 ? "lunch" : h < 18 ? "snack" : "dinner"; }

/* single-series bar chart: meals logged per day */
function weekChart(days) {
  const W = 560, H = 210, L = 30, R = 8, T = 12, B = 30;
  const max = Math.max(4, ...days.map((d) => d.meals_logged), ...days.map((d) => d.planned_meals));
  const step = max > 6 ? 2 : 1;
  const yMax = Math.ceil(max / step) * step;
  const band = (W - L - R) / days.length, bw = Math.min(34, band * 0.52);
  const y = (v) => T + (H - T - B) * (1 - v / yMax);
  let g = "";
  for (let v = 0; v <= yMax; v += step) g += `<line class="${v ? "gridline" : "baseline"}" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="lbl" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  const cols = days.map((d, i) => {
    const cx = L + band * i + band / 2, x = cx - bw / 2, v = d.meals_logged, top = y(v), base = y(0), r = Math.min(4, (base - top) / 2);
    const bar = v ? `<path class="bar" d="M${x},${base} V${top + r} Q${x},${top} ${x + r},${top} H${x + bw - r} Q${x + bw},${top} ${x + bw},${top + r} V${base} Z"/>` : `<text class="nodata" x="${cx}" y="${base - 6}" text-anchor="middle">${d.missing_data ? "no logs" : "0"}</text>`;
    const tip = `<strong>${fmtDay(d.date)}</strong><br>${v} meal${v === 1 ? "" : "s"} logged${d.planned_meals ? ` of ${d.planned_meals} planned` : ""}${d.adherence_estimate != null ? `<br>Plan followed ≈ ${Math.round(d.adherence_estimate * 100)}%` : ""}${d.water_glasses != null ? `<br>Water: ${d.water_glasses} glasses` : ""}`;
    return `<g class="col" data-tip="${esc(tip)}" data-x="${cx}" data-y="${top}"><rect class="hit" x="${L + band * i}" y="${T}" width="${band}" height="${H - T - B}"/>${bar}
      <text class="lbl" x="${cx}" y="${H - 10}" text-anchor="middle">${fmtDay(d.date, { weekday: "short" })}</text></g>`;
  }).join("");
  return `<div class="chart chart-wrap"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Bar chart of meals logged on each of the last 7 days">${g}${cols}</svg><div class="tooltip" hidden></div></div>`;
}

function bindChart() {
  const wrap = $(".chart-wrap"); if (!wrap) return;
  const svg = $("svg", wrap), tip = $(".tooltip", wrap);
  $$(".col", svg).forEach((c) => {
    c.addEventListener("mouseenter", () => {
      const vb = svg.viewBox.baseVal, k = svg.clientWidth / vb.width;
      tip.innerHTML = c.dataset.tip; tip.hidden = false;
      tip.style.left = `${c.dataset.x * k}px`; tip.style.top = `${Math.max(+c.dataset.y * k, 40)}px`;
    });
    c.addEventListener("mouseleave", () => (tip.hidden = true));
  });
}

function weekTable(days) {
  return `<div class="table-wrap"><table><thead><tr><th>Day</th><th class="num">Meals</th><th class="num">Planned</th><th class="num">Plan followed</th><th class="num">Water</th></tr></thead><tbody>
    ${days.map((d) => `<tr><td>${fmtDay(d.date)}</td>${d.missing_data ? '<td colspan="4" class="num muted">No logs</td>' :
      `<td class="num">${d.meals_logged}</td><td class="num">${d.planned_meals || "–"}</td><td class="num">${d.adherence_estimate == null ? "–" : Math.round(d.adherence_estimate * 100) + "%"}</td><td class="num">${d.water_glasses ?? "–"}</td>`}</tr>`).join("")}
  </tbody></table></div>`;
}

/* =========================================================== meal plan */
let planDayIndex = 0;
async function renderPlan() {
  setPage("Meal plan", "Approved home-style recipes that fit your preferences and care plan.", `<button class="btn primary" id="btn-gen">${icon("plan", 16)} New 7-day plan</button>`);
  let plan = await getPlan();
  const draw = () => {
    if (!plan) { $("#content").innerHTML = `<div class="card">${emptyState("You don't have a plan yet. Make one, and we'll also build your shopping list.")}</div>`; return; }
    const p = plan.plan;
    const todayIdx = p.days.findIndex((d) => d.date === isoDate());
    if (planDayIndex >= p.days.length) planDayIndex = 0;
    const d = p.days[planDayIndex];
    $("#content").innerHTML = `
      ${p.notices.map((n) => alertBox("warn", "", n.message)).join("")}
      <section class="card"><div class="card-head"><div><h2>About this plan</h2><p>Checked against all your safety rules · ${plan.validation.checks} checks passed</p></div><span class="chip ok">${icon("shield", 13)} Verified</span></div>
        <p style="margin:0">${esc(plan.rationale)}</p></section>
      <div class="tabs" role="tablist">${p.days.map((x, i) => `<button class="tab ${i === planDayIndex ? "on" : ""}" data-i="${i}" role="tab" aria-selected="${i === planDayIndex}">${fmtDay(x.date, { weekday: "short" })}<small>${i === todayIdx ? "Today" : fmtDay(x.date, { day: "numeric", month: "short" })}</small></button>`).join("")}</div>
      ${d.meals.map((m) => `
        <section class="card meal-card">
          <div>
            <span class="slot-tag">${esc(m.slot)}</span>
            <h3>${esc(m.name)}</h3>
            <div class="muted small">${m.prep_minutes} min · ${esc(m.portion_note)}${m.cost_estimate != null ? ` · ≈ PKR ${m.cost_estimate}` : ""}</div>
            ${facts(m.nutrients_estimate)}
            ${m.why.length ? `<div class="why">${m.why.map(esc).join(" · ")}</div>` : ""}
            <details class="more"><summary>Ingredients & method</summary>
              <ul>${m.ingredients.map((i) => `<li>${esc(i.name)}: about ${i.approx_g} g</li>`).join("")}</ul>
              <ol>${m.steps.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>
              ${m.ingredient_swaps.map((s) => `<p class="small">Swap idea: ${esc(s.from)} → ${esc(s.to)}. ${esc(s.reason)}</p>`).join("")}
            </details>
          </div>
          <div class="alts">${m.substitutions.length ? `<span class="muted">Not in the mood? Swap for:</span>${m.substitutions.map((s) => `<button class="btn sm" data-slot="${m.slot}" data-recipe="${s.recipe_id}">${esc(s.name)}</button>`).join("")}` : ""}</div>
        </section>`).join("")}
      <section class="card"><div class="card-head"><div><h2>Day total (estimate)</h2></div>${d.cost_estimate != null ? `<strong>≈ PKR ${d.cost_estimate}</strong>` : ""}</div>${facts(d.totals_estimate)}
        <p class="muted small" style="margin:.5rem 0 0">${esc(p.uncertainty_note)}</p></section>`;
    $$(".tab").forEach((b) => (b.onclick = () => { planDayIndex = +b.dataset.i; draw(); }));
    $$("[data-recipe]").forEach((b) => (b.onclick = async () => {
      b.disabled = true;
      try { plan = await api(`/plans/${plan.id}/swap`, { method: "POST", body: { date: d.date, slot: b.dataset.slot, recipe_id: b.dataset.recipe } }); toast("Meal swapped"); draw(); }
      catch (e) { toast(e.message); b.disabled = false; }
    }));
  };
  if (plan) { const t = plan.plan.days.findIndex((d) => d.date === isoDate()); planDayIndex = t >= 0 ? t : 0; }
  draw();
  $("#btn-gen").onclick = async (e) => {
    e.currentTarget.disabled = true;
    try { plan = await api("/plans/generate", { method: "POST", body: { days: 7 } }); planDayIndex = 0; toast("New plan ready"); draw(); }
    catch (ex) { $("#content").insertAdjacentHTML("afterbegin", alertBox("warn", "We couldn't make a plan", ex.message)); }
    finally { $("#btn-gen").disabled = false; }
  };
}

/* =========================================================== shopping */
async function renderShopping() {
  setPage("Shopping list", "Everything for your current plan, grouped by aisle.", `<button class="btn" onclick="window.print()">Print</button>`);
  const plan = await getPlan();
  if (!plan) { $("#content").innerHTML = `<div class="card">${emptyState("Make a meal plan first.", '<a class="btn primary" href="#/plan">Go to meal plan</a>')}</div>`; return; }
  const s = await api(`/plans/${plan.id}/shopping-list`);
  $("#content").innerHTML = `
    <section class="kpis" style="grid-template-columns:repeat(3,minmax(0,1fr))">
      <div class="card kpi"><div class="label">Days covered</div><div class="value">${s.days}</div></div>
      <div class="card kpi"><div class="label">Items</div><div class="value">${s.groups.reduce((a, g) => a + g.items.length, 0)}</div></div>
      <div class="card kpi"><div class="label">Estimated cost</div><div class="value">${s.total_cost_estimate != null ? `<small>${s.currency} </small>${s.total_cost_estimate.toLocaleString()}` : "n/a"}</div></div>
    </section>
    <div class="grid-2e">${s.groups.map((g) => `
      <section class="card"><div class="card-head"><h2>${esc(titleCase(g.category))}</h2><span class="muted small">${g.items.length} items</span></div>
        <div class="table-wrap"><table><thead><tr><th>Item</th><th class="num">≈ Qty</th><th class="num">≈ PKR</th></tr></thead><tbody>
        ${g.items.map((i) => `<tr><td><label class="check"><input type="checkbox"><span>${esc(i.name)}${i.local_name ? ` <span class="muted" dir="rtl" lang="ur">${esc(i.local_name)}</span>` : ""}</span></label></td>
          <td class="num">${i.approx_quantity_g >= 1000 ? (i.approx_quantity_g / 1000).toFixed(1) + " kg" : i.approx_quantity_g + " g"}</td><td class="num">${i.cost_estimate ?? "–"}</td></tr>`).join("")}
        </tbody></table></div></section>`).join("")}</div>
    <p class="muted small">${esc(s.note)}</p>`;
}

/* =========================================================== log & progress */
async function renderLog() {
  setPage("Log & progress", "Log in your own words. We'll estimate and you can correct.");
  if (!me.consents.food_logs) {
    $("#content").innerHTML = `<div class="card">${emptyState("Meal logging is turned off.", '<button class="btn primary" id="on">Turn on logging</button>')}</div>`;
    $("#on").onclick = async () => { await api("/me/consents/food_logs", { method: "PUT", body: { granted: true } }); me = await api("/me"); renderLog(); };
    return;
  }
  const [logs, prog] = await Promise.all([api(`/logs?start=${isoDate(new Date(Date.now() - 6 * 864e5))}`), api("/progress?days=14")]);
  $("#content").innerHTML = `
    <section class="card"><div class="card-head"><div><h2>Log a meal</h2><p>Example: "1 plate chicken karahi and 2 roti"</p></div></div>
      <form id="log-form" class="row">
        <select name="slot" style="width:auto" aria-label="Meal">${["breakfast", "lunch", "dinner", "snack"].map((s) => `<option value="${s}" ${defaultSlot() === s ? "selected" : ""}>${titleCase(s)}</option>`).join("")}</select>
        <input name="text" class="grow" placeholder="What did you eat?" aria-label="What did you eat?" maxlength="1000">
        <button class="btn primary">Log meal</button>
        <button type="button" class="btn" id="water">${icon("drop", 16)} +1 water</button>
      </form><div id="log-result"></div></section>
    <div class="grid-2">
      <section class="card"><div class="card-head"><div><h2>Recent entries</h2><p>Last 7 days</p></div></div>
        ${logs.length ? `<div class="table-wrap"><table><thead><tr><th>When</th><th>What</th><th class="num"></th></tr></thead><tbody>
          ${logs.map((l) => `<tr><td>${fmtDay(l.logged_for, { weekday: "short", day: "numeric" })}<br><span class="muted small">${esc(l.kind === "meal" ? titleCase(l.meal_slot || "meal") : titleCase(l.habit_type))}</span></td>
            <td>${l.kind === "meal" ? (l.items.map((i) => esc(i.name) + (i.servings !== 1 ? ` ×${i.servings}` : "")).join(", ") || `<span class="muted">${esc(l.raw_text)}</span>`) : `${l.habit_value}`}
              ${l.needs_confirmation ? `<div class="estimate">Estimated, please check</div>` : l.corrected ? `<div class="muted small">Corrected</div>` : ""}</td>
            <td class="num"><button class="btn sm ghost" data-del="${l.id}" aria-label="Delete entry">Delete</button></td></tr>`).join("")}
        </tbody></table></div>` : emptyState("Nothing logged yet this week.")}</section>
      <section class="card"><div class="card-head"><div><h2>Last 14 days</h2><p>${esc(prog.disclaimer)}</p></div></div>
        <div class="table-wrap"><table><thead><tr><th>Day</th><th class="num">Meals</th><th class="num">Veg</th><th class="num">Water</th><th class="num">Plan</th></tr></thead><tbody>
        ${prog.days.slice().reverse().map((d) => `<tr><td>${fmtDay(d.date)}</td>${d.missing_data ? '<td colspan="4" class="num muted">No logs</td>' :
          `<td class="num">${d.meals_logged}</td><td class="num">${d.vegetable_servings_estimate ?? "–"}</td><td class="num">${d.water_glasses ?? "–"}</td><td class="num">${d.adherence_estimate == null ? "–" : Math.round(d.adherence_estimate * 100) + "%"}</td>`}</tr>`).join("")}
        </tbody></table></div></section>
    </div>`;
  $("#log-form").onsubmit = async (e) => {
    e.preventDefault();
    const text = e.target.text.value.trim(); if (!text) return;
    try {
      const r = await api("/logs/meal", { method: "POST", body: { text, meal_slot: e.target.slot.value } });
      await renderLog();
      if (r.safety) showSafety(r.safety);
      $("#log-result").innerHTML = `<div style="margin-top:.9rem">${alertBox(r.needs_confirmation ? "warn" : "info", "Logged",
        (r.items.map((i) => `${i.name} (×${i.servings}${i.confidence < 0.85 ? ", estimated" : ""})`).join(", ") || "Nothing recognised") +
        (r.unrecognized.length ? `. Not recognised: ${r.unrecognized.join(", ")}` : "") + (r.confirmation_hint ? `. ${r.confirmation_hint.replace(/\(PATCH.*\)/, "")}` : ""))}</div>`;
    } catch (ex) { toast(ex.message); }
  };
  $("#water").onclick = async () => { await api("/logs/habit", { method: "POST", body: { habit_type: "water_glasses", value: 1 } }); toast("Added a glass of water"); renderLog(); };
  $$("[data-del]").forEach((b) => (b.onclick = async () => { if (!confirm("Delete this entry?")) return; await api(`/logs/${b.dataset.del}`, { method: "DELETE" }); renderLog(); }));
}

/* =========================================================== learn */
async function renderLearn() {
  setPage("Learn", "Answers come only from approved nutrition education, with sources.");
  const topics = await api("/education/topics");
  $("#content").innerHTML = `
    <section class="card"><form id="ask" class="row"><input name="q" class="grow" placeholder="e.g. How can I reduce salt in my cooking?" aria-label="Your question" maxlength="1000"><button class="btn primary">Ask</button></form>
      <div id="answer" style="margin-top:1rem"></div></section>
    <section class="card"><div class="card-head"><h2>Topics</h2></div>
      <div class="chips-list">${topics.map((t) => `<button class="btn sm" data-topic="${esc(t.title)}">${esc(t.title)}</button>`).join("")}</div>
      <p class="muted small" style="margin:.9rem 0 0">General education, not personal medical advice. Your clinician or dietitian knows your situation best.</p></section>`;
  const ask = async (q) => {
    $("#answer").innerHTML = '<div class="skeleton" style="height:60px"></div>';
    try {
      const r = await api("/education/ask", { method: "POST", body: { question: q } });
      showSafety(r.safety);
      $("#answer").innerHTML = r.answer ? `<p class="answer">${esc(r.answer)}</p>${r.citations.map((c) => `<p class="cite">[${c.ref}] ${esc(c.title)}, ${esc(c.section)}. Source: ${esc(c.source)}${c.source_url ? ` · <a href="${esc(c.source_url)}" target="_blank" rel="noopener">link</a>` : ""}</p>`).join("")}` : "";
    } catch (e) { $("#answer").innerHTML = alertBox("warn", "", e.message); }
  };
  $("#ask").onsubmit = (e) => { e.preventDefault(); const q = e.target.q.value.trim(); if (q.length >= 3) ask(q); };
  $$("[data-topic]").forEach((b) => (b.onclick = () => { $("#ask").q.value = b.dataset.topic; ask(b.dataset.topic); }));
}

/* =========================================================== profile, setup & privacy */
async function renderProfile(isSetup) {
  setPage(isSetup ? "Set up your profile" : "Profile & privacy", isSetup ? "Tell us how you eat. You can change this any time." : "Your preferences, health details and data choices.");
  const [profile, allergies] = await Promise.all([safe(api("/me/profile")), me.consents.health_context ? safe(api("/me/allergies"), []) : null]);
  const p = profile || {};
  const has = (k, v) => (p[k] || (k === "cooking_equipment" ? ["stove"] : k === "meal_slots" ? ["breakfast", "lunch", "dinner", "snack"] : [])).includes(v);
  const cb = (name, value, label) => `<label class="check"><input type="checkbox" name="${name}" value="${value}" ${has(name, value) ? "checked" : ""}><span>${label}</span></label>`;
  $("#content").innerHTML = `
    ${isSetup ? '<div class="steps" aria-label="Step 2 of 2"><span class="on"></span><span class="on"></span></div>' : ""}
    <form id="profile-form" class="card form-card">
      <div class="card-head"><div><h2>Eating preferences</h2><p>Used to personalise your meal ideas.</p></div></div>
      <div class="grid-form">
        <label class="field">Diet pattern<select name="diet_pattern">${[["omnivore", "I eat everything"], ["vegetarian", "Vegetarian (eggs & dairy OK)"], ["lacto_vegetarian", "Vegetarian (no eggs)"], ["pescatarian", "Pescatarian"], ["vegan", "Vegan"]].map(([v, l]) => `<option value="${v}" ${p.diet_pattern === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label class="field">Age group<select name="age_band"><option value="">Prefer not to say</option>${[["18_39", "18–39"], ["40_64", "40–64"], ["65_plus", "65+"], ["under_18", "Under 18"]].map(([v, l]) => `<option value="${v}" ${p.age_band === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label class="field">Daily food budget (PKR) <input name="budget_per_day" type="number" min="1" value="${p.budget_per_day ?? ""}" placeholder="e.g. 900"></label>
        <label class="field">Max cooking time per meal (minutes)<input name="max_prep_minutes" type="number" min="5" max="240" value="${p.max_prep_minutes ?? ""}" placeholder="e.g. 40"></label>
        <div class="field wide">Religious or cultural preferences <span class="hint">Optional</span><div class="checks">${cb("religious_preferences", "halal", "Halal")}${cb("religious_preferences", "no_beef", "No beef")}${cb("religious_preferences", "no_pork", "No pork")}</div></div>
        <div class="field wide">Meals to plan<div class="checks">${["breakfast", "lunch", "dinner", "snack"].map((s) => cb("meal_slots", s, titleCase(s))).join("")}</div></div>
        <div class="field wide">Kitchen equipment<div class="checks">${cb("cooking_equipment", "stove", "Stove")}${cb("cooking_equipment", "oven", "Oven")}${cb("cooking_equipment", "pressure_cooker", "Pressure cooker")}${cb("cooking_equipment", "microwave", "Microwave")}</div></div>
        <div class="field wide">Goals<div class="checks">${[["more_vegetables", "More vegetables"], ["more_fiber", "More fiber"], ["more_protein", "More protein"], ["reduce_sodium", "Less salt"], ["reduce_added_sugar", "Less added sugar"], ["budget_friendly", "Budget friendly"], ["regular_meals", "Regular meal times"]].map(([v, l]) => cb("goals", v, l)).join("")}</div></div>
        <label class="field wide">Foods I don't eat <span class="hint">Comma separated. Treated as strict exclusions.</span><input name="excluded_ingredients" value="${esc((p.excluded_ingredients || []).join(", "))}" placeholder="e.g. beef, okra"></label>
        <label class="field wide">Foods I'd rather avoid <span class="hint">Comma separated. We'll suggest them less.</span><input name="disliked_foods" value="${esc((p.disliked_foods || []).join(", "))}" placeholder="e.g. lauki"></label>
        <label class="check wide"><input type="checkbox" name="hide_calorie_numbers" ${p.hide_calorie_numbers ? "checked" : ""}><span>Don't show me calorie numbers</span></label>
      </div>
      <div class="err" id="profile-err"></div>
      <div class="row"><button class="btn primary">${isSetup ? "Save and continue" : "Save preferences"}</button></div>
    </form>

    <section class="card"><div class="card-head"><div><h2>Allergies & intolerances</h2><p>Always strict rules: meals containing these are never suggested.</p></div></div>
      ${allergies === null ? emptyState("Health details are off. Turn on health-context consent below to add allergies.") : `
      <form id="allergy-form" class="row">
        <input name="allergen" class="grow" placeholder="e.g. peanut, milk, gluten" aria-label="Allergen">
        <select name="kind" style="width:auto" aria-label="Type"><option value="allergy">Allergy</option><option value="intolerance">Intolerance</option></select>
        <select name="severity" style="width:auto" aria-label="Severity"><option>mild</option><option selected>moderate</option><option>severe</option><option>anaphylaxis</option></select>
        <button class="btn">Add</button></form>
      <div class="chips-list" style="margin-top:.9rem">${allergies.length ? allergies.map((a) => `<span class="chip neutral">${esc(a.allergen)} · ${esc(a.severity)}<button class="btn ghost sm" data-del-allergy="${a.id}" aria-label="Remove ${esc(a.allergen)}" style="padding:0 .2rem">×</button></span>`).join("") : '<span class="muted small">None added</span>'}</div>`}
    </section>

    ${isSetup ? "" : `<section class="card"><div class="card-head"><div><h2>Privacy & consent</h2><p>Change what we may use at any time.</p></div></div>
      <div style="display:grid;gap:.7rem">${Object.entries((await getNotice()).consent_scopes).filter(([s]) => s !== "images").map(([s, text]) =>
        `<label class="check"><input type="checkbox" data-consent="${s}" ${me.consents[s] ? "checked" : ""} ${["terms_and_limits", "profile_processing"].includes(s) ? "disabled" : ""}><span>${esc(text)}${["terms_and_limits", "profile_processing"].includes(s) ? " <em>Required for the app</em>" : ""}</span></label>`).join("")}</div>
      <div class="row" style="margin-top:1.1rem"><button class="btn" id="export">Download my data</button><button class="btn" id="delete" style="color:var(--crit)">Delete my account</button></div>
    </section>`}`;

  $("#profile-form").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target;
    const checks = (n) => $$(`[name=${n}]:checked`, f).map((x) => x.value);
    const list = (n) => f[n].value.split(",").map((s) => s.trim()).filter(Boolean);
    const body = {
      diet_pattern: f.diet_pattern.value, age_band: f.age_band.value || null, religious_preferences: checks("religious_preferences"),
      budget_per_day: f.budget_per_day.value ? Number(f.budget_per_day.value) : null, max_prep_minutes: f.max_prep_minutes.value ? Number(f.max_prep_minutes.value) : null,
      cooking_equipment: checks("cooking_equipment"), meal_slots: checks("meal_slots"), goals: checks("goals"),
      excluded_ingredients: list("excluded_ingredients"), disliked_foods: list("disliked_foods"),
      hide_calorie_numbers: f.hide_calorie_numbers.checked, liked_cuisines: ["pakistani"],
    };
    if (!body.meal_slots.length) return ($("#profile-err").textContent = "Choose at least one meal to plan.");
    try {
      const r = await api("/me/profile", { method: "PUT", body });
      me = await api("/me");
      if (r.warnings.length) toast(r.warnings.join(" "));
      if (isSetup) {
        try { await api("/plans/generate", { method: "POST", body: { days: 7 } }); } catch { /* dashboard explains */ }
        toast("All set. Here's your dashboard."); location.hash = "#/dashboard";
      } else toast("Preferences saved");
    } catch (ex) { $("#profile-err").textContent = ex.message; }
  };
  $("#allergy-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target; if (!f.allergen.value.trim()) return;
    try {
      const r = await api("/me/allergies", { method: "POST", body: { allergen: f.allergen.value.trim(), kind: f.kind.value, severity: f.severity.value } });
      if (r.warning || r.advice) toast(r.warning || r.advice);
      renderProfile(isSetup);
    } catch (ex) { toast(ex.message); }
  });
  $$("[data-del-allergy]").forEach((b) => (b.onclick = async () => { await api(`/me/allergies/${b.dataset.delAllergy}`, { method: "DELETE" }); renderProfile(isSetup); }));
  $$("[data-consent]").forEach((c) => (c.onchange = async () => {
    await api(`/me/consents/${c.dataset.consent}`, { method: "PUT", body: { granted: c.checked } });
    me = await api("/me"); toast(c.checked ? "Consent granted" : "Consent withdrawn");
  }));
  $("#export")?.addEventListener("click", async () => {
    const data = await api("/me/export");
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" })), download: "nutricare-my-data.json" });
    a.click(); URL.revokeObjectURL(a.href);
  });
  $("#delete")?.addEventListener("click", async () => {
    if (!confirm("This permanently deletes your account, plans and logs. Continue?")) return;
    await api("/me", { method: "DELETE" }); toast("Your account has been deleted"); signOutLocal();
  });
}

/* =========================================================== clinician dashboard */
async function renderClinician() {
  setPage("Clinical overview", "Patients who have shared their data with you.", `<a class="btn" href="#/settings">${icon("user", 16)} My care-team ID</a>`);
  const [patients, events, queue] = await Promise.all([api("/clinician/patients"), api("/clinician/safety-events?status=open"), api("/clinician/review-queue")]);
  const critical = events.filter((e) => e.severity === "critical").length;
  $("#content").innerHTML = `
    <section class="kpis">
      <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("users", 16)}</span>Linked patients</div><div class="value">${patients.length}</div></div>
      <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("shield", 16)}</span>Open safety events</div><div class="value">${events.length}</div><div class="sub">${critical ? sevChip("critical") + ` ${critical} critical` : "None critical"}</div></div>
      <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("clipboard", 16)}</span>Awaiting your review</div><div class="value">${queue.length}</div><div class="sub">Patient-reported constraints</div></div>
      <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("activity", 16)}</span>Supported pathways</div><div class="value" style="font-size:1.05rem;padding-top:.45rem">Type 2 diabetes<br>Hypertension</div></div>
    </section>
    <section class="card"><div class="card-head"><div><h2>Safety queue</h2><p>Open events, most recent first</p></div></div>
      ${events.length ? `<div class="table-wrap"><table><thead><tr><th>Severity</th><th>Patient</th><th>Category</th><th>Context</th><th>When</th><th></th></tr></thead><tbody>
      ${events.map((e) => `<tr><td>${sevChip(e.severity)}</td><td>${esc(e.patient_name)}</td><td>${esc(titleCase(e.category))}<div class="muted small">${esc(e.rule_id)} · ${esc(titleCase(e.escalation_path))}</div></td>
        <td class="small">${esc(e.trigger_excerpt || "")}</td><td class="small">${new Date(e.created_at).toLocaleString()}</td><td class="num"><button class="btn sm" data-resolve="${e.id}">Resolve</button></td></tr>`).join("")}
      </tbody></table></div>` : emptyState("No open safety events.")}</section>
    <section class="card"><div class="card-head"><div><h2>Constraints awaiting review</h2><p>Restrictions already apply. Targets apply only after you approve them.</p></div></div>
      ${queue.length ? `<div class="table-wrap"><table><thead><tr><th>Patient</th><th>Constraint</th><th>Source</th><th>Note</th><th></th></tr></thead><tbody>
      ${queue.map((c) => `<tr><td>${esc(c.patient_name)}</td><td><strong>${esc(titleCase(c.kind))}</strong><div class="small muted">${esc(Object.entries(c.params).map(([k, v]) => `${k}: ${v}`).join(", "))}</div></td>
        <td>${esc(titleCase(c.source))}</td><td class="small">${esc(c.rationale || "")}</td>
        <td class="num" style="white-space:nowrap"><button class="btn sm primary" data-review="${c.id}" data-d="approve">Approve</button> <button class="btn sm" data-review="${c.id}" data-d="reject">Reject</button></td></tr>`).join("")}
      </tbody></table></div>` : emptyState("Nothing to review.")}</section>
    <section class="card"><div class="card-head"><div><h2>Patients</h2></div></div>
      ${patients.length ? `<div class="table-wrap"><table><thead><tr><th>Name</th><th class="num">Open events</th><th class="num">Awaiting review</th><th></th></tr></thead><tbody>
      ${patients.map((p) => `<tr><td>${esc(p.display_name)}</td><td class="num">${p.open_safety_events}</td><td class="num">${p.constraints_awaiting_review}</td><td class="num"><button class="btn sm" data-view="${p.patient_id}">View summary</button></td></tr>`).join("")}
      </tbody></table></div>` : emptyState("No patients have linked you yet. Patients add you from their care team using your user ID: " + me.id)}</section>
    <div id="patient-detail"></div>`;
  $$("[data-resolve]").forEach((b) => (b.onclick = async () => {
    const note = prompt("Resolution note (e.g. 'Called patient, advised GP visit')"); if (!note) return;
    await api(`/clinician/safety-events/${b.dataset.resolve}/resolve`, { method: "POST", body: { note } }); toast("Event resolved"); renderClinician();
  }));
  $$("[data-review]").forEach((b) => (b.onclick = async () => {
    await api(`/clinician/constraints/${b.dataset.review}/review`, { method: "POST", body: { decision: b.dataset.d } }); toast(`Constraint ${b.dataset.d}d`); renderClinician();
  }));
  $$("[data-view]").forEach((b) => (b.onclick = async () => {
    const s = await api(`/clinician/patients/${b.dataset.view}/summary?days=14`);
    const sum = s.progress?.summary;
    $("#patient-detail").innerHTML = `<section class="card"><div class="card-head"><div><h2>${esc(s.display_name)}</h2><p>Last 14 days · data shared with consent</p></div>${s.profile?.ed_risk_flag ? sevChip("high").replace("High", "Eating-disorder support mode") : ""}</div>
      <div class="detail-grid">
        <div><h3>Profile</h3><div class="small">${s.profile ? `${esc(titleCase(s.profile.diet_pattern))}${s.profile.age_band ? " · " + esc(s.profile.age_band.replace("_", "–")) : ""}<br>Goals: ${esc((s.profile.goals || []).map(titleCase).join(", ") || "–")}` : "No profile"}</div></div>
        <div><h3>Allergies</h3><div class="small">${(s.allergies || []).map((a) => `${esc(a.allergen)} (${esc(a.severity)})`).join(", ") || "None recorded"}</div></div>
        <div><h3>Conditions</h3><div class="small">${(s.conditions || []).map((c) => esc(titleCase(c.code))).join(", ") || "None recorded"}</div></div>
        <div><h3>Logging</h3><div class="small">${sum ? `${sum.days_with_logs} of 14 days · plan followed ${sum.average_adherence_estimate == null ? "n/a" : "≈ " + Math.round(sum.average_adherence_estimate * 100) + "%"}` : "Logging not shared"}</div></div>
      </div>
      <h3 style="margin:1.1rem 0 .5rem;font-size:.9rem">Constraints</h3>
      ${(s.constraints || []).length ? `<div class="table-wrap"><table><thead><tr><th>Constraint</th><th>Status</th><th>Source</th><th class="num">Version</th></tr></thead><tbody>${s.constraints.map((c) => `<tr><td>${esc(titleCase(c.kind))} <span class="muted small">${esc(Object.values(c.params).join(" "))}</span></td><td><span class="chip ${c.status === "approved" ? "ok" : "neutral"}">${esc(titleCase(c.status))}</span></td><td>${esc(titleCase(c.source))}</td><td class="num">v${c.version}</td></tr>`).join("")}</tbody></table></div>` : emptyState("No constraints yet.")}
      <form id="constraint-form" class="card-inset">
        <h3 style="font-size:.9rem;margin:0 0 .6rem">Add a clinical limit</h3>
        <div class="grid-form">
          <label class="field">Type<select name="kind"><option value="max_per_day">Maximum per day</option><option value="max_per_meal">Maximum per meal</option><option value="min_per_day">Minimum per day</option></select></label>
          <label class="field">Nutrient<select name="nutrient">${NUTRIENT_FIELDS.map(([k, l]) => `<option value="${k}" ${k === "sodium_mg" ? "selected" : ""}>${l}</option>`).join("")}</select></label>
          <label class="field">Value<input name="value" type="number" min="0.1" step="any" required placeholder="e.g. 2000"></label>
          <label class="field wide">Rationale<input name="rationale" maxlength="1000" placeholder="e.g. Hypertension, per clinic protocol"></label>
        </div>
        <div class="err" id="constraint-err" role="alert"></div>
        <div class="row"><button class="btn primary">Add limit</button><span class="hint">Applies to future plans immediately and is recorded in the audit log.</span></div>
      </form>
      </section>`;
    $("#constraint-form").onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target;
      try {
        await api(`/clinician/patients/${b.dataset.view}/constraints`, { method: "POST", body: { kind: f.kind.value, params: { nutrient: f.nutrient.value, value: Number(f.value.value) }, rationale: f.rationale.value.trim() || null } });
        toast("Limit added"); b.click();
      } catch (ex) { $("#constraint-err").textContent = ex.message; }
    };
    $("#patient-detail").scrollIntoView({ behavior: "smooth" });
  }));
}

/* =========================================================== account & security (every role) */
const fmtWhen = (iso) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "Never");

async function renderSettings() {
  setPage("Account & security", "Your sign-in details, password and active sessions.");
  const sessions = await api("/auth/sessions");
  $("#content").innerHTML = `
    <div class="grid-2e">
      <section class="card"><div class="card-head"><div><h2>Account</h2><p>Details used to identify you in NutriCare AI.</p></div><span class="chip ok">${icon("shield", 13)} ${esc(me.role_label)}</span></div>
        <dl class="dl">
          <dt>Name</dt><dd>${esc(me.display_name)}</dd>
          <dt>Email</dt><dd>${esc(me.email || "Not set (API token account)")}</dd>
          <dt>Last sign-in</dt><dd>${fmtWhen(me.last_login_at)}</dd>
          <dt>Your ID</dt><dd><code class="copy" title="Click to copy" id="my-id">${esc(me.id)}</code>${["clinician", "caregiver"].includes(me.role) ? `<div class="hint">Patients add you to their care team with this ID.</div>` : ""}</dd>
        </dl>
        <h3 class="sub-h">Your permissions</h3>
        <div class="chips-list">${me.permissions.map((p) => `<span class="chip neutral">${esc(p)}</span>`).join("")}</div>
      </section>
      <section class="card"><div class="card-head"><div><h2>Change password</h2><p>Other devices are signed out when you change it.</p></div></div>
        <form id="pw-form" class="form-grid" novalidate>
          <label class="field">Current password<div class="pw-wrap"><input name="current" type="password" autocomplete="current-password" required><button type="button" class="btn ghost sm pw-toggle">Show</button></div></label>
          ${strengthField("next", "New password")}
          <label class="field">Confirm new password<input name="confirm" type="password" autocomplete="new-password" required></label>
          <div class="err" id="pw-err" role="alert"></div>
          <div class="row"><button class="btn primary">Update password</button></div>
        </form>
      </section>
    </div>
    <section class="card"><div class="card-head"><div><h2>Active sessions</h2><p>Each sign-in creates a session that expires after 14 days.</p></div>
      <button class="btn" id="logout-all">Sign out everywhere</button></div>
      ${sessions.length ? `<div class="table-wrap"><table><thead><tr><th>Signed in</th><th>Expires</th></tr></thead><tbody>
      ${sessions.map((s) => `<tr><td>${fmtWhen(s.created_at)}</td><td>${fmtWhen(s.expires_at)}</td></tr>`).join("")}</tbody></table></div>` : emptyState("You're signed in with an API token, which has no sessions.")}
    </section>`;
  bindPwToggles();
  const f = $("#pw-form");
  bindStrength(f, "next");
  $("#my-id").onclick = () => navigator.clipboard?.writeText(me.id).then(() => toast("ID copied"));
  f.onsubmit = async (e) => {
    e.preventDefault();
    const err = $("#pw-err"); err.textContent = "";
    if (scorePassword(f.next.value) < 2 || f.next.value.length < 8) return (err.textContent = "Use at least 8 characters, mixing letters with numbers or symbols.");
    if (f.next.value !== f.confirm.value) return (err.textContent = "New passwords don't match.");
    try {
      const r = await api("/auth/change-password", { method: "POST", body: { current_password: f.current.value, new_password: f.next.value } });
      f.reset(); toast(`Password updated. ${r.other_sessions_ended} other session${r.other_sessions_ended === 1 ? "" : "s"} signed out.`); renderSettings();
    } catch (ex) { err.textContent = ex.message; }
  };
  $("#logout-all").onclick = async () => {
    if (!confirm("Sign out of NutriCare AI on every device, including this one?")) return;
    await api("/auth/logout-all", { method: "POST" });
    signOutLocal("You've been signed out on all devices.");
  };
}

/* =========================================================== patient: care team */
async function renderCareTeam() {
  setPage("Care team", "Choose who can support you. You can remove access at any time.");
  const [team, n] = await Promise.all([api("/me/care-team"), getNotice()]);
  const consentFor = { clinician: "clinician_sharing", caregiver: "caregiver_sharing" };
  $("#content").innerHTML = `
    <div class="grid-2">
      <section class="card"><div class="card-head"><div><h2>People who can see your information</h2><p>Access also depends on your sharing consents.</p></div></div>
        ${team.length ? `<div class="table-wrap"><table><thead><tr><th>Name</th><th>Role</th><th>Can</th><th></th></tr></thead><tbody>
        ${team.map((m) => `<tr><td>${esc(m.display_name || "Unknown")}</td><td>${esc(titleCase(m.role))}</td><td class="small">${m.scopes.map((s) => esc(titleCase(s))).join(", ")}</td>
          <td class="num"><button class="btn sm" data-unlink="${m.member_id}">Remove</button></td></tr>`).join("")}</tbody></table></div>` : emptyState("You haven't added anyone yet.")}
      </section>
      <section class="card"><div class="card-head"><div><h2>Add a clinician or caregiver</h2><p>Ask them for the ID shown on their Account page.</p></div></div>
        <form id="link-form" class="form-grid">
          <label class="field">Role<select name="role"><option value="clinician">Clinician (dietitian or doctor)</option><option value="caregiver">Caregiver (family or carer)</option></select></label>
          <label class="field">Their NutriCare ID<input name="member_id" required placeholder="e.g. 3f2c…" autocomplete="off"></label>
          <div class="hint" id="link-hint"></div>
          <div class="err" id="link-err" role="alert"></div>
          <div class="row"><button class="btn primary">Add to care team</button></div>
        </form>
      </section>
    </div>`;
  const f = $("#link-form");
  const hint = () => {
    const scope = consentFor[f.role.value];
    $("#link-hint").innerHTML = me.consents[scope] ? `${icon("check", 14)} You've consented to: ${esc(n.consent_scopes[scope])}`
      : `${icon("info", 14)} This needs your consent: "${esc(n.consent_scopes[scope])}". <a href="#/profile">Turn it on in Profile & privacy</a>.`;
  };
  f.role.onchange = hint; hint();
  f.onsubmit = async (e) => {
    e.preventDefault();
    try {
      const r = await api("/me/care-team", { method: "POST", body: { role: f.role.value, member_id: f.member_id.value.trim() } });
      toast(`${r.display_name} added to your care team`); renderCareTeam();
    } catch (ex) { $("#link-err").textContent = ex.message; }
  };
  $$("[data-unlink]").forEach((b) => (b.onclick = async () => {
    if (!confirm("Remove this person's access to your information?")) return;
    await api(`/me/care-team/${b.dataset.unlink}`, { method: "DELETE" }); toast("Access removed"); renderCareTeam();
  }));
}

/* =========================================================== caregiver */
let cgPatient = null;
async function renderCaregiver() {
  setPage("My patients", "Plan meals and shop for the people who have linked you.");
  const patients = await api("/caregiver/patients");
  if (!patients.length) {
    $("#content").innerHTML = `<section class="card">${emptyState(`No one has linked you yet. Share your ID with the person you care for: ${me.id}`, '<a class="btn" href="#/settings">View my ID</a>')}</section>`;
    return;
  }
  if (!patients.some((p) => p.patient_id === cgPatient)) cgPatient = patients[0].patient_id;
  const plan = await safe(api(`/caregiver/patients/${cgPatient}/plans/current`));
  const sl = plan?.shopping_list;
  $("#content").innerHTML = `
    <section class="card"><div class="row">
      <label class="field grow" style="max-width:360px">Patient<select id="cg-select">${patients.map((p) => `<option value="${p.patient_id}" ${p.patient_id === cgPatient ? "selected" : ""}>${esc(p.display_name)}</option>`).join("")}</select></label>
      <button class="btn primary" id="cg-gen" style="margin-left:auto">${icon("plan", 16)} ${plan ? "Make a new 7-day plan" : "Make a 7-day plan"}</button></div>
      <p class="hint" style="margin:.6rem 0 0">Plans use the patient's own allergies and clinician limits. Caregivers can't see or change health details.</p></section>
    ${plan ? `<section class="card"><div class="card-head"><div><h2>Meal plan</h2><p>${fmtDay(plan.plan.days[0].date)} to ${fmtDay(plan.plan.days.at(-1).date)}</p></div><span class="chip ok">${icon("shield", 13)} Safety-checked</span></div>
      <div class="table-wrap"><table class="plan-grid"><thead><tr><th>Day</th>${[...new Set(plan.plan.days.flatMap((d) => d.meals.map((m) => m.slot)))].map((s) => `<th>${esc(titleCase(s))}</th>`).join("")}</tr></thead><tbody>
      ${plan.plan.days.map((d) => `<tr><td><strong>${fmtDay(d.date)}</strong></td>${d.meals.map((m) => `<td>${esc(m.name)}<div class="muted small">${m.prep_minutes} min</div></td>`).join("")}</tr>`).join("")}
      </tbody></table></div></section>
    ${sl ? `<section class="card"><div class="card-head"><div><h2>Shopping list</h2><p>${sl.days} days${sl.total_cost_estimate != null ? ` · about ${esc(sl.currency)} ${sl.total_cost_estimate.toLocaleString()}` : ""}</p></div><button class="btn" onclick="window.print()">Print</button></div>
      <div class="shop-cols">${sl.groups.map((g) => `<div><h3 class="sub-h">${esc(titleCase(g.category))}</h3><ul class="plain">${g.items.map((i) => `<li><label class="check"><input type="checkbox"><span>${esc(i.name)} <span class="muted small">≈ ${i.approx_quantity_g >= 1000 ? (i.approx_quantity_g / 1000).toFixed(1) + " kg" : i.approx_quantity_g + " g"}</span></span></label></li>`).join("")}</ul></div>`).join("")}</div></section>` : ""}`
    : `<section class="card">${emptyState("No active plan for this person yet.")}</section>`}`;
  $("#cg-select").onchange = (e) => { cgPatient = e.target.value; renderCaregiver(); };
  $("#cg-gen").onclick = async (e) => {
    e.currentTarget.disabled = true;
    try { await api(`/caregiver/patients/${cgPatient}/plans/generate`, { method: "POST", body: { days: 7 } }); toast("New plan ready"); renderCaregiver(); }
    catch (ex) { toast(ex.message); e.currentTarget.disabled = false; }
  };
}

/* =========================================================== curator: catalog */
const NUTRIENT_FIELDS = [["kcal", "Energy (kcal)"], ["protein_g", "Protein (g)"], ["carbs_g", "Carbohydrate (g)"], ["fat_g", "Fat (g)"], ["fiber_g", "Fiber (g)"], ["sugar_g", "Sugar (g)"], ["sodium_mg", "Sodium (mg)"], ["potassium_mg", "Potassium (mg)"]];
const STATUS_CHIP = { approved: ["ok", "✓", "Approved"], draft: ["medium", "●", "Draft"], retired: ["neutral", "–", "Retired"] };
const statusChip = (s) => { const [c, i, l] = STATUS_CHIP[s] || STATUS_CHIP.draft; return `<span class="chip ${c}"><span aria-hidden="true">${i}</span>${l}</span>`; };
let catState = { tab: "foods", q: "", status: "" };

async function renderCatalog() {
  const writer = can("catalog:write"), approver = can("catalog:approve");
  setPage("Food catalog", "Versioned foods and recipes. Edits start as drafts; a different curator approves them.",
    writer ? `<button class="btn primary" id="new-food">${icon("plus", 16)} New food</button>` : "");
  const [foods, recipes] = await Promise.all([api("/catalog/foods?include_drafts=true"), api("/catalog/recipes")]);
  const counts = foods.reduce((a, f) => ((a[f.status] = (a[f.status] || 0) + 1), a), {});
  const q = catState.q.toLowerCase();
  const rows = foods.filter((f) => (!catState.status || f.status === catState.status) && (!q || f.id.includes(q) || (f.names.en || "").toLowerCase().includes(q)));
  $("#content").innerHTML = `
    <section class="kpis">
      <div class="card kpi"><div class="label">Foods</div><div class="value">${foods.length}</div></div>
      <div class="card kpi"><div class="label">Awaiting approval</div><div class="value">${counts.draft || 0}</div><div class="sub">Drafts need a second curator</div></div>
      <div class="card kpi"><div class="label">Retired</div><div class="value">${counts.retired || 0}</div></div>
      <div class="card kpi"><div class="label">Approved recipes</div><div class="value">${recipes.length}</div></div>
    </section>
    <div id="food-editor"></div>
    <section class="card">
      <div class="card-head"><div class="seg" role="tablist"><button class="${catState.tab === "foods" ? "on" : ""}" data-tab="foods">Foods</button><button class="${catState.tab === "recipes" ? "on" : ""}" data-tab="recipes">Recipes</button></div>
        ${catState.tab === "foods" ? `<div class="row"><input id="cat-q" placeholder="Search foods" value="${esc(catState.q)}" style="width:220px" aria-label="Search foods">
        <select id="cat-status" style="width:auto" aria-label="Status"><option value="">All statuses</option>${["draft", "approved", "retired"].map((s) => `<option value="${s}" ${catState.status === s ? "selected" : ""}>${titleCase(s)}</option>`).join("")}</select></div>` : ""}</div>
      ${catState.tab === "foods" ? `<div class="table-wrap"><table><thead><tr><th>Food</th><th>Category</th><th>Serving</th><th class="num">kcal</th><th class="num">Sodium mg</th><th>Allergens</th><th>Status</th><th class="num">Ver.</th><th></th></tr></thead><tbody>
        ${rows.map((f) => `<tr><td><strong>${esc(f.names.en || f.id)}</strong>${f.names.ur ? ` <span class="muted" dir="rtl" lang="ur">${esc(f.names.ur)}</span>` : ""}<div class="muted small">${esc(f.id)}</div></td>
          <td>${esc(titleCase(f.category))}</td><td class="small">${esc(f.serving_desc)}</td><td class="num">${f.nutrients.kcal}</td><td class="num">${f.nutrients.sodium_mg}</td>
          <td class="small">${f.allergens.map(esc).join(", ") || "–"}</td><td>${statusChip(f.status)}</td><td class="num">v${f.version}</td>
          <td class="num actions">${writer ? `<button class="btn sm" data-edit="${f.id}">Edit</button>` : ""}
            ${approver && f.status !== "approved" ? `<button class="btn sm primary" data-status="approved" data-id="${f.id}">Approve</button>` : ""}
            ${approver && f.status !== "retired" ? `<button class="btn sm" data-status="retired" data-id="${f.id}">Retire</button>` : ""}</td></tr>`).join("") || `<tr><td colspan="9">${emptyState("No foods match.")}</td></tr>`}
        </tbody></table></div>`
      : `<div class="table-wrap"><table><thead><tr><th>Recipe</th><th>Meals</th><th class="num">Prep</th><th class="num">kcal</th><th>Allergens</th><th class="num">Data coverage</th><th class="num">Ver.</th><th></th></tr></thead><tbody>
        ${recipes.map((r) => `<tr><td><strong>${esc(r.name)}</strong><div class="muted small">${esc(r.id)}</div></td><td class="small">${r.meal_types.map(titleCase).join(", ")}</td><td class="num">${r.prep_minutes} min</td>
          <td class="num">${r.nutrients_estimate?.kcal ?? "–"}</td><td class="small">${r.allergens.map(esc).join(", ") || "–"}</td><td class="num">${Math.round((r.data_coverage ?? 1) * 100)}%</td><td class="num">v${r.version}</td>
          <td class="num">${approver ? `<button class="btn sm" data-rstatus="retired" data-id="${r.id}">Retire</button>` : ""}</td></tr>`).join("")}
        </tbody></table></div>`}
    </section>`;
  $$("[data-tab]").forEach((b) => (b.onclick = () => { catState.tab = b.dataset.tab; renderCatalog(); }));
  $("#cat-q")?.addEventListener("change", (e) => { catState.q = e.target.value.trim(); renderCatalog(); });
  $("#cat-status")?.addEventListener("change", (e) => { catState.status = e.target.value; renderCatalog(); });
  const setStatus = async (entity, id, status) => {
    if (status === "retired" && !confirm(`Retire ${id}? It will no longer be used in new plans.`)) return;
    try { await api(`/catalog/${entity}/${id}/status?status=${status}`, { method: "POST" }); toast(`${id}: ${status}`); renderCatalog(); } catch (ex) { toast(ex.message); }
  };
  $$("[data-status]").forEach((b) => (b.onclick = () => setStatus("foods", b.dataset.id, b.dataset.status)));
  $$("[data-rstatus]").forEach((b) => (b.onclick = () => setStatus("recipes", b.dataset.id, b.dataset.rstatus)));
  $$("[data-edit]").forEach((b) => (b.onclick = () => foodEditor(foods.find((f) => f.id === b.dataset.edit))));
  $("#new-food")?.addEventListener("click", () => foodEditor(null));
}

function foodEditor(f) {
  const v = f || { id: "", names: {}, category: "", serving_desc: "", serving_g: 100, nutrients: {}, allergens: [], tags: [], cost_per_serving: null, source: "", source_ref: "" };
  $("#food-editor").innerHTML = `<form id="food-form" class="card form-card">
    <div class="card-head"><div><h2>${f ? `Edit ${esc(f.names.en || f.id)}` : "New food"}</h2><p>Saving creates ${f ? `version ${f.version + 1}` : "version 1"} as a draft. Another curator must approve it.</p></div><button type="button" class="btn ghost" id="food-cancel">Cancel</button></div>
    <div class="grid-form">
      <label class="field">ID<input name="id" value="${esc(v.id)}" ${f ? "readonly" : ""} required pattern="[a-z0-9_]{2,60}" placeholder="e.g. brown_rice_cooked"></label>
      <label class="field">Name (English)<input name="en" value="${esc(v.names.en || "")}" required></label>
      <label class="field">Name (Urdu)<input name="ur" value="${esc(v.names.ur || "")}" dir="rtl" lang="ur"></label>
      <label class="field">Category<input name="category" value="${esc(v.category)}" required placeholder="e.g. grains"></label>
      <label class="field">Serving description<input name="serving_desc" value="${esc(v.serving_desc)}" required placeholder="e.g. 1 cup cooked"></label>
      <label class="field">Serving size (g)<input name="serving_g" type="number" min="1" step="any" value="${v.serving_g}" required></label>
      ${NUTRIENT_FIELDS.map(([k, l]) => `<label class="field">${l} per serving<input name="n_${k}" type="number" min="0" step="any" value="${v.nutrients[k] ?? ""}" required></label>`).join("")}
      <label class="field">Cost per serving (PKR)<input name="cost" type="number" min="0" step="any" value="${v.cost_per_serving ?? ""}"></label>
      <label class="field wide">Allergens <span class="hint">Comma separated, e.g. milk, gluten, peanut_may_contain</span><input name="allergens" value="${esc(v.allergens.join(", "))}"></label>
      <label class="field wide">Tags <span class="hint">Comma separated, e.g. vegetarian, high_fiber</span><input name="tags" value="${esc(v.tags.join(", "))}"></label>
      <label class="field">Data source<input name="source" value="${esc(v.source)}" required minlength="3" placeholder="e.g. USDA FoodData Central"></label>
      <label class="field">Source reference<input name="source_ref" value="${esc(v.source_ref || "")}" placeholder="e.g. FDC 169704"></label>
    </div>
    <div class="err" id="food-err" role="alert"></div>
    <div class="row"><button class="btn primary">Save as draft</button></div></form>`;
  $("#food-editor").scrollIntoView({ behavior: "smooth", block: "start" });
  $("#food-cancel").onclick = () => ($("#food-editor").innerHTML = "");
  $("#food-form").onsubmit = async (e) => {
    e.preventDefault();
    const x = e.target, list = (s) => s.split(",").map((t) => t.trim()).filter(Boolean);
    const body = {
      id: x.id.value.trim(), names: { en: x.en.value.trim(), ...(x.ur.value.trim() ? { ur: x.ur.value.trim() } : {}) }, category: x.category.value.trim(),
      serving_desc: x.serving_desc.value.trim(), serving_g: Number(x.serving_g.value),
      nutrients: Object.fromEntries(NUTRIENT_FIELDS.map(([k]) => [k, Number(x[`n_${k}`].value)])),
      allergens: list(x.allergens.value), tags: list(x.tags.value), cost_per_serving: x.cost.value ? Number(x.cost.value) : null,
      source: x.source.value.trim(), source_ref: x.source_ref.value.trim() || null,
    };
    try { const r = await api(`/catalog/foods/${body.id}`, { method: "PUT", body }); toast(`Saved ${r.id} v${r.version} as draft`); renderCatalog(); }
    catch (ex) { $("#food-err").textContent = ex.message; }
  };
}

/* =========================================================== admin */
async function renderAdminOverview() {
  setPage("Admin overview", "Accounts, sign-in activity and safety across your organisation.",
    `${can("retention:run") ? `<button class="btn" id="run-retention">Run data retention</button>` : ""}<a class="btn primary" href="#/users">${icon("users", 16)} Manage users</a>`);
  const o = await api("/admin/overview");
  const roles = Object.entries(o.users_by_role).sort((a, b) => b[1] - a[1]);
  const maxRole = Math.max(1, ...roles.map((r) => r[1]));
  const d = o.last_24h;
  const cats = Object.entries(o.safety.by_category).sort((a, b) => b[1] - a[1]);
  $("#content").innerHTML = `
    <section class="kpis">
      <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("users", 16)}</span>Active accounts</div><div class="value">${o.active_users}</div><div class="sub">${roles.reduce((a, r) => a + r[1], 0)} total</div></div>
      <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("key", 16)}</span>Active sessions</div><div class="value">${o.active_sessions}</div></div>
      <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("lock", 16)}</span>Locked accounts</div><div class="value">${o.locked_accounts}</div><div class="sub">${o.locked_accounts ? `<a href="#/users">Review</a>` : "None"}</div></div>
      <div class="card kpi"><div class="label"><span class="kpi-icon">${icon("shield", 16)}</span>Open safety events</div><div class="value">${o.safety.open}</div><div class="sub">${o.safety.open_critical ? `${sevChip("critical")} ${o.safety.open_critical} critical` : "None critical"}</div></div>
    </section>
    <div class="grid-2e">
      <section class="card"><div class="card-head"><div><h2>Last 24 hours</h2><p>From the audit log</p></div><a class="btn sm" href="#/audit">Open audit log</a></div>
        <div class="stat-grid">
          ${[["Sign-ins", d.logins], ["Failed sign-ins", d.failed_logins], ["New registrations", d.registrations], ["API requests", d.api_requests], ["Denied requests (403)", d.forbidden], ["Plans generated", d.plans_generated]]
            .map(([l, v]) => `<div><span>${l}</span><strong>${v.toLocaleString()}</strong></div>`).join("")}
        </div></section>
      <section class="card"><div class="card-head"><div><h2>Accounts by role</h2></div></div>
        <div class="hbars">${roles.map(([r, n]) => `<div class="hbar"><span>${esc(titleCase(r === "user" ? "patient" : r))}</span><div class="meter-track"><div class="meter-fill" style="width:${(n / maxRole) * 100}%"></div></div><strong>${n}</strong></div>`).join("")}</div>
      </section>
    </div>
    <section class="card"><div class="card-head"><div><h2>Safety events by category</h2><p>All time, open and resolved</p></div></div>
      ${cats.length ? `<div class="table-wrap"><table><thead><tr><th>Category</th><th class="num">Events</th></tr></thead><tbody>${cats.map(([c, n]) => `<tr><td>${esc(titleCase(c))}</td><td class="num">${n}</td></tr>`).join("")}</tbody></table></div>` : emptyState("No safety events recorded.")}
    </section>`;
  $("#run-retention")?.addEventListener("click", async () => {
    if (!confirm("Delete log entries older than each patient's retention period?")) return;
    const r = await api("/admin/retention/run", { method: "POST" }); toast(`${r.log_entries_removed} expired log entries removed`);
  });
}

let userFilter = { q: "", role: "", status: "" };
const STAFF_ROLES = [["clinician", "Clinician"], ["caregiver", "Caregiver"], ["curator", "Catalog curator"], ["admin", "Administrator"]];
async function renderUsers() {
  setPage("Users & roles", "Create staff accounts, change roles and control access. Patients register themselves.",
    `<button class="btn primary" id="add-staff">${icon("plus", 16)} Add staff member</button>`);
  const qs = new URLSearchParams(Object.entries(userFilter).filter(([, v]) => v)).toString();
  const users = await api(`/admin/users${qs ? "?" + qs : ""}`);
  const stateChip = (u) => !u.is_active ? `<span class="chip neutral">– Deactivated</span>` : u.locked ? `<span class="chip high">${icon("lock", 12)} Locked</span>` : `<span class="chip ok">✓ Active</span>`;
  $("#content").innerHTML = `
    <div id="staff-form-slot"></div>
    <section class="card">
      <form id="user-filter" class="row" style="margin-bottom:1rem">
        <input name="q" class="grow" placeholder="Search name or email" value="${esc(userFilter.q)}" aria-label="Search users">
        <select name="role" style="width:auto" aria-label="Role"><option value="">All roles</option><option value="user" ${userFilter.role === "user" ? "selected" : ""}>Patient</option>${STAFF_ROLES.map(([v, l]) => `<option value="${v}" ${userFilter.role === v ? "selected" : ""}>${l}</option>`).join("")}</select>
        <select name="status" style="width:auto" aria-label="Status"><option value="">Any status</option>${["active", "locked", "inactive"].map((s) => `<option value="${s}" ${userFilter.status === s ? "selected" : ""}>${titleCase(s === "inactive" ? "deactivated" : s)}</option>`).join("")}</select>
        <button class="btn">Filter</button></form>
      <div class="table-wrap"><table><thead><tr><th>User</th><th>Role</th><th>Status</th><th>Last sign-in</th><th>Created</th><th class="num">Actions</th></tr></thead><tbody>
      ${users.map((u) => {
        const self = u.id === me.id, staff = u.role !== "user";
        return `<tr><td><strong>${esc(u.display_name)}</strong>${self ? ' <span class="chip neutral">You</span>' : ""}<div class="muted small">${esc(u.email || "no email")}</div></td>
        <td>${staff && !self ? `<select data-role="${u.id}" aria-label="Role for ${esc(u.display_name)}" style="width:auto;padding:.3rem .5rem">${STAFF_ROLES.map(([v, l]) => `<option value="${v}" ${u.role === v ? "selected" : ""}>${l}</option>`).join("")}</select>` : esc(u.role === "user" ? "Patient" : u.role_label)}</td>
        <td>${stateChip(u)}</td><td class="small">${fmtWhen(u.last_login_at)}</td><td class="small">${fmtWhen(u.created_at)}</td>
        <td class="num actions">${self ? '<a class="btn sm" href="#/settings">Account</a>' : `
          ${u.locked ? `<button class="btn sm" data-act="unlock" data-id="${u.id}">Unlock</button>` : ""}
          ${u.email ? `<button class="btn sm" data-act="reset" data-id="${u.id}">Reset password</button>` : ""}
          ${u.is_active ? `<button class="btn sm danger" data-act="deactivate" data-id="${u.id}">Deactivate</button>` : `<button class="btn sm" data-act="activate" data-id="${u.id}">Reactivate</button>`}`}</td></tr>`;
      }).join("") || `<tr><td colspan="6">${emptyState("No users match these filters.")}</td></tr>`}
      </tbody></table></div>
      <p class="hint" style="margin:.8rem 0 0">Role changes and deactivation end the user's sessions immediately. Every action here is recorded in the audit log.</p>
    </section>`;
  $("#user-filter").onsubmit = (e) => { e.preventDefault(); const f = e.target; userFilter = { q: f.q.value.trim(), role: f.role.value, status: f.status.value }; renderUsers(); };
  $$("[data-role]").forEach((s) => (s.onchange = async () => {
    try { await api(`/admin/users/${s.dataset.role}`, { method: "PATCH", body: { role: s.value } }); toast("Role updated; their sessions were ended"); renderUsers(); }
    catch (ex) { toast(ex.message); renderUsers(); }
  }));
  $$("[data-act]").forEach((b) => (b.onclick = async () => {
    const id = b.dataset.id, act = b.dataset.act;
    try {
      if (act === "unlock") { await api(`/admin/users/${id}/unlock`, { method: "POST" }); toast("Account unlocked"); }
      if (act === "deactivate") { if (!confirm("Deactivate this account? They will be signed out and unable to sign in.")) return; await api(`/admin/users/${id}/deactivate`, { method: "POST" }); toast("Account deactivated"); }
      if (act === "activate") { await api(`/admin/users/${id}`, { method: "PATCH", body: { is_active: true } }); toast("Account reactivated"); }
      if (act === "reset") {
        if (!confirm("Generate a new temporary password? Their current sessions will end.")) return;
        const r = await api(`/admin/users/${id}/reset-password`, { method: "POST" });
        await renderUsers(); showSecret("Temporary password created", "Share it securely. They should change it after signing in.", [["Temporary password", r.temporary_password]]); return;
      }
      renderUsers();
    } catch (ex) { toast(ex.message); }
  }));
  $("#add-staff").onclick = () => {
    $("#staff-form-slot").innerHTML = `<form id="staff-form" class="card form-card">
      <div class="card-head"><div><h2>Add staff member</h2><p>Leave the password blank to generate a temporary one.</p></div><button type="button" class="btn ghost" id="staff-cancel">Cancel</button></div>
      <div class="grid-form">
        <label class="field">Full name<input name="name" required maxlength="120"></label>
        <label class="field">Work email<input name="email" type="email" required></label>
        <label class="field">Role<select name="role">${STAFF_ROLES.map(([v, l]) => `<option value="${v}">${l}</option>`).join("")}</select></label>
        <label class="field">Initial password <span class="hint">Optional</span><input name="password" type="text" autocomplete="off" minlength="8"></label>
      </div><div class="err" id="staff-err" role="alert"></div>
      <div class="row"><button class="btn primary">Create account</button></div></form>`;
    $("#staff-cancel").onclick = () => ($("#staff-form-slot").innerHTML = "");
    $("#staff-form").name.focus();
    $("#staff-form").onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target;
      try {
        const r = await api("/admin/users", { method: "POST", body: { display_name: f.name.value.trim(), email: f.email.value.trim(), role: f.role.value, ...(f.password.value ? { password: f.password.value } : {}) } });
        await renderUsers();
        showSecret(`${r.display_name} can now sign in`, "These are shown only once. Share them securely.",
          [["Email", r.email], ...(r.temporary_password ? [["Temporary password", r.temporary_password]] : []), ["API token (integrations)", r.api_token]]);
      } catch (ex) { $("#staff-err").textContent = ex.message; }
    };
  };
}

function showSecret(title, note, rows) {
  $("#staff-form-slot").innerHTML = `<section class="card secret"><div class="card-head"><div><h2>${esc(title)}</h2><p>${esc(note)}</p></div><button class="btn ghost" id="secret-close">Done</button></div>
    <dl class="dl">${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd><code class="copy" title="Click to copy">${esc(v)}</code></dd>`).join("")}</dl></section>`;
  $$("#staff-form-slot code.copy").forEach((c) => (c.onclick = () => navigator.clipboard?.writeText(c.textContent).then(() => toast("Copied"))));
  $("#secret-close").onclick = () => ($("#staff-form-slot").innerHTML = "");
}

let auditState = { kind: "", action: "", offset: 0, limit: 50 };
async function renderAudit() {
  setPage("Audit log", "Every API request, sign-in and data access in your organisation.");
  const qs = new URLSearchParams({ limit: auditState.limit, offset: auditState.offset, ...(auditState.kind ? { kind: auditState.kind } : {}), ...(auditState.action ? { action: auditState.action } : {}) });
  const a = await api(`/admin/audit?${qs}`);
  const from = a.total ? a.offset + 1 : 0, to = a.offset + a.items.length;
  const statusChipFor = (c) => c == null ? "" : `<span class="chip ${c >= 500 ? "critical" : c >= 400 ? "medium" : "ok"}">${c}</span>`;
  const describe = (x) => {
    const dt = x.detail || {};
    if (x.action === "api_request") return `${esc(dt.method || "")} ${esc(dt.route || "")}${dt.ms != null ? ` · ${dt.ms} ms` : ""}`;
    return esc(Object.entries(dt).filter(([k]) => !["actor_role", "params"].includes(k)).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · "));
  };
  $("#content").innerHTML = `
    <section class="card">
      <form id="audit-filter" class="row" style="margin-bottom:1rem">
        <div class="seg" role="tablist">${[["", "All"], ["security", "Security"], ["events", "Data & actions"], ["requests", "API requests"]].map(([k, l]) => `<button type="button" data-kind="${k}" class="${auditState.kind === k ? "on" : ""}">${l}</button>`).join("")}</div>
        <input name="action" class="grow" placeholder="Filter by action, e.g. login_failed, forbidden, plan_generated" value="${esc(auditState.action)}" aria-label="Action filter">
        <button class="btn">Apply</button></form>
      <div class="table-wrap"><table class="audit"><thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Details</th><th>Subject</th><th>Status</th><th>IP</th></tr></thead><tbody>
      ${a.items.map((x) => `<tr><td class="small nowrap">${fmtWhen(x.created_at)}</td>
        <td>${x.actor_name ? esc(x.actor_name) : `<span class="muted">${x.actor_id ? "Deleted user" : "Anonymous"}</span>`}<div class="muted small">${esc(titleCase(x.actor_role || ""))}</div></td>
        <td><code>${esc(x.action)}</code></td><td class="small">${describe(x)}</td>
        <td class="small">${esc(x.subject_name || "")}</td><td>${statusChipFor(x.status_code)}</td><td class="small">${esc(x.ip || "")}</td></tr>`).join("") || `<tr><td colspan="7">${emptyState("No audit entries match.")}</td></tr>`}
      </tbody></table></div>
      <div class="row pager"><span class="muted small">${from}–${to} of ${a.total.toLocaleString()}</span>
        <button class="btn sm" id="pg-prev" ${a.offset ? "" : "disabled"}>Newer</button><button class="btn sm" id="pg-next" ${to < a.total ? "" : "disabled"}>Older</button></div>
    </section>`;
  $$("[data-kind]").forEach((b) => (b.onclick = () => { auditState = { ...auditState, kind: b.dataset.kind, offset: 0 }; renderAudit(); }));
  $("#audit-filter").onsubmit = (e) => { e.preventDefault(); auditState = { ...auditState, action: e.target.action.value.trim(), offset: 0 }; renderAudit(); };
  $("#pg-prev").onclick = () => { auditState.offset = Math.max(0, auditState.offset - auditState.limit); renderAudit(); };
  $("#pg-next").onclick = () => { auditState.offset += auditState.limit; renderAudit(); };
}

async function renderRoles() {
  setPage("Permissions", "What each role can do. Enforced by the server on every request.");
  const m = await api("/admin/roles");
  $("#content").innerHTML = `<section class="card"><div class="table-wrap"><table class="matrix"><thead><tr><th>Permission</th>${m.roles.map((r) => `<th class="center">${esc(r.label)}</th>`).join("")}</tr></thead><tbody>
    ${m.permissions.map((p) => `<tr><td><code>${esc(p.id)}</code><div class="muted small">${esc(p.description)}</div></td>${m.roles.map((r) => r.permissions.includes(p.id)
      ? `<td class="center"><span class="yes" aria-label="Allowed">${icon("check", 16)}</span></td>` : `<td class="center muted" aria-label="Not allowed">–</td>`).join("")}</tr>`).join("")}
    </tbody></table></div>
    <p class="hint" style="margin:.8rem 0 0">Clinicians and caregivers also need an active care-team link and the patient's sharing consent before they can access that patient's data.</p></section>`;
}

/* =========================================================== boot */
$("#btn-logout").onclick = async () => { try { await api("/auth/logout", { method: "POST" }); } catch { /* ignore */ } signOutLocal(); toast("Signed out"); };
$("#btn-menu").onclick = () => $("#sidebar").classList.toggle("open");
window.addEventListener("hashchange", route);
(async () => {
  if (token) { try { await enterApp(); return; } catch { setToken(null); } }
  route();
})();
