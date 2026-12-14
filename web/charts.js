/**
 * Clean journal-grade inline SVG charts for the universal Zhuoji Mahjong tool.
 * Adapts dynamically to any active ruleset (prior line, score range, labels).
 */

(function (global) {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const INK = "#161D1A";
  const MUTED = "#55635D";
  const GRID = "#DCE2DC";
  const CELADON = "#0F5243";
  const CELADON_SOFT = "#6B9B8E";
  const VERMILION = "#B33A2E";
  const VERMILION_DEEP = "#7D2018";
  const GOLD = "#8C5C12";
  const FONT_SANS = "Noto Sans SC, PingFang SC, Microsoft YaHei, sans-serif";

  function el(tag, attrs, parent) {
    const node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        node.setAttribute(k, String(v));
      }
    }
    if (parent) parent.appendChild(node);
    return node;
  }

  function textEl(content, attrs, parent) {
    const t = el("text", Object.assign({ "font-family": FONT_SANS, fill: INK }, attrs), parent);
    t.textContent = content;
    return t;
  }

  function clearAndMount(container, svg) {
    while (container.firstChild) container.removeChild(container.firstChild);
    container.appendChild(svg);
  }

  function renderRushScenarioChart(container, scenarios) {
    const W = 740;
    const H = Math.max(224, scenarios.length * 40 + 64);
    const pad = { top: 22, right: 128, bottom: 38, left: 164 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}` });
    const scores = scenarios.map((s) => s.marginal_score);
    const maxAbs = Math.max(8, ...scores.map((v) => Math.abs(v)));
    const tickStep = maxAbs >= 35 ? 10 : maxAbs >= 16 ? 5 : 2;
    const minScore = Math.min(0, ...scores);
    const maxScore = Math.max(0, ...scores);
    const minVal = Math.floor((minScore - tickStep * 0.4) / tickStep) * tickStep;
    const maxVal = Math.ceil((maxScore + tickStep * 0.4) / tickStep) * tickStep;
    const xOf = (v) => pad.left + ((v - minVal) / (maxVal - minVal || 1)) * plotW;
    const zeroX = xOf(0);

    el("rect", { x: pad.left, y: pad.top, width: plotW, height: plotH, fill: "#FFFFFF", stroke: INK, "stroke-width": 1 }, svg);

    for (let v = minVal; v <= maxVal; v += tickStep) {
      const x = xOf(v);
      el("line", { x1: x, y1: pad.top, x2: x, y2: pad.top + plotH, stroke: GRID, "stroke-width": 0.7, "stroke-dasharray": "3 3" }, svg);
      el("line", { x1: x, y1: pad.top + plotH, x2: x, y2: pad.top + plotH - 5, stroke: INK, "stroke-width": 1 }, svg);
      textEl(v > 0 ? `+${v}` : `${v}`, { x, y: pad.top + plotH + 16, "text-anchor": "middle", "font-size": 12, fill: v === 0 ? INK : MUTED }, svg);
    }
    el("line", { x1: zeroX, y1: pad.top, x2: zeroX, y2: pad.top + plotH, stroke: INK, "stroke-width": 1.1 }, svg);
    textEl("相对留手的收益差（分）", { x: pad.left + plotW / 2, y: H - 5, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);

    const toneColor = {
      gold: GOLD,
      celadon: CELADON,
      vermilion: VERMILION,
      vermilion_deep: VERMILION_DEEP,
      plum: "#7A4A62",
      plum_deep: "#4F2B3E",
      neutral: "#9CA8A3",
    };
    const rowH = plotH / scenarios.length;
    scenarios.forEach((s, idx) => {
      const cy = pad.top + rowH * idx + rowH / 2;
      const barH = 20;
      const xVal = xOf(s.marginal_score);
      textEl(s.label, { x: pad.left - 10, y: cy + 4, "text-anchor": "end", "font-size": 12.5, fill: INK }, svg);
      el("rect", { x: Math.min(zeroX, xVal), y: cy - barH / 2, width: Math.max(2, Math.abs(xVal - zeroX)), height: barH, fill: toneColor[s.tone] || CELADON }, svg);
      const sign = s.marginal_score > 0 ? "+" : "";
      textEl(`${sign}${s.marginal_score} 分 (${(s.probability * 100).toFixed(2)}%)`, { x: pad.left + plotW + 10, y: cy + 4, "text-anchor": "start", "font-size": 12, fill: INK }, svg);
    });

    clearAndMount(container, svg);
  }

  function renderFlipProbChart(container, data) {
    const W = 760;
    const H = 252;
    const pad = { top: 28, right: 20, bottom: 48, left: 54 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}` });
    const tiles = data.tiles;
    const maxP = Math.max(0.10, data.prior_single_prob * 1.4, ...tiles.map((t) => t.conditional_prob)) * 1.15;
    const yOf = (p) => pad.top + plotH - (p / maxP) * plotH;

    el("rect", { x: pad.left, y: pad.top, width: plotW, height: plotH, fill: "#FFFFFF", stroke: INK, "stroke-width": 1 }, svg);

    const tickStep = maxP > 0.25 ? 0.05 : maxP > 0.14 ? 0.04 : 0.02;
    for (let p = 0; p <= maxP + 1e-6; p += tickStep) {
      const y = yOf(p);
      el("line", { x1: pad.left, y1: y, x2: pad.left + plotW, y2: y, stroke: GRID, "stroke-width": 0.7 }, svg);
      el("line", { x1: pad.left, y1: y, x2: pad.left + 5, y2: y, stroke: INK, "stroke-width": 1 }, svg);
      textEl(`${(p * 100).toFixed(0)}%`, { x: pad.left - 8, y: y + 4, "text-anchor": "end", "font-size": 12, fill: MUTED }, svg);
    }

    const stepX = plotW / tiles.length;
    [9, 18].forEach((idx) => {
      const gx = pad.left + idx * stepX;
      el("line", { x1: gx, y1: pad.top, x2: gx, y2: pad.top + plotH, stroke: "#B8C2BC", "stroke-width": 1, "stroke-dasharray": "4 3" }, svg);
    });

    // Dynamic prior line (adapts automatically to +1 = 3.70%, +/-1 = 7.41%, etc.)
    const priorY = yOf(data.prior_single_prob);
    const priorPct = (data.prior_single_prob * 100).toFixed(2);
    el("line", { x1: pad.left, y1: priorY, x2: pad.left + plotW, y2: priorY, stroke: VERMILION, "stroke-width": 1.2, "stroke-dasharray": "5 4" }, svg);
    el("line", { x1: pad.left + plotW - 134, y1: 12, x2: pad.left + plotW - 114, y2: 12, stroke: VERMILION, "stroke-width": 1.4, "stroke-dasharray": "5 3" }, svg);
    textEl(`开局先验 ${priorPct}%`, { x: pad.left + plotW, y: 16, "text-anchor": "end", "font-size": 12, fill: VERMILION }, svg);

    const barW = Math.max(10, stepX * 0.64);
    tiles.forEach((t, i) => {
      const cx = pad.left + (i + 0.5) * stepX;
      const yTop = yOf(t.conditional_prob);
      const bh = Math.max(0, pad.top + plotH - yTop);
      let fill = "#9CA8A3";
      if (t.is_fixed) fill = GOLD;
      else if (t.is_dead) fill = "#D8DDD7";
      else if (t.conditional_prob >= data.prior_single_prob - 1e-6) fill = CELADON;

      el("rect", { x: cx - barW / 2, y: yTop, width: barW, height: bh, fill }, svg);

      const lbl = t.is_fixed && t.code === "T1" ? "幺" : t.is_fixed && t.code === "B8" ? "乌" : String(t.rank);
      textEl(lbl, { x: cx, y: pad.top + plotH + 16, "text-anchor": "middle", "font-size": 12, fill: t.is_fixed ? GOLD : MUTED, "font-weight": t.is_fixed ? 700 : 400 }, svg);
    });

    const suitTitles = [
      { label: "万字（1–9 万）", cx: pad.left + 4.5 * stepX },
      { label: data.rules_summary.enable_yaoji ? "条子（幺 = 幺鸡）" : "条子（1–9 条）", cx: pad.left + 13.5 * stepX },
      { label: data.rules_summary.enable_wuguji ? "筒子（乌 = 乌骨鸡）" : "筒子（1–9 筒）", cx: pad.left + 22.5 * stepX },
    ];
    suitTitles.forEach((s) => {
      textEl(s.label, { x: s.cx, y: H - 8, "text-anchor": "middle", "font-size": 12, fill: INK }, svg);
    });

    textEl("翻中概率", { x: 14, y: pad.top + plotH / 2, transform: `rotate(-90 14 ${pad.top + plotH / 2})`, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);

    clearAndMount(container, svg);
  }

  function renderLlnChart(container, seriesA, seriesB, labelA, labelB) {
    const W = 740;
    const H = 236;
    const pad = { top: 28, right: 20, bottom: 40, left: 54 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}` });
    const allY = [...seriesA.map((p) => p.cum_mean), ...seriesB.map((p) => p.cum_mean)];
    const minY = Math.min(...allY) - 0.8;
    const maxY = Math.max(...allY) + 0.8;
    const maxK = seriesA[seriesA.length - 1].k;

    const xOf = (k) => pad.left + ((k - 1) / Math.max(1, maxK - 1)) * plotW;
    const yOf = (y) => pad.top + plotH - ((y - minY) / (maxY - minY || 1)) * plotH;

    el("rect", { x: pad.left, y: pad.top, width: plotW, height: plotH, fill: "#FFFFFF", stroke: INK, "stroke-width": 1 }, svg);

    for (let i = 0; i <= 4; i++) {
      const v = minY + ((maxY - minY) * i) / 4;
      const y = yOf(v);
      el("line", { x1: pad.left, y1: y, x2: pad.left + plotW, y2: y, stroke: GRID, "stroke-width": 0.7 }, svg);
      el("line", { x1: pad.left, y1: y, x2: pad.left + 5, y2: y, stroke: INK, "stroke-width": 1 }, svg);
      textEl(v.toFixed(1), { x: pad.left - 8, y: y + 4, "text-anchor": "end", "font-size": 12, fill: MUTED }, svg);
    }

    if (minY < 0 && maxY > 0) {
      const zy = yOf(0);
      el("line", { x1: pad.left, y1: zy, x2: pad.left + plotW, y2: zy, stroke: "#B8C2BC", "stroke-width": 1, "stroke-dasharray": "4 3" }, svg);
    }

    const toPath = (arr) =>
      arr.map((p, idx) => `${idx === 0 ? "M" : "L"} ${xOf(p.k).toFixed(1)} ${yOf(p.cum_mean).toFixed(1)}`).join(" ");

    el("path", { d: toPath(seriesA), fill: "none", stroke: CELADON, "stroke-width": 2 }, svg);
    el("path", { d: toPath(seriesB), fill: "none", stroke: GOLD, "stroke-width": 2, "stroke-dasharray": "6 4" }, svg);

    el("line", { x1: pad.left + 6, y1: 12, x2: pad.left + 28, y2: 12, stroke: CELADON, "stroke-width": 2.2 }, svg);
    textEl(`打法 A：${labelA}`, { x: pad.left + 34, y: 16, "font-size": 12, fill: INK }, svg);
    el("line", { x1: pad.left + 240, y1: 12, x2: pad.left + 262, y2: 12, stroke: GOLD, "stroke-width": 2.2, "stroke-dasharray": "6 4" }, svg);
    textEl(`打法 B：${labelB}`, { x: pad.left + 268, y: 16, "font-size": 12, fill: INK }, svg);

    [1, Math.round(maxK * 0.25), Math.round(maxK * 0.5), Math.round(maxK * 0.75), maxK].forEach((k) => {
      const x = xOf(k);
      el("line", { x1: x, y1: pad.top + plotH, x2: x, y2: pad.top + plotH - 5, stroke: INK, "stroke-width": 1 }, svg);
      textEl(`${k}`, { x, y: pad.top + plotH + 16, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);
    });

    textEl("累计模拟局数（局）", { x: pad.left + plotW / 2, y: H - 6, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);
    textEl("场均净分（分）", { x: 15, y: pad.top + plotH / 2, transform: `rotate(-90 15 ${pad.top + plotH / 2})`, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);

    clearAndMount(container, svg);
  }

  function renderHistogramChart(container, hist, titleSuffix) {
    const W = 740;
    const H = 228;
    const pad = { top: 22, right: 24, bottom: 40, left: 60 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}` });
    const bars = hist.bars;
    const maxD = Math.max(0.01, ...bars.map((b) => b.density)) * 1.18;
    const xOf = (x) => pad.left + ((x - hist.min) / (hist.max - hist.min)) * plotW;
    const yOf = (d) => pad.top + plotH - (d / maxD) * plotH;

    el("rect", { x: pad.left, y: pad.top, width: plotW, height: plotH, fill: "#FFFFFF", stroke: INK, "stroke-width": 1 }, svg);

    for (let i = 0; i <= 4; i++) {
      const d = (maxD * i) / 4;
      const y = yOf(d);
      el("line", { x1: pad.left, y1: y, x2: pad.left + plotW, y2: y, stroke: GRID, "stroke-width": 0.7 }, svg);
      el("line", { x1: pad.left, y1: y, x2: pad.left + 5, y2: y, stroke: INK, "stroke-width": 1 }, svg);
      textEl(d.toFixed(3), { x: pad.left - 8, y: y + 4, "text-anchor": "end", "font-size": 12, fill: MUTED }, svg);
    }

    if (hist.min < 0 && hist.max > 0) {
      const zx = xOf(0);
      el("line", { x1: zx, y1: pad.top, x2: zx, y2: pad.top + plotH, stroke: VERMILION, "stroke-width": 1, "stroke-dasharray": "4 3" }, svg);
    }

    bars.forEach((b) => {
      const x1 = xOf(b.left);
      const x2 = xOf(b.right);
      const y = yOf(b.density);
      el("rect", { x: x1, y, width: Math.max(1, x2 - x1 - 1), height: Math.max(0, pad.top + plotH - y), fill: b.mid >= 0 ? CELADON : VERMILION, opacity: 0.82 }, svg);
    });

    for (let i = 0; i <= 6; i++) {
      const v = hist.min + ((hist.max - hist.min) * i) / 6;
      const x = xOf(v);
      el("line", { x1: x, y1: pad.top + plotH, x2: x, y2: pad.top + plotH - 5, stroke: INK, "stroke-width": 1 }, svg);
      textEl(v.toFixed(0), { x, y: pad.top + plotH + 16, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);
    }

    textEl(`单局净分 x（分） · ${titleSuffix}`, { x: pad.left + plotW / 2, y: H - 6, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);
    textEl("密度 φ_n(x)", { x: 15, y: pad.top + plotH / 2, transform: `rotate(-90 15 ${pad.top + plotH / 2})`, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);
    clearAndMount(container, svg);
  }

  function renderEcdfChart(container, points, titleSuffix) {
    const W = 740;
    const H = 228;
    const pad = { top: 22, right: 24, bottom: 40, left: 56 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}` });
    const xs = points.map((p) => p.x);
    const minX = Math.min(...xs) - 2;
    const maxX = Math.max(...xs) + 2;
    const xOf = (x) => pad.left + ((x - minX) / (maxX - minX || 1)) * plotW;
    const yOf = (fn) => pad.top + plotH - fn * plotH;

    el("rect", { x: pad.left, y: pad.top, width: plotW, height: plotH, fill: "#FFFFFF", stroke: INK, "stroke-width": 1 }, svg);

    for (let i = 0; i <= 4; i++) {
      const fn = i * 0.25;
      const y = yOf(fn);
      el("line", { x1: pad.left, y1: y, x2: pad.left + plotW, y2: y, stroke: GRID, "stroke-width": 0.7 }, svg);
      el("line", { x1: pad.left, y1: y, x2: pad.left + 5, y2: y, stroke: INK, "stroke-width": 1 }, svg);
      textEl(fn.toFixed(2), { x: pad.left - 8, y: y + 4, "text-anchor": "end", "font-size": 12, fill: MUTED }, svg);
    }

    let d = `M ${xOf(minX).toFixed(1)} ${yOf(0).toFixed(1)}`;
    let prevY = yOf(0);
    for (const pt of points) {
      const px = xOf(pt.x);
      const py = yOf(pt.fn);
      d += ` L ${px.toFixed(1)} ${prevY.toFixed(1)} L ${px.toFixed(1)} ${py.toFixed(1)}`;
      prevY = py;
    }
    d += ` L ${xOf(maxX).toFixed(1)} ${prevY.toFixed(1)}`;
    el("path", { d, fill: "none", stroke: CELADON, "stroke-width": 2 }, svg);

    for (let i = 0; i <= 6; i++) {
      const v = minX + ((maxX - minX) * i) / 6;
      const x = xOf(v);
      el("line", { x1: x, y1: pad.top + plotH, x2: x, y2: pad.top + plotH - 5, stroke: INK, "stroke-width": 1 }, svg);
      textEl(v.toFixed(0), { x, y: pad.top + plotH + 16, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);
    }

    textEl(`单局净分 x（分） · ${titleSuffix}`, { x: pad.left + plotW / 2, y: H - 6, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);
    textEl("经验分布 F_n(x)", { x: 15, y: pad.top + plotH / 2, transform: `rotate(-90 15 ${pad.top + plotH / 2})`, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);
    clearAndMount(container, svg);
  }

  function renderCiChart(container, simData) {
    const W = 740;
    const H = 200;
    const pad = { top: 22, right: 24, bottom: 38, left: 132 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;

    const svg = el("svg", { viewBox: `0 0 ${W} ${H}` });
    const rows = [
      { label: "打法 A 场均", mean: simData.strategy_a.stats.mean, lo: simData.strategy_a.stats.ci_low, hi: simData.strategy_a.stats.ci_high, color: CELADON },
      { label: "打法 B 场均", mean: simData.strategy_b.stats.mean, lo: simData.strategy_b.stats.ci_low, hi: simData.strategy_b.stats.ci_high, color: GOLD },
      { label: "两者差值 A - B", mean: simData.comparison.diff_mean, lo: simData.comparison.ci_low, hi: simData.comparison.ci_high, color: simData.comparison.contains_zero ? VERMILION : CELADON },
    ];

    const allX = [0, ...rows.flatMap((r) => [r.lo, r.hi])];
    const minX = Math.min(...allX) - 1;
    const maxX = Math.max(...allX) + 1;
    const xOf = (v) => pad.left + ((v - minX) / (maxX - minX || 1)) * plotW;

    el("rect", { x: pad.left, y: pad.top, width: plotW, height: plotH, fill: "#FFFFFF", stroke: INK, "stroke-width": 1 }, svg);
    const zx = xOf(0);
    el("line", { x1: zx, y1: pad.top, x2: zx, y2: pad.top + plotH, stroke: VERMILION, "stroke-width": 1.1, "stroke-dasharray": "4 3" }, svg);

    const rowH = plotH / rows.length;
    rows.forEach((r, idx) => {
      const cy = pad.top + rowH * (idx + 0.5);
      textEl(r.label, { x: pad.left - 10, y: cy + 4, "text-anchor": "end", "font-size": 12.5, fill: INK }, svg);
      const xLo = xOf(r.lo);
      const xHi = xOf(r.hi);
      const xM = xOf(r.mean);
      el("line", { x1: xLo, y1: cy, x2: xHi, y2: cy, stroke: r.color, "stroke-width": 2.4 }, svg);
      el("line", { x1: xLo, y1: cy - 6, x2: xLo, y2: cy + 6, stroke: r.color, "stroke-width": 1.8 }, svg);
      el("line", { x1: xHi, y1: cy - 6, x2: xHi, y2: cy + 6, stroke: r.color, "stroke-width": 1.8 }, svg);
      el("circle", { cx: xM, cy, r: 4.5, fill: r.color }, svg);
      textEl(`${r.mean >= 0 ? "+" : ""}${r.mean.toFixed(2)}`, { x: xM, y: cy - 9, "text-anchor": "middle", "font-size": 12, fill: INK }, svg);
    });

    for (let i = 0; i <= 5; i++) {
      const v = minX + ((maxX - minX) * i) / 5;
      const x = xOf(v);
      el("line", { x1: x, y1: pad.top + plotH, x2: x, y2: pad.top + plotH - 4, stroke: INK, "stroke-width": 1 }, svg);
      textEl(v.toFixed(1), { x, y: pad.top + plotH + 16, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);
    }
    textEl("95% t 置信区间（分/局，红虚线为无差异 0）", { x: pad.left + plotW / 2, y: H - 5, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);

    clearAndMount(container, svg);
  }

  function renderCltChart(container, clt) {
    const W = 740;
    const H = 220;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}` });

    const panels = [
      { title: "每组抽 10 局（小样本偏斜更明显）", bars: clt.n10_bars, ox: 48, fill: CELADON_SOFT },
      { title: "每组抽 50 局（逐渐贴近标准正态）", bars: clt.n50_bars, ox: 406, fill: CELADON },
    ];
    const plotW = 310;
    const plotH = 148;
    const padTop = 30;
    const maxY = 0.56;

    for (const p of panels) {
      const xOf = (z) => p.ox + ((z - clt.z_min) / (clt.z_max - clt.z_min)) * plotW;
      const yOf = (d) => padTop + plotH - (Math.min(maxY, d) / maxY) * plotH;

      textEl(p.title, { x: p.ox + plotW / 2, y: 18, "text-anchor": "middle", "font-size": 12, "font-weight": 600, fill: INK }, svg);
      el("rect", { x: p.ox, y: padTop, width: plotW, height: plotH, fill: "#FFFFFF", stroke: INK, "stroke-width": 1 }, svg);

      p.bars.forEach((b) => {
        const x1 = xOf(b.left);
        const x2 = xOf(b.right);
        const y = yOf(b.density);
        el("rect", { x: x1, y, width: Math.max(1, x2 - x1 - 1), height: Math.max(0, padTop + plotH - y), fill: p.fill, opacity: 0.78 }, svg);
      });

      let pathD = "";
      for (let i = 0; i <= 60; i++) {
        const z = clt.z_min + ((clt.z_max - clt.z_min) * i) / 60;
        const pdf = Math.exp(-0.5 * z * z) / Math.sqrt(2 * Math.PI);
        pathD += `${i === 0 ? "M" : "L"} ${xOf(z).toFixed(1)} ${yOf(pdf).toFixed(1)} `;
      }
      el("path", { d: pathD, fill: "none", stroke: VERMILION, "stroke-width": 1.8 }, svg);

      [-3, -2, -1, 0, 1, 2, 3].forEach((z) => {
        const x = xOf(z);
        el("line", { x1: x, y1: padTop + plotH, x2: x, y2: padTop + plotH - 4, stroke: INK, "stroke-width": 1 }, svg);
        textEl(String(z), { x, y: padTop + plotH + 15, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);
      });
      textEl("标准化均值 Z", { x: p.ox + plotW / 2, y: H - 6, "text-anchor": "middle", "font-size": 12, fill: MUTED }, svg);
    }

    [0, 0.2, 0.4].forEach((d) => {
      const y = padTop + plotH - (d / maxY) * plotH;
      textEl(d.toFixed(1), { x: 41, y: y + 4, "text-anchor": "end", "font-size": 12, fill: MUTED }, svg);
    });

    clearAndMount(container, svg);
  }

  global.ZhuojiCharts = {
    renderRushScenarioChart,
    renderFlipProbChart,
    renderLlnChart,
    renderHistogramChart,
    renderEcdfChart,
    renderCiChart,
    renderCltChart,
  };
})(window);
