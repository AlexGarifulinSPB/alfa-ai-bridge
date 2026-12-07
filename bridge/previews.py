"""Интерактивные HTML-страницы предпросмотра для «Альфа · Мост ИИ» (брендбук пульта ЭЗС + Executive Luxury)."""
from __future__ import annotations

import html
from datetime import date, datetime, timedelta, timezone
from typing import Any

from bridge.ui_template import _COMMON_CSS

MSK_TZ = timezone(timedelta(hours=3))

_PREVIEW_CSS = r"""
    :root, [data-theme="dark"] {
      --pult-accent: #f08400;
      --pult-accent-soft: rgba(240, 132, 0, 0.16);
      --pult-accent-border: rgba(240, 132, 0, 0.45);
    }
    [data-theme="light"] {
      --pult-accent: #d97200;
      --pult-accent-soft: rgba(217, 114, 0, 0.12);
      --pult-accent-border: rgba(217, 114, 0, 0.38);
    }

    .preview-shell {
      width: 100%;
      max-width: 1920px;
      margin: 0 auto;
      padding: 20px 28px 40px;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }
    @media (max-width: 720px) {
      .preview-shell { padding: 12px 14px 32px; gap: 14px; }
    }

    .top-bar {
      background: var(--bg-surface);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 12px 18px;
      box-shadow: var(--shadow-card);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }

    .top-left, .top-right {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
    }

    .back-link {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 9px 14px;
      border-radius: 10px;
      border: 1px solid var(--border-strong);
      background: var(--bg-elevated);
      color: var(--text-main);
      text-decoration: none;
      font-weight: 600;
      font-size: 13px;
    }
    .back-link:hover { background: var(--bg-hover); }

    .btn-pill {
      padding: 8px 14px;
      border-radius: 999px;
      border: 1px solid var(--border-strong);
      background: var(--bg-elevated);
      color: var(--text-main);
      cursor: pointer;
      font-size: 13px;
      font-weight: 600;
      transition: all 0.15s ease;
    }
    .btn-pill:hover { background: var(--bg-hover); }
    .btn-pill.active {
      background: var(--pult-accent-soft);
      border-color: var(--pult-accent-border);
      color: var(--pult-accent);
    }

    .btn-orange {
      padding: 9px 16px;
      border-radius: 10px;
      border: 1px solid var(--pult-accent);
      background: var(--pult-accent);
      color: #ffffff;
      cursor: pointer;
      font-size: 13px;
      font-weight: 700;
    }

    .hero-panel, .card-panel {
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 18px 22px;
      box-shadow: var(--shadow-card);
    }

    .hero-title {
      font-size: 21px;
      font-weight: 700;
      letter-spacing: -0.01em;
      margin-bottom: 6px;
    }
    .hero-sub { color: var(--text-sec); font-size: 14px; }

    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 600;
      border: 1px solid transparent;
      white-space: nowrap;
    }
    .badge-orange { background: var(--pult-accent-soft); color: var(--pult-accent); border-color: var(--pult-accent-border); }
    .badge-sky { background: var(--sky-soft); color: var(--sky); border-color: var(--border-sky); }
    .badge-emerald { background: var(--emerald-soft); color: var(--emerald); border-color: rgba(16, 185, 129, 0.35); }
    .badge-amber { background: var(--amber-soft); color: var(--amber); border-color: rgba(245, 158, 11, 0.38); }
    .badge-rose { background: var(--rose-soft); color: var(--rose); border-color: rgba(244, 63, 94, 0.38); }
    .badge-muted { background: var(--bg-elevated); color: var(--text-sec); border-color: var(--border-strong); }

    .sec-head {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 14px;
    }
    .sec-title { font-size: 17px; font-weight: 700; }

    /* Таблица станций и заявок (брендбук пульта ЭЗС: hairline, на телефоне строка = карточка) */
    .tbl-wrap { width: 100%; overflow-x: auto; }
    table.pult-tbl {
      width: 100%;
      border-collapse: collapse;
      font-size: 14px;
      font-variant-numeric: tabular-nums;
    }
    table.pult-tbl th, table.pult-tbl td {
      padding: 11px 12px;
      border-bottom: 1px solid var(--border);
      text-align: left;
      vertical-align: middle;
    }
    table.pult-tbl th {
      color: var(--text-sec);
      font-size: 13px;
      font-weight: 600;
      background: var(--bg-inset);
    }

    @media (max-width: 760px) {
      table.pult-tbl thead { display: none; }
      table.pult-tbl, table.pult-tbl tbody, table.pult-tbl tr, table.pult-tbl td {
        display: block;
        width: 100%;
      }
      table.pult-tbl tr {
        background: var(--bg-inset);
        border: 1px solid var(--border);
        border-radius: 14px;
        padding: 12px 14px;
        margin-bottom: 12px;
      }
      table.pult-tbl td {
        padding: 6px 0;
        border-bottom: 1px dashed var(--border);
        white-space: normal;
        word-break: break-word;
      }
      table.pult-tbl td:last-child { border-bottom: none; }
      table.pult-tbl td::before {
        content: attr(data-label);
        display: block;
        font-size: 12px;
        font-weight: 600;
        color: var(--text-muted);
        margin-bottom: 2px;
      }
    }

    /* Карточка станции с закреплённой шапкой, × и Escape */
    .station-drawer {
      background: var(--bg-surface);
      border: 1px solid var(--pult-accent-border);
      border-radius: 16px;
      max-height: 540px;
      overflow-y: auto;
      box-shadow: var(--shadow-card);
    }
    .station-drawer.closed { display: none; }
    .station-sticky-head {
      position: sticky;
      top: 0;
      z-index: 10;
      background: var(--bg-elevated);
      border-bottom: 1px solid var(--border-strong);
      padding: 14px 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    .close-x {
      width: 34px;
      height: 34px;
      border-radius: 9px;
      border: 1px solid var(--border-strong);
      background: var(--bg-surface);
      color: var(--text-main);
      font-size: 18px;
      font-weight: 700;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }
    .station-body { padding: 18px 20px; }

    .kv-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
      gap: 12px;
    }
    .kv-item {
      background: var(--bg-inset);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .kv-label {
      font-size: 13px;
      color: var(--text-muted);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .kv-val {
      font-size: 15px;
      font-weight: 600;
      color: var(--text-main);
      font-variant-numeric: tabular-nums;
    }
    .empty-dash { color: var(--text-muted); font-weight: 500; }
    .empty-hint { font-size: 12px; color: var(--text-muted); opacity: 0.72; font-weight: 400; margin-left: 6px; }
    .src-tag {
      font-size: 12px;
      color: var(--text-sec);
      background: var(--bg-elevated);
      padding: 2px 8px;
      border-radius: 999px;
      border: 1px solid var(--border);
    }

    .diff-chip {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      margin-top: 4px;
      padding: 3px 9px;
      border-radius: 8px;
      background: var(--amber-soft);
      border: 1px solid rgba(245, 158, 11, 0.42);
      color: var(--amber);
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      width: fit-content;
    }
    .diff-tip {
      display: none;
      margin-top: 6px;
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--bg-elevated);
      border: 1px solid var(--border-strong);
      color: var(--text-sec);
      font-size: 13px;
    }
    .diff-chip.open + .diff-tip { display: block; }

    .role-switcher { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }
    .hubex-btn {
      padding: 7px 12px;
      border-radius: 8px;
      border: 1px solid var(--border-strong);
      background: var(--bg-elevated);
      color: var(--text-muted);
      font-size: 13px;
      font-weight: 600;
      cursor: not-allowed;
      opacity: 0.72;
    }
    .hidden-by-role { display: none !important; }
"""


def _format_ticket_badge(opened: date, term_days: int | None, closed: date | None, today: date) -> tuple[str, str, str]:
    """Считает плановую дату и статус срока на текущую дату МСК (ежедневный живой пересчёт)."""
    if term_days is None:
        return "—", "badge-muted", "срок не определён"
    plan_dt = opened + timedelta(days=term_days)
    plan_str = plan_dt.strftime("%d.%m.%Y")
    ref_dt = closed or today
    rem = (plan_dt - ref_dt).days
    if closed is not None:
        if rem < 0:
            return plan_str, "badge-rose", f"выполнена с просрочкой {abs(rem)} дн."
        return plan_str, "badge-emerald", "выполнена в срок"
    if rem < 0:
        return plan_str, "badge-rose", f"просрочена на {abs(rem)} дн."
    if rem <= 1:
        return plan_str, "badge-amber", f"срок истекает ({max(0, rem)} дн.)"
    return plan_str, "badge-emerald", f"в срок (осталось {rem} дн.)"


def _render_ezs_pilot_preview(room: dict[str, Any], agreement: dict[str, Any], display_name: str) -> str:
    room_id = html.escape(str(room.get("id") or "partner_room"))
    room_title = html.escape(str(room.get("title") or "PartnerWorkspace"))
    agr_title = html.escape(str(agreement.get("title") or "Тестовый контур пульта ЭЗС"))
    dl_note = html.escape(str(agreement.get("deadline_note") or "Предпросмотр на стенде"))
    bg_note = html.escape(str(agreement.get("budget_note") or "По условиям этапа"))
    user_esc = html.escape(display_name)

    today = datetime.now(MSK_TZ).date()
    today_str = today.strftime("%d.%m.%Y")

    # Учебные заявки с ежедневным пересчётом относительно текущей даты МСК:
    # 1) ПО: Д-ТЕСТ-01 п. 4.6.2 (5 дн.) — возникла позавчера -> в срок
    # 2) Оборудование: Д-ТЕСТ-01 п. 4.6.1 (7 дн.) — возникла 6 дн. назад -> истекает (1 дн.)
    # 3) Оборудование: Д-ТЕСТ-01 п. 4.6.1 (7 дн.) — возникла 11 дн. назад -> просрочена на 4 дн.
    # 4) Другое: срок не определён
    t1_open = today - timedelta(days=2)
    t2_open = today - timedelta(days=6)
    t3_open = today - timedelta(days=11)
    t4_open = today - timedelta(days=3)

    t1_plan, t1_cls, t1_lbl = _format_ticket_badge(t1_open, 5, None, today)
    t2_plan, t2_cls, t2_lbl = _format_ticket_badge(t2_open, 7, None, today)
    t3_plan, t3_cls, t3_lbl = _format_ticket_badge(t3_open, 7, None, today)
    t4_plan, t4_cls, t4_lbl = _format_ticket_badge(t4_open, None, None, today)

    return f"""<!DOCTYPE html>
<html lang="ru" data-theme="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{agr_title} — Предпросмотр</title>
  <style>{_COMMON_CSS}{_PREVIEW_CSS}</style>
</head>
<body>
  <main class="preview-shell">
    <header class="top-bar">
      <div class="top-left">
        <a class="back-link" href="/?room={room_id}">← Вернуться в кабинет согласования ({room_title})</a>
        <span class="badge badge-orange">Брендбук пульта ЭЗС · Пересчёт на {today_str}</span>
        <span class="badge badge-sky">Вы вошли как: {user_esc}</span>
      </div>
      <div class="top-right">
        <button type="button" class="btn-orange" id="btn-reopen-card">Открыть карточку ЭЗС ТЕСТ-001</button>
        <button type="button" class="btn-pill" id="btn-theme-toggle">Светлая тема</button>
      </div>
    </header>

    <section class="hero-panel">
      <h1 class="hero-title">{agr_title}</h1>
      <p class="hero-sub">
        Учтены все 9 правок брендбука пульта ЭЗС: утверждённая роль «Аналитик» (вариант Б), прочерки «—», короткая метка «⚠ расходится» (скрыта у Наблюдателя), три даты «Возникла · План · Выполнена» с ежедневным пересчётом, раздельные пункты договора ПО/оборудование и адаптивные карточки для смартфона.
        Срок этапа: <strong>{dl_note}</strong> · Условия: <strong>{bg_note}</strong>
      </p>
      <div class="role-switcher" role="group" aria-label="Переключатель ролей">
        <button type="button" class="btn-pill active" id="role-director" data-role="director">Руководитель</button>
        <button type="button" class="btn-pill" id="role-analyst" data-role="analyst">Аналитик (утверждённый вариант Б)</button>
        <button type="button" class="btn-pill" id="role-observer" data-role="observer">Наблюдатель</button>
      </div>
      <p class="hero-sub" id="role-summary" style="margin-top:10px;">
        Сейчас открыта роль <strong>Руководитель</strong>: видны денежные блоки, источники полей и панель действий HubEx (на стенде «не подключено»).
      </p>
    </section>

    <!-- Список станций: в таблице только № ЭЗС и № локации, начало и конец гарантии — двумя столбцами -->
    <section class="card-panel">
      <div class="sec-head">
        <h2 class="sec-title">Реестр станций (учебный контур)</h2>
        <span class="badge badge-muted">Единицы и «№ договора от» вынесены в шапку столбцов</span>
      </div>
      <div class="tbl-wrap">
        <table class="pult-tbl">
          <thead>
            <tr>
              <th>№ ЭЗС</th>
              <th>№ локации</th>
              <th>Адрес (регион, населённый пункт, улица)</th>
              <th>Мощность, кВт</th>
              <th>№ договора от</th>
              <th>Начало гарантии</th>
              <th>Конец гарантии</th>
              <th class="fin-only">Поставка, ₽</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td data-label="№ ЭЗС"><strong>ЭЗС ТЕСТ-001</strong></td>
              <td data-label="№ локации">ЛОК-34-01</td>
              <td data-label="Адрес">Волгоградская, Волгоград, ш. Авиаторов, 12</td>
              <td data-label="Мощность, кВт">150</td>
              <td data-label="№ договора от">Д-ТЕСТ-01 от 15.01.2025</td>
              <td data-label="Начало гарантии">01.02.2025</td>
              <td data-label="Конец гарантии">31.12.2027</td>
              <td data-label="Поставка, ₽" class="fin-only">4 500 000</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- Карточка станции: закреплённая шапка с № ЭЗС и крестиком ×, Escape закрывает -->
    <section class="station-drawer" id="station-card" aria-label="Карточка станции ЭЗС ТЕСТ-001">
      <div class="station-sticky-head">
        <div class="top-left">
          <strong class="sec-title">Карточка станции · ЭЗС ТЕСТ-001</strong>
          <span class="badge badge-emerald">Объект посещён</span>
        </div>
        <div class="top-right">
          <span class="hero-sub" style="font-size:12px;">Закрыть: Esc</span>
          <button type="button" class="close-x" id="btn-close-card" title="Закрыть карточку (Escape)">×</button>
        </div>
      </div>

      <div class="station-body">
        <div class="kv-grid">
          <div class="kv-item">
            <div class="kv-label"><span>Заводской и сетевой номер</span><span class="src-tag src-meta">Паспорт</span></div>
            <div class="kv-val">Зав. № ЗН-0001 · Код станции: TEST-0001</div>
          </div>

          <div class="kv-item">
            <div class="kv-label"><span>Оперативный статус</span><span class="src-tag src-meta">Царь.Таблица</span></div>
            <div class="kv-val">Работает (сессия сегодня 10:00)</div>
            <button type="button" class="diff-chip src-meta" data-tip="tip-status">⚠ расходится</button>
            <div class="diff-tip src-meta" id="tip-status">Царь.Таблица: «Работает» · CRM Dataworker: «На ремонте» (срез 07:59). На экране показан эталон Царь.Таблицы.</div>
          </div>

          <div class="kv-item">
            <div class="kv-label"><span>Бренд, модель и мощность, кВт</span><span class="src-tag src-meta">Царь.Таблица + CRM</span></div>
            <div class="kv-val">ТестЭнерго · Модель У-150 · 150</div>
            <button type="button" class="diff-chip src-meta" data-tip="tip-power">⚠ расходится</button>
            <div class="diff-tip src-meta" id="tip-power">Царь.Таблица: «Модель У-150, 150 кВт» · В CRM Dataworker модель и мощность не заполнены (—).</div>
          </div>

          <div class="kv-item">
            <div class="kv-label"><span>Адрес площадки</span><span class="src-tag src-meta">CRM Dataworker</span></div>
            <div class="kv-val">Волгоградская, Волгоград, ш. Авиаторов, 12</div>
          </div>

          <div class="kv-item">
            <div class="kv-label"><span>Поверка счётчика и последнее ТО</span><span class="src-tag src-meta">CRM Dataworker</span></div>
            <div class="kv-val">
              Поверка: <span class="empty-dash">—</span> <span class="empty-hint">сведения ожидаются</span> ·
              ТО: <span class="empty-dash">—</span>
            </div>
          </div>

          <div class="kv-item fin-only">
            <div class="kv-label"><span>Денежные условия и претензии, ₽</span><span class="src-tag src-meta">Финансы</span></div>
            <div class="kv-val">Договор 4 500 000 · Неустойка: 0 · Претензии: —</div>
          </div>
        </div>
      </div>
    </section>

    <!-- Таблица заявок HubEx: в столбцах № ЭЗС и № локации; сначала описание неисправности, номер вторым; 3 даты Возникла · План · Выполнена -->
    <section class="card-panel">
      <div class="sec-head">
        <div>
          <h2 class="sec-title">Заявки HubEx: индикатор планового срока (пересчёт каждый день)</h2>
          <div class="hero-sub">Отдельно от «Экрана дня» CRM и поручений в «Курсе». Пункт договора хранится раздельно для ПО и для оборудования.</div>
        </div>
        <span class="badge badge-orange">Кнопки HubEx на стенде: не подключено</span>
      </div>

      <div class="tbl-wrap">
        <table class="pult-tbl">
          <thead>
            <tr>
              <th>№ ЭЗС</th>
              <th>№ локации</th>
              <th>Неисправность и № заявки</th>
              <th>Характер и норма договора</th>
              <th>Возникла · План · Выполнена</th>
              <th>Статус срока (на {today_str})</th>
              <th class="hubex-col">Действие HubEx</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td data-label="№ ЭЗС">ЭЗС ТЕСТ-001</td>
              <td data-label="№ локации">ЛОК-34-01</td>
              <td data-label="Неисправность и № заявки"><strong>Сбой прошивки контроллера связи</strong> · заявка № ТЕСТ-101</td>
              <td data-label="Характер и норма договора">ПО · Д-ТЕСТ-01 п. 4.6.2 (5 дн.)</td>
              <td data-label="Возникла · План · Выполнена">{t1_open.strftime("%d.%m.%Y")} · {t1_plan} · <span class="empty-dash">—</span></td>
              <td data-label="Статус срока"><span class="badge {t1_cls}">{t1_lbl}</span></td>
              <td data-label="Действие HubEx" class="hubex-col"><button type="button" class="hubex-btn" disabled>Принять (не подключено)</button></td>
            </tr>
            <tr>
              <td data-label="№ ЭЗС">ЭЗС ТЕСТ-001</td>
              <td data-label="№ локации">ЛОК-34-01</td>
              <td data-label="Неисправность и № заявки"><strong>Замена силового контактора разъёма</strong> · заявка № ТЕСТ-102</td>
              <td data-label="Характер и норма договора">Оборудование · Д-ТЕСТ-01 п. 4.6.1 (7 дн.)</td>
              <td data-label="Возникла · План · Выполнена">{t2_open.strftime("%d.%m.%Y")} · {t2_plan} · <span class="empty-dash">—</span></td>
              <td data-label="Статус срока"><span class="badge {t2_cls}">{t2_lbl}</span></td>
              <td data-label="Действие HubEx" class="hubex-col"><button type="button" class="hubex-btn" disabled>Напомнить (не подключено)</button></td>
            </tr>
            <tr>
              <td data-label="№ ЭЗС">ЭЗС ТЕСТ-001</td>
              <td data-label="№ локации">ЛОК-34-01</td>
              <td data-label="Неисправность и № заявки"><strong>Отказ силового модуля 50 кВт</strong> · заявка № ТЕСТ-103</td>
              <td data-label="Характер и норма договора">Оборудование · Д-ТЕСТ-01 п. 4.6.1 (7 дн.)</td>
              <td data-label="Возникла · План · Выполнена">{t3_open.strftime("%d.%m.%Y")} · {t3_plan} · <span class="empty-dash">—</span></td>
              <td data-label="Статус срока"><span class="badge {t3_cls}">{t3_lbl}</span></td>
              <td data-label="Действие HubEx" class="hubex-col"><button type="button" class="hubex-btn" disabled>Вернуть (не подключено)</button></td>
            </tr>
            <tr>
              <td data-label="№ ЭЗС">ЭЗС ТЕСТ-001</td>
              <td data-label="№ локации">ЛОК-34-01</td>
              <td data-label="Неисправность и № заявки"><strong>Согласование пропуска на территорию</strong> · заявка № ТЕСТ-104</td>
              <td data-label="Характер и норма договора">Другое · пункт не задан</td>
              <td data-label="Возникла · План · Выполнена">{t4_open.strftime("%d.%m.%Y")} · <span class="empty-dash">—</span> · <span class="empty-dash">—</span></td>
              <td data-label="Статус срока"><span class="badge {t4_cls}">{t4_lbl}</span></td>
              <td data-label="Действие HubEx" class="hubex-col"><button type="button" class="hubex-btn" disabled>Закрыть (не подключено)</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </main>

  <script>
    (function () {{
      const root = document.documentElement;
      const themeBtn = document.getElementById("btn-theme-toggle");
      const summary = document.getElementById("role-summary");
      const drawer = document.getElementById("station-card");
      const closeBtn = document.getElementById("btn-close-card");
      const reopenBtn = document.getElementById("btn-reopen-card");

      let theme = "dark";
      try {{ theme = localStorage.getItem("alfa_bridge_theme") || "dark"; }} catch (e) {{}}
      function applyTheme(next) {{
        theme = next === "light" ? "light" : "dark";
        root.setAttribute("data-theme", theme);
        if (themeBtn) themeBtn.textContent = theme === "dark" ? "Светлая тема" : "Тёмная тема";
        try {{ localStorage.setItem("alfa_bridge_theme", theme); }} catch (e) {{}}
      }}
      applyTheme(theme);
      if (themeBtn) themeBtn.addEventListener("click", function () {{ applyTheme(theme === "dark" ? "light" : "dark"); }});

      if (closeBtn && drawer) {{
        closeBtn.addEventListener("click", function () {{ drawer.classList.add("closed"); }});
      }}
      if (reopenBtn && drawer) {{
        reopenBtn.addEventListener("click", function () {{ drawer.classList.remove("closed"); }});
      }}
      document.addEventListener("keydown", function (ev) {{
        if (ev.key === "Escape" && drawer) drawer.classList.add("closed");
      }});

      const ROLE_DESCS = {{
        director: "Сейчас открыта роль <strong>Руководитель</strong>: видны денежные блоки, источники данных, метки расхождений и кнопки HubEx (не подключено).",
        analyst: "Сейчас открыта роль <strong>Аналитик</strong> (утверждённый вариант Б): видны денежные блоки и расхождения источников, но без кнопок действий HubEx и без управления доступом.",
        observer: "Сейчас открыта роль <strong>Наблюдатель</strong>: только чистый экран станций и сроков — денежные блоки, названия источников и метки расхождений скрыты."
      }};

      function applyRole(mode) {{
        const showMoney = (mode === "director" || mode === "analyst");
        const showHubex = (mode === "director");
        const showSourceMeta = (mode !== "observer");
        document.querySelectorAll(".fin-only").forEach(function (el) {{
          el.classList.toggle("hidden-by-role", !showMoney);
        }});
        document.querySelectorAll(".hubex-col").forEach(function (el) {{
          el.classList.toggle("hidden-by-role", !showHubex);
        }});
        document.querySelectorAll(".src-meta").forEach(function (el) {{
          el.classList.toggle("hidden-by-role", !showSourceMeta);
        }});
        document.querySelectorAll("[data-role]").forEach(function (btn) {{
          btn.classList.toggle("active", btn.dataset.role === mode);
        }});
        if (summary && ROLE_DESCS[mode]) summary.innerHTML = ROLE_DESCS[mode];
      }}

      document.querySelectorAll("[data-role]").forEach(function (btn) {{
        btn.addEventListener("click", function () {{ applyRole(btn.dataset.role); }});
      }});
      document.querySelectorAll(".diff-chip").forEach(function (chip) {{
        chip.addEventListener("click", function () {{ chip.classList.toggle("open"); }});
      }});
      applyRole("director");
    }})();
  </script>
</body>
</html>
"""


def render_preview_html(
    room: dict[str, Any],
    agreement: dict[str, Any],
    *,
    role: str,
    display_name: str,
) -> str:
    """Рендерит защищённую страницу предпросмотра для договорённости в комнате Моста."""
    room_id = str(room.get("id") or "")
    agr_id = str(agreement.get("id") or "")
    title_low = str(agreement.get("title") or "").lower()
    if (room_id == "partner_room" and agr_id == "hyd-68869-1") or "эзс" in title_low:
        return _render_ezs_pilot_preview(room, agreement, display_name)

    room_esc = html.escape(str(room.get("title") or room_id))
    agr_title = html.escape(str(agreement.get("title") or "Предпросмотр"))
    agr_desc = html.escape(str(agreement.get("description") or ""))
    stage_esc = html.escape(str(agreement.get("stage") or "proposal"))
    diff_esc = html.escape(str(agreement.get("diff_summary") or "Изменение готово к просмотру."))
    dl_esc = html.escape(str(agreement.get("deadline_note") or "уточняется"))
    bg_esc = html.escape(str(agreement.get("budget_note") or "по согласованию"))
    user_esc = html.escape(display_name)
    _ = role

    return f"""<!DOCTYPE html>
<html lang="ru" data-theme="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{agr_title} — Предпросмотр</title>
  <style>{_COMMON_CSS}{_PREVIEW_CSS}</style>
</head>
<body>
  <main class="preview-shell">
    <header class="top-bar">
      <div class="top-left">
        <a class="back-link" href="/?room={html.escape(room_id)}">← Вернуться в кабинет согласования ({room_esc})</a>
        <span class="badge badge-sky">Вы вошли как: {user_esc}</span>
      </div>
      <div class="top-right">
        <span class="badge badge-orange">Статус: {stage_esc}</span>
      </div>
    </header>
    <section class="hero-panel">
      <h1 class="hero-title">{agr_title}</h1>
      <p class="hero-sub">{agr_desc}</p>
    </section>
    <section class="card-panel">
      <div class="kv-grid">
        <div class="kv-item">
          <div class="kv-label"><span>Срок</span></div>
          <div class="kv-val">{dl_esc}</div>
        </div>
        <div class="kv-item">
          <div class="kv-label"><span>Условия</span></div>
          <div class="kv-val">{bg_esc}</div>
        </div>
        <div class="kv-item">
          <div class="kv-label"><span>Описание изменений</span></div>
          <div class="kv-val">{diff_esc}</div>
        </div>
      </div>
    </section>
  </main>
</body>
</html>
"""
