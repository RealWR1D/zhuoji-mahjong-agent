/**
 * Client controller for the Single-Page Guided Guizhou Zhuoji Mahjong Workbench (v3).
 *
 * Highlights:
 * - Direct 1-click header rule switcher (Tongren / Guiyang / Zunyi / Custom dialog)
 * - Hero visual hand + proportional 4-outcome bar + physical-shuffle trial strip
 * - On-demand drawers: Speaking 27-tile flip board with live board highlights,
 *   Night-vs-Year strategy scoreboard, and quiet Chinese Q&A.
 */

(function () {
  "use strict";

  const ALL_SUITS = [
    { code: "W", label: "万" },
    { code: "T", label: "条" },
    { code: "B", label: "筒" },
  ];

  const RANK_CN = ["", "一", "二", "三", "四", "五", "六", "七", "八", "九"];
  const SUIT_CN = { W: "万", T: "条", B: "筒" };
  const FLIP_OFFSETS = {
    down_only: [1],
    up_down: [-1, 1],
    self_down: [0, 1],
    self_up_down: [-1, 0, 1],
  };

  const DEFAULT_RULES = {
    preset_id: "guiyang",
    preset_name: "贵阳捉鸡",
    total_tiles: 108,
    copies_per_tile: 4,
    flip_mode: "down_only",
    wrap_around: true,
    enable_yaoji: true,
    enable_wuguji: false,
    plain_chicken: 1,
    fixed_rush: 2,
    fixed_hold: 1,
    gold_multiplier: 2,
    responsibility_mode: "sideways_one",
    gang_score: 2,
    pinghu_score: 1,
    daduizi_score: 5,
    qingyise_score: 10,
    qidui_score: 7,
    longqidui_score: 10,
    shuanglong_score: 20,
    baoting_bonus: 10,
    require_call_for_chicken: true,
    uncalled_baoji: true,
  };

  const DEFAULT_EXAMPLE_HANDS = {
    good_orphan: [
      "W2", "W3", "W4", "W6", "W7", "W9",
      "T1", "T4", "T5", "T6",
      "B3", "B4", "B7", "B7",
    ],
    bad_scattered: [
      "W1", "W4", "W7", "W9",
      "T1", "T4", "T7", "T8",
      "B1", "B4", "B6", "B9", "B9", "W3",
    ],
    meld_break: [
      "W9",
      "T1", "T2", "T3", "T5", "T6", "T7",
      "B2", "B3", "B4", "B4", "B5", "B6", "B6",
    ],
    qingyise_gang: [
      "W2", "W2", "W2", "W2",
      "W3", "W4", "W5", "W6", "W7", "W8", "W8", "W9",
      "T1", "B5",
    ],
    dual_chicken: [
      "W2", "W3", "W6", "W7",
      "T1", "T4", "T5", "T6",
      "B3", "B3", "B6", "B7", "B8", "B8",
    ],
  };

  const SUIT_ORDER = { W: 0, T: 1, B: 2 };

  const state = {
    presets: {},
    exampleHands: Object.assign({}, DEFAULT_EXAMPLE_HANDS),
    rules: Object.assign({}, DEFAULT_RULES),
    activePanel: "panel-hand",
    heroMode: "hand", // "hand" | "quick"
    handTiles: DEFAULT_EXAMPLE_HANDS.good_orphan.slice(),
    handPreset: "good_orphan",
    handEval: null,
    selectedHandChicken: null,
    activeRushParams: null,
    flipVisible: {},
    flipPreset: "empty",
    flipPreviewCode: null, // currently highlighted flipped tile on the 27-tile board
    flipPreviewSource: "preview", // "preview" | "draw"
    simRounds: 30,
    simLoaded: false,
    lastSimData: null,
    trialSession: {
      count: 0,
      peng: 0,
      baoji: 0,
      totalDelta: 0,
      history: [],
    },
  };

  const $ = (id) => document.getElementById(id);

  function announce(msg) {
    const live = $("sr-status");
    if (!live) return;
    live.textContent = "";
    window.setTimeout(() => {
      live.textContent = msg;
    }, 30);
  }

  function tileShortLabel(code) {
    const suit = code[0];
    const rank = parseInt(code[1], 10);
    return `${RANK_CN[rank]}${SUIT_CN[suit]}`;
  }

  function tileDescLabel(code) {
    const base = tileShortLabel(code);
    if (code === "T1" && state.rules.enable_yaoji) return `幺鸡（${base}）`;
    if (code === "B8" && state.rules.enable_wuguji) return `乌骨鸡（${base}）`;
    return base;
  }

  function isFixedEnabled(code) {
    if (code === "T1") return Boolean(state.rules.enable_yaoji);
    if (code === "B8") return Boolean(state.rules.enable_wuguji);
    return false;
  }

  function flipChickensLocal(code, rules) {
    const suit = code[0];
    const rank = parseInt(code[1], 10);
    const offsets = FLIP_OFFSETS[rules.flip_mode] || [-1, 1];
    const out = [];
    offsets.forEach((off) => {
      const target = rank + off;
      let mapped = null;
      if (rules.wrap_around) {
        mapped = ((target - 1) % 9 + 9) % 9 + 1;
      } else if (target >= 1 && target <= 9) {
        mapped = target;
      }
      if (mapped !== null) {
        const nextCode = `${suit}${mapped}`;
        if (!out.includes(nextCode)) out.push(nextCode);
      }
    });
    return out;
  }

  async function postJson(url, payload) {
    const body = Object.assign({ rules: state.rules }, payload);
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.error || `请求失败 (${resp.status})`);
    }
    return data;
  }

  /* ------------------------------------------------------------
   * Header Direct 1-Click Region Switcher
   * ------------------------------------------------------------ */
  function syncHeaderRuleChips() {
    const activeId = state.rules.preset_id;
    document.querySelectorAll(".rule-chip[data-preset]").forEach((btn) => {
      const match = btn.dataset.preset === activeId;
      btn.classList.toggle("is-active", match);
      btn.setAttribute("aria-pressed", match ? "true" : "false");
    });
    const customBtn = $("open-rules-btn");
    const isCustom = !["tongren", "guiyang", "zunyi"].includes(activeId);
    customBtn.classList.toggle("is-active", isCustom);
    customBtn.setAttribute("aria-pressed", isCustom ? "true" : "false");
    customBtn.textContent = isCustom ? "自定义 · 改" : "自定义…";
  }

  function syncRuleContextLine() {
    const r = state.rules;
    const modeMap = {
      down_only: "仅下鸡（+1 位）",
      up_down: "上下鸡（-1/+1 位）",
      self_down: "本鸡 + 下鸡",
      self_up_down: "摇摆鸡（-1/0/+1 位）",
    };
    const modeLbl = modeMap[r.flip_mode] || "上下鸡";
    $("rush-rule-context").textContent =
      `${r.preset_name}：${modeLbl}${r.wrap_around ? "（1 与 9 循环）" : "（不循环）"}，冲 ${r.fixed_rush} 留 ${r.fixed_hold}，金鸡 ×${r.gold_multiplier}${r.uncalled_baoji ? "，含未听包鸡" : "，无未听包鸡"}`;
  }

  function applyNewRules(nextRules, rebuildBoard) {
    state.rules = Object.assign({}, nextRules);
    state.selectedHandChicken = null;
    resetTrialSession();
    syncHeaderRuleChips();
    syncRuleContextLine();
    renderChickenChoiceTiles();
    if (rebuildBoard) {
      buildTileBoard();
      buildHandKeypad();
    }
    refreshHero();
    refreshFlipPanel();
    if (state.simLoaded || state.activePanel === "panel-sim") {
      runSimulation();
    }
    announce(`已切换为${state.rules.preset_name}`);
  }

  document.querySelectorAll(".rule-chip[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const preset = state.presets[btn.dataset.preset];
      if (!preset) return;
      applyNewRules(preset, true);
    });
  });

  /* ------------------------------------------------------------
   * Core Hero: Visual Hand, Proportional Outcome Bar & Vignettes
   * ------------------------------------------------------------ */
  function renderChickenChoiceTiles() {
    const s1 = $("mini-tile-t1");
    const s2 = $("mini-tile-b8");
    while (s1.firstChild) s1.removeChild(s1.firstChild);
    while (s2.firstChild) s2.removeChild(s2.firstChild);
    s1.appendChild(window.ZhuojiTiles.createTileSVG("T1", { width: 28, height: 37, isFixed: state.rules.enable_yaoji }));
    s2.appendChild(window.ZhuojiTiles.createTileSVG("B8", { width: 28, height: 37, isFixed: state.rules.enable_wuguji }));
  }

  function syncFixedChickenRadios() {
    const rT1 = $("ck-t1");
    const rB8 = $("ck-b8");
    rT1.disabled = !state.rules.enable_yaoji;
    rB8.disabled = !state.rules.enable_wuguji;
    $("ck-b8-sub").textContent = state.rules.enable_wuguji ? "八筒" : "当前未开";

    if (rB8.checked && rB8.disabled && !rT1.disabled) rT1.checked = true;
    if (rT1.checked && rT1.disabled && !rB8.disabled) rB8.checked = true;
  }

  function syncCallPresetChips() {
    const val = parseInt($("rush-self-call").value, 10);
    document.querySelectorAll(".call-chip[data-call-pct]").forEach((btn) => {
      const match = parseInt(btn.dataset.callPct, 10) === val;
      btn.classList.toggle("is-active", match);
      btn.setAttribute("aria-pressed", match ? "true" : "false");
    });
  }

  function readRushInputs() {
    const checkedCk = document.querySelector('input[name="chicken_code"]:checked');
    const checkedHc = document.querySelector('input[name="hand_copies"]:checked');
    return {
      chicken_code: checkedCk ? checkedCk.value : "T1",
      hand_copies: checkedHc ? parseInt(checkedHc.value, 10) : 1,
      visible_triggers: parseInt($("rush-visible-triggers").value, 10),
      unseen_total: parseInt($("rush-unseen-total").value, 10),
      self_call_prob: parseInt($("rush-self-call").value, 10) / 100,
      opp_call_prob: parseInt($("rush-opp-call").value, 10) / 100,
      opp_peng_prob: parseInt($("rush-opp-peng").value, 10) / 100,
    };
  }

  function renderHandTray(code, copies) {
    const tray = $("hand-visual-strip");
    while (tray.firstChild) tray.removeChild(tray.firstChild);
    for (let i = 0; i < copies; i++) {
      tray.appendChild(
        window.ZhuojiTiles.createTileSVG(code, { width: 32, height: 42, isFixed: true })
      );
    }
  }

  function buildVerdictLine(res) {
    const pResp = res.probabilities.responsibility_chicken;
    const ev = res.moments.expected_delta;
    if (ev < -0.25) return "建议留手不打";
    if (pResp === 0) return "建议先打冲锋";
    if (pResp <= 0.06) return "建议先打冲锋";
    return "长期期望为正，建议先打";
  }

  function buildQuickMetricsLine(res) {
    const pResp = res.probabilities.responsibility_chicken * 100;
    const pBaoji = (res.probabilities.uncalled_baoji || 0) * 100;
    const ev = res.moments.expected_delta;
    const be = res.moments.breakeven_self_call_prob;
    const parts = [
      `被碰 ${pResp.toFixed(1)}%`,
      pBaoji > 0.05 ? `未听包鸡 ${pBaoji.toFixed(1)}%` : null,
      `边际期望 ${ev >= 0 ? "+" : ""}${ev.toFixed(2)} 分`,
      be !== null ? `临界线 ${(be * 100).toFixed(1)}%` : "当前期望恒负",
    ].filter(Boolean);
    return parts.join(" · ");
  }

  function renderOutcomeBar(scenarios) {
    const map = new Map(scenarios.map((s) => [s.key, s]));
    const order = [
      { key: "rush_normal", elId: "seg-rush-normal", short: "冲锋", full: "冲锋成功", swatch: "#0F5243" },
      { key: "rush_gold", elId: "seg-rush-gold", short: "金鸡", full: "冲锋金鸡", swatch: "#B88022" },
      { key: "no_call_void", elId: "seg-no-call-void", short: "作废", full: "未听作废", swatch: "#9CA8A3" },
      { key: "baoji_normal", elId: "seg-baoji-normal", short: "包鸡", full: "未听包鸡", swatch: "#7A4A62" },
      { key: "baoji_gold", elId: "seg-baoji-gold", short: "包金", full: "包鸡金鸡", swatch: "#4F2B3E" },
      { key: "resp_normal", elId: "seg-resp-normal", short: "被碰", full: "被碰责任鸡", swatch: "#B83A2E" },
      { key: "resp_gold", elId: "seg-resp-gold", short: "碰金", full: "被碰金鸡", swatch: "#7A1E16" },
    ];

    const legend = $("outcome-legend");
    while (legend.firstChild) legend.removeChild(legend.firstChild);

    order.forEach((item) => {
      const s = map.get(item.key);
      const prob = s ? s.probability : 0;
      const pct = prob * 100;
      const seg = $(item.elId);
      if (pct < 0.05) {
        seg.classList.add("is-zero");
        seg.style.flexGrow = "0";
        seg.textContent = "";
      } else {
        seg.classList.remove("is-zero");
        seg.style.flexGrow = String(prob);
        seg.textContent = pct >= 12 ? `${item.short} ${pct.toFixed(1)}%` : "";
        seg.title = `${item.full}：${pct.toFixed(2)}%（${s.marginal_score > 0 ? "+" : ""}${s.marginal_score} 分）`;

        const span = document.createElement("span");
        span.className = "legend-item";
        const sw = document.createElement("span");
        sw.className = "legend-swatch";
        sw.style.background = item.swatch;
        span.appendChild(sw);

        const txt = document.createTextNode(`${item.full} `);
        span.appendChild(txt);
        const strong = document.createElement("strong");
        const sign = s.marginal_score > 0 ? "+" : "";
        strong.textContent = `${pct.toFixed(1)}% (${sign}${s.marginal_score}分)`;
        span.appendChild(strong);
        legend.appendChild(span);
      }
    });
  }

  function renderVignettes(res) {
    const code = res.chicken_code;
    const v = res.vignette;
    const pResp = res.probabilities.responsibility_chicken;
    const pBaoji = res.probabilities.uncalled_baoji || 0;
    const pSafeCall = Math.max(0, (1 - pResp) * res.inputs.self_call_prob);

    const grid = $("rush-vignette-grid");
    const safeBox = $("vig-safe-tiles");
    const baojiCard = $("vig-baoji-card");
    const baojiBox = $("vig-baoji-tiles");
    const pengBox = $("vig-peng-tiles");
    while (safeBox.firstChild) safeBox.removeChild(safeBox.firstChild);
    while (baojiBox.firstChild) baojiBox.removeChild(baojiBox.firstChild);
    while (pengBox.firstChild) pengBox.removeChild(pengBox.firstChild);

    safeBox.appendChild(window.ZhuojiTiles.createTileSVG(code, { width: 36, height: 48, isFixed: true }));
    $("vig-safe-title").textContent = `冲锋成功 · ${(pSafeCall * 100).toFixed(1)}%`;
    $("vig-safe-score").textContent = `+${v.marginal_gain_normal} 分`;
    $("vig-safe-desc").textContent = `金鸡 +${v.marginal_gain_gold} 分 · 三家各付 ${v.rush_collect_each_normal} 分`;

    if (pBaoji > 0.001) {
      baojiCard.hidden = false;
      grid.classList.add("has-three");
      baojiBox.appendChild(window.ZhuojiTiles.createTileSVG(code, { width: 34, height: 46, sideways: true, highlight: "vermilion" }));
      const expNormal = -Math.round(3 * res.inputs.opp_call_prob * v.baoji_pay_each_normal);
      const expGold = -Math.round(3 * res.inputs.opp_call_prob * v.baoji_pay_each_gold);
      $("vig-baoji-title").textContent = `未听包鸡 · ${(pBaoji * 100).toFixed(1)}%`;
      $("vig-baoji-score").textContent = `${expNormal} 分`;
      $("vig-baoji-desc").textContent = `金鸡 ${expGold} 分 · 仅明鸡倒赔`;
    } else {
      baojiCard.hidden = true;
      grid.classList.remove("has-three");
    }

    if (v.responsibility_mode === "sideways_one") {
      pengBox.appendChild(
        window.ZhuojiTiles.createTileSVG(code, { width: 34, height: 46, sideways: true, highlight: "vermilion" })
      );
      pengBox.appendChild(window.ZhuojiTiles.createTileSVG(code, { width: 34, height: 46, isFixed: true }));
      pengBox.appendChild(window.ZhuojiTiles.createTileSVG(code, { width: 34, height: 46, isFixed: true }));
      $("vig-peng-title").textContent = `被碰责任鸡 · ${(pResp * 100).toFixed(1)}%`;
      $("vig-peng-score").textContent = `${v.marginal_loss_normal} 分`;
      $("vig-peng-desc").textContent = `金鸡 ${v.marginal_loss_gold} 分 · 横 ${v.peng_sideways_to_discarder} 竖 ${v.peng_upright_two}`;
    } else if (v.responsibility_mode === "double_penalty") {
      pengBox.appendChild(
        window.ZhuojiTiles.createTileSVG(code, { width: 34, height: 46, sideways: true, highlight: "vermilion" })
      );
      pengBox.appendChild(window.ZhuojiTiles.createTileSVG(code, { width: 34, height: 46, isFixed: true }));
      pengBox.appendChild(window.ZhuojiTiles.createTileSVG(code, { width: 34, height: 46, isFixed: true }));
      $("vig-peng-title").textContent = `被碰责任鸡 · ${(pResp * 100).toFixed(1)}%`;
      $("vig-peng-score").textContent = `${v.marginal_loss_normal} 分`;
      $("vig-peng-desc").textContent = `金鸡 ${v.marginal_loss_gold} 分 · 双倍包赔`;
    } else {
      pengBox.appendChild(window.ZhuojiTiles.createTileSVG(code, { width: 34, height: 46, isFixed: true }));
      pengBox.appendChild(window.ZhuojiTiles.createTileSVG(code, { width: 34, height: 46, isFixed: true }));
      pengBox.appendChild(window.ZhuojiTiles.createTileSVG(code, { width: 34, height: 46, isFixed: true }));
      $("vig-peng-title").textContent = `被碰无责任 · ${(pResp * 100).toFixed(1)}%`;
      $("vig-peng-score").textContent = `${v.marginal_loss_normal} 分`;
      $("vig-peng-desc").textContent = `金鸡 ${v.marginal_loss_gold} 分 · 仅失留手分`;
    }
  }

  function sortTiles(list) {
    return list.slice().sort((a, b) => {
      const sd = SUIT_ORDER[a[0]] - SUIT_ORDER[b[0]];
      return sd !== 0 ? sd : parseInt(a[1], 10) - parseInt(b[1], 10);
    });
  }

  function setHeroMode(mode) {
    state.heroMode = mode === "quick" ? "quick" : "hand";
    $("mode-hand-btn").classList.toggle("is-active", state.heroMode === "hand");
    $("mode-hand-btn").setAttribute("aria-pressed", state.heroMode === "hand" ? "true" : "false");
    $("mode-quick-btn").classList.toggle("is-active", state.heroMode === "quick");
    $("mode-quick-btn").setAttribute("aria-pressed", state.heroMode === "quick" ? "true" : "false");

    $("hand-entry-panel").hidden = state.heroMode !== "hand";
    $("rush-form").hidden = state.heroMode !== "quick";
    if (state.heroMode === "quick") {
      setFullHandPanelsVisible(false);
    }
    resetTrialSession();
    refreshHero();
  }

  function setFullHandPanelsVisible(visible) {
    $("hand-routes-grid").hidden = !visible;
    $("hand-top-discards-wrap").hidden = !visible;
    if (!visible) $("hand-gang-banner").hidden = true;
  }

  function renderFullHandAnalysis(ev) {
    const routesGrid = $("hand-routes-grid");
    const gangBanner = $("hand-gang-banner");
    const topWrap = $("hand-top-discards-wrap");
    const topBody = $("hand-top-discards-body");

    if (!ev || !ev.routes) {
      setFullHandPanelsVisible(false);
      return;
    }

    // 1. Concealed Gang & Pinghu Pass notice
    const gangs = ev.routes.concealed_gangs || [];
    if (gangs.length > 0) {
      const msgs = gangs.map((g) => {
        const dragonHint = g.dragon_note ? "（若冲龙七对可暂留不杠）" : "";
        return `持有 4 张 ${g.label}，可暗杠立收三家共 +${g.immediate_score} 分（每家 ${g.gang_score_each} 分）并获平胡通行证${dragonHint}`;
      });
      gangBanner.textContent = `暗杠提示：${msgs.join("；")}。`;
      gangBanner.hidden = false;
    } else {
      gangBanner.hidden = true;
    }

    // 2. Four equal-weight route cards
    const routeList = [
      ev.routes.standard,
      ev.routes.seven_pairs,
      ev.routes.qingyise,
      ev.routes.daduizi,
    ];
    const qys = ev.routes.qingyise;
    let leadId = null;
    if (qys && qys.suit_count >= 10 && qys.shanten <= 2) {
      leadId = "qingyise";
    } else {
      let bestSh = Infinity;
      routeList.forEach((rt) => {
        if (rt && rt.shanten < bestSh) {
          bestSh = rt.shanten;
          leadId = rt.id;
        }
      });
    }

    while (routesGrid.firstChild) routesGrid.removeChild(routesGrid.firstChild);
    routeList.forEach((rt) => {
      if (!rt) return;
      const card = document.createElement("div");
      card.className = `route-card${rt.id === leadId ? " is-leading" : ""}`;

      const head = document.createElement("div");
      head.className = "route-card-head";
      const name = document.createElement("span");
      name.className = "route-name";
      name.textContent = rt.name;
      const sh = document.createElement("span");
      sh.className = "route-shanten";
      sh.textContent = rt.summary;
      head.appendChild(name);
      head.appendChild(sh);

      const note = document.createElement("span");
      note.className = "route-note";
      note.textContent = rt.note;

      card.appendChild(head);
      card.appendChild(note);
      routesGrid.appendChild(card);
    });
    routesGrid.hidden = false;

    // 3. Top-4 Candidate Discard Comparison Table
    const cands = ev.top_discards || [];
    while (topBody.firstChild) topBody.removeChild(topBody.firstChild);
    if (cands.length > 0 && ev.status !== "already_win") {
      cands.forEach((c, idx) => {
        const tr = document.createElement("tr");
        if (c.code === ev.recommended_discard || (idx === 0 && !ev.recommended_discard)) {
          tr.className = "is-active-row";
        }

        const th = document.createElement("th");
        th.scope = "row";
        const rankSpan = document.createElement("span");
        rankSpan.className = "discard-rank";
        rankSpan.textContent = `${idx + 1}.`;
        th.appendChild(rankSpan);
        th.appendChild(document.createTextNode(c.full_label || c.label));
        tr.appendChild(th);

        const tdSh = document.createElement("td");
        tdSh.textContent = c.shanten_label;
        tr.appendChild(tdSh);

        const tdUk = document.createElement("td");
        tdUk.appendChild(document.createTextNode(`${c.ukeire_total} 张`));
        if (c.ukeire_preview) {
          const sub = document.createElement("span");
          sub.className = "discard-ukeire-sub";
          sub.textContent = `(${c.ukeire_preview})`;
          tdUk.appendChild(sub);
        }
        tr.appendChild(tdUk);

        const tdTp = document.createElement("td");
        tdTp.textContent = `${Math.round(c.tenpai_prob * 100)}%`;
        tr.appendChild(tdTp);

        const tdNote = document.createElement("td");
        tdNote.textContent = c.note;
        tr.appendChild(tdNote);

        topBody.appendChild(tr);
      });
      topWrap.hidden = false;
    } else {
      topWrap.hidden = true;
    }
  }

  function setBreakdownVisible(visible) {
    document.querySelector(".outcome-bar-wrap").hidden = !visible;
    $("rush-vignette-grid").hidden = !visible;
    document.querySelector(".trial-strip").hidden = !visible;
    $("rush-deep-fold").hidden = !visible;
  }

  function syncSliderOutputs() {
    syncFixedChickenRadios();
    syncCallPresetChips();
    $("rush-visible-triggers-out").textContent = `${$("rush-visible-triggers").value} 张`;
    $("rush-unseen-total-out").textContent = `${$("rush-unseen-total").value} 张`;
    $("rush-self-call-out").textContent = `${$("rush-self-call").value}%`;
    $("rush-opp-call-out").textContent = `${$("rush-opp-call").value}%`;
    $("rush-opp-peng-out").textContent = `${$("rush-opp-peng").value}%`;
  }

  async function renderRushBreakdown(res, params, headlineOverride, subOverride) {
    state.activeRushParams = Object.assign({}, params);
    setBreakdownVisible(true);

    const slider = $("rush-visible-triggers");
    const maxTr = res.max_other_triggers;
    slider.max = String(maxTr);
    if (parseInt(slider.value, 10) > maxTr) {
      slider.value = String(maxTr);
      $("rush-visible-triggers-out").textContent = `${maxTr} 张`;
    }
    $("trigger-pair-name").textContent =
      res.other_trigger_labels.length > 0 ? res.other_trigger_labels.join("、") : "无外部触发牌";

    const rs = res.rules_summary;
    $("rush-rule-context").textContent =
      `${rs.preset_name}：${rs.flip_mode_label}${rs.wrap_around ? "（1 与 9 循环）" : "（不循环）"}，冲 ${rs.fixed_rush} 留 ${rs.fixed_hold}，金鸡 ×${rs.gold_multiplier}${rs.uncalled_baoji ? "，含未听包鸡" : "，无未听包鸡"}`;

    $("rush-recommendation").textContent = headlineOverride || buildVerdictLine(res);
    $("rush-sub-verdict").textContent = subOverride || buildQuickMetricsLine(res);

    renderOutcomeBar(res.scenarios);
    renderVignettes(res);

    // Deep layer data
    const tableRows = await Promise.all(
      [1, 2, 3, 4].map((k) =>
        postJson("/api/rush", Object.assign({}, params, { hand_copies: k, visible_triggers: Math.min(params.visible_triggers, maxTr) }))
      )
    );

    const ol = $("rush-derivation-list");
    while (ol.firstChild) ol.removeChild(ol.firstChild);
    res.derivation_steps.forEach((step) => {
      const li = document.createElement("li");
      li.textContent = step;
      ol.appendChild(li);
    });

    const be = res.moments.breakeven_self_call_prob;
    $("rush-extra-stats").textContent =
      `金鸡触发概率 ${(res.probabilities.gold_prior * 100).toFixed(2)}%` +
      (be === null ? " · 当前参数下冲锋期望恒负" : ` · 盈亏临界听牌率 ${(be * 100).toFixed(1)}%`) +
      ` · 对应课程：${res.chapter_refs.join("，")}。`;

    window.ZhuojiCharts.renderRushScenarioChart($("rush-scenario-chart"), res.scenarios);

    const tbody = $("rush-sensitivity-body");
    while (tbody.firstChild) tbody.removeChild(tbody.firstChild);
    tableRows.forEach((row) => {
      const k = row.inputs.hand_copies;
      const tr = document.createElement("tr");
      if (k === params.hand_copies) tr.className = "is-active-row";

      const th = document.createElement("th");
      th.scope = "row";
      th.textContent = `${k} 张`;
      tr.appendChild(th);

      [
        `${row.inputs.unseen_chicken} 张`,
        `${(row.probabilities.any_opponent_can_peng * 100).toFixed(2)}%`,
        `${(row.probabilities.naive_independence_approx * 100).toFixed(2)}%`,
        `${row.moments.expected_delta >= 0 ? "+" : ""}${row.moments.expected_delta.toFixed(2)} 分`,
        `${row.moments.std_delta.toFixed(2)} 分`,
      ].forEach((txt) => {
        const td = document.createElement("td");
        td.textContent = txt;
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
  }

  /* ------------------------------------------------------------
   * Mode A: 14-Tile Real Hand Entry & Shanten Evaluation
   * ------------------------------------------------------------ */
  function setKeypadOpen(open) {
    $("hand-keypad").hidden = !open;
    $("btn-toggle-keypad").setAttribute("aria-expanded", open ? "true" : "false");
    $("btn-toggle-keypad").textContent = open ? "收起牌库" : "编辑手牌";
  }

  function buildHandKeypad() {
    const grid = $("hand-keypad-grid");
    while (grid.firstChild) grid.removeChild(grid.firstChild);

    ALL_SUITS.forEach((suit) => {
      const row = document.createElement("div");
      row.className = "keypad-suit-row";
      const lbl = document.createElement("span");
      lbl.className = "suit-label";
      lbl.textContent = suit.label;
      row.appendChild(lbl);

      for (let rank = 1; rank <= 9; rank++) {
        const code = `${suit.code}${rank}`;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "keypad-tile-btn";
        btn.dataset.code = code;
        btn.setAttribute("aria-label", `加入 ${rank}${suit.label}`);

        const dot = document.createElement("span");
        dot.className = "keypad-count-dot";
        dot.hidden = true;
        btn.appendChild(dot);

        btn.appendChild(
          window.ZhuojiTiles.createTileSVG(code, { width: 36, height: 48, isFixed: isFixedEnabled(code) })
        );
        btn.addEventListener("click", () => addTileToHand(code));
        row.appendChild(btn);
      }
      grid.appendChild(row);
    });
    updateHandKeypadCounts();
  }

  function updateHandKeypadCounts() {
    const counts = {};
    state.handTiles.forEach((c) => {
      counts[c] = (counts[c] || 0) + 1;
    });
    const full = state.handTiles.length >= 14;
    document.querySelectorAll(".keypad-tile-btn").forEach((btn) => {
      const cnt = counts[btn.dataset.code] || 0;
      const dot = btn.querySelector(".keypad-count-dot");
      if (cnt > 0) {
        dot.hidden = false;
        dot.textContent = String(cnt);
      } else {
        dot.hidden = true;
      }
      btn.disabled = full || cnt >= 4;
    });
  }

  function renderHandRack(recommendedCode, action) {
    const rack = $("hand-rack-tray");
    while (rack.firstChild) rack.removeChild(rack.firstChild);

    const sorted = sortTiles(state.handTiles);
    state.handTiles = sorted;

    if (sorted.length === 0) {
      const note = document.createElement("p");
      note.className = "rack-empty-note";
      note.textContent = "手牌已清空，请在下方牌库中依次点选你手里的 14 张牌（或点上方“随机发一手”）。";
      rack.appendChild(note);
      return;
    }

    let markedRecommended = false;
    sorted.forEach((code, idx) => {
      const isRec = !markedRecommended && recommendedCode && code === recommendedCode;
      if (isRec) markedRecommended = true;

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `rack-tile-btn${isRec ? " is-recommended" : ""}`;
      btn.setAttribute("aria-label", `移除 ${tileDescLabel(code)}`);
      btn.title = `点击移除 ${tileShortLabel(code)}`;

      if (isRec) {
        const tag = document.createElement("span");
        tag.className = `rack-rec-tag${action === "hold" ? " is-hold-discard" : ""}`;
        tag.textContent = action === "rush" ? "打鸡" : (action === "hold" ? "改打" : "推荐");
        btn.appendChild(tag);
      }

      btn.appendChild(
        window.ZhuojiTiles.createTileSVG(code, {
          width: 44,
          height: 58,
          isFixed: isFixedEnabled(code),
          highlight: isRec && action === "rush" ? "gold" : undefined,
        })
      );
      btn.addEventListener("click", () => removeTileFromHandAt(idx));
      rack.appendChild(btn);
    });
  }

  function addTileToHand(code) {
    if (state.handTiles.length >= 14) return;
    const cnt = state.handTiles.filter((t) => t === code).length;
    if (cnt >= 4) return;
    state.handPreset = "custom";
    document.querySelectorAll(".pill-btn[data-hand-preset]").forEach((b) => b.classList.remove("is-active"));
    state.handTiles.push(code);
    state.selectedHandChicken = null;
    resetTrialSession();
    if (state.handTiles.length === 14) {
      setKeypadOpen(false);
    }
    refreshHandPanel();
  }

  function removeTileFromHandAt(idx) {
    state.handPreset = "custom";
    document.querySelectorAll(".pill-btn[data-hand-preset]").forEach((b) => b.classList.remove("is-active"));
    state.handTiles.splice(idx, 1);
    state.selectedHandChicken = null;
    resetTrialSession();
    setKeypadOpen(true);
    refreshHandPanel();
  }

  function selectHandPreset(presetId) {
    const tiles = state.exampleHands[presetId];
    if (!tiles) return;
    state.handPreset = presetId;
    state.handTiles = tiles.slice();
    state.selectedHandChicken = null;
    document.querySelectorAll(".pill-btn[data-hand-preset]").forEach((b) => {
      b.classList.toggle("is-active", b.dataset.handPreset === presetId);
    });
    setKeypadOpen(false);
    resetTrialSession();
    refreshHandPanel();
  }

  async function dealRandomHand() {
    const btn = $("btn-deal-hand");
    btn.disabled = true;
    try {
      const res = await postJson("/api/hand/deal", { require_fixed: true });
      state.handPreset = "custom";
      document.querySelectorAll(".pill-btn[data-hand-preset]").forEach((b) => b.classList.remove("is-active"));
      state.handTiles = res.tiles.slice();
      state.selectedHandChicken = null;
      setKeypadOpen(false);
      resetTrialSession();
      refreshHandPanel();
    } catch (err) {
      announce(err.message);
    } finally {
      btn.disabled = false;
    }
  }

  async function renderSelectedHandOption() {
    const ev = state.handEval;
    if (!ev || ev.status !== "evaluated" || !ev.chicken_options.length) return;

    let opt = ev.chicken_options.find((o) => o.chicken_code === state.selectedHandChicken);
    if (!opt) {
      opt = ev.chicken_options[0];
      state.selectedHandChicken = opt.chicken_code;
    }

    const tabs = $("hand-chicken-tabs");
    while (tabs.firstChild) tabs.removeChild(tabs.firstChild);
    if (ev.chicken_options.length > 1) {
      tabs.hidden = false;
      ev.chicken_options.forEach((o) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = `pill-btn${o.chicken_code === opt.chicken_code ? " is-active" : ""}`;
        const d = o.rush_analysis.moments.expected_delta;
        b.textContent = `${o.short_label}（${o.hand_copies}张 · ${d >= 0 ? "+" : ""}${d.toFixed(2)}分）`;
        b.addEventListener("click", () => {
          state.selectedHandChicken = o.chicken_code;
          resetTrialSession();
          renderSelectedHandOption();
        });
        tabs.appendChild(b);
      });
    } else {
      tabs.hidden = true;
    }

    const shTxt = opt.shanten_rush === 0 ? "已听牌" : `${opt.shanten_rush} 向听`;
    const drawsTxt = opt.ukeire_tiles.slice(0, 5).map((t) => t.label).join("、");
    const extraDot = opt.ukeire_tiles.length > 5 ? " 等" : "";
    const trNote = opt.in_hand_triggers > 0 ? ` · 手里已捏 ${opt.in_hand_triggers} 张金鸡触发牌` : "";
    const wuguNote =
      !state.rules.enable_wuguji && state.handTiles.includes("B8")
        ? ` · ${state.rules.preset_name}未开乌骨鸡（点顶部「铜仁」可双鸡对比）`
        : "";
    $("hand-diag-strip").textContent =
      `打 ${opt.short_label} 后：${shTxt} · ${opt.ukeire_rush} 张有效进张` +
      (drawsTxt ? `（${drawsTxt}${extraDot}）` : "") +
      ` · 估算听牌把握 ${Math.round(opt.tenpai_prob_rush * 100)}%${trNote}${wuguNote}`;

    const isPrimary = opt.chicken_code === ev.chicken_options[0].chicken_code;
    const optBe = opt.rush_analysis.moments.breakeven_self_call_prob;
    const optEv = opt.rush_analysis.moments.expected_delta;
    const headline = isPrimary ? ev.headline : `${opt.chicken_label}：${opt.verdict_tag}`;
    const sub = isPrimary
      ? ev.detail
      : `${shTxt} · ${opt.ukeire_rush} 进张 · 听牌把握 ${Math.round(opt.tenpai_prob_rush * 100)}% · 边际期望 ${optEv >= 0 ? "+" : ""}${optEv.toFixed(2)} 分${optBe !== null ? ` · 临界线 ${(optBe * 100).toFixed(1)}%` : ""}`;

    const effectiveParams = {
      chicken_code: opt.chicken_code,
      hand_copies: opt.hand_copies,
      visible_triggers: opt.in_hand_triggers,
      unseen_total: parseInt($("rush-unseen-total").value, 10),
      self_call_prob: opt.tenpai_prob_rush,
      opp_call_prob: parseInt($("rush-opp-call").value, 10) / 100,
      opp_peng_prob: parseInt($("rush-opp-peng").value, 10) / 100,
    };
    await renderRushBreakdown(opt.rush_analysis, effectiveParams, headline, sub);
  }

  async function refreshHandPanel() {
    syncSliderOutputs();
    updateHandKeypadCounts();

    const len = state.handTiles.length;
    if (len < 14) {
      renderHandRack(null, null);
      $("hand-count-status").textContent = `当前手牌 ${len} / 14 张（还差 ${14 - len} 张，请点下方牌库补齐）`;
      $("hand-discard-legend").textContent = "";
      $("hand-diag-strip").textContent = "补齐 14 张手牌后，自动计算四类牌型向听、候选出牌对比与固定鸡期望。";
      $("hand-chicken-tabs").hidden = true;
      $("rush-recommendation").textContent = `还差 ${14 - len} 张牌即可自动算出建议`;
      $("rush-sub-verdict").textContent = "在上方牌库中点击手里的牌，或点「随机发牌」直接试算。";
      setFullHandPanelsVisible(false);
      setBreakdownVisible(false);
      return;
    }

    $("hand-count-status").textContent = "当前手牌 14 / 14 张（点任意一张手牌可移除换牌）";
    try {
      const ev = await postJson("/api/hand/evaluate", {
        hand_tiles: state.handTiles,
        unseen_total: parseInt($("rush-unseen-total").value, 10),
        opp_call_prob: parseInt($("rush-opp-call").value, 10) / 100,
        opp_peng_prob: parseInt($("rush-opp-peng").value, 10) / 100,
      });
      state.handEval = ev;
      renderHandRack(ev.recommended_discard, ev.action);
      $("hand-discard-legend").textContent =
        ev.recommended_discard ? `上浮牌（${tileShortLabel(ev.recommended_discard)}）为建议打出` : "已成胡牌";
      renderFullHandAnalysis(ev);

      if (ev.status !== "evaluated") {
        $("hand-chicken-tabs").hidden = true;
        $("hand-diag-strip").textContent = ev.detail;
        $("rush-recommendation").textContent = ev.headline;
        $("rush-sub-verdict").textContent = ev.detail;
        setBreakdownVisible(false);
        return;
      }
      await renderSelectedHandOption();
    } catch (err) {
      $("rush-recommendation").textContent = err.message;
      announce(err.message);
    }
  }

  async function refreshRushPanel() {
    syncSliderOutputs();
    const params = readRushInputs();
    renderHandTray(params.chicken_code, params.hand_copies);

    if (!state.rules.enable_yaoji && !state.rules.enable_wuguji) {
      $("rush-recommendation").textContent = "当前自定义规则未开启固定鸡，请点顶部“自定义…”开启幺鸡或乌骨鸡。";
      $("rush-sub-verdict").textContent = "";
      setBreakdownVisible(false);
      return;
    }

    try {
      const res = await postJson("/api/rush", params);
      await renderRushBreakdown(res, params, null, null);
    } catch (err) {
      $("rush-recommendation").textContent = err.message;
      announce(err.message);
    }
  }

  function refreshHero() {
    if (state.heroMode === "hand") refreshHandPanel();
    else refreshRushPanel();
  }

  /* ------------------------------------------------------------
   * Interactive Physical-Shuffle Trial Strip (1 / 10 hands)
   * ------------------------------------------------------------ */
  function resetTrialSession() {
    state.trialSession = { count: 0, peng: 0, baoji: 0, totalDelta: 0, history: [] };
    $("trial-result-box").hidden = true;
    $("btn-trial-reset").hidden = true;
    $("trial-tally").textContent = "按 108 张牌库不放回随机发牌，观测单局波动（模拟抽样）。";
  }

  function renderTrialSession(latestTrial) {
    const sess = state.trialSession;
    $("btn-trial-reset").hidden = false;
    const avg = sess.totalDelta / sess.count;
    const baojiPart = sess.baoji > 0 ? ` · 包鸡 ${sess.baoji} 次` : "";
    $("trial-tally").textContent =
      `已抽样 ${sess.count} 局 · 被碰 ${sess.peng} 次${baojiPart} · 累计净差 ${sess.totalDelta >= 0 ? "+" : ""}${sess.totalDelta} 分（场均 ${avg >= 0 ? "+" : ""}${avg.toFixed(1)} 分）`;

    const box = $("trial-result-box");
    box.hidden = false;
    box.classList.remove("is-gold", "is-peng", "is-baoji");
    if (latestTrial.peng_by) box.classList.add("is-peng");
    else if (latestTrial.baoji_hit) box.classList.add("is-baoji");
    else if (latestTrial.is_gold) box.classList.add("is-gold");

    const tileRow = $("trial-latest-tiles");
    while (tileRow.firstChild) tileRow.removeChild(tileRow.firstChild);
    tileRow.appendChild(
      window.ZhuojiTiles.createTileSVG(latestTrial.flipped_code, {
        width: 34,
        height: 45,
        isFixed: isFixedEnabled(latestTrial.flipped_code),
      })
    );
    const arrow = document.createElement("span");
    arrow.className = "draw-arrow";
    arrow.textContent = "→";
    tileRow.appendChild(arrow);

    if (latestTrial.triggered_codes.length === 0) {
      const none = document.createElement("span");
      none.className = "quiet-note";
      none.style.margin = "0";
      none.textContent = "无翻牌鸡";
      tileRow.appendChild(none);
    } else {
      const activeCk = state.activeRushParams ? state.activeRushParams.chicken_code : readRushInputs().chicken_code;
      latestTrial.triggered_codes.forEach((ck) => {
        const isGold = ck === activeCk && latestTrial.is_gold;
        tileRow.appendChild(
          window.ZhuojiTiles.createTileSVG(ck, {
            width: 34,
            height: 45,
            isFixed: isFixedEnabled(ck),
            highlight: isGold ? "gold" : undefined,
          })
        );
      });
    }

    $("trial-latest-text").textContent = `第 ${sess.count} 局（模拟洗牌）：${latestTrial.summary}`;

    const chips = $("trial-history-chips");
    while (chips.firstChild) chips.removeChild(chips.firstChild);
    sess.history.slice(-20).forEach((item) => {
      const chip = document.createElement("span");
      chip.className = `trial-chip tone-${item.tone}`;
      const sign = item.score > 0 ? "+" : "";
      const tag = item.peng ? (item.gold ? " 碰金" : " 碰") : item.baoji ? (item.gold ? " 包金" : " 包") : item.gold ? " 金" : "";
      chip.textContent = `${sign}${item.score}${tag}`;
      chips.appendChild(chip);
    });
  }

  async function runRushTrial(count) {
    const btn1 = $("btn-trial-1");
    const btn10 = $("btn-trial-10");
    btn1.disabled = true;
    btn10.disabled = true;
    try {
      const params = state.activeRushParams || readRushInputs();
      const res = await postJson("/api/rush/trial", Object.assign({}, params, { count }));
      res.trials.forEach((tr) => {
        state.trialSession.count += 1;
        if (tr.peng_by) state.trialSession.peng += 1;
        if (tr.baoji_hit) state.trialSession.baoji += 1;
        state.trialSession.totalDelta += tr.marginal_score;
        state.trialSession.history.push({
          score: tr.marginal_score,
          peng: Boolean(tr.peng_by),
          baoji: Boolean(tr.baoji_hit),
          gold: Boolean(tr.is_gold),
          tone: tr.outcome_tone,
        });
      });
      const last = res.trials[res.trials.length - 1];
      renderTrialSession(last);
    } catch (err) {
      announce(err.message);
    } finally {
      btn1.disabled = false;
      btn10.disabled = false;
    }
  }

  $("btn-trial-1").addEventListener("click", () => runRushTrial(1));
  $("btn-trial-10").addEventListener("click", () => runRushTrial(10));
  $("btn-trial-reset").addEventListener("click", resetTrialSession);

  document.querySelectorAll(".mode-btn[data-hero-mode]").forEach((btn) => {
    btn.addEventListener("click", () => setHeroMode(btn.dataset.heroMode));
  });

  document.querySelectorAll(".pill-btn[data-hand-preset]").forEach((btn) => {
    btn.addEventListener("click", () => selectHandPreset(btn.dataset.handPreset));
  });

  $("btn-deal-hand").addEventListener("click", dealRandomHand);
  $("btn-toggle-keypad").addEventListener("click", () => setKeypadOpen($("hand-keypad").hidden));
  $("btn-clear-hand").addEventListener("click", () => {
    state.handPreset = "custom";
    document.querySelectorAll(".pill-btn[data-hand-preset]").forEach((b) => b.classList.remove("is-active"));
    state.handTiles = [];
    state.handEval = null;
    state.selectedHandChicken = null;
    resetTrialSession();
    setKeypadOpen(true);
    refreshHandPanel();
  });

  document.querySelectorAll(".call-chip[data-call-pct]").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("rush-self-call").value = btn.dataset.callPct;
      resetTrialSession();
      refreshRushPanel();
    });
  });

  $("rush-form").addEventListener("change", () => {
    resetTrialSession();
    refreshRushPanel();
  });
  ["rush-visible-triggers", "rush-unseen-total", "rush-self-call", "rush-opp-call", "rush-opp-peng"].forEach((id) => {
    $(id).addEventListener("input", () => {
      resetTrialSession();
      refreshHero();
    });
  });

  /* ------------------------------------------------------------
   * Drawer 1: Speaking 27-Tile Flip Board + Live Highlight
   * ------------------------------------------------------------ */
  function currentBoardMode() {
    const el = document.querySelector('input[name="board_mode"]:checked');
    return el ? el.value : "preview";
  }

  function updateBoardModeHint() {
    const mode = currentBoardMode();
    if (mode === "preview") {
      $("flip-rule-context").textContent =
        `当前为「预览翻鸡」模式（${state.rules.preset_name}）：点击任意牌面高亮翻鸡对应关系，切换顶部地区可实时对比。`;
    } else {
      $("flip-rule-context").textContent =
        `当前为「标记现牌」模式（${state.rules.preset_name}）：左键加 1 张、右键减 1 张记录已现牌，下方实时更新条件概率与断鸡状态。`;
    }
  }

  function buildTileBoard() {
    const board = $("tile-board");
    while (board.firstChild) board.removeChild(board.firstChild);

    ALL_SUITS.forEach((suit) => {
      const row = document.createElement("div");
      row.className = "tile-suit-row";

      const label = document.createElement("span");
      label.className = "suit-label";
      label.textContent = suit.label;
      row.appendChild(label);

      for (let rank = 1; rank <= 9; rank++) {
        const code = `${suit.code}${rank}`;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "tile-btn";
        btn.dataset.code = code;
        btn.setAttribute("aria-label", `${rank}${suit.label}`);

        const roleBadge = document.createElement("span");
        roleBadge.className = "tile-role-badge";
        roleBadge.hidden = true;
        btn.appendChild(roleBadge);

        const seenBadge = document.createElement("span");
        seenBadge.className = "tile-seen-badge";
        seenBadge.hidden = true;
        btn.appendChild(seenBadge);

        btn.appendChild(
          window.ZhuojiTiles.createTileSVG(code, { width: 46, height: 61, isFixed: isFixedEnabled(code) })
        );

        const probLine = document.createElement("span");
        probLine.className = "tile-prob-line";
        probLine.textContent = "7.4%";
        btn.appendChild(probLine);

        btn.addEventListener("click", () => handleBoardTileClick(code, +1));
        btn.addEventListener("contextmenu", (event) => {
          event.preventDefault();
          if (currentBoardMode() === "visible") {
            handleBoardTileClick(code, -1);
          }
        });
        row.appendChild(btn);
      }
      board.appendChild(row);
    });
  }

  function applyBoardPreviewHighlights() {
    const src = state.flipPreviewCode;
    const chickens = src ? flipChickensLocal(src, state.rules) : [];
    const chickenSet = new Set(chickens);

    document.querySelectorAll(".tile-btn").forEach((btn) => {
      const code = btn.dataset.code;
      const isSrc = code === src;
      const isCk = chickenSet.has(code);
      btn.classList.toggle("is-drawn-source", isSrc);
      btn.classList.toggle("is-drawn-chicken", !isSrc && isCk);

      const badge = btn.querySelector(".tile-role-badge");
      if (isSrc && isCk) {
        badge.hidden = false;
        badge.className = "tile-role-badge is-chicken";
        badge.textContent = isFixedEnabled(code) ? "本金" : "本鸡";
      } else if (isSrc) {
        badge.hidden = false;
        badge.className = "tile-role-badge is-source";
        badge.textContent = "翻出";
      } else if (isCk) {
        badge.hidden = false;
        badge.className = "tile-role-badge is-chicken";
        badge.textContent = isFixedEnabled(code) ? "金鸡" : "翻鸡";
      } else {
        badge.hidden = true;
      }
    });

    if (!src) {
      $("flip-draw-stage").hidden = true;
      return;
    }

    const stage = $("flip-draw-stage");
    stage.hidden = false;
    const goldHits = chickens.filter((c) => isFixedEnabled(c));
    stage.classList.toggle("is-gold-hit", goldHits.length > 0);

    const vis = $("draw-tiles-visual");
    while (vis.firstChild) vis.removeChild(vis.firstChild);
    vis.appendChild(window.ZhuojiTiles.createTileSVG(src, { width: 38, height: 50, isFixed: isFixedEnabled(src) }));

    const arrow = document.createElement("span");
    arrow.className = "draw-arrow";
    arrow.textContent = "→";
    vis.appendChild(arrow);

    if (chickens.length === 0) {
      const sp = document.createElement("span");
      sp.className = "quiet-note";
      sp.style.margin = "0";
      sp.textContent = "边界无鸡";
      vis.appendChild(sp);
      $("draw-headline").textContent = `翻出 ${tileShortLabel(src)}：当前不循环规则下该边界牌不产生翻牌鸡`;
      $("draw-detail").textContent = "可在顶部点击“自定义…”开启 1 与 9 首尾循环后再对比。";
      return;
    }

    chickens.forEach((ck) => {
      vis.appendChild(
        window.ZhuojiTiles.createTileSVG(ck, {
          width: 38,
          height: 50,
          isFixed: isFixedEnabled(ck),
          highlight: isFixedEnabled(ck) ? "gold" : undefined,
        })
      );
    });

    const prefix = state.flipPreviewSource === "draw" ? "从剩余牌墙随机翻出" : "如果翻出";
    if (goldHits.length > 0) {
      $("draw-headline").textContent =
        `${prefix} ${tileShortLabel(src)}，命中 ${goldHits.map(tileDescLabel).join("、")} 升级金鸡（×${state.rules.gold_multiplier}）！`;
    } else {
      $("draw-headline").textContent =
        `${prefix} ${tileShortLabel(src)}，本局翻牌鸡为 ${chickens.map(tileShortLabel).join("、")}（每张 ${state.rules.plain_chicken} 分）。`;
    }
    $("draw-detail").textContent = chickens
      .map((ck) =>
        isFixedEnabled(ck)
          ? `${tileShortLabel(ck)}：金鸡 ×${state.rules.gold_multiplier}（冲 ${state.rules.fixed_rush * state.rules.gold_multiplier} / 留 ${state.rules.fixed_hold * state.rules.gold_multiplier}）`
          : `${tileShortLabel(ck)}：普通翻牌鸡 ${state.rules.plain_chicken} 分`
      )
      .join("；");
  }

  function handleBoardTileClick(code, delta) {
    if (currentBoardMode() === "preview") {
      state.flipPreviewCode = state.flipPreviewCode === code ? null : code;
      state.flipPreviewSource = "preview";
      applyBoardPreviewHighlights();
      return;
    }

    // Mark visible tiles
    state.flipPreset = "custom";
    document.querySelectorAll(".pill-btn[data-flip-preset]").forEach((b) => b.classList.remove("is-active"));
    const cur = state.flipVisible[code] || 0;
    state.flipVisible[code] = (cur + delta + 5) % 5;
    refreshFlipPanel();
  }

  function applyFlipPreset(preset) {
    state.flipPreset = preset;
    state.flipVisible = {};
    state.flipPreviewCode = null;
    document.querySelectorAll(".pill-btn[data-flip-preset]").forEach((b) => {
      b.classList.toggle("is-active", b.dataset.flipPreset === preset);
    });

    if (preset === "dead_yaoji") {
      state.flipVisible = { T9: 4, T2: 4 };
    } else if (preset === "late_hot_gold") {
      state.flipVisible = {
        W1: 4, W2: 4, W3: 4, W4: 4, W5: 4, W6: 4, W7: 4, W8: 4, W9: 4,
        T3: 4, T4: 4, T5: 4, T6: 4,
        B1: 4, B2: 4, B3: 4, B4: 4,
      };
    }
    refreshFlipPanel();
  }

  async function refreshFlipPanel() {
    updateBoardModeHint();
    try {
      const data = await postJson("/api/flip", {
        visible_counts: state.flipVisible,
        held_counts: {},
        rushed_codes: [],
      });

      $("f-unseen").textContent = `${data.unseen_total} 张`;

      const gp = data.gold_probabilities;
      $("f-any-gold").textContent = `${(gp.any_gold * 100).toFixed(2)}%`;
      $("f-any-gold").className = `num-value ${gp.any_gold === 0 ? "is-neg" : "is-gold"}`;

      if (gp.gold_yaoji !== null && gp.gold_wuguji !== null) {
        $("f-gold-detail-label").textContent = "金幺鸡 / 金乌骨鸡";
        $("f-gold-split").textContent = `${(gp.gold_yaoji * 100).toFixed(2)}% / ${(gp.gold_wuguji * 100).toFixed(2)}%`;
      } else if (gp.gold_yaoji !== null) {
        $("f-gold-detail-label").textContent = `金幺鸡（剩 ${gp.yaoji_remaining_triggers} 张触发牌）`;
        $("f-gold-split").textContent = `${(gp.gold_yaoji * 100).toFixed(2)}%`;
      } else if (gp.gold_wuguji !== null) {
        $("f-gold-detail-label").textContent = `金乌骨鸡（剩 ${gp.wuguji_remaining_triggers} 张触发牌）`;
        $("f-gold-split").textContent = `${(gp.gold_wuguji * 100).toFixed(2)}%`;
      } else {
        $("f-gold-detail-label").textContent = "固定鸡";
        $("f-gold-split").textContent = "未启用";
      }

      const byCode = new Map(data.tiles.map((t) => [t.code, t]));
      document.querySelectorAll(".tile-btn").forEach((btn) => {
        const info = byCode.get(btn.dataset.code);
        if (!info) return;

        const seenBadge = btn.querySelector(".tile-seen-badge");
        if (info.visible_count > 0) {
          seenBadge.hidden = false;
          seenBadge.textContent = `现${info.visible_count}`;
        } else {
          seenBadge.hidden = true;
        }

        const probLine = btn.querySelector(".tile-prob-line");
        if (info.is_dead) {
          probLine.textContent = "已断";
        } else if (info.is_fixed) {
          probLine.textContent = `金 ${(info.conditional_prob * 100).toFixed(1)}%`;
        } else {
          probLine.textContent = `${(info.conditional_prob * 100).toFixed(1)}%`;
        }

        btn.classList.toggle("has-visible", info.visible_count > 0);
        btn.classList.toggle("is-depleted", info.visible_count === 4);
        btn.classList.toggle("is-dead-chicken", info.is_dead);
        btn.classList.toggle("is-fixed-tile", info.is_fixed);
      });

      applyBoardPreviewHighlights();

      $("f-dead-summary").textContent =
        data.dead_tiles.length > 0
          ? `已经不可能成鸡的牌：${data.dead_tiles.map((d) => d.label).join("、")}（对应触发牌已全现，牌面上已标“已断”）。`
          : "目前还没有断掉的鸡牌；每张牌下方直接标出它此刻被翻中成鸡的条件概率。";

      $("flip-deep-explanation").textContent = data.deep_explanation;
      window.ZhuojiCharts.renderFlipProbChart($("flip-prob-chart"), data);
    } catch (err) {
      announce(err.message);
    }
  }

  async function drawOneFlipTile() {
    try {
      const res = await postJson("/api/flip/draw", { visible_counts: state.flipVisible });
      state.flipPreviewCode = res.flipped_code;
      state.flipPreviewSource = "draw";
      applyBoardPreviewHighlights();
    } catch (err) {
      announce(err.message);
    }
  }

  $("flip-draw-btn").addEventListener("click", drawOneFlipTile);
  document.querySelectorAll(".pill-btn[data-flip-preset]").forEach((btn) => {
    btn.addEventListener("click", () => applyFlipPreset(btn.dataset.flipPreset));
  });
  document.querySelectorAll('input[name="board_mode"]').forEach((r) => {
    r.addEventListener("change", updateBoardModeHint);
  });

  /* ------------------------------------------------------------
   * Drawer 2: Night vs Year Strategy Scoreboard + Statistics
   * ------------------------------------------------------------ */
  function renderSelectedDistChart() {
    if (!state.lastSimData) return;
    const mode = document.querySelector('input[name="dist_view"]:checked').value;
    const el = $("sim-dist-chart");
    const suffix = `${state.lastSimData.strategy_a.name}（模拟数据）`;
    if (mode === "hist") window.ZhuojiCharts.renderHistogramChart(el, state.lastSimData.strategy_a.histogram, suffix);
    else window.ZhuojiCharts.renderEcdfChart(el, state.lastSimData.strategy_a.ecdf, suffix);
  }

  async function runSimulation() {
    const stratA = $("sim-strat-a").value;
    const stratB = $("sim-strat-b").value;
    const nRounds = state.simRounds;
    const seed = parseInt($("sim-seed").value, 10) || 2026;
    const runBtn = $("sim-run-btn");
    runBtn.disabled = true;

    try {
      const data = await postJson("/api/simulate", {
        strategy_a: stratA,
        strategy_b: stratB,
        n_rounds: nRounds,
        seed,
      });
      state.simLoaded = true;
      state.lastSimData = data;

      const sA = data.strategy_a.stats;
      const sB = data.strategy_b.stats;
      const diff = data.comparison;
      const totA = Math.round(sA.mean * sA.n);
      const totB = Math.round(sB.mean * sB.n);

      $("sim-rule-context").textContent =
        `${data.rules_name} · ${data.strategy_a.name} vs ${data.strategy_b.name}（seed = ${seed}，108 张物理洗牌模拟数据）`;

      $("s-name-a").textContent = `策略 A：${data.strategy_a.name}`;
      $("s-mean-a").textContent = `场均 ${sA.mean >= 0 ? "+" : ""}${sA.mean.toFixed(2)} 分`;
      $("s-mean-a").className = `score-card-main ${sA.mean >= 0 ? "is-pos" : "is-neg"}`;
      $("s-sub-a").textContent = `${nRounds} 局累计 ${totA >= 0 ? "+" : ""}${totA} 分 · 最小单局 ${sA.min} 分`;

      $("s-name-b").textContent = `策略 B：${data.strategy_b.name}`;
      $("s-mean-b").textContent = `场均 ${sB.mean >= 0 ? "+" : ""}${sB.mean.toFixed(2)} 分`;
      $("s-mean-b").className = `score-card-main ${sB.mean >= 0 ? "is-pos" : "is-neg"}`;
      $("s-sub-b").textContent = `${nRounds} 局累计 ${totB >= 0 ? "+" : ""}${totB} 分 · 最小单局 ${sB.min} 分`;

      if (diff.contains_zero) {
        $("sim-conclusion").textContent =
          `${nRounds} 局均值差 ${diff.diff_mean >= 0 ? "+" : ""}${diff.diff_mean.toFixed(2)} 分，95% t 区间含 0，样本量偏小尚无显著差异（模拟数据）。`;
      } else {
        const winner = diff.diff_mean > 0 ? data.strategy_a.name : data.strategy_b.name;
        $("sim-conclusion").textContent =
          `${nRounds} 局均值差 ${diff.diff_mean >= 0 ? "+" : ""}${diff.diff_mean.toFixed(2)} 分，95% t 区间不含 0，「${winner}」具有统计显著优势（模拟数据）。`;
      }

      $("sim-variance-note").textContent =
        `第 7 章统计量（${data.strategy_a.name}）：无偏方差 s² = ${sA.variance_unbiased.toFixed(1)}，矩/极大似然估计 s*² = ${sA.variance_mle.toFixed(1)}，标准差 s = ${sA.std.toFixed(2)} 分。`;
      $("sim-ci-note").textContent = `${diff.ci_caution}（当前均值差 95% t 区间：${diff.ci_low >= 0 ? "+" : ""}${diff.ci_low.toFixed(2)} 至 ${diff.ci_high >= 0 ? "+" : ""}${diff.ci_high.toFixed(2)} 分）。`;

      window.ZhuojiCharts.renderLlnChart(
        $("sim-lln-chart"),
        data.strategy_a.lln_series,
        data.strategy_b.lln_series,
        data.strategy_a.name,
        data.strategy_b.name
      );
      renderSelectedDistChart();
      window.ZhuojiCharts.renderCiChart($("sim-ci-chart"), data);
      window.ZhuojiCharts.renderCltChart($("sim-clt-chart"), data.clt_demo);
    } catch (err) {
      $("sim-conclusion").textContent = err.message;
    } finally {
      runBtn.disabled = false;
    }
  }

  function setSimRounds(n) {
    state.simRounds = n;
    $("sim-rounds-input").value = String(n);
    document.querySelectorAll(".duration-btn[data-rounds]").forEach((b) => {
      b.classList.toggle("is-active", parseInt(b.dataset.rounds, 10) === n);
    });
  }

  document.querySelectorAll(".duration-btn[data-rounds]").forEach((btn) => {
    btn.addEventListener("click", () => {
      setSimRounds(parseInt(btn.dataset.rounds, 10));
      runSimulation();
    });
  });

  $("sim-rounds-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const raw = parseInt($("sim-rounds-input").value.trim(), 10);
    if (Number.isNaN(raw) || raw < 20 || raw > 10000) {
      $("sim-conclusion").textContent = "模拟局数需为 20 到 10000 之间的整数。";
      $("sim-rounds-input").focus();
      return;
    }
    setSimRounds(raw);
    runSimulation();
  });

  $("sim-run-btn").addEventListener("click", () => {
    const nextSeed = (parseInt($("sim-seed").value, 10) || 2026) + 1;
    $("sim-seed").value = String(nextSeed);
    runSimulation();
  });

  $("sim-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const raw = parseInt($("sim-rounds-input").value.trim(), 10);
    if (!Number.isNaN(raw) && raw >= 20 && raw <= 10000) {
      setSimRounds(raw);
    }
    runSimulation();
  });

  document.querySelectorAll('input[name="dist_view"]').forEach((r) => {
    r.addEventListener("change", renderSelectedDistChart);
  });

  /* ------------------------------------------------------------
   * Equal-Weight 4-Card Module Switcher (ARIA Tabs + Roving Focus)
   * ------------------------------------------------------------ */
  const moduleTabs = Array.from(document.querySelectorAll('.module-card[role="tab"]'));

  function activateModule(panelId, focusTab) {
    state.activePanel = panelId;
    moduleTabs.forEach((tab) => {
      const selected = tab.dataset.panel === panelId;
      tab.setAttribute("aria-selected", selected ? "true" : "false");
      tab.tabIndex = selected ? 0 : -1;
      const panel = $(tab.dataset.panel);
      if (panel) panel.hidden = !selected;
      if (selected && focusTab) tab.focus();
    });
    if (panelId === "panel-sim" && !state.simLoaded) {
      runSimulation();
    }
  }

  moduleTabs.forEach((tab, idx) => {
    tab.addEventListener("click", () => activateModule(tab.dataset.panel, false));
    tab.addEventListener("keydown", (event) => {
      let nextIdx = -1;
      if (event.key === "ArrowRight" || event.key === "ArrowDown") nextIdx = (idx + 1) % moduleTabs.length;
      else if (event.key === "ArrowLeft" || event.key === "ArrowUp") nextIdx = (idx - 1 + moduleTabs.length) % moduleTabs.length;
      else if (event.key === "Home") nextIdx = 0;
      else if (event.key === "End") nextIdx = moduleTabs.length - 1;
      if (nextIdx >= 0) {
        event.preventDefault();
        activateModule(moduleTabs[nextIdx].dataset.panel, true);
      }
    });
  });

  /* ------------------------------------------------------------
   * Panel 4: Q&A Sync Action
   * ------------------------------------------------------------ */
  function applySyncAction(action) {
    if (!action) return;
    const p = action.params || action;
    if (action.rule_preset_id && state.presets[action.rule_preset_id]) {
      state.rules = Object.assign({}, state.presets[action.rule_preset_id]);
      syncHeaderRuleChips();
      renderChickenChoiceTiles();
      buildTileBoard();
      buildHandKeypad();
    }

    if (action.tab === "rush") {
      activateModule("panel-hand", false);
      setHeroMode("quick");
      if (p.chicken_code) {
        const ck = document.querySelector(`input[name="chicken_code"][value="${p.chicken_code}"]`);
        if (ck && !ck.disabled) ck.checked = true;
      }
      if (p.hand_copies) {
        const hc = document.querySelector(`input[name="hand_copies"][value="${p.hand_copies}"]`);
        if (hc) hc.checked = true;
      }
      if (typeof p.visible_triggers === "number") $("rush-visible-triggers").value = String(p.visible_triggers);
      if (typeof p.unseen_total === "number") $("rush-unseen-total").value = String(p.unseen_total);
      if (typeof p.self_call_prob === "number") $("rush-self-call").value = String(Math.round(p.self_call_prob * 100));
      resetTrialSession();
      refreshRushPanel();
      window.scrollTo({ top: 0, behavior: "smooth" });
    } else if (action.tab === "flip") {
      activateModule("panel-flip", false);
      state.flipVisible = Object.assign({}, p.visible_counts || {});
      state.flipPreviewCode = null;
      refreshFlipPanel();
    } else if (action.tab === "sim" || action.tab === "simulate") {
      activateModule("panel-sim", false);
      if (p.strategy_a) $("sim-strat-a").value = p.strategy_a;
      if (p.strategy_b) $("sim-strat-b").value = p.strategy_b;
      if (p.n_rounds) {
        setSimRounds(Number(p.n_rounds));
      }
      runSimulation();
    }
  }

  function renderAskResult(res) {
    const box = $("ask-result");
    while (box.firstChild) box.removeChild(box.firstChild);
    box.hidden = false;

    const head = document.createElement("div");
    head.className = "ask-result-head";
    const h3 = document.createElement("h3");
    h3.textContent = res.headline;
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "text-action";
    closeBtn.textContent = "收起";
    closeBtn.addEventListener("click", () => {
      box.hidden = true;
    });
    head.appendChild(h3);
    head.appendChild(closeBtn);
    box.appendChild(head);

    const p = document.createElement("p");
    p.className = "ask-result-body";
    p.textContent = res.answer;
    box.appendChild(p);

    if (res.metrics && res.metrics.length > 0) {
      const mRow = document.createElement("div");
      mRow.className = "ask-result-metrics";
      res.metrics.forEach((m) => {
        const pair = document.createElement("div");
        const sp = document.createElement("span");
        sp.textContent = `${m.label}：`;
        const st = document.createElement("strong");
        st.textContent = m.value;
        pair.appendChild(sp);
        pair.appendChild(st);
        mRow.appendChild(pair);
      });
      box.appendChild(mRow);
    }

    const details = document.createElement("details");
    const sum = document.createElement("summary");
    sum.className = "text-action";
    sum.style.textDecoration = "none";
    sum.textContent = "查看计算步骤与边界";
    details.appendChild(sum);
    const ul = document.createElement("ul");
    ul.className = "calm-list";
    ul.style.marginTop = "0.5rem";
    (res.steps || []).forEach((s) => {
      const li = document.createElement("li");
      li.textContent = s;
      ul.appendChild(li);
    });
    (res.assumptions_and_limits || []).forEach((lim) => {
      const li = document.createElement("li");
      li.textContent = lim;
      ul.appendChild(li);
    });
    details.appendChild(ul);

    const foot = document.createElement("div");
    foot.className = "ask-result-foot";
    foot.appendChild(details);

    if (res.sync_action) {
      const syncBtn = document.createElement("button");
      syncBtn.type = "button";
      syncBtn.className = "text-action";
      syncBtn.textContent = "同步到上方手牌决策";
      syncBtn.addEventListener("click", () => applySyncAction(res.sync_action));
      foot.appendChild(syncBtn);
    }
    box.appendChild(foot);
  }

  async function submitAsk(raw) {
    const query = raw.trim();
    if (!query) return;
    $("ask-send-btn").disabled = true;
    try {
      const res = await postJson("/api/chat", { message: query });
      renderAskResult(res);
    } catch (err) {
      renderAskResult({
        headline: "计算提示",
        answer: err.message,
        metrics: [],
        steps: [],
        assumptions_and_limits: [],
        sync_action: null,
      });
    } finally {
      $("ask-send-btn").disabled = false;
    }
  }

  $("ask-form").addEventListener("submit", (e) => {
    e.preventDefault();
    submitAsk($("ask-input").value);
  });

  $("ask-input").addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      if (event.isComposing || event.keyCode === 229) return;
      event.preventDefault();
      submitAsk($("ask-input").value);
    }
  });

  document.querySelectorAll(".example-link").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("ask-input").value = btn.dataset.query;
      submitAsk(btn.dataset.query);
    });
  });

  /* ------------------------------------------------------------
   * Universal Rules Customizer <dialog>
   * ------------------------------------------------------------ */
  const rulesDialog = $("rules-dialog");

  function fillRulesForm(r) {
    $("r-flip-mode").value = r.flip_mode;
    $("r-resp-mode").value = r.responsibility_mode;
    $("r-fixed-rush").value = String(r.fixed_rush);
    $("r-fixed-hold").value = String(r.fixed_hold);
    $("r-gold-mult").value = String(r.gold_multiplier);
    $("r-plain-ck").value = String(r.plain_chicken);
    $("r-wrap").checked = Boolean(r.wrap_around);
    $("r-enable-yaoji").checked = Boolean(r.enable_yaoji);
    $("r-enable-wuguji").checked = Boolean(r.enable_wuguji);
    $("r-req-call").checked = Boolean(r.require_call_for_chicken);
    $("r-uncalled-baoji").checked = Boolean(r.uncalled_baoji);
    $("r-gang").value = String(r.gang_score);
    $("r-pinghu").value = String(r.pinghu_score);
    $("r-daduizi").value = String(r.daduizi_score);
    $("r-qingyise").value = String(r.qingyise_score);
    $("r-qidui").value = String(r.qidui_score);
    $("r-longqidui").value = String(r.longqidui_score);
    $("r-shuanglong").value = String(r.shuanglong_score);
    $("r-baoting").value = String(r.baoting_bonus);

    const presetRadio = document.querySelector(`input[name="preset_pick"][value="${r.preset_id}"]`);
    if (presetRadio) presetRadio.checked = true;
    $("rules-err").textContent = "";
  }

  document.querySelectorAll('input[name="preset_pick"]').forEach((radio) => {
    radio.addEventListener("change", () => {
      const p = state.presets[radio.value];
      if (p) fillRulesForm(p);
    });
  });

  $("open-rules-btn").addEventListener("click", () => {
    fillRulesForm(state.rules);
    rulesDialog.showModal();
  });

  $("close-rules-btn").addEventListener("click", () => rulesDialog.close());

  $("rules-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const picked = document.querySelector('input[name="preset_pick"]:checked');
    const pickedPreset = picked ? state.presets[picked.value] : null;

    const next = {
      flip_mode: $("r-flip-mode").value,
      responsibility_mode: $("r-resp-mode").value,
      fixed_rush: parseInt($("r-fixed-rush").value, 10),
      fixed_hold: parseInt($("r-fixed-hold").value, 10),
      gold_multiplier: parseInt($("r-gold-mult").value, 10),
      plain_chicken: parseInt($("r-plain-ck").value, 10),
      wrap_around: $("r-wrap").checked,
      enable_yaoji: $("r-enable-yaoji").checked,
      enable_wuguji: $("r-enable-wuguji").checked,
      require_call_for_chicken: $("r-req-call").checked,
      uncalled_baoji: $("r-uncalled-baoji").checked,
      gang_score: parseInt($("r-gang").value, 10),
      pinghu_score: parseInt($("r-pinghu").value, 10),
      daduizi_score: parseInt($("r-daduizi").value, 10),
      qingyise_score: parseInt($("r-qingyise").value, 10),
      qidui_score: parseInt($("r-qidui").value, 10),
      longqidui_score: parseInt($("r-longqidui").value, 10),
      shuanglong_score: parseInt($("r-shuanglong").value, 10),
      baoting_bonus: parseInt($("r-baoting").value, 10),
    };

    if (
      [
        next.fixed_rush, next.fixed_hold, next.gold_multiplier, next.plain_chicken,
        next.gang_score, next.pinghu_score, next.daduizi_score, next.qingyise_score,
        next.qidui_score, next.longqidui_score, next.shuanglong_score,
      ].some((v) => Number.isNaN(v) || v <= 0) ||
      Number.isNaN(next.baoting_bonus) || next.baoting_bonus < 0
    ) {
      $("rules-err").textContent = "各项分值须为正整数（报听加分可为 0）。";
      return;
    }
    if (next.fixed_rush < next.fixed_hold) {
      $("rules-err").textContent = "冲锋鸡分值不能低于留手分值。";
      return;
    }

    let matchesPreset = Boolean(pickedPreset);
    if (pickedPreset) {
      for (const [k, v] of Object.entries(next)) {
        if (pickedPreset[k] !== v) {
          matchesPreset = false;
          break;
        }
      }
    }

    const merged = Object.assign({}, state.rules, next, {
      preset_id: matchesPreset ? pickedPreset.preset_id : "custom",
      preset_name: matchesPreset ? pickedPreset.preset_name : "自定义规则",
    });

    rulesDialog.close();
    applyNewRules(merged, true);
  });

  /* ------------------------------------------------------------
   * Teacher / Beginner 30-Second Visual Rule Guide & Roadmap Jumps
   * ------------------------------------------------------------ */
  function buildRuleGuideVisuals() {
    const g1 = $("guide-tiles-1");
    const g2 = $("guide-tiles-2");
    if (!g1 || !g2) return;
    while (g1.firstChild) g1.removeChild(g1.firstChild);
    while (g2.firstChild) g2.removeChild(g2.firstChild);

    // Visual 1: T9 -> Gold T1
    g1.appendChild(window.ZhuojiTiles.createTileSVG("T9", { width: 32, height: 42 }));
    const arrow = document.createElement("span");
    arrow.className = "draw-arrow";
    arrow.textContent = "→";
    g1.appendChild(arrow);
    g1.appendChild(window.ZhuojiTiles.createTileSVG("T1", { width: 32, height: 42, isFixed: true, highlight: "gold" }));

    // Visual 2: Upright rush T1 vs Sideways 1 + Upright 2 responsibility Peng
    g2.appendChild(window.ZhuojiTiles.createTileSVG("T1", { width: 30, height: 40, isFixed: true }));
    const vs = document.createElement("span");
    vs.className = "draw-arrow";
    vs.textContent = "vs";
    g2.appendChild(vs);
    g2.appendChild(window.ZhuojiTiles.createTileSVG("T1", { width: 30, height: 40, sideways: true, highlight: "vermilion" }));
    g2.appendChild(window.ZhuojiTiles.createTileSVG("T1", { width: 30, height: 40, isFixed: true }));
    g2.appendChild(window.ZhuojiTiles.createTileSVG("T1", { width: 30, height: 40, isFixed: true }));
  }

  function setRuleGuideOpen(open) {
    const panel = $("rule-guide-panel");
    const btn = $("btn-toggle-guide");
    if (!panel || !btn) return;
    panel.hidden = !open;
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    btn.textContent = open ? "收起图解" : "规则图解";
  }

  $("btn-toggle-guide").addEventListener("click", () => {
    setRuleGuideOpen($("rule-guide-panel").hidden);
  });
  $("btn-close-guide").addEventListener("click", () => setRuleGuideOpen(false));

  /* ------------------------------------------------------------
   * Initial Boot
   * ------------------------------------------------------------ */
  async function init() {
    $("brand-tile-mark").appendChild(window.ZhuojiTiles.createTileSVG("T1", { width: 22, height: 29, isFixed: true }));
    buildRuleGuideVisuals();
    try {
      const resp = await fetch("/api/rules");
      if (resp.ok) {
        const meta = await resp.json();
        state.presets = meta.presets || {};
        if (meta.rules) state.rules = meta.rules;
        if (Array.isArray(meta.example_hands)) {
          meta.example_hands.forEach((h) => {
            state.exampleHands[h.id] = h.tiles;
          });
          if (state.exampleHands.good_orphan) {
            state.handTiles = state.exampleHands.good_orphan.slice();
          }
        }
      }
    } catch (_) {
      // Fallback to local defaults
    }
    syncHeaderRuleChips();
    renderChickenChoiceTiles();
    buildTileBoard();
    buildHandKeypad();
    refreshHero();
    refreshFlipPanel();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
