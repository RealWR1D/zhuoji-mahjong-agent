/**
 * Bespoke inline SVG renderer for 108-tile Guizhou Zhuoji Mahjong tiles.
 * Supports upright and 90-degree rotated sideways tiles (for 横1竖2 responsibility chicken).
 */

(function (global) {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const CN_NUM = ["", "一", "二", "三", "四", "五", "六", "七", "八", "九"];
  const INK = "#161D1A";
  const CELADON = "#0F5243";
  const VERMILION = "#B33A2E";
  const GOLD = "#8C5C12";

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

  function drawWan(g, rank) {
    const top = el(
      "text",
      {
        x: 30,
        y: 31,
        "text-anchor": "middle",
        "font-family": "Noto Serif SC, Source Han Serif SC, STSong, serif",
        "font-size": 21,
        "font-weight": 700,
        fill: INK,
      },
      g
    );
    top.textContent = CN_NUM[rank];

    const wan = el(
      "text",
      {
        x: 30,
        y: 59,
        "text-anchor": "middle",
        "font-family": "Noto Serif SC, Source Han Serif SC, STSong, serif",
        "font-size": 22,
        "font-weight": 700,
        fill: VERMILION,
      },
      g
    );
    wan.textContent = "萬";
  }

  function drawStick(parent, x, y, len, color, angle) {
    const g = el("g", angle ? { transform: `rotate(${angle} ${x} ${y})` } : null, parent);
    el("rect", { x: x - 2.6, y: y - len / 2, width: 5.2, height: len, rx: 2.3, fill: color }, g);
    el("line", { x1: x - 1.5, y1: y, x2: x + 1.5, y2: y, stroke: "#FFFFFF", "stroke-width": 1.1 }, g);
  }

  function drawYaojiBird(g) {
    el("circle", { cx: 30, cy: 23, r: 5.5, fill: CELADON }, g);
    el("polygon", { points: "35,22 41,23.5 35,25.5", fill: GOLD }, g);
    el("circle", { cx: 31.8, cy: 21.8, r: 1.1, fill: "#FFFFFF" }, g);
    el("path", { d: "M 25 27 C 19 34, 21 48, 32 49 C 39 49, 43 42, 38 33 C 35 28, 30 27, 25 27 Z", fill: CELADON }, g);
    el("path", { d: "M 27 33 C 33 33, 37 38, 33 44 C 29 44, 25 39, 27 33 Z", fill: VERMILION }, g);
    el("path", { d: "M 23 47 L 16 58 L 23 55 L 26 62 L 30 51 Z", fill: CELADON }, g);
    el("path", { d: "M 32 49 L 36 60 L 40 55 L 36 47 Z", fill: GOLD }, g);
    el("line", { x1: 28, y1: 50, x2: 28, y2: 63, stroke: INK, "stroke-width": 1.6 }, g);
    el("line", { x1: 33, y1: 50, x2: 33, y2: 63, stroke: INK, "stroke-width": 1.6 }, g);
    el("line", { x1: 24, y1: 63, x2: 37, y2: 63, stroke: INK, "stroke-width": 1.4 }, g);
  }

  function drawTiao(g, rank) {
    if (rank === 1) {
      drawYaojiBird(g);
      return;
    }
    const layouts = {
      2: [[30, 25, 19, CELADON], [30, 51, 19, CELADON]],
      3: [[30, 23, 17, CELADON], [21, 50, 17, CELADON], [39, 50, 17, CELADON]],
      4: [[21, 25, 17, CELADON], [39, 25, 17, CELADON], [21, 51, 17, CELADON], [39, 51, 17, CELADON]],
      5: [[19, 24, 16, CELADON], [41, 24, 16, CELADON], [30, 38, 16, VERMILION], [19, 52, 16, CELADON], [41, 52, 16, CELADON]],
      6: [[18, 25, 16, CELADON], [30, 25, 16, CELADON], [42, 25, 16, CELADON], [18, 51, 16, CELADON], [30, 51, 16, CELADON], [42, 51, 16, CELADON]],
      7: [[30, 19, 13, VERMILION], [18, 37, 13, CELADON], [30, 37, 13, CELADON], [42, 37, 13, CELADON], [18, 55, 13, CELADON], [30, 55, 13, CELADON], [42, 55, 13, CELADON]],
      8: [
        [17, 25, 16, CELADON, 0], [43, 25, 16, CELADON, 0],
        [25, 25, 16, CELADON, -24], [35, 25, 16, CELADON, 24],
        [17, 51, 16, CELADON, 0], [43, 51, 16, CELADON, 0],
        [25, 51, 16, CELADON, 24], [35, 51, 16, CELADON, -24],
      ],
      9: [
        [18, 20, 13, CELADON], [30, 20, 13, VERMILION], [42, 20, 13, CELADON],
        [18, 38, 13, CELADON], [30, 38, 13, VERMILION], [42, 38, 13, CELADON],
        [18, 56, 13, CELADON], [30, 56, 13, VERMILION], [42, 56, 13, CELADON],
      ],
    };
    for (const item of layouts[rank]) {
      drawStick(g, item[0], item[1], item[2], item[3], item[4] || 0);
    }
  }

  function drawPip(g, cx, cy, r, color) {
    el("circle", { cx, cy, r, fill: color }, g);
    el("circle", { cx, cy, r: r * 0.56, fill: "none", stroke: "#FFFFFF", "stroke-width": Math.max(1, r * 0.18) }, g);
    el("circle", { cx, cy, r: r * 0.22, fill: "#FFFFFF" }, g);
  }

  function drawTong(g, rank) {
    if (rank === 1) {
      el("circle", { cx: 30, cy: 38, r: 17, fill: CELADON }, g);
      el("circle", { cx: 30, cy: 38, r: 12.5, fill: "#FFFFFF" }, g);
      el("circle", { cx: 30, cy: 38, r: 9.5, fill: VERMILION }, g);
      el("circle", { cx: 30, cy: 38, r: 3.5, fill: "#FFFFFF" }, g);
      return;
    }
    const layouts = {
      2: [[30, 24, 9.2, CELADON], [30, 52, 9.2, VERMILION]],
      3: [[19, 20, 7.6, CELADON], [30, 38, 7.6, VERMILION], [41, 56, 7.6, INK]],
      4: [[20, 24, 7.8, INK], [40, 24, 7.8, CELADON], [20, 52, 7.8, CELADON], [40, 52, 7.8, INK]],
      5: [[19, 21, 7.0, INK], [41, 21, 7.0, CELADON], [30, 38, 7.4, VERMILION], [19, 55, 7.0, CELADON], [41, 55, 7.0, INK]],
      6: [[20, 19, 6.8, CELADON], [40, 19, 6.8, CELADON], [20, 41, 6.8, VERMILION], [40, 41, 6.8, VERMILION], [20, 57, 6.8, VERMILION], [40, 57, 6.8, VERMILION]],
      7: [[17, 17, 5.8, CELADON], [30, 22, 5.8, CELADON], [43, 27, 5.8, CELADON], [20, 43, 6.3, VERMILION], [40, 43, 6.3, VERMILION], [20, 58, 6.3, VERMILION], [40, 58, 6.3, VERMILION]],
      8: [
        [20, 16, 5.9, INK], [40, 16, 5.9, INK],
        [20, 30.5, 5.9, CELADON], [40, 30.5, 5.9, CELADON],
        [20, 45.5, 5.9, CELADON], [40, 45.5, 5.9, CELADON],
        [20, 60, 5.9, INK], [40, 60, 5.9, INK],
      ],
      9: [
        [17, 19, 5.8, INK], [30, 19, 5.8, INK], [43, 19, 5.8, INK],
        [17, 38, 5.8, VERMILION], [30, 38, 5.8, VERMILION], [43, 38, 5.8, VERMILION],
        [17, 57, 5.8, CELADON], [30, 57, 5.8, CELADON], [43, 57, 5.8, CELADON],
      ],
    };
    for (const [cx, cy, r, color] of layouts[rank]) {
      drawPip(g, cx, cy, r, color);
    }
  }

  function createTileSVG(code, options) {
    const opts = options || {};
    const suit = code[0];
    const rank = parseInt(code[1], 10);
    const isFixed = Boolean(opts.isFixed);
    const sideways = Boolean(opts.sideways);

    const svg = el("svg", {
      viewBox: sideways ? "0 0 80 60" : "0 0 60 80",
      width: opts.width || (sideways ? 56 : 44),
      height: opts.height || (sideways ? 42 : 58),
      "aria-hidden": "true",
    });

    const root = sideways
      ? el("g", { transform: "translate(80, 0) rotate(90)" }, svg)
      : el("g", null, svg);

    const borderColor =
      opts.highlight === "vermilion"
        ? VERMILION
        : opts.highlight === "gold"
        ? GOLD
        : isFixed
        ? CELADON
        : "#CFD6D1";

    el("rect", { x: 1, y: 4, width: 58, height: 75, rx: 6, fill: opts.highlight === "vermilion" ? VERMILION : isFixed ? CELADON : "#B9C5BE" }, root);
    el(
      "rect",
      {
        x: 1,
        y: 1,
        width: 58,
        height: 73,
        rx: 6,
        fill: "#FFFFFF",
        stroke: borderColor,
        "stroke-width": opts.highlight ? 2.2 : 1.3,
      },
      root
    );

    if (isFixed) {
      el("circle", { cx: 51, cy: 9, r: 2.6, fill: GOLD }, root);
    }

    if (suit === "W") drawWan(root, rank);
    else if (suit === "T") drawTiao(root, rank);
    else if (suit === "B") drawTong(root, rank);

    return svg;
  }

  global.ZhuojiTiles = { createTileSVG };
})(window);
