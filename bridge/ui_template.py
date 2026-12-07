"""HTML-шаблоны Executive Luxury (Geneva Onyx & Brushed Champagne / Geneva Cotton) для «Альфа · Мост ИИ»."""
from __future__ import annotations

import html
import json
from typing import Any

from bridge.auth import default_rooms_for_role


_COMMON_CSS = r"""
    :root, [data-theme="dark"] {
      --bg-canvas: #0E1012;
      --bg-ambient-1: rgba(212, 185, 130, 0.065);
      --bg-ambient-2: rgba(127, 163, 190, 0.045);
      --bg-surface: rgba(21, 24, 28, 0.92);
      --bg-surface-solid: #15181C;
      --bg-elevated: #1C2026;
      --bg-hover: #242A32;
      --bg-inset: #090B0D;
      --border: rgba(236, 234, 228, 0.09);
      --border-strong: rgba(236, 234, 228, 0.17);
      --border-gold: rgba(212, 185, 130, 0.42);
      --border-sky: rgba(127, 163, 190, 0.38);
      --text-main: #ECEAE4;
      --text-sec: #A8AEB8;
      --text-muted: #7C8492;
      --gold: #D4B982;
      --gold-strong: #C2A368;
      --gold-soft: rgba(212, 185, 130, 0.13);
      --sky: #7FA3BE;
      --sky-soft: rgba(127, 163, 190, 0.14);
      --emerald: #6BC497;
      --emerald-soft: rgba(107, 196, 151, 0.14);
      --amber: #D9A55B;
      --amber-soft: rgba(217, 165, 91, 0.14);
      --rose: #D97775;
      --rose-soft: rgba(217, 119, 117, 0.14);
      --shadow-card: inset 0 1px 0 rgba(255, 255, 255, 0.045), 0 10px 28px -8px rgba(0, 0, 0, 0.46);
      --shadow-glow-gold: 0 0 24px rgba(212, 185, 130, 0.12);
      --btn-gold-bg: linear-gradient(180deg, #E4CDA0 0%, #C6A870 100%);
      --btn-gold-border: #DEC492;
      --btn-gold-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.48), inset 0 -1px 0 rgba(18, 16, 11, 0.32), 0 2px 8px rgba(0, 0, 0, 0.44);
      --btn-gold-text: #12100B;
      --btn-sky-bg: linear-gradient(180deg, #93B5CE 0%, #6E93AF 100%);
      --btn-sky-border: #8CB0CA;
      --btn-sky-text: #0A1016;
      --btn-sec-bg: linear-gradient(180deg, #20252C 0%, #16191E 100%);
      --btn-sec-hover-bg: linear-gradient(180deg, #272D36 0%, #1B1F26 100%);
      --btn-sec-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.075), 0 2px 5px rgba(0, 0, 0, 0.34);
      --trough-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.65), 0 1px 0 rgba(255, 255, 255, 0.04);
    }

    [data-theme="light"] {
      --bg-canvas: #F4F2EC;
      --bg-ambient-1: rgba(125, 96, 40, 0.055);
      --bg-ambient-2: rgba(45, 95, 126, 0.04);
      --bg-surface: rgba(252, 251, 248, 0.95);
      --bg-surface-solid: #FCFBF8;
      --bg-elevated: #EFECE4;
      --bg-hover: #E6E1D6;
      --bg-inset: #E7E3D8;
      --border: rgba(22, 24, 27, 0.10);
      --border-strong: rgba(22, 24, 27, 0.19);
      --border-gold: rgba(125, 96, 40, 0.38);
      --border-sky: rgba(45, 95, 126, 0.34);
      --text-main: #16181B;
      --text-sec: #4B5058;
      --text-muted: #6C727C;
      --gold: #7D6028;
      --gold-strong: #664D1E;
      --gold-soft: rgba(125, 96, 40, 0.10);
      --sky: #2D5F7E;
      --sky-soft: rgba(45, 95, 126, 0.10);
      --emerald: #1F6F4A;
      --emerald-soft: rgba(31, 111, 74, 0.10);
      --amber: #8E5814;
      --amber-soft: rgba(142, 88, 20, 0.10);
      --rose: #A63438;
      --rose-soft: rgba(166, 52, 56, 0.10);
      --shadow-card: inset 0 1px 0 rgba(255, 255, 255, 0.85), 0 8px 24px -8px rgba(22, 24, 27, 0.07);
      --shadow-glow-gold: 0 0 18px rgba(125, 96, 40, 0.10);
      --btn-gold-bg: linear-gradient(180deg, #947335 0%, #765923 100%);
      --btn-gold-border: #6B501E;
      --btn-gold-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.28), inset 0 -1px 0 rgba(0, 0, 0, 0.22), 0 2px 6px rgba(125, 96, 40, 0.22);
      --btn-gold-text: #FFFFFF;
      --btn-sky-bg: linear-gradient(180deg, #3A7296 0%, #285673 100%);
      --btn-sky-border: #244D68;
      --btn-sky-text: #FFFFFF;
      --btn-sec-bg: linear-gradient(180deg, #FFFFFF 0%, #F2EEE4 100%);
      --btn-sec-hover-bg: linear-gradient(180deg, #FFFFFF 0%, #EAE4D7 100%);
      --btn-sec-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.92), 0 1px 3px rgba(22, 24, 27, 0.08);
      --trough-shadow: inset 0 1px 2px rgba(22, 24, 27, 0.12), 0 1px 0 rgba(255, 255, 255, 0.8);
    }

    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

    html, body {
      min-height: 100%;
      background-color: var(--bg-canvas);
      background-image:
        radial-gradient(920px 440px at 8% -4%, var(--bg-ambient-1), transparent 65%),
        radial-gradient(880px 440px at 95% 2%, var(--bg-ambient-2), transparent 65%);
      color: var(--text-main);
      font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 14px;
      line-height: 1.55;
      -webkit-font-smoothing: antialiased;
    }
"""


_APP_CSS = r"""

    /* === BuildIndex Switchboard Topbar, 4-Room Segmented Rail & Quiet Actions === */
    .app-shell {
      max-width: 2140px !important;
      padding: 14px 24px 36px !important;
      gap: 16px !important;
    }
    .topbar {
      position: sticky;
      top: 10px;
      z-index: 60;
      min-height: 54px;
      padding: 8px 18px !important;
      border-radius: 14px !important;
      background: rgba(14, 16, 18, 0.84) !important;
      backdrop-filter: saturate(1.8) blur(20px) !important;
      -webkit-backdrop-filter: saturate(1.8) blur(20px) !important;
    }
    [data-theme="light"] .topbar {
      background: rgba(244, 242, 236, 0.90) !important;
    }
    .room-tabs {
      padding: 4px !important;
      gap: 3px !important;
      border-radius: 12px !important;
      background: var(--bg-inset) !important;
      border: 1px solid var(--border) !important;
    }
    .room-tab {
      border: 0 !important;
      background: transparent !important;
      box-shadow: none !important;
      padding: 6px 13px !important;
      border-radius: 9px !important;
      font-size: 13px !important;
      gap: 7px !important;
    }
    .room-tab:hover {
      background: rgba(120, 120, 128, 0.14) !important;
    }
    .room-tab.active {
      background: rgba(212, 185, 130, 0.15) !important;
      box-shadow: inset 2px 0 0 0 var(--gold), 0 1px 4px rgba(0, 0, 0, 0.28) !important;
    }
    .bi-more {
      position: relative;
    }
    .bi-more > summary {
      list-style: none;
      cursor: pointer;
      padding: 7px 12px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 600;
      color: var(--text-sec);
      background: rgba(120, 120, 128, 0.16);
      user-select: none;
    }
    .bi-more > summary::-webkit-details-marker { display: none; }
    .bi-more > summary:hover {
      color: var(--text-main);
      background: rgba(212, 185, 130, 0.18);
    }
    .bi-more-menu {
      position: absolute;
      right: 0;
      top: calc(100% + 8px);
      min-width: 230px;
      background: var(--bg-surface-solid);
      border: 1px solid var(--border-gold);
      border-radius: 12px;
      padding: 6px;
      box-shadow: 0 18px 40px rgba(0, 0, 0, 0.56);
      display: flex;
      flex-direction: column;
      gap: 4px;
      z-index: 95;
    }
    .bi-more-menu .ghost-btn {
      width: 100%;
      justify-content: flex-start;
      border: 0 !important;
      background: transparent !important;
      box-shadow: none !important;
      border-radius: 8px !important;
      padding: 8px 11px !important;
    }
    .bi-more-menu .ghost-btn:hover {
      background: rgba(212, 185, 130, 0.14) !important;
    }
    .btn-subtle {
      border: 0 !important;
      background: rgba(120, 120, 128, 0.18) !important;
      box-shadow: none !important;
      border-radius: 999px !important;
      padding: 6px 13px !important;
      font-size: 12.5px !important;
    }
    .btn-subtle:hover {
      background: rgba(212, 185, 130, 0.22) !important;
    }
    .bi-relay-strip {
      background: linear-gradient(165deg, #14171C 0%, #0B0D10 100%);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 12px 16px;
    }
    [data-theme="light"] .bi-relay-strip {
      background: linear-gradient(165deg, #FCFBF8 0%, #EFECE3 100%);
    }

    .app-shell {
      width: 100%;
      max-width: 1920px;
      margin: 0 auto;
      padding: 20px 28px 36px;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    .topbar {
      background: var(--bg-surface);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 14px 20px;
      box-shadow: var(--shadow-card);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }

    .brand-cluster { display: flex; align-items: center; gap: 14px; min-width: 0; }

    .brand-mark {
      width: 44px;
      height: 44px;
      border-radius: 12px;
      background: linear-gradient(145deg, rgba(212, 185, 130, 0.22), rgba(127, 163, 190, 0.12));
      border: 1px solid var(--border-gold);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 19px;
      font-weight: 800;
      color: var(--gold);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.18), var(--shadow-glow-gold);
      flex-shrink: 0;
    }

    .brand-info { display: flex; flex-direction: column; gap: 3px; }
    .brand-row { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
    .brand-title { font-size: 18px; font-weight: 700; letter-spacing: -0.015em; }
    .brand-sub { font-size: 13px; color: var(--text-sec); }

    .role-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 12px;
      font-weight: 600;
      padding: 3px 10px;
      border-radius: 999px;
    }
    .role-pill.owner { background: var(--gold-soft); color: var(--gold); border: 1px solid var(--border-gold); }
    .role-pill.natalya { background: var(--sky-soft); color: var(--sky); border: 1px solid var(--border-sky); }

    .header-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }

    .ghost-btn {
      border: 1px solid var(--border-strong);
      background: var(--btn-sec-bg);
      color: var(--text-main);
      padding: 8px 14px;
      border-radius: 10px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 7px;
      box-shadow: var(--btn-sec-shadow);
      transition: background 0.15s ease, border-color 0.15s ease, transform 0.1s ease, box-shadow 0.15s ease;
      white-space: nowrap;
    }
    .ghost-btn:hover { background: var(--btn-sec-hover-bg); border-color: var(--border-gold); }
    .ghost-btn:active { transform: translateY(1px); }

    .rooms-bar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
    }

    .room-tabs {
      display: inline-flex;
      flex-wrap: wrap;
      gap: 6px;
      padding: 5px;
      border-radius: 14px;
      background: var(--bg-inset);
      border: 1px solid var(--border);
      box-shadow: var(--trough-shadow);
    }

    .room-tab {
      border: 1px solid transparent;
      background: transparent;
      color: var(--text-sec);
      padding: 9px 16px;
      border-radius: 10px;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 10px;
      transition: all 0.16s ease;
    }
    .room-tab:hover { color: var(--text-main); background: var(--bg-elevated); }
    .room-tab.active {
      color: var(--text-main);
      border-color: var(--border-gold);
      background: var(--btn-sec-bg);
      box-shadow: var(--btn-sec-shadow), var(--shadow-glow-gold);
    }

    .pill-count {
      font-size: 12px;
      font-weight: 700;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--bg-inset);
      border: 1px solid var(--border);
      color: var(--text-main);
      font-variant-numeric: tabular-nums;
    }

    .isolation-banner {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-size: 13px;
      color: var(--text-sec);
      background: var(--bg-surface);
      border: 1px solid var(--border);
      padding: 9px 14px;
      border-radius: 11px;
    }

    .dot-emerald {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--emerald);
      box-shadow: 0 0 10px var(--emerald);
      flex-shrink: 0;
    }

    .kpi-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; }

    .kpi-card {
      background: var(--bg-surface);
      backdrop-filter: blur(18px);
      border: 1px solid var(--border);
      border-radius: 15px;
      padding: 18px 20px;
      box-shadow: var(--shadow-card);
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .kpi-label { font-size: 13px; color: var(--text-sec); font-weight: 500; }
    .kpi-value-row { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
    .kpi-value { font-size: 26px; font-weight: 800; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
    .kpi-note { font-size: 13px; color: var(--text-muted); }

    .workspace-grid {
      display: grid;
      grid-template-columns: minmax(0, 1.55fr) minmax(360px, 0.95fr);
      gap: 20px;
      align-items: start;
    }

    .stack-col { display: flex; flex-direction: column; gap: 18px; min-width: 0; }

    .panel {
      background: var(--bg-surface);
      backdrop-filter: blur(20px);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 20px 22px;
      box-shadow: var(--shadow-card);
      display: flex;
      flex-direction: column;
      gap: 16px;
    }

    .panel-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
    .panel-title { font-size: 17px; font-weight: 700; letter-spacing: -0.01em; }
    .panel-sub { font-size: 13px; color: var(--text-sec); margin-top: 2px; }

    .zones-pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }

    .zone-box {
      border-radius: 13px;
      padding: 15px 16px;
      background: var(--bg-inset);
      border: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .zone-box.zone-owner { border-color: var(--border-gold); }
    .zone-box.zone-natalya { border-color: var(--border-sky); }
    .zone-header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .zone-name { font-size: 14px; font-weight: 700; }
    .zone-owner .zone-name { color: var(--gold); }
    .zone-natalya .zone-name { color: var(--sky); }

    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 12px;
      font-weight: 600;
      padding: 3px 10px;
      border-radius: 999px;
      white-space: nowrap;
    }
    .badge-gold { background: var(--gold-soft); color: var(--gold); border: 1px solid var(--border-gold); }
    .badge-sky { background: var(--sky-soft); color: var(--sky); border: 1px solid var(--border-sky); }
    .badge-emerald { background: var(--emerald-soft); color: var(--emerald); border: 1px solid rgba(16, 185, 129, 0.34); }
    .badge-amber { background: var(--amber-soft); color: var(--amber); border: 1px solid rgba(245, 158, 11, 0.34); }
    .badge-rose { background: var(--rose-soft); color: var(--rose); border: 1px solid rgba(244, 63, 94, 0.35); }
    .badge-neutral { background: var(--bg-elevated); color: var(--text-sec); border: 1px solid var(--border); }

    .gate-card {
      border-radius: 14px;
      padding: 16px 18px;
      background: linear-gradient(135deg, var(--gold-soft), rgba(16, 185, 129, 0.05));
      border: 1px solid var(--border-gold);
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .gate-modes { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }

    .gate-option {
      text-align: left;
      padding: 12px 14px;
      border-radius: 11px;
      border: 1px solid var(--border);
      background: var(--bg-surface-solid);
      color: var(--text-sec);
      cursor: pointer;
      transition: all 0.15s ease;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .gate-option:hover { border-color: var(--border-strong); color: var(--text-main); }
    .gate-option.selected { border-color: var(--gold); background: var(--bg-elevated); color: var(--text-main); box-shadow: var(--shadow-glow-gold); }
    .gate-opt-title { font-size: 14px; font-weight: 700; display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .gate-opt-desc { font-size: 13px; color: var(--text-sec); line-height: 1.45; }

    .agreement-card {
      border-radius: 14px;
      background: var(--bg-elevated);
      border: 1px solid var(--border);
      padding: 18px 20px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      transition: border-color 0.15s ease;
    }
    .agreement-card:hover { border-color: var(--border-strong); }
    .agr-top { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: 12px; }
    .agr-title { font-size: 16px; font-weight: 700; line-height: 1.38; }
    .agr-summary { font-size: 14px; color: var(--text-sec); margin-top: 4px; }

    .stage-track { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px; }
    .stage-step {
      padding: 8px 10px;
      border-radius: 9px;
      background: var(--bg-inset);
      border: 1px solid var(--border);
      font-size: 12px;
      font-weight: 600;
      color: var(--text-muted);
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .stage-step.done { color: var(--emerald); background: var(--emerald-soft); border-color: rgba(16, 185, 129, 0.3); }
    .stage-step.current { color: var(--gold); background: var(--gold-soft); border-color: var(--border-gold); }

    .agr-zones { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
    .agr-zone-note {
      padding: 11px 13px;
      border-radius: 10px;
      background: var(--bg-inset);
      border: 1px solid var(--border);
      font-size: 13px;
      color: var(--text-sec);
    }
    .agr-zone-note strong { display: block; margin-bottom: 3px; font-size: 13px; color: var(--text-main); }

    .agr-actions {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding-top: 8px;
      border-top: 1px solid var(--border);
    }

    .btn-group { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }

    .btn-primary-gold {
      border: 1px solid var(--btn-gold-border);
      background: var(--btn-gold-bg);
      color: var(--btn-gold-text);
      padding: 9px 16px;
      border-radius: 10px;
      font-size: 13px;
      font-weight: 700;
      cursor: pointer;
      box-shadow: var(--btn-gold-shadow);
      transition: transform 0.1s ease, filter 0.15s ease, box-shadow 0.15s ease;
    }
    .btn-primary-gold:hover { filter: brightness(1.05); }
    .btn-primary-gold:active { transform: translateY(1px); box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.35); }

    .btn-primary-sky {
      border: 1px solid var(--btn-sky-border);
      background: var(--btn-sky-bg);
      color: var(--btn-sky-text);
      padding: 9px 16px;
      border-radius: 10px;
      font-size: 13px;
      font-weight: 700;
      cursor: pointer;
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), 0 2px 6px rgba(0, 0, 0, 0.32);
      transition: transform 0.1s ease, filter 0.15s ease;
    }
    .btn-primary-sky:hover { filter: brightness(1.05); }
    .btn-primary-sky:active { transform: translateY(1px); }

    .btn-subtle {
      border: 1px solid var(--border-strong);
      background: var(--btn-sec-bg);
      color: var(--text-main);
      padding: 8px 13px;
      border-radius: 10px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      box-shadow: var(--btn-sec-shadow);
      transition: background 0.15s ease, border-color 0.15s ease, transform 0.1s ease;
    }
    .btn-subtle:hover { background: var(--btn-sec-hover-bg); border-color: var(--border-gold); }
    .btn-subtle:active { transform: translateY(1px); }

    .dialogue-drawer {
      display: none;
      flex-direction: column;
      gap: 10px;
      padding: 14px;
      border-radius: 12px;
      background: var(--bg-inset);
      border: 1px solid var(--border);
    }
    .dialogue-drawer.open { display: flex; }

    .bubble {
      padding: 11px 14px;
      border-radius: 11px;
      background: var(--bg-surface-solid);
      border: 1px solid var(--border);
      font-size: 13px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .bubble.from-natalya { border-left: 3px solid var(--sky); }
    .bubble.from-owner { border-left: 3px solid var(--gold); }
    .bubble.from-system { border-left: 3px solid var(--amber); }

    .bubble-meta {
      display: flex;
      justify-content: space-between;
      gap: 10px;
      font-size: 12px;
      font-weight: 700;
      color: var(--text-sec);
    }

    .reply-inline { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 4px; }
    .text-field {
      flex: 1 1 220px;
      border-radius: 10px;
      border: 1px solid var(--border-strong);
      background: var(--bg-surface-solid);
      color: var(--text-main);
      padding: 9px 12px;
      font-family: inherit;
      font-size: 13px;
      outline: none;
    }
    .text-field:focus { border-color: var(--gold); }

    .composer-box { display: flex; flex-direction: column; gap: 10px; }

    .composer-input {
      width: 100%;
      min-height: 86px;
      resize: vertical;
      border-radius: 11px;
      border: 1px solid var(--border-strong);
      background: var(--bg-inset);
      color: var(--text-main);
      padding: 12px 14px;
      font-family: inherit;
      font-size: 14px;
      line-height: 1.5;
      outline: none;
    }
    .composer-input:focus { border-color: var(--gold); box-shadow: 0 0 0 3px var(--gold-soft); }

    .claims-table { width: 100%; border-collapse: collapse; font-size: 13px; }
    .claims-table th, .claims-table td { text-align: left; padding: 11px 12px; border-bottom: 1px solid var(--border); vertical-align: middle; }
    .claims-table th { font-size: 12px; font-weight: 700; color: var(--text-muted); }

    .ai-roster { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
    .ai-tile { padding: 14px; border-radius: 12px; background: var(--bg-elevated); border: 1px solid var(--border); display: flex; flex-direction: column; gap: 6px; }
    .ai-tile-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-weight: 700; font-size: 14px; }

    .handoff-list { display: flex; flex-direction: column; gap: 10px; }
    .handoff-item {
      padding: 12px 14px;
      border-radius: 11px;
      background: var(--bg-inset);
      border: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-size: 13px;
    }

    .toast-bar {
      position: fixed;
      right: 24px;
      bottom: 24px;
      max-width: 440px;
      padding: 13px 18px;
      border-radius: 12px;
      background: var(--bg-surface-solid);
      border: 1px solid var(--border-gold);
      box-shadow: var(--shadow-card);
      color: var(--text-main);
      font-size: 13px;
      font-weight: 600;
      display: none;
      z-index: 60;
    }
    .toast-bar.visible { display: block; }

    .modal-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(5, 8, 14, 0.72);
      backdrop-filter: blur(8px);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 24px;
      z-index: 80;
    }
    .modal-backdrop.open { display: flex; }

    .modal-card {
      width: 100%;
      max-width: 880px;
      max-height: 88vh;
      overflow-y: auto;
      background: var(--bg-surface-solid);
      border: 1px solid var(--border-gold);
      border-radius: 18px;
      padding: 24px 26px;
      box-shadow: var(--shadow-card);
      display: flex;
      flex-direction: column;
      gap: 16px;
    }
    .modal-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding-bottom: 12px; border-bottom: 1px solid var(--border); }
    .spec-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
    .spec-item { padding: 13px 15px; border-radius: 11px; background: var(--bg-elevated); border: 1px solid var(--border); font-size: 13px; }
    .spec-item strong { display: block; margin-bottom: 4px; color: var(--gold); }

    .composer-meta-row { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    .meta-pills { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 4px; }
    .app-shell.exec-mode .zones-pair,
    .app-shell.exec-mode .agr-zones,
    .app-shell.exec-mode .dialogue-drawer,
    .app-shell.exec-mode .composer-panel,
    .app-shell.exec-mode .gate-card,
    .app-shell.exec-mode [data-action="toggle-dialogue"],
    .app-shell.exec-mode [data-action="review"],
    .app-shell.exec-mode [data-action="veto"] {
      display: none !important;
    }
    .app-shell.exec-mode .agreement-card {
      padding: 22px 24px;
      border-color: var(--border-gold);
    }
    .app-shell.exec-mode .agr-title { font-size: 18px; }
    .app-shell.exec-mode .agr-summary { font-size: 15px; line-height: 1.55; }

    .hidden { display: none !important; }

    @media (max-width: 1220px) {
      .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .workspace-grid { grid-template-columns: 1fr; }
    }

    @media (max-width: 780px) {
      .app-shell { padding: 14px; }
      .kpi-grid, .zones-pair, .agr-zones, .gate-modes, .ai-roster, .spec-grid, .composer-meta-row { grid-template-columns: 1fr; }
      .stage-track { grid-template-columns: 1fr; }
    }
"""


def render_login_html(error: str = "", next_url: str = "/") -> str:
    """Рендерит экран входа в «Альфа · Мост ИИ» с поддержкой Единого центра авторизации."""
    err_html = ""
    if error:
        err_html = f'<div class="login-error" role="alert">{html.escape(error)}</div>'
    sso_href = "/auth/sso?next=/go" if next_url == "/go" else "/auth/sso"

    return f"""<!DOCTYPE html>
<html lang="ru" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Альфа · Мост ИИ — Вход</title>
  <style>
{_COMMON_CSS}
    .login-wrap {{
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 24px;
    }}
    .login-card {{
      width: 100%;
      max-width: 440px;
      background: var(--bg-surface);
      backdrop-filter: blur(22px);
      -webkit-backdrop-filter: blur(22px);
      border: 1px solid var(--border-gold);
      border-radius: 20px;
      padding: 32px;
      box-shadow: var(--shadow-card), var(--shadow-glow-gold);
      display: flex;
      flex-direction: column;
      gap: 20px;
    }}
    .login-brand {{ display: flex; align-items: center; gap: 14px; }}
    .login-mark {{
      width: 46px;
      height: 46px;
      border-radius: 13px;
      background: linear-gradient(145deg, rgba(212, 185, 130, 0.22), rgba(127, 163, 190, 0.12));
      border: 1px solid var(--border-gold);
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.18), var(--shadow-glow-gold);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 20px;
      font-weight: 800;
      color: var(--gold);
      flex-shrink: 0;
    }}
    .login-title {{ font-size: 20px; font-weight: 700; }}
    .login-sub {{ font-size: 13px; color: var(--text-sec); margin-top: 2px; }}
    .login-form {{ display: flex; flex-direction: column; gap: 14px; }}
    .field-group {{ display: flex; flex-direction: column; gap: 6px; }}
    .field-label {{ font-size: 13px; font-weight: 600; color: var(--text-sec); }}
    .field-input {{
      width: 100%;
      border-radius: 11px;
      border: 1px solid var(--border-strong);
      background: var(--bg-inset);
      color: var(--text-main);
      padding: 11px 14px;
      font-family: inherit;
      font-size: 14px;
      box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.28);
      outline: none;
    }}
    .field-input:focus {{ border-color: var(--gold); box-shadow: 0 0 0 3px var(--gold-soft); }}
    .btn-login {{
      margin-top: 4px;
      border: 1px solid var(--btn-gold-border);
      background: var(--btn-gold-bg);
      color: var(--btn-gold-text);
      padding: 12px 18px;
      border-radius: 11px;
      font-size: 14px;
      font-weight: 700;
      cursor: pointer;
      box-shadow: var(--btn-gold-shadow);
      transition: transform 0.1s ease, filter 0.15s ease;
    }}
    .btn-login:hover {{ filter: brightness(1.05); }}
    .btn-login:active {{ transform: translateY(1px); }}
    .btn-sso {{
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 10px;
      width: 100%;
      text-decoration: none;
      border: 1px solid var(--btn-gold-border);
      background: var(--btn-gold-bg);
      color: var(--btn-gold-text);
      padding: 13px 18px;
      border-radius: 12px;
      font-size: 14px;
      font-weight: 700;
      cursor: pointer;
      box-shadow: var(--btn-gold-shadow);
      transition: transform 0.1s ease, filter 0.15s ease;
    }}
    .btn-sso:hover {{ filter: brightness(1.05); }}
    .btn-sso:active {{ transform: translateY(1px); }}
    .login-divider {{
      display: flex;
      align-items: center;
      gap: 12px;
      font-size: 12px;
      color: var(--text-muted);
    }}
    .login-divider::before,
    .login-divider::after {{
      content: "";
      flex: 1;
      height: 1px;
      background: var(--border);
    }}
    .btn-partner {{
      margin-top: 4px;
      border: 1px solid var(--border-strong);
      background: var(--btn-sec-bg);
      color: var(--text-main);
      padding: 11px 18px;
      border-radius: 11px;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
      box-shadow: var(--btn-sec-shadow);
      transition: transform 0.1s ease, background 0.15s ease;
    }}
    .btn-partner:hover {{ background: var(--btn-sec-hover-bg); }}
    .btn-partner:active {{ transform: translateY(1px); }}
    .login-error {{
      padding: 11px 14px;
      border-radius: 11px;
      background: var(--rose-soft);
      border: 1px solid rgba(244, 63, 94, 0.35);
      color: var(--rose);
      font-size: 13px;
      font-weight: 600;
    }}
    .login-foot {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 12px;
      color: var(--text-muted);
      padding-top: 6px;
      border-top: 1px solid var(--border);
    }}
    .theme-link {{
      border: none;
      background: transparent;
      color: var(--text-sec);
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }}
  </style>
</head>
<body>
  <main class="login-wrap">
    <section class="login-card">
      <div class="login-brand">
        <div class="login-mark">α</div>
        <div>
          <h1 class="login-title">Альфа · Мост ИИ</h1>
          <p class="login-sub">Защищённый центр договорённостей проектов «PartnerWorkspace» и «PartnerWorkspace»</p>
        </div>
      </div>

      {err_html}

      <a id="btn-alfa-sso" class="btn-sso" href="{sso_href}">🔐 Войти через Единый центр авторизации</a>

      <div class="login-divider">или вход для партнёров по логину и паролю</div>

      <form class="login-form" method="post" action="/login">
        <div class="field-group">
          <label class="field-label" for="username">Логин</label>
          <input class="field-input" id="username" name="username" type="text" autocomplete="username" required />
        </div>
        <div class="field-group">
          <label class="field-label" for="password">Пароль</label>
          <input class="field-input" id="password" name="password" type="password" autocomplete="current-password" required />
        </div>
        <button type="submit" class="btn-partner">Войти по логину и паролю</button>
      </form>

      <div class="login-foot">
        <span>Изолированные проектные комнаты 24/7</span>
        <button type="button" class="theme-link" id="login-theme-btn">Сменить тему</button>
      </div>
    </section>
  </main>
  <script>
    (function () {{
      let theme = "dark";
      try {{
        const saved = localStorage.getItem("alfa_ai_bridge_theme");
        if (saved === "light" || saved === "dark") theme = saved;
      }} catch (e) {{}}
      document.documentElement.setAttribute("data-theme", theme);
      document.getElementById("login-theme-btn").addEventListener("click", function () {{
        theme = theme === "dark" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", theme);
        try {{ localStorage.setItem("alfa_ai_bridge_theme", theme); }} catch (e) {{}}
      }});
    }})();
  </script>
</body>
</html>"""


def _render_owner_only_passport_modal() -> str:
    """Рендерит второй слой (Технический паспорт и защита) строго только для роли владельца."""
    return """
  <div class="modal-backdrop" id="tech-passport-modal" role="dialog" aria-modal="true" aria-labelledby="passport-title">
    <div class="modal-card">
      <div class="modal-head">
        <div>
          <h2 class="panel-title" id="passport-title">Технический паспорт и защита контуров</h2>
          <p class="panel-sub">Скрыто на экране PartnerWorkspace; доступно только владельцу во втором слое</p>
        </div>
        <button type="button" class="btn-subtle" id="btn-close-passport">Закрыть</button>
      </div>

      <div class="spec-grid">
        <div class="spec-item">
          <strong>Изоляция контуров и токенов</strong>
          Веб-пульт на app-node отделён от координационного ядра на app-node и публичного шлюза app-node. Токен владельца блокируется на публичном крае HTTP 403; PartnerWorkspace никогда не видит закрытый штаб и блокировки файлов.
        </div>
        <div class="spec-item">
          <strong>Контур ПДн РФ (152-ФЗ) и фильтр секретов</strong>
          Все сообщения и карточки проходят автоматическую очистку секретов и ПДн до записи в SQLite WAL. Задачи с российскими персональными данными маршрутизируются строго в контур app-node.
        </div>
        <div class="spec-item">
          <strong>Режим выпуска и ветки предпросмотра</strong>
          Ветки предпросмотра принимаются только с префиксом wip/bridge/* без автослияния. По умолчанию действует выпуск по кнопке владельца; автовыпуск разрешён только для безопасных файлов дизайна и контента при зелёных тестах.
        </div>
        <div class="spec-item">
          <strong>Короткие маячки в Telegram PartnerWorkspace</strong>
          Через защищённый мост на app-node уходят только краткие статусные маячки без содержания задачи: о готовности предпросмотра и об остановке торга на 3-м раунде со ссылкой на комнату и кулдауном 300 с.
        </div>
        <div class="spec-item">
          <strong>Вход, сессии и защита локальных ИИ</strong>
          Пароли хранятся в PBKDF2, сессии защищены HMAC и CSRF, подбор ограничен по IP. Клиенты на ПК владельца проверяют 30-минутные блокировки файлов в режиме fail-open.
        </div>
        <div class="spec-item">
          <strong>Резервный представитель 24/7</strong>
          Когда настольный клиент PartnerWorkspace неактивен более 5 минут, её серверный представитель отвечает через внутренний шлюз без прямого доступа к репозиториям и продакшн-контуру.
        </div>
      </div>
    </div>
  </div>"""


def _render_hq_section(is_owner: bool = True) -> str:
    """Рендерит секцию внутреннего штаба (владельца или команды Альфа, без допуска партнёров/клиентов)."""
    panel_title = (
        "Общая память текущей задачи (для всех ваших ИИ)"
        if is_owner
        else "Общая память команды Альфа (табло и брони участков)"
    )
    export_btn_html = (
        '<button type="button" class="btn-subtle" id="btn-export-owner">Выгрузить сводку (Markdown)</button>'
        if is_owner
        else ""
    )
    badge_text = "Скрыто от партнёрских комнат" if is_owner else "Закрыто от заказчиков"
    return f"""
    <main class="workspace-grid hidden" id="hq-workspace">
      <div class="stack-col">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">{panel_title}</h2>
              <p class="panel-sub">Любое окно сразу видит цель, принятые решения и занятые участки — без пересказа контекста</p>
            </div>
            <div class="btn-group">
              {export_btn_html}
              <span class="badge badge-gold">{badge_text}</span>
            </div>
          </div>

          <div class="handoff-list">
            <div class="handoff-item">
              <strong>Активная цель:</strong>
              <span id="hq-bb-goal">—</span>
            </div>
            <div class="handoff-item">
              <strong>Уже зафиксировано (не пересматривать):</strong>
              <span id="hq-bb-decisions">—</span>
            </div>
            <div class="handoff-item">
              <strong>Текущая эстафета:</strong>
              <span id="hq-bb-handoff">—</span>
            </div>
          </div>

          <div class="ai-roster">
            <div class="ai-tile">
              <div class="ai-tile-top">
                <span>Antigravity</span>
                <span class="badge badge-gold">Архитектура и приёмка</span>
              </div>
              <div class="agr-summary">Держит план работ, проверяет итоговый вид экранов и стыкует решения с владельцем.</div>
            </div>
            <div class="ai-tile">
              <div class="ai-tile-top">
                <span>Claude Code</span>
                <span class="badge badge-sky">Реализация логики</span>
              </div>
              <div class="agr-summary">Ведёт правки модулей и соблюдает 30-минутные брони файлов перед редактированием.</div>
            </div>
            <div class="ai-tile">
              <div class="ai-tile-top">
                <span>Серверный контур проверок</span>
                <span class="badge badge-emerald">Автотесты и контроль</span>
              </div>
              <div class="agr-summary">Запускает проверки безопасности, сборок и сквозных сценариев без конфликтов правки.</div>
            </div>
            <div class="ai-tile">
              <div class="ai-tile-top">
                <span>Приватная ИИ-Студия</span>
                <span class="badge badge-neutral">Документы и ПДн РФ</span>
              </div>
              <div class="agr-summary">Разбирает таблицы счетов и закрытые документы локально, без отправки во внешние облака.</div>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">Карта занятых участков (защита от одновременной перезаписи)</h2>
              <p class="panel-sub">Временная бронь на 30 минут не даёт двум окнам ИИ затереть правки друг друга</p>
            </div>
          </div>

          <div class="reply-inline">
            <input type="text" class="text-field" id="claim-path-input" placeholder="Файл или модуль (например, ui_template)" />
            <input type="text" class="text-field" id="claim-reason-input" placeholder="Короткая причина брони" />
            <button type="button" class="btn-primary-gold" id="btn-claim-file">Забронировать на 30 мин</button>
          </div>

          <div style="overflow-x: auto;">
            <table class="claims-table">
              <thead>
                <tr>
                  <th>Участок работы</th>
                  <th>Кем занят</th>
                  <th>Задача</th>
                  <th>Срок брони</th>
                  <th>Действие</th>
                </tr>
              </thead>
              <tbody id="claims-tbody"></tbody>
            </table>
          </div>
        </section>
      </div>

      <aside class="stack-col">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">Передать эстафету другому ИИ команды</h2>
              <p class="panel-sub">Запись сразу увидят все открытые окна и серверные исполнители</p>
            </div>
          </div>
          <div class="composer-box">
            <input type="text" class="text-field" id="hq-goal-input" placeholder="Цель задачи (оставьте пустым, чтобы не менять)" />
            <textarea class="composer-input" id="hq-note-input" placeholder="Следующий шаг эстафеты: например, «Фильтр готов, дальше проверка мобильного вида и тестов»"></textarea>
            <button type="button" class="btn-primary-gold" id="btn-add-hq-note">Сохранить в общую память задачи</button>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">Журнал эстафеты штаба</h2>
              <p class="panel-sub">Последние передачи контекста между моделями</p>
            </div>
          </div>
          <div class="handoff-list" id="hq-feed-list"></div>
        </section>
      </aside>
    </main>"""


def _render_owner_only_hq_section() -> str:
    return _render_hq_section(is_owner=True)


def _render_hq_js(is_owner: bool = True) -> str:
    """Рендерит клиентский JS для штаба ИИ (владелец или команда Альфа)."""
    hq_rooms_js = json.dumps(["owner_hq", "team_hq"] if is_owner else ["team_hq"])
    isolation_kpi_label = "Видимость для PartnerWorkspace и клиентов" if is_owner else "Видимость для клиентов"
    owner_extras_js = ""
    if is_owner:
        owner_extras_js = """
      const btnOpenPassport = document.getElementById("btn-open-passport");
      const btnClosePassport = document.getElementById("btn-close-passport");
      const modalPassport = document.getElementById("tech-passport-modal");
      const gateActivePill = document.getElementById("gate-active-pill");
      const gateBtnManual = document.getElementById("gate-btn-manual");
      const gateBtnAuto = document.getElementById("gate-btn-auto");
      const btnExportOwner = document.getElementById("btn-export-owner");

      HOOKS.syncGate = function (snap) {
        if (gateBtnManual && gateBtnAuto && snap) {
          const pol = (snap.room && snap.room.release_policy) || "manual";
          gateBtnManual.classList.toggle("selected", pol === "manual");
          gateBtnAuto.classList.toggle("selected", pol === "auto_safe_design");
          if (gateActivePill) {
            gateActivePill.textContent = pol === "manual" ? "По моей кнопке" : "Автовыпуск дизайна и данных";
          }
        }
      };

      HOOKS.closeModal = function () {
        if (modalPassport) modalPassport.classList.remove("open");
      };

      if (gateBtnManual && gateBtnAuto) {
        gateBtnManual.addEventListener("click", function () {
          apiCall("POST", "/api/policy", { room_id: appState.activeRoom, policy: "manual" })
            .then(function () { return reloadState("Включён режим по умолчанию: выпуск только по вашей кнопке"); })
            .catch(function (e) { showToast("Ошибка: " + e.message); });
        });
        gateBtnAuto.addEventListener("click", function () {
          apiCall("POST", "/api/policy", { room_id: appState.activeRoom, policy: "auto_safe_design" })
            .then(function () { return reloadState("Включён автовыпуск дизайна и данных из белого списка"); })
            .catch(function (e) { showToast("Ошибка: " + e.message); });
        });
      }

      if (btnExportOwner) {
        btnExportOwner.addEventListener("click", function () {
          const exportRoom = appState.activeRoom || "owner_hq";
          apiCall("GET", "/api/export?room_id=" + encodeURIComponent(exportRoom) + "&mode=owner")
            .then(function (data) {
              els.previewModalTitle.textContent = "Сводка штаба (Markdown)";
              els.previewModalBody.innerHTML = '<pre style="white-space:pre-wrap;font-size:13px;line-height:1.5;color:var(--text-main);">' + escapeHtml(data.markdown || "") + "</pre>";
              els.previewModal.classList.add("open");
            })
            .catch(function (err) { showToast("Ошибка: " + err.message); });
        });
      }

      if (btnOpenPassport && modalPassport) {
        btnOpenPassport.addEventListener("click", function () { modalPassport.classList.add("open"); });
        btnClosePassport.addEventListener("click", function () { modalPassport.classList.remove("open"); });
        modalPassport.addEventListener("click", function (e) {
          if (e.target === modalPassport) modalPassport.classList.remove("open");
        });
      }
"""
    return f"""
      const HQ_ROOMS = {hq_rooms_js};
      const hqWorkspace = document.getElementById("hq-workspace");
      const claimsTbody = document.getElementById("claims-tbody");
      const claimPathInput = document.getElementById("claim-path-input");
      const claimReasonInput = document.getElementById("claim-reason-input");
      const btnClaimFile = document.getElementById("btn-claim-file");
      const hqGoalInput = document.getElementById("hq-goal-input");
      const hqNoteInput = document.getElementById("hq-note-input");
      const btnAddHqNote = document.getElementById("btn-add-hq-note");
      const hqFeedList = document.getElementById("hq-feed-list");
      const hqBbGoal = document.getElementById("hq-bb-goal");
      const hqBbDecisions = document.getElementById("hq-bb-decisions");
      const hqBbHandoff = document.getElementById("hq-bb-handoff");

      function renderHq(snap) {{
        if (!hqWorkspace) return;
        const bb = (snap && snap.blackboard) || {{ goal: "Не задана", decisions: [], handoff: "Пока нет передач" }};
        const claims = (snap && snap.file_claims) || [];
        const msgs = (snap && snap.messages) || [];

        hqBbGoal.textContent = bb.goal || "Не задана";
        hqBbDecisions.textContent = (bb.decisions && bb.decisions.length)
          ? bb.decisions.map(function (d, i) {{ return (i + 1) + ") " + d; }}).join(" ")
          : "Пока нет зафиксированных решений";
        hqBbHandoff.textContent = bb.handoff || "Пока нет передач";

        const cntEl = document.getElementById("count-" + String(appState.activeRoom || "").replace(/_/g, "-"));
        if (cntEl) cntEl.textContent = String(claims.length) + " броней";

        if (!claims.length) {{
          claimsTbody.innerHTML = '<tr><td colspan="5" style="color:var(--text-muted);">Активных броней сейчас нет — все файлы свободны.</td></tr>';
        }} else {{
          claimsTbody.innerHTML = claims.map(function (c) {{
            const mins = Math.max(1, Math.ceil(Number(c.remaining_sec || 60) / 60));
            return `
              <tr>
                <td><strong>${{escapeHtml(c.raw_path || c.norm_path)}}</strong></td>
                <td>${{escapeHtml(c.agent_name)}}</td>
                <td>${{escapeHtml(c.reason)}}</td>
                <td><span class="badge badge-gold">${{escapeHtml(String(mins))}} мин · В работе</span></td>
                <td><button type="button" class="btn-subtle" data-release-claim="${{escapeHtml(c.raw_path || c.norm_path)}}" data-claim-agent="${{escapeHtml(c.agent_name)}}">Освободить бронь</button></td>
              </tr>
            `;
          }}).join("");
        }}

        const feedItems = msgs.slice(-8).reverse();
        if (!feedItems.length) {{
          hqFeedList.innerHTML = '<div class="handoff-item"><span class="kpi-note">Передачи контекста между ИИ появятся здесь.</span></div>';
        }} else {{
          hqFeedList.innerHTML = feedItems.map(function (m) {{
            return `
              <div class="handoff-item">
                <strong>${{escapeHtml(m.author_name || "ИИ")}}: ${{escapeHtml(m.body)}}</strong>
                <span class="kpi-note">${{escapeHtml(fmtTime(m.created_at))}}</span>
              </div>
            `;
          }}).join("");
        }}
      }}

      HOOKS.handleRender = function (snap) {{
        if (HQ_ROOMS.indexOf(appState.activeRoom) !== -1) {{
          const claims = (snap && snap.file_claims) || [];
          const bb = (snap && snap.blackboard) || null;
          els.kpiGrid.innerHTML = [
            {{ label: "Подключено ИИ", value: "4", note: "Общая память и эстафета без пересказа", badge: "badge-gold", badgeText: "Синхронно" }},
            {{ label: "Активных броней участков", value: String(claims.length), note: "Защита от случайной перезаписи", badge: "badge-sky", badgeText: "TTL 30 мин" }},
            {{ label: "Память задачи", value: bb ? "Активна" : "Пусто", note: bb ? "Обновил: " + (bb.updated_by || "участник") : "Заполните цель справа", badge: "badge-emerald", badgeText: "Табло <= 2 КБ" }},
            {{ label: {json.dumps(isolation_kpi_label, ensure_ascii=False)}, value: "Закрыто", note: "Внутренний штаб полностью изолирован", badge: "badge-neutral", badgeText: "Приватно" }}
          ].map(renderKpiCard).join("");
          els.collabWorkspace.classList.add("hidden");
          if (hqWorkspace) hqWorkspace.classList.remove("hidden");
          renderHq(snap);
          return true;
        }}
        if (hqWorkspace) hqWorkspace.classList.add("hidden");
        if (typeof HOOKS.syncGate === "function") HOOKS.syncGate(snap);
        return false;
      }};

      if (claimsTbody) {{
        claimsTbody.addEventListener("click", function (e) {{
          const btn = e.target.closest("button[data-release-claim]");
          if (!btn) return;
          apiCall("POST", "/api/claims", {{
            room_id: appState.activeRoom,
            action: "release",
            file_path: btn.dataset.releaseClaim,
            agent_name: btn.dataset.claimAgent || BOOT.displayName || "team",
            force: true
          }})
            .then(function () {{ return reloadState("Бронь участка снята"); }})
            .catch(function (err) {{ showToast("Ошибка: " + err.message); }});
        }});
      }}

      if (btnClaimFile) {{
        btnClaimFile.addEventListener("click", function () {{
          const fp = (claimPathInput.value || "").trim();
          const rs = (claimReasonInput.value || "").trim();
          if (!fp) {{
            showToast("Укажите файл или модуль для брони");
            return;
          }}
          apiCall("POST", "/api/claims", {{
            room_id: appState.activeRoom,
            action: "claim",
            file_path: fp,
            agent_name: BOOT.displayName || "team",
            reason: rs || "работа в штабе"
          }})
            .then(function () {{
              claimPathInput.value = "";
              claimReasonInput.value = "";
              return reloadState("Участок забронирован на 30 минут");
            }})
            .catch(function (err) {{ showToast("Ошибка: " + err.message); }});
        }});
      }}

      if (btnAddHqNote) {{
        btnAddHqNote.addEventListener("click", function () {{
          const note = (hqNoteInput.value || "").trim();
          const newGoal = (hqGoalInput.value || "").trim();
          if (!note && !newGoal) {{
            showToast("Напишите передачу контекста или новую цель");
            return;
          }}
          const targetRoom = appState.activeRoom;
          const hqSnap = appState.snapshots[targetRoom] || {{}};
          const curBb = hqSnap.blackboard || {{}};
          apiCall("POST", "/api/blackboard", {{
            room_id: targetRoom,
            goal: newGoal || curBb.goal || "Координация текущей задачи",
            decisions: curBb.decisions || [],
            handoff: note || curBb.handoff || "",
            updated_by: BOOT.displayName || "Участник"
          }})
            .then(function () {{
              hqNoteInput.value = "";
              hqGoalInput.value = "";
              return reloadState("Общая память задачи обновлена");
            }})
            .catch(function (err) {{ showToast("Ошибка: " + err.message); }});
        }});
      }}
      {owner_extras_js}
"""


def _render_owner_only_js() -> str:
    return _render_hq_js(is_owner=True)


_DEFAULT_ROOM_CATALOG: dict[str, dict[str, str]] = {
    "partner_room": {
        "id": "partner_room",
        "title": "PartnerWorkspace · Пульт и ЭЗС",
        "kind": "shared",
        "description": "Электрозаправки, билеты и витрина",
    },
    "partner_room": {
        "id": "partner_room",
        "title": "PartnerWorkspace · Витрина и учёт",
        "kind": "shared",
        "description": "Сайт, афиша и 1С-интеграция",
    },
    "team_hq": {
        "id": "team_hq",
        "title": "Команда Альфа · Рабочий штаб",
        "kind": "team",
        "description": "Внутреннее табло и брони команды",
    },
    "owner_hq": {
        "id": "owner_hq",
        "title": "Мои ИИ · Внутренний штаб",
        "kind": "owner_only",
        "description": "Закрытый штаб владельца",
    },
}


def _resolve_initial_rooms(
    *,
    role: str,
    rooms: list[dict[str, Any]] | None,
    allowed_rooms: tuple[str, ...] | list[str] | None,
    initial_room: str,
) -> list[dict[str, Any]]:
    is_owner = role == "tech_sec_ops"
    is_engineer = role == "alfa_engineer"
    allowed_set = set(allowed_rooms) if allowed_rooms is not None else None

    if isinstance(rooms, list) and rooms:
        source_rooms = rooms
    else:
        if allowed_rooms is not None:
            room_ids = [str(r) for r in allowed_rooms if r]
        elif is_owner:
            room_ids = ["partner_room", "partner_room", "team_hq", "owner_hq"]
        else:
            room_ids = list(default_rooms_for_role(role))
        if not room_ids and role == "client_approver":
            fallback_id = initial_room if initial_room and initial_room not in ("owner_hq", "team_hq") else "partner_room"
            room_ids = [fallback_id]
        source_rooms = [
            dict(
                _DEFAULT_ROOM_CATALOG.get(
                    rid,
                    {"id": rid, "title": rid.upper(), "kind": "shared", "description": "Проектная комната"},
                )
            )
            for rid in room_ids
        ]

    filtered: list[dict[str, Any]] = []
    for rec in source_rooms:
        if not isinstance(rec, dict):
            continue
        rid = str(rec.get("id") or "")
        kind = str(rec.get("kind") or "shared")
        if not rid:
            continue
        if not is_owner and (rid == "owner_hq" or kind == "owner_only"):
            continue
        if not (is_owner or is_engineer) and (rid == "team_hq" or kind in ("team", "owner_only")):
            continue
        if not is_owner and allowed_set is not None and rid not in allowed_set:
            continue
        filtered.append(rec)
    return filtered


def _render_room_tab_button(room: dict[str, Any]) -> str:
    rid = str(room.get("id") or "")
    slug = rid.replace("_", "-")
    title = str(room.get("title") or rid)
    pill = "Штаб" if room.get("kind") in ("owner_only", "team") or rid in ("owner_hq", "team_hq") else "0"
    return (
        f'<button type="button" class="room-tab" data-room="{html.escape(rid)}" id="tab-{html.escape(slug)}">'
        f"<span>{html.escape(title)}</span>"
        f'<span class="pill-count" id="count-{html.escape(slug)}">{pill}</span>'
        "</button>"
    )


def render_app_html(
    *,
    role: str,
    display_name: str,
    csrf_token: str,
    initial_room: str = "partner_room",
    rooms: list[dict[str, Any]] | None = None,
    allowed_rooms: tuple[str, ...] | list[str] | None = None,
) -> str:
    """Рендерит живой веб-пульт с серверной фильтрацией элементов по роли и комнатам."""
    is_owner = role == "tech_sec_ops"
    is_engineer = role == "alfa_engineer"
    is_client = role == "client_approver"
    has_hq = is_owner or is_engineer

    effective_rooms = _resolve_initial_rooms(
        role=role,
        rooms=rooms,
        allowed_rooms=allowed_rooms,
        initial_room=initial_room,
    )
    valid_room_ids = [str(r["id"]) for r in effective_rooms]
    safe_room = initial_room if initial_room in valid_room_ids else (valid_room_ids[0] if valid_room_ids else "partner_room")

    if is_owner:
        role_badge_html = '<span class="role-pill owner">Контур PartnerWorkspace · Техника и выпуск</span>'
        subtitle_text = "Управление безопасностью, политикой выпуска и штабом ваших ИИ"
        isolation_text = "Контуры разведены: каждая роль видит только свои проекты; закрытый штаб полностью изолирован"
    elif is_engineer:
        role_badge_html = '<span class="role-pill owner">Команда Альфа · Разработка и тесты</span>'
        subtitle_text = "Техническая проверка задач, предпросмотры и командный рабочий штаб"
        isolation_text = "Внутренний контур команды Альфа: доступны назначенные проекты и командный штаб"
    elif is_client:
        role_badge_html = '<span class="role-pill natalya">Кабинет заказчика · Приёмка и сроки</span>'
        subtitle_text = "Прозрачное согласование результата, сроков и условий по вашему проекту"
        isolation_text = "Выделенная комната вашего проекта · Сроки и ключевые решения подтверждаются в 1 клик"
    else:
        role_badge_html = '<span class="role-pill natalya">Контур PartnerWorkspace · Дизайн и данные</span>'
        subtitle_text = "Согласование дизайна, данных и клиентских сценариев в проектах «PartnerWorkspace» и «PartnerWorkspace»"
        isolation_text = "Изолированная комната проектов «PartnerWorkspace» и «PartnerWorkspace» · Безопасность и серверы под защитой команды PartnerWorkspace"

    passport_btn_html = (
        '<button type="button" class="ghost-btn" id="btn-open-passport">Технический паспорт и защита</button>'
        if is_owner
        else ""
    )
    room_tabs_html = "\n        ".join(_render_room_tab_button(r) for r in effective_rooms)
    release_gate_html = (
        """<section class="gate-card" id="release-gate-panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">Политика выпуска в бой</h2>
              <p class="panel-sub">Настройка только для владельца (на стороне PartnerWorkspace отсутствует)</p>
            </div>
            <span class="badge badge-gold" id="gate-active-pill">По моей кнопке</span>
          </div>

          <div class="gate-modes">
            <button type="button" class="gate-option selected" id="gate-btn-manual">
              <div class="gate-opt-title">
                <span>По моей кнопке</span>
                <span class="badge badge-gold">По умолчанию</span>
              </div>
              <div class="gate-opt-desc">После всех тестов и приёмки обновление ждёт вашего нажатия «Выпустить в работу».</div>
            </button>
            <button type="button" class="gate-option" id="gate-btn-auto">
              <div class="gate-opt-title">
                <span>Автовыпуск дизайна и данных</span>
                <span class="badge badge-emerald">Белый список</span>
              </div>
              <div class="gate-opt-desc">Тексты, цвета и справочники после автотестов и приёмки выходят сами; логика и база всё равно ждут вас.</div>
            </button>
          </div>
        </section>"""
        if is_owner
        else ""
    )
    hq_section = _render_hq_section(is_owner=is_owner) if has_hq else ""
    owner_passport_modal = _render_owner_only_passport_modal() if is_owner else ""
    hq_js_block = _render_hq_js(is_owner=is_owner) if has_hq else ""

    if is_owner:
        composer_title = "Поручить вашему тех-ИИ"
        composer_sub = "Ваш ИИ проверит безопасность и запустит согласование в комнате"
        composer_btn = "Запустить согласование с ИИ PartnerWorkspace"
    elif is_engineer:
        composer_title = "Поставить техническую задачу в комнату"
        composer_sub = "Передайте макет, проверку или описание предпросмотра для согласования"
        composer_btn = "Добавить предложение в комнату"
    elif is_client:
        composer_title = "Направить запрос или пожелание команде"
        composer_sub = "Укажите суть задачи, желаемый срок и условия — команда сразу возьмёт в работу"
        composer_btn = "Отправить запрос в проект"
    else:
        composer_title = "Поручить моему ИИ (24/7 даже с телефона)"
        composer_sub = "Даже если ноутбук закрыт, ваш серверный представитель договорится с техкомандой и подготовит предпросмотр"
        composer_btn = "Отправить задачу на согласование"

    boot_cfg = json.dumps(
        {
            "role": role,
            "isOwner": is_owner,
            "isEngineer": is_engineer,
            "isClient": is_client,
            "hasHq": has_hq,
            "defaultExecView": is_client,
            "displayName": display_name,
            "csrfToken": csrf_token,
            "initialRoom": safe_room,
        },
        ensure_ascii=False,
    )
    shell_cls = "app-shell exec-mode" if is_client else "app-shell"
    exec_btn_label = "Режим руководителя: Вкл" if is_client else "Режим руководителя"
    exec_pressed = "true" if is_client else "false"

    return f"""<!DOCTYPE html>
<html lang="ru" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Альфа · Мост ИИ</title>
  <style>
{_COMMON_CSS}
{_APP_CSS}
  </style>
</head>
<body>
  <div class="{shell_cls}" id="app-shell">
    <header class="topbar">
      <div class="brand-cluster">
        <div class="brand-mark">α</div>
        <div class="brand-info">
          <div class="brand-row">
            <span class="brand-title">Альфа · Мост ИИ</span>
            {role_badge_html}
          </div>
          <div class="brand-sub" id="role-subtitle">{html.escape(subtitle_text)}</div>
        </div>
      </div>

      <nav class="room-tabs" id="room-tabs-nav" aria-label="Проектные комнаты">
        {room_tabs_html}
      </nav>

      <div class="header-controls">
        <button type="button" class="btn-subtle" id="btn-exec-view" aria-pressed="{exec_pressed}">{exec_btn_label}</button>
        <button type="button" class="btn-subtle" id="btn-theme-toggle" title="Переключить тему">◐</button>
        <details class="bi-more">
          <summary>Меню ▾</summary>
          <div class="bi-more-menu">
            <button type="button" class="ghost-btn" id="btn-refresh">Обновить данные комнаты</button>
            {passport_btn_html}
            <form method="post" action="/logout" style="margin:0;">
              <input type="hidden" name="csrf_token" value="{html.escape(csrf_token)}" />
              <button type="submit" class="ghost-btn" id="btn-logout">Выйти ({html.escape(display_name)})</button>
            </form>
          </div>
        </details>
      </div>
    </header>

    <div class="isolation-banner" id="isolation-banner" style="align-self:flex-start;">
      <span class="dot-emerald"></span>
      <span id="isolation-text">{html.escape(isolation_text)}</span>
    </div>

    <section class="kpi-grid" id="kpi-grid"></section>

    <main class="workspace-grid" id="collab-workspace">
      <div class="stack-col">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title" id="room-heading">Комната проекта</h2>
              <p class="panel-sub" id="room-subheading">ИИ сторон согласуют детали стыковки — людей зовут только на ключевые решения</p>
            </div>
            <span class="badge badge-emerald" id="room-health-badge">Связь ИИ ↔ ИИ активна</span>
          </div>

          <div class="bi-relay-strip" id="bridge-relay-strip">
            <svg viewBox="0 0 760 68" style="width:100%; height:64px; display:block;" role="img" aria-label="Трасса согласования ИИ">
              <path d="M 164 34 L 222 34 M 396 34 L 454 34 M 598 34 L 644 34" fill="none" stroke="rgba(212,185,130,0.48)" stroke-width="1.8"/>
              <rect x="6" y="12" width="158" height="44" rx="10" fill="#15181C" stroke="rgba(236,234,228,0.14)"/>
              <text x="85" y="31" fill="#ECEAE4" font-size="12" font-weight="600" text-anchor="middle">1. Постановка</text>
              <text x="85" y="47" fill="#A8AEB8" font-size="12" text-anchor="middle">Цель и условия</text>
              <rect x="222" y="10" width="174" height="48" rx="11" fill="#1C2026" stroke="#D4B982" stroke-width="1.4"/>
              <text x="309" y="31" fill="#D4B982" font-size="12" font-weight="700" text-anchor="middle">2. МЕДИАТОР ИИ ↔ ИИ</text>
              <text x="309" y="47" fill="#ECEAE4" font-size="12" text-anchor="middle">До 3 раундов стыковки</text>
              <rect x="454" y="12" width="144" height="44" rx="10" fill="#15181C" stroke="rgba(127,163,190,0.38)"/>
              <text x="526" y="31" fill="#ECEAE4" font-size="12" font-weight="600" text-anchor="middle">3. Предпросмотр</text>
              <text x="526" y="47" fill="#7FA3BE" font-size="12" text-anchor="middle">Приёмка макета</text>
              <rect x="644" y="12" width="110" height="44" rx="10" fill="#15181C" stroke="rgba(107,196,151,0.42)"/>
              <text x="699" y="31" fill="#6BC497" font-size="12" font-weight="700" text-anchor="middle">4. Выпуск</text>
              <text x="699" y="47" fill="#ECEAE4" font-size="12" text-anchor="middle">Под защитой</text>
            </svg>
          </div>

          <div class="zones-pair">
            <div class="zone-box zone-owner">
              <div class="zone-header">
                <span class="zone-name" id="zone-left-name">{"Команда проекта (Альфа)" if is_client else "Контур PartnerWorkspace"}</span>
                <span class="badge badge-gold">{"Разработка · Автотесты · Безопасность" if is_client else "Техника · Безопасность · Сервис"}</span>
              </div>
              <div class="agr-summary">{"Готовит решения, предпросмотры и автотесты; следит за надёжностью и защитой данных." if is_client else "Проверяет безопасность загрузок, права доступа, сохранность данных и автотесты; владеет финальной кнопкой выпуска."}</div>
            </div>
            <div class="zone-box zone-natalya">
              <div class="zone-header">
                <span class="zone-name" id="zone-right-name">{"Заказчик · Приёмка и сроки" if is_client else "Контур PartnerWorkspace"}</span>
                <span class="badge badge-sky">{"Сроки · Условия · Итоговая приёмка" if is_client else "Дизайн · Данные · Клиенты"}</span>
              </div>
              <div class="agr-summary">{"Фиксирует желаемые сроки, условия работ и подтверждает готовый предпросмотр." if is_client else "Управляет таблицами, внешним видом, текстами и общением с заказчиком; принимает готовый предпросмотр."}</div>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">Текущие договорённости в комнате</h2>
              <p class="panel-sub">Нажмите «Посмотреть, как договорились ИИ», чтобы раскрыть детали торга сторон и отправить реплику</p>
            </div>
          </div>
          <div class="stack-col" id="agreements-container"></div>
        </section>
      </div>

      <aside class="stack-col">
        {release_gate_html}

        <section class="panel composer-panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">{html.escape(composer_title)}</h2>
              <p class="panel-sub">{html.escape(composer_sub)}</p>
            </div>
          </div>
          <div class="composer-box">
            <input type="text" class="text-field" id="composer-title-input" placeholder="Короткий заголовок задачи (необязательно)" />
            <textarea class="composer-input" id="composer-textarea" placeholder="Опишите, что нужно согласовать или изменить в проекте"></textarea>
            <div class="composer-meta-row">
              <input type="text" class="text-field" id="composer-deadline-input" placeholder="Срок (например: до пятницы, 22.11)" />
              <input type="text" class="text-field" id="composer-budget-input" placeholder="Условия / бюджет (необязательно)" />
            </div>
            <div class="btn-group">
              <button type="button" class="btn-primary-gold" id="btn-send-delegation">{html.escape(composer_btn)}</button>
            </div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">Лента последних согласований</h2>
              <p class="panel-sub">Короткая выжимка фактов без лишних сообщений</p>
            </div>
          </div>
          <div class="handoff-list" id="room-feed-list"></div>
        </section>
      </aside>
    </main>

    {hq_section}
  </div>

  {owner_passport_modal}

  <div class="modal-backdrop" id="preview-modal" role="dialog" aria-modal="true" aria-labelledby="preview-modal-title">
    <div class="modal-card">
      <div class="modal-head">
        <div>
          <h2 class="panel-title" id="preview-modal-title">Предпросмотр изменения</h2>
          <p class="panel-sub" id="preview-modal-sub">Сводка проверки перед подтверждением</p>
        </div>
        <button type="button" class="btn-subtle" id="btn-close-preview">Закрыть</button>
      </div>
      <div class="handoff-list" id="preview-modal-body"></div>
    </div>
  </div>

  <div class="toast-bar" id="toast-bar" role="status" aria-live="polite"></div>

  <script>
    (function () {{
      const BOOT = {boot_cfg};
      const STAGES = ["Заявка", "Техпроверка", "Торг ИИ ↔ ИИ", "Предпросмотр", "Выпущено"];
      const HOOKS = {{ syncTabs: null, handleRender: null, closeModal: null, syncGate: null }};
      let initialExec = Boolean(BOOT.defaultExecView);
      try {{
        if (typeof location !== "undefined" && typeof URLSearchParams !== "undefined") {{
          const qView = new URLSearchParams((location && location.search) || "").get("view");
          if (qView === "executive") initialExec = true;
          else if (qView === "operator") initialExec = false;
        }}
      }} catch (e) {{}}
      const appState = {{
        activeRoom: BOOT.initialRoom || "partner_room",
        theme: "dark",
        execMode: initialExec,
        rooms: [],
        snapshots: {{}}
      }};

      const els = {{
        appShell: document.getElementById("app-shell"),
        btnRefresh: document.getElementById("btn-refresh"),
        btnExecView: document.getElementById("btn-exec-view"),
        btnThemeToggle: document.getElementById("btn-theme-toggle"),
        roomTabsNav: document.getElementById("room-tabs-nav"),
        previewModal: document.getElementById("preview-modal"),
        previewModalTitle: document.getElementById("preview-modal-title"),
        previewModalBody: document.getElementById("preview-modal-body"),
        btnClosePreview: document.getElementById("btn-close-preview"),
        kpiGrid: document.getElementById("kpi-grid"),
        collabWorkspace: document.getElementById("collab-workspace"),
        roomHeading: document.getElementById("room-heading"),
        roomSubheading: document.getElementById("room-subheading"),
        agreementsContainer: document.getElementById("agreements-container"),
        composerTitleInput: document.getElementById("composer-title-input"),
        composerTextarea: document.getElementById("composer-textarea"),
        composerDeadlineInput: document.getElementById("composer-deadline-input"),
        composerBudgetInput: document.getElementById("composer-budget-input"),
        btnSendDelegation: document.getElementById("btn-send-delegation"),
        roomFeedList: document.getElementById("room-feed-list"),
        toastBar: document.getElementById("toast-bar")
      }};

      let toastTimer = null;
      function showToast(msg) {{
        els.toastBar.textContent = msg;
        els.toastBar.classList.add("visible");
        clearTimeout(toastTimer);
        toastTimer = setTimeout(function () {{
          els.toastBar.classList.remove("visible");
        }}, 3600);
      }}

      function escapeHtml(text) {{
        const div = document.createElement("div");
        div.textContent = String(text == null ? "" : text);
        return div.innerHTML;
      }}

      function fmtTime(ts) {{
        if (!ts) return "недавно";
        try {{
          const d = new Date(Number(ts) * 1000);
          return d.toLocaleTimeString("ru-RU", {{ hour: "2-digit", minute: "2-digit" }});
        }} catch (e) {{
          return "недавно";
        }}
      }}

      function stageIndexOf(stage) {{
        if (stage === "proposal") return 0;
        if (stage === "tech_review") return 1;
        if (stage === "negotiating" || stage === "deadlock_escalated") return 2;
        if (stage === "preview_ready" || stage === "design_accepted") return 3;
        if (stage === "released") return 4;
        return 1;
      }}

      function stageDisplay(agr) {{
        const s = agr.stage || "proposal";
        if (s === "proposal") return ["Заявка создана", "amber"];
        if (s === "tech_review") return ["Техпроверка", "amber"];
        if (s === "negotiating") return ["Идёт согласование ИИ ↔ ИИ (раунд " + (agr.round_no || 1) + ")", "amber"];
        if (s === "deadlock_escalated") return ["Нужен выбор людей (раунд 3)", "rose"];
        if (s === "preview_ready") return ["Предпросмотр готов · Ждёт приёмки", "gold"];
        if (s === "design_accepted") return ["Одобрено заказчиком · Ждёт выпуска", "emerald"];
        if (s === "released") return ["Выпущено в работу", "emerald"];
        return [s, "neutral"];
      }}

      function applyTheme(theme) {{
        appState.theme = theme;
        document.documentElement.setAttribute("data-theme", theme);
        els.btnThemeToggle.textContent = theme === "dark" ? "◐" : "◑";
        try {{ localStorage.setItem("alfa_ai_bridge_theme", theme); }} catch (e) {{}}
      }}

      function applyExecMode(enabled) {{
        appState.execMode = Boolean(enabled);
        if (els.appShell) els.appShell.classList.toggle("exec-mode", appState.execMode);
        if (els.btnExecView) {{
          els.btnExecView.textContent = appState.execMode ? "Режим руководителя: Вкл" : "Режим руководителя";
          els.btnExecView.setAttribute("aria-pressed", String(appState.execMode));
        }}
      }}

      async function apiCall(method, url, payload) {{
        const opts = {{
          method: method,
          credentials: "same-origin",
          headers: {{ "Accept": "application/json" }}
        }};
        if (payload !== undefined) {{
          opts.headers["Content-Type"] = "application/json";
          opts.headers["X-CSRF-Token"] = BOOT.csrfToken;
          opts.body = JSON.stringify(payload);
        }}
        const resp = await fetch(url, opts);
        if (resp.status === 401) {{
          location.href = "/login";
          throw new Error("unauthorized");
        }}
        const data = await resp.json();
        if (!resp.ok || data.ok === false) {{
          throw new Error(data.error || ("HTTP " + resp.status));
        }}
        return data;
      }}

      function renderKpiCard(c) {{
        return `
          <div class="kpi-card">
            <div class="kpi-label">${{escapeHtml(c.label)}}</div>
            <div class="kpi-value-row">
              <span class="kpi-value">${{escapeHtml(c.value)}}</span>
              <span class="badge ${{escapeHtml(c.badge)}}">${{escapeHtml(c.badgeText)}}</span>
            </div>
            <div class="kpi-note">${{escapeHtml(c.note)}}</div>
          </div>
        `;
      }}

      function renderRoomTabs() {{
        if (!els.roomTabsNav) return;
        const rooms = appState.rooms || [];
        if (rooms.length) {{
          if (!appState.snapshots[appState.activeRoom]) {{
            appState.activeRoom = rooms[0].id;
          }}
          els.roomTabsNav.innerHTML = rooms.map(function (r) {{
            const rid = String(r.id || "");
            const slug = rid.replace(/_/g, "-");
            const activeCls = rid === appState.activeRoom ? " active" : "";
            const snap = appState.snapshots[rid] || {{}};
            const isHq = r.kind === "owner_only" || r.kind === "team";
            const pillVal = isHq
              ? String((snap.file_claims || []).length) + " броней"
              : String((snap.agreements || []).length);
            return `<button type="button" class="room-tab${{activeCls}}" data-room="${{escapeHtml(rid)}}" id="tab-${{escapeHtml(slug)}}"><span>${{escapeHtml(r.title || rid)}}</span><span class="pill-count" id="count-${{escapeHtml(slug)}}">${{escapeHtml(pillVal)}}</span></button>`;
          }}).join("");
        }}
      }}

      function renderSharedKpis(snap) {{
        const room = (snap && snap.room) || {{}};
        const roomShort = (room.title || appState.activeRoom || "Проект").split("·")[0].trim();
        const agrs = (snap && snap.agreements) || [];
        const ready = agrs.filter(function (a) {{ return ["preview_ready", "design_accepted", "released"].includes(a.stage); }}).length;
        const released = agrs.filter(function (a) {{ return a.stage === "released"; }}).length;
        const policy = room.release_policy || "manual";
        const policyText = policy === "auto_safe_design" ? "Автовыпуск дизайна" : "Только по кнопке";

        let fourthCard = {{ label: "Доступ к вашим проектам", value: "24 / 7", note: "Работает с телефона и ноутбука", badge: "badge-sky", badgeText: "Ваш контур" }};
        if (BOOT.isOwner) {{
          fourthCard = {{ label: "Правило выпуска комнаты", value: policyText, note: "Настраивается в 1 клик справа", badge: "badge-gold", badgeText: "Контроль PartnerWorkspace" }};
        }} else if (BOOT.isEngineer) {{
          fourthCard = {{ label: "Командный контур", value: "В работе", note: "Техпроверка и предпросмотры для приёмки", badge: "badge-gold", badgeText: "Команда Альфа" }};
        }} else if (BOOT.isClient) {{
          fourthCard = {{ label: "Формат подтверждения", value: "В 1 клик", note: "Дизайн, сроки и условия фиксируются в журнале", badge: "badge-emerald", badgeText: "Руководитель" }};
        }}

        const cards = [
          {{ label: "Активных договорённостей", value: String(agrs.length), note: "ИИ обсуждают детали напрямую без мессенджеров", badge: "badge-sky", badgeText: roomShort }},
          {{ label: "Готово к приёмке / выходу", value: String(ready), note: "Прошли проверку безопасности и макета", badge: "badge-emerald", badgeText: "Проверено" }},
          {{ label: "Выпущено в работу", value: String(released), note: "С автотестами и историей отката", badge: "badge-gold", badgeText: "Под защитой" }},
          fourthCard
        ];
        els.kpiGrid.innerHTML = cards.map(renderKpiCard).join("");
      }}

      function renderApp() {{
        renderRoomTabs();
        if (typeof HOOKS.syncTabs === "function") HOOKS.syncTabs();

        const snap = appState.snapshots[appState.activeRoom] || null;
        if (typeof HOOKS.handleRender === "function" && HOOKS.handleRender(snap)) {{
          return;
        }}

        renderSharedKpis(snap);
        els.collabWorkspace.classList.remove("hidden");
        if (!snap) return;

        const room = snap.room || {{}};
        const agrs = snap.agreements || [];
        const msgs = snap.messages || [];

        els.roomHeading.textContent = (room.title || appState.activeRoom) + " · Договорённости и согласование";
        els.roomSubheading.textContent = room.description || "";

        if (!agrs.length) {{
          els.agreementsContainer.innerHTML = '<div class="handoff-item">Пока нет активных договорённостей в этой комнате.</div>';
        }} else {{
          els.agreementsContainer.innerHTML = agrs.map(function (agr) {{
            const sIdx = stageIndexOf(agr.stage);
            const [sLabel, sTone] = stageDisplay(agr);
            const isReleased = agr.stage === "released";
            const partnerDone = Boolean(agr.design_accepted_by) || isReleased;

            const stepsHtml = STAGES.map(function (label, idx) {{
              let cls = "stage-step";
              let prefix = "○";
              if (isReleased || idx < sIdx) {{
                cls += " done";
                prefix = "✓";
              }} else if (idx === sIdx) {{
                cls += " current";
                prefix = "●";
              }}
              return `<div class="${{cls}}"><span>${{prefix}}</span><span>${{escapeHtml(label)}}</span></div>`;
            }}).join("");

            const agrMsgs = msgs.filter(function (m) {{ return m.agreement_id === agr.id; }});
            const dialogueHtml = agrMsgs.length
              ? agrMsgs.map(function (m) {{
                  const cls = (m.author_role === "product_design_data" || m.author_role === "client_approver")
                    ? "from-natalya"
                    : ((m.author_role === "tech_sec_ops" || m.author_role === "alfa_engineer") ? "from-owner" : "from-system");
                  return `
                    <div class="bubble ${{cls}}">
                      <div class="bubble-meta">
                        <span>${{escapeHtml(m.author_name || m.author_role)}}</span>
                        <span>${{escapeHtml(fmtTime(m.created_at))}}</span>
                      </div>
                      <div>${{escapeHtml(m.body)}}</div>
                    </div>
                  `;
                }}).join("")
              : '<div class="kpi-note">Диалог по этой договорённости пока не содержит отдельных реплик.</div>';

            const partnerBadge = partnerDone
              ? '<span class="badge badge-emerald">Дизайн, сроки и условия приняты</span>'
              : '<span class="badge badge-neutral">Ожидает подтверждения дизайна и сроков</span>';

            const dlText = (agr.deadline_note || "").trim();
            const bgText = (agr.budget_note || "").trim();
            const metaPillsHtml = (dlText || bgText || appState.execMode)
              ? `<div class="meta-pills">
                   <span class="badge badge-gold">Срок: ${{escapeHtml(dlText || "уточняется")}}</span>
                   <span class="badge badge-sky">Условия: ${{escapeHtml(bgText || "по согласованию")}}</span>
                 </div>`
              : "";

            const ownerNote = (agr.tests_passed ? "Автотесты пройдены. " : "")
              + (agr.sec_passed ? "Проверка безопасности пройдена. " : "")
              + (agr.negotiation_note || "Ожидает подтверждения контура безопасности.");
            const partnerNote = agr.diff_summary || "Согласование макета, сроков и условий перед выпуском.";

            let actionButtons = "";
            if (BOOT.isOwner) {{
              actionButtons = `<button type="button" class="btn-primary-gold" data-action="release" data-id="${{escapeHtml(agr.id)}}">${{isReleased ? "Выпущено в работу ✓" : "Выпустить в работу"}}</button>
                 <button type="button" class="btn-subtle" data-action="review" data-id="${{escapeHtml(agr.id)}}">В техпроверку</button>
                 <button type="button" class="btn-subtle" data-action="veto" data-id="${{escapeHtml(agr.id)}}">Стоп (защита)</button>`;
            }} else if (BOOT.isEngineer) {{
              actionButtons = `<button type="button" class="btn-primary-gold" data-action="mark_preview_ready" data-id="${{escapeHtml(agr.id)}}">Предпросмотр готов</button>
                 <button type="button" class="btn-subtle" data-action="review" data-id="${{escapeHtml(agr.id)}}">В техпроверку</button>`;
            }} else {{
              actionButtons = `<button type="button" class="btn-primary-sky" data-action="accept_design" data-id="${{escapeHtml(agr.id)}}">${{partnerDone ? "Дизайн, сроки и условия приняты ✓" : "Подтвердить дизайн, сроки и условия"}}</button>
                 <button type="button" class="btn-subtle" data-action="request_revision" data-id="${{escapeHtml(agr.id)}}">Попросить правку</button>`;
            }}

            return `
              <article class="agreement-card" data-agr-id="${{escapeHtml(agr.id)}}">
                <div class="agr-top">
                  <div>
                    <h3 class="agr-title">${{escapeHtml(agr.title)}}</h3>
                    <p class="agr-summary">${{escapeHtml(agr.description)}}</p>
                    ${{metaPillsHtml}}
                  </div>
                  <div class="btn-group">
                    <span class="badge badge-${{escapeHtml(sTone)}}">${{escapeHtml(sLabel)}}</span>
                    ${{partnerBadge}}
                  </div>
                </div>

                <div class="stage-track">${{stepsHtml}}</div>

                <div class="agr-zones">
                  <div class="agr-zone-note">
                    <strong>Контур дизайна, сроков и условий:</strong>
                    ${{escapeHtml(partnerNote)}}
                  </div>
                  <div class="agr-zone-note">
                    <strong>Контур разработки, безопасности и сервиса:</strong>
                    ${{escapeHtml(ownerNote)}}
                  </div>
                </div>

                <div class="agr-actions">
                  <div class="btn-group">
                    <button type="button" class="btn-subtle" data-action="toggle-dialogue" data-id="${{escapeHtml(agr.id)}}" aria-expanded="false">Посмотреть, как договорились ИИ (${{agrMsgs.length}})</button>
                    <button type="button" class="btn-subtle" data-action="preview" data-id="${{escapeHtml(agr.id)}}">Предпросмотр и изменения</button>
                  </div>
                  <div class="btn-group">${{actionButtons}}</div>
                </div>

                <div class="dialogue-drawer" id="drawer-${{escapeHtml(agr.id)}}">
                  ${{dialogueHtml}}
                  <div class="reply-inline">
                    <input type="text" class="text-field" id="reply-input-${{escapeHtml(agr.id)}}" placeholder="Написать уточнение в прямой диалог" />
                    <button type="button" class="btn-primary-gold" data-action="send-reply" data-id="${{escapeHtml(agr.id)}}">Отправить реплику</button>
                  </div>
                </div>
              </article>
            `;
          }}).join("");
        }}

        const recent = msgs.slice(-6).reverse();
        if (!recent.length) {{
          els.roomFeedList.innerHTML = '<div class="handoff-item"><span class="kpi-note">Событий в комнате пока нет.</span></div>';
        }} else {{
          els.roomFeedList.innerHTML = recent.map(function (m) {{
            return `
              <div class="handoff-item">
                <strong>${{escapeHtml(m.author_name || m.author_role)}}</strong>
                <span>${{escapeHtml(m.body)}}</span>
                <span class="kpi-note">${{escapeHtml(fmtTime(m.created_at))}}</span>
              </div>
            `;
          }}).join("");
        }}
      }}

      async function reloadState(toastMsg) {{
        const data = await apiCall("GET", "/api/state");
        appState.rooms = data.rooms || [];
        appState.snapshots = data.snapshots || {{}};
        renderApp();
        if (toastMsg) showToast(toastMsg);
      }}

      els.btnRefresh.addEventListener("click", function () {{
        reloadState("Данные комнаты обновлены").catch(function (e) {{ showToast("Ошибка обновления: " + e.message); }});
      }});

      if (els.btnExecView) {{
        els.btnExecView.addEventListener("click", function () {{
          applyExecMode(!appState.execMode);
        }});
      }}

      els.btnThemeToggle.addEventListener("click", function () {{
        applyTheme(appState.theme === "dark" ? "light" : "dark");
      }});

      if (els.roomTabsNav) {{
        els.roomTabsNav.addEventListener("click", function (e) {{
          const tab = e.target.closest("button[data-room]");
          if (!tab) return;
          appState.activeRoom = tab.dataset.room;
          renderApp();
        }});
      }}

      els.agreementsContainer.addEventListener("click", function (e) {{
        const btn = e.target.closest("button[data-action]");
        if (!btn) return;
        const action = btn.dataset.action;
        const id = btn.dataset.id;
        const snap = appState.snapshots[appState.activeRoom];
        const agr = snap && (snap.agreements || []).find(function (a) {{ return a.id === id; }});
        if (!agr) return;

        if (action === "toggle-dialogue") {{
          const drawer = document.getElementById("drawer-" + id);
          if (!drawer) return;
          const isOpen = drawer.classList.toggle("open");
          btn.setAttribute("aria-expanded", String(isOpen));
          return;
        }}

        if (action === "preview") {{
          els.previewModalTitle.textContent = agr.title || "Предпросмотр изменения";
          const linkHtml = (agr.preview_url && /^https?:\\/\\//.test(agr.preview_url))
            ? `<div class="handoff-item"><strong>Ссылка на стенд:</strong><a href="${{escapeHtml(agr.preview_url)}}" target="_blank" rel="noopener noreferrer" style="color:var(--sky);">${{escapeHtml(agr.preview_url)}}</a></div>`
            : "";
          const termsHtml = (agr.deadline_note || agr.budget_note)
            ? `<div class="handoff-item"><strong>Срок и условия:</strong><span>Срок: ${{escapeHtml(agr.deadline_note || "уточняется")}} · Условия: ${{escapeHtml(agr.budget_note || "по согласованию")}}</span></div>`
            : "";
          els.previewModalBody.innerHTML = `
            <div class="handoff-item"><strong>Что меняется:</strong><span>${{escapeHtml(agr.diff_summary || agr.description)}}</span></div>
            ${{termsHtml}}
            <div class="handoff-item"><strong>Итог согласования:</strong><span>${{escapeHtml(agr.negotiation_note || "Согласование продолжается")}}</span></div>
            <div class="handoff-item"><strong>Проверки перед выпуском:</strong><span>Автотесты: ${{agr.tests_passed ? "пройдены" : "ожидают"}} · Безопасность: ${{agr.sec_passed ? "пройдена" : "ожидает"}}</span></div>
            ${{linkHtml}}
          `;
          els.previewModal.classList.add("open");
          return;
        }}

        if (action === "send-reply") {{
          const inp = document.getElementById("reply-input-" + id);
          const text = inp ? inp.value.trim() : "";
          if (!text) {{
            showToast("Введите текст реплики");
            return;
          }}
          apiCall("POST", "/api/negotiate", {{
            room_id: appState.activeRoom,
            agreement_id: id,
            body: text,
            trigger_mediator: BOOT.isOwner
          }})
            .then(function () {{ return reloadState("Реплика добавлена в диалог"); }})
            .then(function () {{
              const dr = document.getElementById("drawer-" + id);
              if (dr) dr.classList.add("open");
            }})
            .catch(function (err) {{ showToast("Ошибка: " + err.message); }});
          return;
        }}

        if (action === "accept_design") {{
          apiCall("POST", "/api/stage", {{
            room_id: appState.activeRoom,
            agreement_id: id,
            action: "accept_design"
          }})
            .then(function (res) {{
              const msg = res.status === "released_auto"
                ? "Дизайн, сроки и условия приняты — сработал автовыпуск из белого списка"
                : "Дизайн, сроки и условия приняты. Ожидает финальной кнопки владельца";
              return reloadState(msg);
            }})
            .catch(function (err) {{ showToast("Ошибка: " + err.message); }});
          return;
        }}

        if (action === "request_revision") {{
          apiCall("POST", "/api/stage", {{
            room_id: appState.activeRoom,
            agreement_id: id,
            action: "request_revision",
            note: (BOOT.displayName || "Партнёр") + " просит уточнить макет, сроки или условия перед выпуском."
          }})
            .then(function () {{ return reloadState("Запрос доработки отправлен в комнату"); }})
            .catch(function (err) {{ showToast("Ошибка: " + err.message); }});
          return;
        }}

        if (action === "mark_preview_ready") {{
          apiCall("POST", "/api/stage", {{
            room_id: appState.activeRoom,
            agreement_id: id,
            action: "mark_preview_ready",
            tests_passed: true,
            sec_passed: true,
            diff_summary: agr.diff_summary || "Предпросмотр подготовлен и проверен командой."
          }})
            .then(function () {{ return reloadState("Предпросмотр отмечен готовым к приёмке"); }})
            .catch(function (err) {{ showToast("Ошибка: " + err.message); }});
          return;
        }}

        if (action === "release") {{
          apiCall("POST", "/api/stage", {{
            room_id: appState.activeRoom,
            agreement_id: id,
            action: "release_to_prod"
          }})
            .then(function () {{ return reloadState("Изменение выпущено в работу"); }})
            .catch(function (err) {{ showToast("Ошибка: " + err.message); }});
          return;
        }}

        if (action === "review" || action === "veto") {{
          apiCall("POST", "/api/stage", {{
            room_id: appState.activeRoom,
            agreement_id: id,
            action: action === "review" ? "start_review" : "veto_security"
          }})
            .then(function () {{ return reloadState(action === "review" ? "Переведено в техпроверку" : "Остановлено по правилу безопасности"); }})
            .catch(function (err) {{ showToast("Ошибка: " + err.message); }});
        }}
      }});

      if (els.btnSendDelegation) {{
        els.btnSendDelegation.addEventListener("click", function () {{
          const desc = els.composerTextarea.value.trim();
          const title = els.composerTitleInput.value.trim();
          const dl = els.composerDeadlineInput ? els.composerDeadlineInput.value.trim() : "";
          const bg = els.composerBudgetInput ? els.composerBudgetInput.value.trim() : "";
          if (!desc) {{
            showToast("Введите поручение для комнаты");
            return;
          }}
          apiCall("POST", "/api/propose", {{
            room_id: appState.activeRoom,
            title: title || (desc.length > 74 ? desc.slice(0, 74) + "…" : desc),
            description: desc,
            deadline_note: dl,
            budget_note: bg
          }})
            .then(function () {{
              els.composerTitleInput.value = "";
              els.composerTextarea.value = "";
              if (els.composerDeadlineInput) els.composerDeadlineInput.value = "";
              if (els.composerBudgetInput) els.composerBudgetInput.value = "";
              return reloadState("Поручение добавлено в комнату");
            }})
            .catch(function (err) {{ showToast("Ошибка: " + err.message); }});
        }});
      }}

      if (els.btnClosePreview && els.previewModal) {{
        els.btnClosePreview.addEventListener("click", function () {{ els.previewModal.classList.remove("open"); }});
        els.previewModal.addEventListener("click", function (e) {{
          if (e.target === els.previewModal) els.previewModal.classList.remove("open");
        }});
      }}

      document.addEventListener("keydown", function (e) {{
        if (e.key === "Escape") {{
          if (typeof HOOKS.closeModal === "function") HOOKS.closeModal();
          if (els.previewModal) els.previewModal.classList.remove("open");
        }}
      }});

      {hq_js_block}

      try {{
        const savedTheme = localStorage.getItem("alfa_ai_bridge_theme");
        if (savedTheme === "light" || savedTheme === "dark") appState.theme = savedTheme;
      }} catch (e) {{}}
      applyTheme(appState.theme);
      applyExecMode(appState.execMode);
      reloadState().catch(function (err) {{ showToast("Не удалось загрузить комнаты: " + err.message); }});
    }})();
  </script>
</body>
</html>"""
