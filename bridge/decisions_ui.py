"""Мобильное приложение владельца «Альфа · Решения» (iPhone Web Push PWA + Telegram Mini App)."""
from __future__ import annotations

import html
import json


DECISIONS_MANIFEST_JSON = json.dumps(
    {
        "name": "Альфа · Решения в 1 тап",
        "short_name": "Альфа Решения",
        "description": "Чистое мобильное приложение владельца: одобрения в 1 тап, системные Push-уведомления и автопилот ИИ.",
        "start_url": "/go",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait-primary",
        "background_color": "#090b10",
        "theme_color": "#090b10",
        "icons": [
            {
                "src": "/decisions-icon.svg",
                "sizes": "192x192 512x512",
                "type": "image/svg+xml",
                "purpose": "any maskable",
            }
        ],
    },
    ensure_ascii=False,
    indent=2,
)

DECISIONS_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#121622"/>
      <stop offset="100%" stop-color="#07090e"/>
    </linearGradient>
    <linearGradient id="gold" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#f3d59b"/>
      <stop offset="100%" stop-color="#c99b49"/>
    </linearGradient>
  </defs>
  <rect width="512" height="512" rx="116" fill="url(#bg)"/>
  <rect x="24" y="24" width="464" height="464" rx="96" fill="none" stroke="url(#gold)" stroke-opacity="0.32" stroke-width="6"/>
  <path d="M256 116 L366 376 H312 L288 316 H224 L200 376 H146 Z M240 272 H272 L256 228 Z" fill="url(#gold)"/>
  <circle cx="384" cy="144" r="34" fill="#32d583"/>
</svg>
"""

DECISIONS_SW_JS = """const SW_VERSION = "alfa-decisions-sw-v1";

self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("push", (event) => {
  let data = {
    title: "Альфа · Решения",
    body: "Новый запрос ждёт подтверждения в 1 тап",
    url: "/go",
    tag: "alfa-decision",
    badge_count: 1
  };
  if (event.data) {
    try {
      data = Object.assign(data, event.data.json());
    } catch (_) {
      data.body = event.data.text() || data.body;
    }
  }

  const tasks = [];
  if (self.navigator && typeof self.navigator.setAppBadge === "function") {
    const cnt = Number(data.badge_count || 1);
    tasks.push(cnt > 0 ? self.navigator.setAppBadge(cnt).catch(() => {}) : self.navigator.clearAppBadge().catch(() => {}));
  }

  tasks.push(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: "/decisions-icon.svg",
      badge: "/decisions-icon.svg",
      tag: data.tag || "alfa-decision",
      renotify: true,
      data: { url: data.url || "/go" }
    })
  );

  tasks.push(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windowClients) => {
      windowClients.forEach((client) => {
        client.postMessage({ type: "ALFA_PUSH_ARRIVED", payload: data });
      });
    })
  );

  event.waitUntil(Promise.all(tasks));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || "/go";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clientList) => {
      for (const client of clientList) {
        if (client.url.includes("/go") && "focus" in client) {
          client.postMessage({ type: "ALFA_PUSH_OPENED" });
          return client.focus();
        }
      }
      if (self.clients.openWindow) {
        return self.clients.openWindow(targetUrl);
      }
    })
  );
});
"""


def render_decisions_app_html(*, csrf_token: str = "", authenticated: bool = False, display_name: str = "Александр") -> str:
    """Рендерит ультра-чистое мобильное приложение «Альфа · Решения» (iOS PWA + Telegram Mini App)."""
    safe_name = html.escape(display_name or "Александр")
    boot_json = json.dumps({"authenticated": bool(authenticated), "csrfToken": csrf_token or ""})
    return f"""<!DOCTYPE html>
<html lang="ru" data-theme="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#090b10">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
  <meta name="apple-mobile-web-app-title" content="Альфа Решения">
  <meta name="robots" content="noindex, nofollow, noarchive">
  <title>Альфа · Решения в 1 тап</title>
  <link rel="manifest" href="/manifest-decisions.json">
  <link rel="icon" type="image/svg+xml" href="/decisions-icon.svg">
  <link rel="apple-touch-icon" href="/decisions-icon.svg">
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    :root {{
      --bg: #090b10;
      --surface: rgba(20, 24, 34, 0.86);
      --surface-elev: rgba(28, 34, 48, 0.95);
      --border: rgba(255, 255, 255, 0.09);
      --border-gold: rgba(226, 189, 123, 0.36);
      --text: #f5f7fb;
      --muted: #98a2b3;
      --gold: #e2bd7b;
      --gold-ink: #12141c;
      --green: #32d583;
      --danger: #f97066;
      --shadow: 0 20px 44px rgba(0, 0, 0, 0.45);
    }}
    html[data-theme="light"] {{
      --bg: #f6f4ef;
      --surface: rgba(255, 255, 255, 0.92);
      --surface-elev: #ffffff;
      --border: rgba(18, 22, 33, 0.10);
      --border-gold: rgba(176, 130, 52, 0.35);
      --text: #121621;
      --muted: #596273;
      --gold: #b88736;
      --gold-ink: #ffffff;
      --green: #16a34a;
      --danger: #dc2626;
      --shadow: 0 14px 32px rgba(18, 22, 33, 0.08);
    }}
    * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
    body {{
      margin: 0;
      min-height: 100dvh;
      background: radial-gradient(120% 80% at 50% -10%, rgba(226, 189, 123, 0.12), transparent 60%), var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", system-ui, sans-serif;
      font-size: 14px;
      line-height: 1.48;
      display: flex;
      flex-direction: column;
      padding-top: env(safe-area-inset-top, 0px);
      padding-bottom: calc(94px + env(safe-area-inset-bottom, 12px));
    }}
    .num {{ font-variant-numeric: tabular-nums; }}
    .wrap {{ width: 100%; max-width: 680px; margin: 0 auto; padding: 14px 16px 24px; flex: 1; }}

    .topbar {{
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      padding: 10px 0 14px;
    }}
    .brand {{ display: flex; align-items: center; gap: 11px; }}
    .crest {{
      width: 38px; height: 38px; border-radius: 12px;
      background: linear-gradient(145deg, var(--gold), #b9893d);
      color: var(--gold-ink); font-weight: 800; font-size: 17px;
      display: flex; align-items: center; justify-content: center;
      box-shadow: 0 6px 18px rgba(226, 189, 123, 0.25);
    }}
    .brand-title {{ font-weight: 700; font-size: 15px; letter-spacing: 0.01em; }}
    .brand-sub {{ font-size: 13px; color: var(--muted); display: flex; align-items: center; gap: 6px; }}
    .dot {{ width: 8px; height: 8px; border-radius: 50%; background: var(--green); box-shadow: 0 0 10px var(--green); }}

    .icon-row {{ display: flex; align-items: center; gap: 8px; }}
    .icon-btn {{
      min-height: 38px; padding: 0 12px; border-radius: 12px;
      border: 1px solid var(--border); background: var(--surface);
      color: var(--text); font-size: 13px; font-weight: 600; cursor: pointer;
      backdrop-filter: blur(18px); display: inline-flex; align-items: center; gap: 6px;
    }}

    .push-banner {{
      margin-bottom: 14px; padding: 13px 15px; border-radius: 18px;
      border: 1px solid var(--border-gold); background: var(--surface);
      backdrop-filter: blur(20px); display: flex; align-items: center; justify-content: space-between; gap: 12px;
    }}
    .push-banner-txt {{ font-size: 13px; line-height: 1.4; }}
    .push-cta {{
      white-space: nowrap; padding: 9px 14px; border-radius: 12px; border: none;
      background: var(--gold); color: var(--gold-ink); font-weight: 700; font-size: 13px; cursor: pointer;
    }}

    .tabs {{
      display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 6px;
      padding: 5px; border-radius: 16px; background: var(--surface); border: 1px solid var(--border);
      margin-bottom: 16px;
    }}
    .tab-btn {{
      border: none; background: transparent; color: var(--muted);
      padding: 9px 8px; border-radius: 12px; font-size: 13px; font-weight: 600; cursor: pointer;
      transition: all 0.16s ease;
    }}
    .tab-btn.active {{
      background: var(--surface-elev); color: var(--text);
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.18);
    }}

    .focus-card {{
      border-radius: 22px; padding: 20px 18px;
      background: var(--surface-elev); border: 1px solid var(--border-gold);
      box-shadow: var(--shadow); backdrop-filter: blur(20px);
      transition: transform 0.2s ease, opacity 0.2s ease;
    }}
    .card-head {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; }}
    .badge {{
      display: inline-flex; align-items: center; padding: 4px 10px; border-radius: 999px;
      font-size: 13px; font-weight: 600; background: rgba(226, 189, 123, 0.15); color: var(--gold);
    }}
    .step-pill {{ font-size: 13px; color: var(--muted); font-weight: 600; }}
    .card-title {{ font-size: 18px; font-weight: 700; line-height: 1.32; margin: 0 0 10px; }}
    .card-body {{
      font-size: 14px; color: var(--text); opacity: 0.92; white-space: pre-wrap;
      word-break: break-word; margin: 0; max-height: 260px; overflow-y: auto;
      padding: 12px 14px; border-radius: 14px; background: var(--bg); border: 1px solid var(--border);
    }}
    .preview-link {{
      display: inline-flex; align-items: center; gap: 6px; margin-top: 12px;
      padding: 9px 14px; border-radius: 12px; border: 1px solid var(--border);
      color: var(--gold); text-decoration: none; font-weight: 600; font-size: 13px;
    }}
    .edit-box {{ margin-top: 12px; display: none; }}
    .edit-box.open {{ display: block; }}
    .textarea {{
      width: 100%; min-height: 92px; border-radius: 14px; padding: 12px;
      border: 1px solid var(--border-gold); background: var(--bg); color: var(--text);
      font-family: inherit; font-size: 14px; line-height: 1.45; resize: vertical; outline: none;
    }}

    .queue-rest {{ margin-top: 16px; display: flex; flex-direction: column; gap: 8px; }}
    .mini-row {{
      padding: 12px 14px; border-radius: 15px; background: var(--surface); border: 1px solid var(--border);
      display: flex; align-items: center; justify-content: space-between; gap: 10px; cursor: pointer;
    }}
    .mini-title {{ font-size: 13px; font-weight: 600; }}
    .mini-sub {{ font-size: 13px; color: var(--muted); }}

    .zero-state {{
      text-align: center; padding: 48px 20px; border-radius: 22px;
      background: var(--surface); border: 1px solid var(--border);
    }}
    .zero-title {{ font-size: 19px; font-weight: 700; margin-bottom: 6px; }}
    .zero-sub {{ font-size: 14px; color: var(--muted); max-width: 380px; margin: 0 auto; }}

    .feed-list {{ display: flex; flex-direction: column; gap: 10px; }}
    .feed-item {{
      padding: 14px 16px; border-radius: 16px; background: var(--surface); border: 1px solid var(--border);
    }}
    .feed-title {{ font-size: 14px; font-weight: 600; margin-bottom: 3px; }}
    .feed-sub {{ font-size: 13px; color: var(--muted); }}

    .thumb-bar {{
      position: fixed; left: 0; right: 0; bottom: 0; z-index: 40;
      padding: 12px 16px calc(12px + env(safe-area-inset-bottom, 8px));
      background: var(--surface-elev); border-top: 1px solid var(--border);
      backdrop-filter: blur(22px);
    }}
    .thumb-inner {{
      max-width: 680px; margin: 0 auto; display: grid; grid-template-columns: 6fr 3fr 3fr; gap: 8px;
    }}
    .btn-approve {{
      min-height: 50px; border-radius: 15px; border: none;
      background: linear-gradient(145deg, var(--gold), #c79645); color: var(--gold-ink);
      font-size: 15px; font-weight: 800; cursor: pointer;
      box-shadow: 0 8px 22px rgba(226, 189, 123, 0.28);
    }}
    .btn-sec {{
      min-height: 50px; border-radius: 15px; border: 1px solid var(--border);
      background: var(--surface); color: var(--text); font-size: 13px; font-weight: 600; cursor: pointer;
    }}
    .btn-skip {{
      min-height: 50px; border-radius: 15px; border: 1px solid var(--border);
      background: transparent; color: var(--muted); font-size: 13px; font-weight: 600; cursor: pointer;
    }}

    .toast {{
      position: fixed; top: calc(14px + env(safe-area-inset-top, 0px)); left: 50%; transform: translateX(-50%);
      padding: 10px 18px; border-radius: 999px; background: var(--surface-elev);
      border: 1px solid var(--border-gold); color: var(--text); font-size: 13px; font-weight: 600;
      box-shadow: var(--shadow); z-index: 90; opacity: 0; pointer-events: none; transition: opacity 0.22s ease;
    }}
    .toast.show {{ opacity: 1; }}
  </style>
</head>
<body>
  <div id="toast" class="toast"></div>

  <main class="wrap">
    <header class="topbar">
      <div class="brand">
        <div class="crest">А</div>
        <div>
          <div class="brand-title">АЛЬФА · РЕШЕНИЯ</div>
          <div class="brand-sub">
            <span class="dot"></span>
            <span id="subStatus">{safe_name} · Автопилот 24/7</span>
          </div>
        </div>
      </div>
      <div class="icon-row">
        <button id="btnTestPush" type="button" class="icon-btn" style="display:none" title="Проверить пуш на этот iPhone">🔔 Тест</button>
        <button id="btnRefresh" type="button" class="icon-btn" title="Обновить">🔄</button>
        <button id="btnTheme" type="button" class="icon-btn" title="Тема">☀️</button>
      </div>
    </header>

    <div id="pushBanner" class="push-banner" style="display:none">
      <div id="pushBannerText" class="push-banner-txt"></div>
      <button id="pushBannerBtn" type="button" class="push-cta"></button>
    </div>

    <nav class="tabs">
      <button id="tabPending" type="button" class="tab-btn active" onclick="switchTab('pending')">
        ⚡ Ждут (<span id="cntPending" class="num">0</span>)
      </button>
      <button id="tabAuto" type="button" class="tab-btn" onclick="switchTab('auto')">
        🤖 Автопилот (<span id="cntAuto" class="num">0</span>)
      </button>
      <button id="tabCmd" type="button" class="tab-btn" onclick="switchTab('cmd')">
        🎙️ Поручить
      </button>
    </nav>

    <section id="secPending">
      <div id="focusWrap"></div>
      <div id="queueRest" class="queue-rest"></div>
    </section>

    <section id="secAuto" style="display:none">
      <div id="autoList" class="feed-list"></div>
    </section>

    <section id="secCmd" style="display:none">
      <div class="focus-card">
        <div class="card-title">Быстрое поручение голосом или текстом</div>
        <p class="mini-sub" style="margin:0 0 12px">Нажми микрофон на клавиатуре iPhone и скажи одной фразой — серверные ИИ сами подхватят задачу без переписки.</p>
        <textarea id="cmdInput" class="textarea" placeholder="Например: проверь тестовый пульт PartnerWorkspace и подготовь сводку к вечеру…"></textarea>
        <button id="btnSendCmd" type="button" class="btn-approve" style="width:100%;margin-top:12px">🚀 Отправить в работу ИИ</button>
      </div>
    </section>
  </main>

  <footer id="thumbBar" class="thumb-bar" style="display:none">
    <div class="thumb-inner">
      <button id="btnApprove" type="button" class="btn-approve">✅ Одобрить в 1 тап</button>
      <button id="btnEdit" type="button" class="btn-sec">🎙️ Правка</button>
      <button id="btnReject" type="button" class="btn-skip">Отмена</button>
    </div>
  </footer>

  <script>
    const BOOT = {boot_json};
    let csrfToken = BOOT.csrfToken || "";
    let sessionHeaderToken = "";
    let state = {{ cards: [], autopilot: [], push: {{}} }};
    let activeTab = "pending";
    let swReg = null;

    function vibrate(ms) {{
      if (navigator.vibrate) try {{ navigator.vibrate(ms); }} catch (_) {{}}
    }}

    function toast(msg) {{
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.classList.add("show");
      setTimeout(() => el.classList.remove("show"), 2200);
    }}

    function urlBase64ToUint8Array(base64String) {{
      const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
      const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
      const rawData = atob(base64);
      const out = new Uint8Array(rawData.length);
      for (let i = 0; i < rawData.length; ++i) out[i] = rawData.charCodeAt(i);
      return out;
    }}

    async function apiFetch(path, opts = {{}}) {{
      const headers = Object.assign({{ "Accept": "application/json" }}, opts.headers || {{}});
      if (sessionHeaderToken) headers["X-Bridge-Session"] = sessionHeaderToken;
      if (opts.method === "POST") {{
        headers["Content-Type"] = "application/json";
        if (csrfToken) headers["X-CSRF-Token"] = csrfToken;
      }}
      const res = await fetch(path, Object.assign({{ credentials: "same-origin" }}, opts, {{ headers }}));
      const data = await res.json().catch(() => ({{ ok: false }}));
      return {{ status: res.status, data }};
    }}

    async function ensureAuth() {{
      if (BOOT.authenticated && csrfToken) return true;
      const tg = window.Telegram && window.Telegram.WebApp;
      if (tg && tg.initData) {{
        try {{ tg.ready(); tg.expand(); }} catch (_) {{}}
        const r = await apiFetch("/api/tg_webapp_auth", {{
          method: "POST",
          body: JSON.stringify({{ init_data: tg.initData }})
        }});
        if (r.status === 200 && r.data.ok) {{
          csrfToken = r.data.csrf_token || "";
          sessionHeaderToken = r.data.session_token || "";
          BOOT.authenticated = true;
          return true;
        }}
      }}
      window.location.href = "/login?next=/go";
      return false;
    }}

    function updateAppBadge(cnt) {{
      if ("setAppBadge" in navigator) {{
        if (cnt > 0) navigator.setAppBadge(cnt).catch(() => {{}});
        else navigator.clearAppBadge().catch(() => {{}});
      }}
    }}

    async function setupServiceWorkerAndPushBanner() {{
      const banner = document.getElementById("pushBanner");
      const bTxt = document.getElementById("pushBannerText");
      const bBtn = document.getElementById("pushBannerBtn");
      const btnTest = document.getElementById("btnTestPush");

      const tg = window.Telegram && window.Telegram.WebApp;
      const inTgMiniApp = Boolean(tg && tg.initData);
      const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
      const isStandalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;

      if ("serviceWorker" in navigator) {{
        try {{
          swReg = await navigator.serviceWorker.register("/sw-decisions.js", {{ scope: "/" }});
          navigator.serviceWorker.addEventListener("message", (ev) => {{
            if (ev.data && (ev.data.type === "ALFA_PUSH_ARRIVED" || ev.data.type === "ALFA_PUSH_OPENED")) {{
              loadSnapshot();
            }}
          }});
        }} catch (_) {{}}
      }}

      if (inTgMiniApp) {{
        banner.style.display = "flex";
        bTxt.textContent = "Хочешь отдельную иконку на экран iPhone с системными пушами Apple?";
        bBtn.textContent = "📲 В Safari";
        bBtn.onclick = async () => {{
          const r = await apiFetch("/api/decisions/magic_link", {{ method: "POST", body: "{{}}" }});
          if (r.data && r.data.url) {{
            if (tg.openLink) tg.openLink(r.data.url);
            else window.open(r.data.url, "_blank");
          }}
        }};
        return;
      }}

      if (isIOS && !isStandalone) {{
        banner.style.display = "flex";
        bTxt.textContent = "Для системных уведомлений iPhone нажми внизу Safari «Поделиться ⬆️ → На экран Домой».";
        bBtn.style.display = "none";
        return;
      }}

      if (!("PushManager" in window) || !swReg || !(state.push && state.push.vapid_public_key)) {{
        banner.style.display = "none";
        return;
      }}

      const existingSub = await swReg.pushManager.getSubscription();
      if (existingSub) {{
        banner.style.display = "none";
        btnTest.style.display = "inline-flex";
        return;
      }}

      banner.style.display = "flex";
      bBtn.style.display = "inline-block";
      bTxt.textContent = "Включи системные Push-уведомления на этот iPhone, чтобы одобрять запросы прямо с экрана блокировки.";
      bBtn.textContent = "🔔 Включить";
      bBtn.onclick = async () => {{
        try {{
          const perm = await Notification.requestPermission();
          if (perm !== "granted") {{
            toast("Разреши уведомления в настройках iPhone");
            return;
          }}
          const sub = await swReg.pushManager.subscribe({{
            userVisibleOnly: true,
            applicationServerKey: urlBase64ToUint8Array(state.push.vapid_public_key)
          }});
          const subJson = sub.toJSON();
          const r = await apiFetch("/api/push/subscribe", {{
            method: "POST",
            body: JSON.stringify({{
              endpoint: subJson.endpoint,
              keys: subJson.keys,
              label: isIOS ? "iPhone владельца" : "Устройство владельца"
            }})
          }});
          if (r.data && r.data.ok) {{
            banner.style.display = "none";
            btnTest.style.display = "inline-flex";
            toast("🔔 Уведомления на iPhone включены!");
          }}
        }} catch (e) {{
          toast("Не удалось подключить Push");
        }}
      }};
    }}

    function switchTab(tab) {{
      activeTab = tab;
      document.getElementById("tabPending").classList.toggle("active", tab === "pending");
      document.getElementById("tabAuto").classList.toggle("active", tab === "auto");
      document.getElementById("tabCmd").classList.toggle("active", tab === "cmd");
      document.getElementById("secPending").style.display = tab === "pending" ? "block" : "none";
      document.getElementById("secAuto").style.display = tab === "auto" ? "block" : "none";
      document.getElementById("secCmd").style.display = tab === "cmd" ? "block" : "none";
      renderThumbBar();
    }}

    function renderThumbBar() {{
      const bar = document.getElementById("thumbBar");
      if (activeTab !== "pending" || !state.cards.length) {{
        bar.style.display = "none";
        return;
      }}
      const top = state.cards[0];
      bar.style.display = "block";
      document.getElementById("btnApprove").textContent = top.approve_label || "✅ Одобрить в 1 тап";
      document.getElementById("btnReject").textContent = top.reject_label || "Отмена";
      document.getElementById("btnEdit").style.display = top.edit_mode === "none" ? "none" : "inline-block";
    }}

    function promoteCard(idx) {{
      if (idx <= 0 || idx >= state.cards.length) return;
      const picked = state.cards.splice(idx, 1)[0];
      state.cards.unshift(picked);
      render();
    }}

    function esc(s) {{
      const d = document.createElement("div");
      d.textContent = s || "";
      return d.innerHTML;
    }}

    function render() {{
      const pCnt = state.cards.length;
      const aCnt = state.autopilot.length;
      document.getElementById("cntPending").textContent = String(pCnt);
      document.getElementById("cntAuto").textContent = String(aCnt);
      updateAppBadge(pCnt);

      const fw = document.getElementById("focusWrap");
      const qr = document.getElementById("queueRest");

      if (!pCnt) {{
        fw.innerHTML = `
          <div class="zero-state">
            <div class="zero-title">✨ Всё решено — 0 хвостов</div>
            <div class="zero-sub">Тестовые ветки, сверки и ответы в «Мосте ИИ» идут сами на автопилоте. Когда понадобится твоё решение — прилетит пуш.</div>
          </div>`;
        qr.innerHTML = "";
      }} else {{
        const c = state.cards[0];
        const prevBtn = c.preview_url
          ? `<a class="preview-link" href="${{esc(c.preview_url)}}" target="_blank" rel="noopener">👁️ Открыть живой предпросмотр</a>`
          : "";
        const ph = c.edit_mode === "message_text"
          ? "Отредактируй или надиктуй текст перед отправкой клиенту…"
          : "Короткое уточнение голосом или текстом (необязательно)…";
        fw.innerHTML = `
          <article class="focus-card">
            <div class="card-head">
              <span class="badge">${{esc(c.badge)}}</span>
              <span class="step-pill num">1 из ${{pCnt}}</span>
            </div>
            <h1 class="card-title">${{esc(c.title)}}</h1>
            <pre class="card-body">${{esc(c.body)}}</pre>
            ${{prevBtn}}
            <div id="editBox" class="edit-box">
              <textarea id="editNote" class="textarea" placeholder="${{ph}}">${{esc(c.initial_text || "")}}</textarea>
            </div>
          </article>`;

        qr.innerHTML = state.cards.slice(1).map((item, i) => `
          <div class="mini-row" onclick="promoteCard(${{i + 1}})">
            <div>
              <div class="mini-title">${{esc(item.title)}}</div>
              <div class="mini-sub">${{esc(item.badge)}}</div>
            </div>
            <span class="step-pill">Открыть →</span>
          </div>`).join("");
      }}

      const al = document.getElementById("autoList");
      al.innerHTML = aCnt
        ? state.autopilot.map((a) => `
            <div class="feed-item">
              <div class="feed-title">🤖 ${{esc(a.title)}}</div>
              <div class="feed-sub">${{esc(a.detail)}}</div>
            </div>`).join("")
        : `<div class="zero-state"><div class="zero-sub">Пока нет записей автопилота</div></div>`;

      renderThumbBar();
    }}

    async function actOnTop(decision) {{
      if (!state.cards.length) return;
      const top = state.cards[0];
      const editBox = document.getElementById("editBox");
      const editNoteEl = document.getElementById("editNote");
      let note = "";
      if (editBox && editBox.classList.contains("open") && editNoteEl) {{
        note = editNoteEl.value.trim();
      }}
      vibrate(18);
      state.cards.shift();
      render();

      const payload = Object.assign({{}}, top, {{ decision, note }});
      const r = await apiFetch("/api/decisions/act", {{
        method: "POST",
        body: JSON.stringify(payload)
      }});
      if (r.data && r.data.ok) {{
        toast("✓ " + (r.data.message || "Выполнено"));
        loadSnapshot();
      }} else {{
        toast("⚠️ Ошибка: " + ((r.data && r.data.error) || "повтори попытку"));
        loadSnapshot();
      }}
    }}

    async function loadSnapshot() {{
      const r = await apiFetch("/api/decisions");
      if (r.status === 401) {{
        await ensureAuth();
        return;
      }}
      if (r.data && r.data.ok) {{
        state = r.data;
        render();
      }}
    }}

    document.getElementById("btnApprove").addEventListener("click", () => actOnTop("approve"));
    document.getElementById("btnReject").addEventListener("click", () => actOnTop("reject"));
    document.getElementById("btnEdit").addEventListener("click", () => {{
      const b = document.getElementById("editBox");
      if (!b) return;
      b.classList.toggle("open");
      if (b.classList.contains("open")) document.getElementById("editNote").focus();
    }});
    document.getElementById("btnRefresh").addEventListener("click", () => {{ vibrate(10); loadSnapshot(); }});
    document.getElementById("btnTheme").addEventListener("click", () => {{
      const cur = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
      document.documentElement.setAttribute("data-theme", cur);
      document.getElementById("btnTheme").textContent = cur === "light" ? "🌙" : "☀️";
    }});
    document.getElementById("btnTestPush").addEventListener("click", async () => {{
      const r = await apiFetch("/api/push/test", {{ method: "POST", body: "{{}}" }});
      if (r.data && r.data.ok) toast("🔔 Тестовый пуш отправлен на твой iPhone!");
      else toast("Не удалось отправить тестовый пуш");
    }});
    document.getElementById("btnSendCmd").addEventListener("click", async () => {{
      const inp = document.getElementById("cmdInput");
      const val = inp.value.trim();
      if (!val) return;
      vibrate(18);
      inp.value = "";
      const r = await apiFetch("/api/decisions/act", {{
        method: "POST",
        body: JSON.stringify({{ kind: "quick_command", note: val }})
      }});
      if (r.data && r.data.ok) {{
        toast("✓ Поручение передано в работу ИИ");
        switchTab("auto");
        loadSnapshot();
      }}
    }});

    (async () => {{
      const ok = await ensureAuth();
      if (!ok) return;
      await loadSnapshot();
      await setupServiceWorkerAndPushBanner();
    }})();
  </script>
</body>
</html>
"""
