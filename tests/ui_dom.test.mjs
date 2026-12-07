import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { execFileSync } from "node:child_process";

function renderFromPython(pyExpr) {
  const candidates = process.platform === "win32" ? ["python", "python3"] : ["python3", "python"];
  let lastErr = null;
  for (const bin of candidates) {
    try {
      return execFileSync(bin, ["-c", pyExpr], { encoding: "utf8" });
    } catch (err) {
      lastErr = err;
    }
  }
  throw lastErr;
}

function extractInlineScript(htmlText) {
  const match = htmlText.match(/<script>([\s\S]*?)<\/script>/);
  assert.ok(match, "HTML must contain inline <script>");
  return match[1];
}

function makeFakeElement() {
  const listeners = {};
  const classes = new Set();
  const attrs = {};
  return {
    textContent: "",
    innerHTML: "",
    value: "",
    dataset: {},
    style: {},
    listeners,
    attrs,
    classList: {
      toggle(name, force) {
        const next = force === undefined ? !classes.has(name) : Boolean(force);
        if (next) classes.add(name);
        else classes.delete(name);
        return next;
      },
      add(name) { classes.add(name); },
      remove(name) { classes.delete(name); },
      contains(name) { return classes.has(name); },
    },
    setAttribute(k, v) { attrs[k] = String(v); },
    addEventListener(evt, fn) {
      listeners[evt] = fn;
    },
    closest() { return null; },
  };
}

test("Login HTML parses cleanly and satisfies Executive Luxury rules", () => {
  const html = renderFromPython("from bridge.ui_template import render_login_html; print(render_login_html('Тестовая ошибка'))");
  const script = extractInlineScript(html);
  assert.doesNotThrow(() => new vm.Script(script, { filename: "login.js" }));
  assert.ok(html.includes("Альфа · Мост ИИ"));
  assert.ok(!/btn-role-/.test(html));
});

test("Owner and Natalya app HTML parse cleanly, boot safely, and enforce isolation", () => {
  const ownerHtml = renderFromPython(
    "from bridge.ui_template import render_app_html; print(render_app_html(role='tech_sec_ops', display_name='Ильнар', csrf_token='csrf-own'))"
  );
  const natalyaHtml = renderFromPython(
    "from bridge.ui_template import render_app_html; print(render_app_html(role='product_design_data', display_name='Наталья', csrf_token='csrf-nat', initial_room='owner_hq'))"
  );

  for (const [label, html] of [["owner", ownerHtml], ["natalya", natalyaHtml]]) {
    const script = extractInlineScript(html);
    assert.doesNotThrow(() => new vm.Script(script, { filename: `${label}.js` }));

    const sandbox = {
      document: {
        documentElement: { setAttribute() {} },
        getElementById() { return makeFakeElement(); },
        createElement() { return makeFakeElement(); },
        addEventListener() {},
      },
      localStorage: { getItem() { return "dark"; }, setItem() {} },
      fetch: async () => ({
        status: 200,
        ok: true,
        async json() { return { ok: true, rooms: [], snapshots: {} }; },
      }),
      setTimeout,
      clearTimeout,
      Date,
      JSON,
      String,
      Number,
      Boolean,
      Math,
    };
    assert.doesNotThrow(() => vm.runInNewContext(script, sandbox), `${label} bootstrap script must run cleanly`);
  }

  for (const forbidden of ["tech-passport-modal", "tab-owner-hq", "release-gate-panel", "hq-workspace", "owner_hq", "btn-role-"]) {
    assert.ok(!natalyaHtml.includes(forbidden), `Natalya HTML leaked forbidden token: ${forbidden}`);
  }
  assert.ok(ownerHtml.includes("tech-passport-modal"));
  assert.ok(ownerHtml.includes("Короткие маячки в Telegram Наталье"));
});

test("Engineer and Client Approver HTML boot cleanly and handle Executive View toggle & dynamic tabs", () => {
  const engHtml = renderFromPython(
    "from bridge.ui_template import render_app_html; print(render_app_html(role='alfa_engineer', display_name='Илья', csrf_token='c3', initial_room='team_hq', allowed_rooms=('team_hq', 'hydro')))"
  );
  const cliHtml = renderFromPython(
    "from bridge.ui_template import render_app_html; print(render_app_html(role='client_approver', display_name='ИСТОК', csrf_token='c4', initial_room='istok', rooms=[{'id':'istok','title':'ИСТОК · Портал','kind':'shared','description':'Тест'}], allowed_rooms=('istok',)))"
  );

  for (const [label, html, expectExec] of [["engineer", engHtml, false], ["client_approver", cliHtml, true]]) {
    const script = extractInlineScript(html);
    assert.doesNotThrow(() => new vm.Script(script, { filename: `${label}.js` }));
    const byId = new Map();
    const getEl = (id) => {
      if (!byId.has(id)) byId.set(id, makeFakeElement());
      return byId.get(id);
    };
    const sandbox = {
      document: {
        documentElement: { setAttribute() {} },
        getElementById: getEl,
        createElement() { return makeFakeElement(); },
        addEventListener() {},
      },
      localStorage: { getItem() { return "dark"; }, setItem() {} },
      fetch: async () => ({
        status: 200,
        ok: true,
        async json() { return { ok: true, rooms: [], snapshots: {} }; },
      }),
      setTimeout,
      clearTimeout,
      Date,
      JSON,
      String,
      Number,
      Boolean,
      Math,
    };
    assert.doesNotThrow(() => vm.runInNewContext(script, sandbox), `${label} script must boot without URLSearchParams`);
    const appShell = byId.get("app-shell");
    const execBtn = byId.get("btn-exec-view");
    assert.ok(execBtn && typeof execBtn.listeners.click === "function");
    assert.equal(appShell.classList.contains("exec-mode"), expectExec);
    execBtn.listeners.click();
    assert.equal(appShell.classList.contains("exec-mode"), !expectExec);
  }

  assert.ok(engHtml.includes("tab-team-hq"));
  assert.ok(!engHtml.includes("tab-owner-hq"));
  assert.ok(cliHtml.includes("tab-istok"));
  assert.ok(!cliHtml.includes("hq-workspace"));
});

test("Decisions iPhone App (/go) and Service Worker parse cleanly and boot without errors", () => {
  const goHtml = renderFromPython(
    "from bridge.decisions_ui import render_decisions_app_html; print(render_decisions_app_html(csrf_token='csrf-go', authenticated=True, display_name='Александр'))"
  );
  const swJs = renderFromPython("from bridge.decisions_ui import DECISIONS_SW_JS; print(DECISIONS_SW_JS)");

  // Extract the inline app script (second <script> after telegram-web-app.js)
  const scripts = [...goHtml.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
  assert.equal(scripts.length, 1, "/go must contain exactly 1 inline <script>");
  assert.doesNotThrow(() => new vm.Script(scripts[0], { filename: "decisions_app.js" }));
  assert.doesNotThrow(() => new vm.Script(swJs, { filename: "sw-decisions.js" }));

  const byId = new Map();
  const getEl = (id) => {
    if (!byId.has(id)) byId.set(id, makeFakeElement());
    return byId.get(id);
  };
  const sandbox = {
    window: {
      Telegram: null,
      matchMedia: () => ({ matches: true }),
      navigator: { standalone: true },
      location: { href: "/go" },
    },
    navigator: {
      userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)",
      standalone: true,
      setAppBadge: async () => {},
      clearAppBadge: async () => {},
    },
    document: {
      documentElement: { getAttribute: () => "dark", setAttribute() {} },
      getElementById: getEl,
      createElement() { return makeFakeElement(); },
    },
    fetch: async () => ({
      status: 200,
      ok: true,
      async json() {
        return {
          ok: true,
          pending_count: 1,
          cards: [{ id: "cp:cp_12345678", kind: "client_proposal", badge: "💬 Личный Telegram · Гидро", title: "Отправить: Наталья", body: "Текст", approve_label: "✅ Отправить в 1 тап", reject_label: "Отменить", edit_mode: "message_text" }],
          autopilot_count: 1,
          autopilot: [{ title: "Автопилот", detail: "Ок" }],
          push: { vapid_public_key: "BEl62iUYgUivxIkv69yViEuiBIa-Ib9-SkvMeAtA3LFgDzkrxZJjSgSnfckjBJuBkr3qBUYIHBQFLXYp5Nksh8U", subscribed_devices: 1 },
        };
      },
    }),
    setTimeout,
    clearTimeout,
    Uint8Array,
    atob: (b64) => Buffer.from(b64, "base64").toString("binary"),
    JSON,
    String,
    Number,
    Boolean,
  };
  assert.doesNotThrow(() => vm.runInNewContext(scripts[0], sandbox), "/go inline script must boot cleanly in iOS standalone mode");
});
