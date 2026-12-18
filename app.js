/* 초 5-1 일품 — 책 뷰어 · 필기 캔버스 · 텍스트 보기
   데이터는 pages.json 하나만 읽습니다. 쪽을 더하려면 pages/pNNN.jpg 복사 + pages.json의 pages 배열에 항목 추가. */
(function () {
  'use strict';

  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  var INK_FALLBACK_PREFIX = 'ilpum_5_1_ink_';
  var LAST_FALLBACK_KEY = 'ilpum_5_1_last';
  var HIDE_KEY = 'ilpum_5_1_ink_hidden';
  var WIDTHS = { 1: 2.6, 2: 4.0, 3: 6.0 };
  var CIRCLED = ['①', '②', '③', '④', '⑤', '⑥', '⑦', '⑧', '⑨', '⑩'];
  var SPREAD_MIN = 900;

  var state = {
    data: null,
    idx: 0,
    viewMode: 'image',   // 'image' | 'text'
    spread: false,
    penMode: false,
    tool: 'pen',          // 'pen' | 'highlighter' | 'eraser'
    color: '#1b2430',
    width: 2,
    inkHidden: false,
    activePage: null
  };

  var inkStore = {};      // pageNo -> {strokes:[], history:[]}
  var drawing = null;     // active pointer stroke
  var toastTimer = null;
  var clearArmedUntil = 0;

  /* ───────────── 유틸 ───────────── */
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function pad3(n) { return String(n).padStart(3, '0'); }
  function inkKey(pageNo) {
    var prefix = (state.data && state.data.meta && state.data.meta.inkPrefix) || INK_FALLBACK_PREFIX;
    return prefix + 'p' + pad3(pageNo);
  }
  function lastKey() {
    return (state.data && state.data.meta && state.data.meta.lastPageKey) || LAST_FALLBACK_KEY;
  }
  function pageIndex(pageNo) {
    var ps = state.data.pages;
    for (var i = 0; i < ps.length; i++) if (ps[i].page === pageNo) return i;
    return -1;
  }
  function pageByNo(pageNo) {
    var i = pageIndex(pageNo);
    return i < 0 ? null : state.data.pages[i];
  }
  function rangeText() {
    var nums = state.data.pages.map(function (p) { return p.page; });
    var out = [], start = nums[0], prev = nums[0];
    for (var i = 1; i <= nums.length; i++) {
      if (nums[i] === prev + 1) { prev = nums[i]; continue; }
      out.push(start === prev ? String(start) : start + '~' + prev);
      start = prev = nums[i];
    }
    return out.join(', ');
  }
  function toast(msg) {
    var el = $('#toast');
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove('show'); }, 2400);
  }

  /* ───────────── 필기 저장소 ───────────── */
  function loadInk(pageNo) {
    if (inkStore[pageNo]) return inkStore[pageNo];
    var strokes = [];
    try {
      var raw = localStorage.getItem(inkKey(pageNo));
      if (raw) {
        var d = JSON.parse(raw);
        if (d && Array.isArray(d.strokes)) strokes = d.strokes.filter(function (s) { return s && Array.isArray(s.pts); });
      }
    } catch (e) { /* 저장소를 못 읽어도 빈 필기로 시작 */ }
    inkStore[pageNo] = { strokes: strokes, history: [] };
    return inkStore[pageNo];
  }
  function hasInk(pageNo) {
    if (inkStore[pageNo] && inkStore[pageNo].strokes.length) return true;
    try {
      var raw = localStorage.getItem(inkKey(pageNo));
      if (!raw) return false;
      var d = JSON.parse(raw);
      return !!(d && d.strokes && d.strokes.length);
    } catch (e) { return false; }
  }
  var savedTimer = null;
  function flashSaved(text) {
    var el = $('#saveState');
    if (!el || !state.data) return;
    el.textContent = text || ('자동 저장됨 · ' + new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' }));
    el.classList.add('is-saving');
    clearTimeout(savedTimer);
    savedTimer = setTimeout(function () { el.classList.remove('is-saving'); }, 900);
  }
  function saveInk(pageNo) {
    var rec = loadInk(pageNo);
    try {
      if (rec.strokes.length) localStorage.setItem(inkKey(pageNo), JSON.stringify({ v: 1, strokes: rec.strokes }));
      else localStorage.removeItem(inkKey(pageNo));
    } catch (e) {
      toast('저장 공간이 부족해 필기를 저장하지 못했어요.');
      return;
    }
    refreshInkMarkers(pageNo);
    flashSaved();
  }

  /* ───────────── 그리기 ───────────── */
  function drawStroke(ctx, s, W, H) {
    var pts = s.pts;
    if (!pts || pts.length < 2) return;
    var lw = Math.max(1, Number(s.w) || 3);
    ctx.save();
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.strokeStyle = s.c || '#1b2430';
    ctx.fillStyle = s.c || '#1b2430';
    ctx.lineWidth = lw;
    ctx.globalAlpha = (s.tool === 'hl') ? 0.3 : (s.a == null ? 1 : s.a);
    if (pts.length === 2) {
      ctx.beginPath();
      ctx.arc(pts[0] * W, pts[1] * H, lw / 2, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
      return;
    }
    ctx.beginPath();
    ctx.moveTo(pts[0] * W, pts[1] * H);
    for (var i = 1; i < pts.length / 2 - 1; i++) {
      var x1 = pts[i * 2] * W, y1 = pts[i * 2 + 1] * H;
      var x2 = pts[i * 2 + 2] * W, y2 = pts[i * 2 + 3] * H;
      ctx.quadraticCurveTo(x1, y1, (x1 + x2) / 2, (y1 + y2) / 2);
    }
    var n = pts.length;
    ctx.lineTo(pts[n - 2] * W, pts[n - 1] * H);
    ctx.stroke();
    ctx.restore();
  }
  function drawSheetInk(sheet) {
    var pageNo = Number(sheet.dataset.page);
    var canvas = sheet.querySelector('canvas.ink');
    if (!canvas) return;
    var ctx = canvas.getContext('2d');
    var W = canvas.width, H = canvas.height;
    ctx.clearRect(0, 0, W, H);
    var rec = loadInk(pageNo);
    for (var i = 0; i < rec.strokes.length; i++) drawStroke(ctx, rec.strokes[i], W, H);
  }
  function redrawAll() {
    $$('.sheet[data-page]').forEach(drawSheetInk);
  }
  function normPoint(canvas, e) {
    var r = canvas.getBoundingClientRect();
    var x = (e.clientX - r.left) / r.width;
    var y = (e.clientY - r.top) / r.height;
    return [Math.min(1.05, Math.max(-0.05, x)), Math.min(1.05, Math.max(-0.05, y))];
  }
  function distToSeg(px, py, ax, ay, bx, by) {
    var dx = bx - ax, dy = by - ay;
    var len2 = dx * dx + dy * dy;
    if (len2 === 0) return Math.hypot(px - ax, py - ay);
    var t = ((px - ax) * dx + (py - ay) * dy) / len2;
    t = Math.max(0, Math.min(1, t));
    return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
  }
  function strokeHit(s, x, y, W, H, tol) {
    var pts = s.pts;
    if (!pts || pts.length < 2) return false;
    if (pts.length === 2) return Math.hypot(x - pts[0] * W, y - pts[1] * H) <= tol + 2;
    for (var i = 0; i < pts.length / 2 - 1; i++) {
      var ax = pts[i * 2] * W, ay = pts[i * 2 + 1] * H;
      var bx = pts[i * 2 + 2] * W, by = pts[i * 2 + 3] * H;
      if (distToSeg(x, y, ax, ay, bx, by) <= tol) return true;
    }
    return false;
  }
  function eraseAt(sheet, pageNo, pt) {
    var rec = loadInk(pageNo);
    var canvas = sheet.querySelector('canvas.ink');
    var W = canvas.width, H = canvas.height;
    var x = pt[0] * W, y = pt[1] * H;
    for (var i = rec.strokes.length - 1; i >= 0; i--) {
      var s = rec.strokes[i];
      var tol = (Number(s.w) || 3) / 2 + (s.tool === 'hl' ? 6 : 8);
      if (strokeHit(s, x, y, W, H, tol)) {
        rec.strokes.splice(i, 1);
        rec.history.push({ type: 'remove', stroke: s, index: i });
        drawSheetInk(sheet);
        return true;
      }
    }
    return false;
  }

  function bindCanvas(sheet, pageNo) {
    var canvas = sheet.querySelector('canvas.ink');
    if (!canvas) return;

    canvas.addEventListener('pointerdown', function (e) {
      if (!state.penMode) return;
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      e.preventDefault();
      setActivePage(pageNo);
      try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* noop */ }
      var pt = normPoint(canvas, e);
      if (state.tool === 'eraser') {
        drawing = { mode: 'erase', pointerId: e.pointerId, pageNo: pageNo, sheet: sheet, dirty: false };
        if (eraseAt(sheet, pageNo, pt)) drawing.dirty = true;
        return;
      }
      if (canvas.width < 2 || canvas.height < 2) return;
      var base = WIDTHS[state.width] || 4;
      var isHl = state.tool === 'highlighter';
      var stroke = {
        c: state.color,
        w: isHl ? base * 4 : base,
        a: 1,
        tool: isHl ? 'hl' : 'pen',
        pts: [pt[0], pt[1]]
      };
      var rec = loadInk(pageNo);
      rec.strokes.push(stroke);
      rec.history.push({ type: 'add', stroke: stroke });
      drawing = { mode: 'draw', pointerId: e.pointerId, pageNo: pageNo, sheet: sheet, stroke: stroke };
      drawSheetInk(sheet);
    });

    canvas.addEventListener('pointermove', function (e) {
      if (!drawing || e.pointerId !== drawing.pointerId) return;
      e.preventDefault();
      var pt = normPoint(canvas, e);
      if (drawing.mode === 'erase') {
        if (eraseAt(drawing.sheet, drawing.pageNo, pt)) drawing.dirty = true;
        return;
      }
      var s = drawing.stroke;
      var n = s.pts.length;
      if (Math.hypot(pt[0] - s.pts[n - 2], pt[1] - s.pts[n - 1]) < 0.0012) return;
      s.pts.push(pt[0], pt[1]);
      drawSheetInk(drawing.sheet);
    });

    function end(e) {
      if (!drawing || e.pointerId !== drawing.pointerId) return;
      if (drawing.mode === 'draw') saveInk(drawing.pageNo);
      else if (drawing.dirty) saveInk(drawing.pageNo);
      drawing = null;
    }
    canvas.addEventListener('pointerup', end);
    canvas.addEventListener('pointercancel', end);
    canvas.addEventListener('pointerleave', function (e) { /* capture keeps move events */ });

    // 보기 모드에서 탭하면 펼침 보기의 필기 대상 쪽이 된다
    sheet.addEventListener('click', function () {
      if (!state.penMode) setActivePage(pageNo);
    });
  }

  /* ───────────── 쪽 렌더 ───────────── */
  function answerBlockHTML(pr) {
    var itemAnswers = (pr.items || []).filter(function (i) { return i && i.answer; });
    var html = '';
    if (pr.answer) {
      html += '<div class="ans-main"><small>정답</small>' + esc(pr.answer) + '</div>';
    }
    if (itemAnswers.length) {
      html += '<ul>' + itemAnswers.map(function (i) {
        return '<li><b>' + rich(i.label || '') + '</b> ' + esc(i.answer) + '</li>';
      }).join('') + '</ul>';
    }
    if (pr.explain) html += '<p class="explain">' + esc(pr.explain) + '</p>';
    if (!html) html = '<div class="ans-main"><small>정답</small>풀이 참고</div>';
    return html;
  }

  /* ───────────── 텍스트 보기: 기호·그림 렌더 ───────────── */
  // ㉠~㉭, ㉮~㉻, ⓐ~ⓕ 는 폰트마다 모양이 달라지므로 동그라미 배지로 직접 그린다
  var CIRCLE_HANGUL = {
    '㉠': 'ㄱ', '㉡': 'ㄴ', '㉢': 'ㄷ', '㉣': 'ㄹ', '㉤': 'ㅁ', '㉥': 'ㅂ', '㉦': 'ㅅ', '㉧': 'ㅇ', '㉨': 'ㅈ', '㉩': 'ㅊ', '㉪': 'ㅋ', '㉫': 'ㅌ', '㉬': 'ㅍ', '㉭': 'ㅎ',
    '㉮': '가', '㉯': '나', '㉰': '다', '㉱': '라', '㉲': '마', '㉳': '바', '㉴': '사', '㉵': '아', '㉶': '자', '㉷': '차', '㉸': '카', '㉹': '타', '㉺': '파', '㉻': '하'
  };
  var CIRCLE_LATIN = { 'ⓐ': 'a', 'ⓑ': 'b', 'ⓒ': 'c', 'ⓓ': 'd', 'ⓔ': 'e', 'ⓕ': 'f' };

  function circleBadge(ch, cls) {
    return '<span class="ci' + (cls ? ' ' + cls : '') + '">' + esc(ch) + '</span>';
  }
  // 문제 본문용: [보기] 배지, ★Jump★ 배지, 빈 네모(□)·빈 동그라미(○), 동그라미 기호, 카드 [[0]]
  function rich(s) {
    var t = esc(s == null ? '' : s);
    t = t.replace(/\n/g, '<br>');
    t = t.replace(/\[보기\]/g, '<span class="t-boki">보기</span>');
    t = t.replace(/★Jump★/g, '<span class="t-jump">★Jump★</span>');
    t = t.replace(/\[\[([0-9])\]\]/g, '<span class="card inl">$1</span>');
    t = t.replace(/□/g, '<span class="sym sq" aria-label="빈 네모"></span>');
    t = t.replace(/○/g, '<span class="sym cir" aria-label="빈 동그라미"></span>');
    t = t.replace(/[㉠-㉭]/g, function (ch) { return circleBadge(CIRCLE_HANGUL[ch]); });
    t = t.replace(/[㉮-㉻]/g, function (ch) { return circleBadge(CIRCLE_HANGUL[ch]); });
    t = t.replace(/[ⓐ-ⓕ]/g, function (ch) { return circleBadge(CIRCLE_LATIN[ch], 'lat'); });
    return t;
  }

  function bokiBoxHTML(title, inner) {
    var t = title ? String(title).replace(/^\[|\]$/g, '') : '';
    return '<div class="boki-box' + (t ? ' has-tab' : '') + '">' +
      (t ? '<span class="boki-tab">' + esc(t) + '</span>' : '') + inner + '</div>';
  }

  /* ── 인라인 SVG 도우미 ── */
  function r1(n) { return Math.round(n * 10) / 10; }
  function svgWrap(W, H, inner, alt) {
    return '<svg class="vis-svg" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(alt || '그림') + '" xmlns="http://www.w3.org/2000/svg">' + inner + '</svg>';
  }
  function svgText(x, y, str, size, opt) {
    opt = opt || {};
    return '<text x="' + r1(x) + '" y="' + r1(y) + '" text-anchor="' + (opt.anchor || 'middle') + '" font-size="' + size + '" font-weight="' + (opt.weight || 600) + '" fill="#1f2937"' +
      (opt.halo ? ' stroke="#ffffff" stroke-width="5" paint-order="stroke"' : '') + '>' + esc(str) + '</text>';
  }
  function svgCircleChar(cx, cy, r, ch) {
    var base = CIRCLE_HANGUL[ch] || CIRCLE_LATIN[ch] || ch;
    var fs = Math.round(r * 1.12);
    return '<circle cx="' + r1(cx) + '" cy="' + r1(cy) + '" r="' + r + '" fill="#ffffff" stroke="#1f2937" stroke-width="1.9"/>' +
      '<text x="' + r1(cx) + '" y="' + r1(cy + fs * 0.36) + '" text-anchor="middle" font-size="' + fs + '" font-weight="700" fill="#1f2937">' + esc(base) + '</text>';
  }
  function charW(ch, size) {
    if (ch === ' ') return size * 0.32;
    if (ch >= '0' && ch <= '9') return size * 0.56;
    if (ch === '(' || ch === ')') return size * 0.36;
    if (ch === '+' || ch === '−' || ch === '-' || ch === '×' || ch === '÷' || ch === '=' || ch === '<' || ch === '>') return size * 0.86;
    if (ch === '{' || ch === '}' || ch === '〈' || ch === '〉') return size * 0.46;
    return size * 0.62;
  }
  function strW(str, size) {
    var w = 0;
    for (var i = 0; i < str.length; i++) w += charW(str.charAt(i), size);
    return w;
  }
  // 수식 한 줄(‘= ㉠×㉣−㉡×㉢’ 같은)을 yMid 기준 세로 가운데로 그린다
  function svgMathRun(str, x, yMid, size, rr) {
    var out = '', cx = x, i = 0;
    while (i < str.length) {
      var ch = str.charAt(i);
      if (CIRCLE_HANGUL[ch] || CIRCLE_LATIN[ch]) {
        var base = CIRCLE_HANGUL[ch] || CIRCLE_LATIN[ch];
        out += '<circle cx="' + r1(cx + rr) + '" cy="' + r1(yMid) + '" r="' + rr + '" fill="#ffffff" stroke="#1f2937" stroke-width="1.9"/>' +
          '<text x="' + r1(cx + rr) + '" y="' + r1(yMid + rr * 0.4) + '" text-anchor="middle" font-size="' + Math.round(rr * 1.12) + '" font-weight="700" fill="#1f2937">' + esc(base) + '</text>';
        cx += rr * 2 + size * 0.12;
        i++;
      } else if (ch === ' ') {
        cx += size * 0.32;
        i++;
      } else if ((ch >= '0' && ch <= '9') || ch === '=') {
        var j = i;
        while (j < str.length && ((str.charAt(j) >= '0' && str.charAt(j) <= '9') || str.charAt(j) === '=')) j++;
        var run = str.slice(i, j);
        var w = strW(run, size);
        out += svgText(cx + w / 2, yMid + size * 0.36, run, size, { weight: 600 });
        cx += w + size * 0.14;
        i = j;
      } else {
        var cw = charW(ch, size);
        out += svgText(cx + cw / 2, yMid + size * 0.36, ch, size, { weight: 600 });
        cx += cw;
        i++;
      }
    }
    return { svg: out, end: cx };
  }

  /* ── 그림 종류별 SVG ── */
  // 정사각형을 이어 만든 직사각형 그림 (p120 73번 [보기])
  function svgSquarePattern(v) {
    var sq = 38, gap = 84;
    var figs = v.figures || [];
    var W = 80, i;
    for (i = 0; i < figs.length; i++) W += figs[i].cols * sq + (i < figs.length - 1 ? gap : 0);
    var H = 112, out = [], x = 40;
    for (i = 0; i < figs.length; i++) {
      var f = figs[i], w = f.cols * sq, h = f.rows * sq, y = Math.round((H - h) / 2);
      out.push('<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" fill="#dfe3e8" stroke="#2b3440" stroke-width="3"/>');
      for (var c = 1; c < f.cols; c++) out.push('<line x1="' + (x + c * sq) + '" y1="' + y + '" x2="' + (x + c * sq) + '" y2="' + (y + h) + '" stroke="#2b3440" stroke-width="2.4"/>');
      for (var rw = 1; rw < f.rows; rw++) out.push('<line x1="' + x + '" y1="' + (y + rw * sq) + '" x2="' + (x + w) + '" y2="' + (y + rw * sq) + '" stroke="#2b3440" stroke-width="2.4"/>');
      x += w + gap;
    }
    return svgWrap(W, H, out.join(''), v.alt);
  }
  // 색 테이프를 일정하게 겹쳐 붙인 그림 (p105 56번)
  function svgTapeOverlap(v) {
    var tape = Number(v.tape) || 50, ov = Number(v.overlap) || 2, n = Number(v.count) || 3;
    var s = Number(v.scale) || 4.2;
    var total = tape * n - ov * (n - 1);
    var x0 = 24, barY = 58, barH = 32;
    var W = Math.ceil(x0 * 2 + total * s);
    var H = 132;
    function X(cm2) { return x0 + cm2 * s; }
    var out = [];
    out.push('<rect x="' + r1(X(0)) + '" y="' + barY + '" width="' + r1(total * s) + '" height="' + barH + '" fill="#ffffff" stroke="#2b3440" stroke-width="2.2"/>');
    for (var i = 1; i < n; i++) {
      var a = i * (tape - ov), b = a + ov;
      out.push('<rect x="' + r1(X(a)) + '" y="' + barY + '" width="' + r1((b - a) * s) + '" height="' + barH + '" fill="#ccd3db" stroke="#2b3440" stroke-width="1.6"/>');
    }
    var bx = X(0), ex = X(tape), mx = (bx + ex) / 2;
    out.push('<path d="M ' + r1(bx) + ' ' + (barY - 2) + ' Q ' + r1(mx) + ' ' + (barY - 40) + ' ' + r1(ex) + ' ' + (barY - 2) + '" fill="none" stroke="#2b3440" stroke-width="1.8"/>');
    out.push(svgText(mx, barY - 22, (v.labels && v.labels.tape) || '50cm', 22, { halo: true }));
    var oa = X(tape - ov), ob = X(tape), om = (oa + ob) / 2;
    out.push('<path d="M ' + r1(oa) + ' ' + (barY + barH + 2) + ' v7 H ' + r1(ob) + ' v-7" fill="none" stroke="#2b3440" stroke-width="1.6"/>');
    out.push(svgText(om, barY + barH + 32, (v.labels && v.labels.overlap) || '2cm', 22, { halo: true }));
    return svgWrap(W, H, out.join(''), v.alt);
  }
  // 두 종류 색 테이프를 번갈아 이어 붙인 그림 (p105 57번)
  function svgTapeAlternate(v) {
    var s = Number(v.scale) || 26;
    var blocks = v.blocks || [5, 2, 5, 2, 5];
    var h = (Number(v.height) || 3) * s;
    var x0 = 88, y0 = 30;
    var widths = blocks.map(function (b) { return b * s; });
    var totalW = 0;
    widths.forEach(function (w) { totalW += w; });
    var more = v.more !== false;
    var W = Math.ceil(x0 + totalW + (more ? 46 : 0) + 16);
    var H = Math.ceil(y0 + h + 52);
    var out = [], x = x0;
    widths.forEach(function (w) {
      out.push('<rect x="' + r1(x) + '" y="' + y0 + '" width="' + r1(w) + '" height="' + h + '" fill="#d6dae0" stroke="#374151" stroke-width="1.8"/>');
      x += w;
    });
    if (more) out.push(svgText(x + 16, y0 + h / 2 + 10, '…', 30, { weight: 700 }));
    var ym = y0 + h / 2;
    out.push('<path d="M ' + x0 + ' ' + y0 + ' C ' + (x0 - 22) + ' ' + (y0 + 10) + ' ' + (x0 - 22) + ' ' + (y0 + h - 10) + ' ' + x0 + ' ' + (y0 + h) + '" fill="none" stroke="#2b3440" stroke-width="1.8"/>');
    out.push(svgText(x0 - 30, ym + 8, (v.labels && v.labels.height) || '3cm', 22, { anchor: 'end' }));
    var by = y0 + h + 4;
    if (widths.length) {
      out.push('<path d="M ' + x0 + ' ' + by + ' v6 H ' + r1(x0 + widths[0]) + ' v-6" fill="none" stroke="#2b3440" stroke-width="1.6"/>');
      out.push(svgText(x0 + widths[0] / 2, by + 30, (v.labels && v.labels.wide) || '5cm', 22));
    }
    if (widths.length > 1) {
      out.push('<path d="M ' + r1(x0 + widths[0]) + ' ' + by + ' v6 H ' + r1(x0 + widths[0] + widths[1]) + ' v-6" fill="none" stroke="#2b3440" stroke-width="1.6"/>');
      out.push(svgText(x0 + widths[0] + widths[1] / 2, by + 30, (v.labels && v.labels.narrow) || '2cm', 22));
    }
    return svgWrap(W, H, out.join(''), v.alt);
  }
  // |11 ★ / 4 11| 같은 2×2 세로줄 행렬 기호 (p102 34번)
  function svgMatrixNotation(v) {
    var size = 26, W = 600, H = 146;
    var colW = 66, rowH = 28, barH = 62, rr = 13;
    function matrix(x0, yc, cells) {
      var c1 = x0 + colW * 0.5, c2 = x0 + colW * 1.5, right = x0 + colW * 2;
      var s = '<line x1="' + x0 + '" y1="' + (yc - barH / 2) + '" x2="' + x0 + '" y2="' + (yc + barH / 2) + '" stroke="#1f2937" stroke-width="2.6" stroke-linecap="round"/>' +
              '<line x1="' + right + '" y1="' + (yc - barH / 2) + '" x2="' + right + '" y2="' + (yc + barH / 2) + '" stroke="#1f2937" stroke-width="2.6" stroke-linecap="round"/>';
      var pos = [[c1, yc - rowH / 2], [c2, yc - rowH / 2], [c1, yc + rowH / 2], [c2, yc + rowH / 2]];
      for (var k = 0; k < 4; k++) {
        var ch = String(cells[k] == null ? '' : cells[k]);
        if (CIRCLE_HANGUL[ch] || CIRCLE_LATIN[ch]) s += svgCircleChar(pos[k][0], pos[k][1], rr, ch);
        else s += svgText(pos[k][0], pos[k][1] + size * 0.36, ch, size, { weight: 600 });
      }
      return s;
    }
    function line(yc, spec) {
      var x0 = 46;
      var s = matrix(x0, yc, spec.cells || []);
      s += svgMathRun(String(spec.rhs || ''), x0 + colW * 2 + 26, yc, size, rr).svg;
      return s;
    }
    var out = [line(36, v.example || {}), line(110, v.rule || {})];
    return svgWrap(W, H, out.join(''), v.alt);
  }
  // 식 아래 계산 순서 화살표 + 빈 네모/기호 (p099 8·9번)
  function svgStepArrows(v) {
    var size = 30;
    var tokens = v.tokens || [];
    var widths = tokens.map(function (tk) { return strW(String(tk.t), size); });
    var total = 0;
    widths.forEach(function (w) { total += w; });
    var W = Math.max(520, Math.ceil(total + 80));
    var x = Math.round((W - total) / 2);
    var baseY = 44, isBox = v.shape === 'box';
    var H = isBox ? 154 : 146;
    var out = [], arrows = [];
    tokens.forEach(function (tk, i) {
      var w = widths[i], cx = x + w / 2;
      if (tk.arrow) arrows.push({ cx: cx, label: tk.arrow === true ? '' : tk.arrow });
      out.push(svgText(cx, baseY, String(tk.t), size, { weight: 500 }));
      x += w;
    });
    arrows.forEach(function (a) {
      out.push('<line x1="' + r1(a.cx) + '" y1="' + (baseY + 56) + '" x2="' + r1(a.cx) + '" y2="' + (baseY + 18) + '" stroke="#1f2937" stroke-width="1.8"/>');
      out.push('<path d="M ' + r1(a.cx) + ' ' + (baseY + 10) + ' l -5.5 12 h 11 z" fill="#1f2937"/>');
      if (isBox) out.push('<rect x="' + r1(a.cx - 21) + '" y="' + (baseY + 56) + '" width="42" height="42" rx="2" fill="#ffffff" stroke="#2b3440" stroke-width="2"/>');
      else out.push(svgCircleChar(a.cx, baseY + 74, 17, a.label));
    });
    return svgWrap(W, H, out.join(''), v.alt);
  }
  // 왼쪽 식 카드와 오른쪽 수 카드 선 잇기 배치 (p100 12번) — 정답 선은 그리지 않는다
  function svgMatchCards(v) {
    var left = v.left || [], right = v.right || [];
    var size = 24, rowH = 46, gapY = 18, padY = 12, W = 560;
    var rows = Math.max(left.length, right.length);
    var H = padY * 2 + rows * rowH + (rows - 1) * gapY;
    var maxw = 0;
    left.forEach(function (s) { maxw = Math.max(maxw, strW(String(s), size)); });
    var lw = Math.ceil(maxw + 30), rw = 96;
    var lx = 12, rx = W - 12 - rw;
    var out = [];
    for (var i = 0; i < rows; i++) {
      var y = padY + i * (rowH + gapY);
      if (left[i] != null) {
        out.push('<rect x="' + lx + '" y="' + y + '" width="' + lw + '" height="' + rowH + '" rx="14" fill="#ffffff" stroke="#4b5563" stroke-width="2"/>');
        out.push(svgText(lx + lw / 2, y + rowH / 2 + 8.5, String(left[i]), size, { weight: 500 }));
      }
      if (right[i] != null) {
        out.push('<rect x="' + rx + '" y="' + y + '" width="' + rw + '" height="' + rowH + '" rx="14" fill="#ffffff" stroke="#4b5563" stroke-width="2"/>');
        out.push(svgText(rx + rw / 2, y + rowH / 2 + 8.5, String(right[i]), size, { weight: 600 }));
      }
    }
    return svgWrap(W, H, out.join(''), v.alt);
  }

  function visualHTML(pr) {
    var v = pr.visual;
    var fallback = pr.diagram ? '<p class="p-diagram"><b>그림</b> ' + esc(pr.diagram) + '</p>' : '';
    if (!v) return fallback;
    var svg = '';
    switch (v.type) {
      case 'square-pattern': svg = svgSquarePattern(v); break;
      case 'tape-overlap': svg = svgTapeOverlap(v); break;
      case 'tape-alternate': svg = svgTapeAlternate(v); break;
      case 'matrix-notation': svg = svgMatrixNotation(v); break;
      case 'step-arrows': svg = svgStepArrows(v); break;
      case 'match-cards': svg = svgMatchCards(v); break;
      default: svg = ''; break;
    }
    if (!svg) return fallback;
    var fig = '<figure class="vis">' + svg + '</figure>';
    if (v.title) return bokiBoxHTML(v.title, fig);
    return fig;
  }

  function problemHTML(pr, seq) {
    var out = '<section class="problem" data-no="' + esc(pr.no) + '">';
    out += '<div class="p-head"><span class="p-no">' + esc(pr.no) + '</span>';
    if (pr.badge) out += '<span class="p-badge">' + esc(pr.badge) + '</span>';
    out += '</div>';
    if (pr.stem) out += '<p class="p-stem">' + rich(pr.stem) + '</p>';
    if (pr.boxLines && pr.boxLines.length) {
      var bl = pr.boxLines.map(function (l) { return '<p>' + rich(l) + '</p>'; }).join('');
      out += pr.boxTitle ? bokiBoxHTML(pr.boxTitle, '<div class="p-box-inner">' + bl + '</div>') : '<div class="p-box">' + bl + '</div>';
    }
    out += visualHTML(pr);
    if (pr.expr) {
      out += '<div class="p-expr">' + String(pr.expr).split('\n').map(function (l) { return '<span class="line">' + rich(l) + '</span>'; }).join('') + '</div>';
    }
    if (pr.lines && pr.lines.length) {
      out += '<div class="p-expr two">' + pr.lines.map(function (l) { return '<span class="line">' + (pr.bullets ? '<i class="dot">•</i>' : '') + rich(l) + '</span>'; }).join('') + '</div>';
    }
    if (pr.cards && pr.cards.length) {
      out += '<div class="p-cards">' + pr.cards.map(function (c) { return '<span class="card">' + esc(c) + '</span>'; }).join('') + '</div>';
    }
    var skipLists = !!(pr.visual && pr.visual.type === 'match-cards');
    var choicesHtml = '';
    if (!skipLists && pr.choices && pr.choices.length) {
      var sym = pr.choices.every(function (c) { return /^[ㄱ-ㅎ]\s/.test(c); });
      choicesHtml = '<ol class="p-choices' + (pr.choicesCols === 2 ? ' cols2' : '') + '">' + pr.choices.map(function (c, i) {
        if (sym) {
          var m = /^([ㄱ-ㅎ])\s+(.*)$/.exec(c);
          return '<li><span class="lab-inl">' + esc(m[1]) + '</span><span>' + rich(m[2]) + '</span></li>';
        }
        return '<li><span class="num">' + (CIRCLED[i] || (i + 1) + '.') + '</span><span>' + rich(c) + '</span></li>';
      }).join('') + '</ol>';
      if (pr.choicesBox) choicesHtml = bokiBoxHTML('', choicesHtml);
    }
    var itemsHtml = '';
    if (!skipLists && pr.items && pr.items.length) {
      itemsHtml = '<ul class="p-items' + (pr.itemsLayout === 'row' ? ' row' : '') + '">' + pr.items.map(function (it) {
        var lab = (it.label && it.label !== '왼쪽') ? '<span class="lab">' + rich(it.label) + '</span>' : '';
        return '<li>' + lab + '<span>' + rich(it.text || '') + '</span></li>';
      }).join('') + '</ul>';
      if (pr.itemsBox) itemsHtml = bokiBoxHTML('', itemsHtml);
    }
    // 이어 긋기 문제는 왼쪽 식을 먼저, 나머지는 보기를 먼저 보여 준다
    if (pr.kind === 'match') out += itemsHtml + choicesHtml; else out += choicesHtml + itemsHtml;
    out += '<div class="ans-row"><button type="button" class="ans-toggle" aria-expanded="false">정답 · 풀이 보기</button>' +
           '<div class="answer" hidden>' + answerBlockHTML(pr) + '</div></div>';
    out += '</section>';
    return out;
  }

  function buildTextSheet(pg) {
    var sheet = document.createElement('article');
    sheet.className = 'sheet text-sheet';
    sheet.dataset.page = pg.page;
    var head = '<header class="tx-head"><span class="tx-page">' + pg.page + '</span>' +
      '<span class="tx-sec">' + esc((pg.sections || []).join(' · ') || pg.unit || '') + '</span>' +
      '<button type="button" class="tx-allbtn">이 쪽 정답 모두 보기</button></header>';
    var note = pg.note ? '<p class="tx-note">' + esc(pg.note) + '</p>' : '';
    var body = '';
    if (!pg.problems || !pg.problems.length) {
      body = '<div class="empty-gap">이 쪽에는 실을 문제가 없습니다. (빈 면)</div>';
    } else {
      body = pg.problems.map(problemHTML).join('');
    }
    sheet.innerHTML = head + note + body;
    return sheet;
  }

  function initSheet(sheet, pg) {
    var img = sheet.querySelector('img.page-img');
    var canvas = sheet.querySelector('canvas.ink');
    function setup() {
      if (img.naturalWidth && (canvas.width !== img.naturalWidth || canvas.height !== img.naturalHeight)) {
        canvas.width = img.naturalWidth;
        canvas.height = img.naturalHeight;
      }
      drawSheetInk(sheet);
    }
    if (img.complete && img.naturalWidth) setup();
    else img.addEventListener('load', setup, { once: true });
    bindCanvas(sheet, pg.page);
  }

  function renderBook() {
    var book = $('#book');
    var pages = state.data.pages;
    var cur = pages[state.idx];
    var list = [cur];
    if (state.spread && pages[state.idx + 1]) list.push(pages[state.idx + 1]);

    book.className = 'book' + (list.length > 1 ? ' spread' : '');
    if (!state.activePage || !list.some(function (p) { return p.page === state.activePage; })) {
      state.activePage = cur.page;
    }
    book.innerHTML = '';

    list.forEach(function (pg) {
      var wrap = document.createElement('div');
      wrap.className = 'sheet-wrap';
      wrap.dataset.page = pg.page;
      if (list.length > 1 && pg.page === state.activePage) wrap.classList.add('is-target');

      var label = document.createElement('div');
      label.className = 'sheet-label';
      label.innerHTML = '<b>' + pg.page + '쪽</b><span>' + esc((pg.sections || []).join(' · ')) + '</span>';
      wrap.appendChild(label);

      if (state.viewMode === 'image') {
        var sheet = document.createElement('div');
        sheet.className = 'sheet';
        sheet.dataset.page = pg.page;
        var img = document.createElement('img');
        img.className = 'page-img';
        img.src = pg.file;
        img.alt = '초 5-1 일품 ' + pg.page + '쪽';
        img.draggable = false;
        img.decoding = 'async';
        var canvas = document.createElement('canvas');
        canvas.className = 'ink';
        canvas.dataset.page = pg.page;
        canvas.setAttribute('aria-hidden', 'true');
        sheet.appendChild(img);
        sheet.appendChild(canvas);
        wrap.appendChild(sheet);
        book.appendChild(wrap);
        initSheet(sheet, pg);
      } else {
        var tsheet = buildTextSheet(pg);
        wrap.appendChild(tsheet);
        book.appendChild(wrap);
      }
    });

    // 쪽 넘김 모션 한 번
    book.classList.remove('turning');
    void book.offsetWidth;
    book.classList.add('turning');
    setTimeout(function () { book.classList.remove('turning'); }, 240);

    // 본문이 없거나 짧아도 무대가 넓게 보이도록
    $('#pageNote').hidden = true;
    updatePenTarget();
    updateToolButtons();
  }

  /* ───────────── 머리글·칩 ───────────── */
  function buildChips() {
    var chips = $('#chips');
    chips.innerHTML = '';
    state.data.pages.forEach(function (pg, i) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'chip';
      b.dataset.page = pg.page;
      b.textContent = String(pg.page);
      b.title = pg.page + '쪽 · ' + ((pg.sections || []).join(' · ') || '');
      b.addEventListener('click', function () { goToIndex(i); });
      chips.appendChild(b);
    });
  }
  function updateChips() {
    var chips = $('#chips');
    var step = state.spread && window.innerWidth >= SPREAD_MIN ? 1 : 0;
    $$('.chip', chips).forEach(function (c, i) {
      c.classList.toggle('is-active', i === state.idx);
      c.classList.toggle('pair', i === state.idx + step && step === 1 && i < state.data.pages.length);
      c.classList.toggle('has-ink', hasInk(state.data.pages[i].page));
    });
    var cur = chips.children[state.idx];
    if (cur) {
      var cr = cur.getBoundingClientRect(), hr = chips.getBoundingClientRect();
      if (cr.left < hr.left + 8 || cr.right > hr.right - 8) {
        chips.scrollTo({ left: chips.scrollLeft + (cr.left - hr.left) - hr.width / 2 + cr.width / 2, behavior: 'smooth' });
      }
    }
  }
  function refreshInkMarkers(pageNo) {
    var i = pageIndex(pageNo);
    var chip = $('#chips').children[i];
    if (chip) chip.classList.toggle('has-ink', hasInk(pageNo));
    var th = $('#grid').querySelector('[data-page="' + pageNo + '"]');
    if (th) th.querySelector('.t-ink').hidden = !hasInk(pageNo);
  }
  function updateHeader() {
    var cur = state.data.pages[state.idx];
    var parts = [];
    if (cur.unit) parts.push(cur.unit);
    if (cur.sections && cur.sections.length) parts.push(cur.sections.join(' · '));
    $('#sectionName').textContent = parts.join(' › ') || '';
    $('#prevBtn').disabled = state.idx <= 0;
    var step = state.spread && window.innerWidth >= SPREAD_MIN ? 2 : 1;
    $('#nextBtn').disabled = state.idx + step > state.data.pages.length - 1;
    document.title = cur.page + '쪽 · 초 5-1 일품';
  }
  function updatePenTarget() {
    var el = $('#penTarget');
    if (!el) return;
    if (state.viewMode === 'text') {
      el.textContent = '텍스트 보기 · 필기는 위의 🖼️ 이미지 보기에서 할 수 있어요';
    } else if (state.penMode) {
      el.textContent = '펜 모드 · 필기 대상 ' + state.activePage + '쪽';
    } else {
      el.textContent = '보기 모드(스크롤·스와이프) · 필기 대상 ' + state.activePage + '쪽';
    }
  }
  function setActivePage(pageNo) {
    if (state.activePage === pageNo) return;
    state.activePage = pageNo;
    $$('.sheet-wrap').forEach(function (w) {
      w.classList.toggle('is-target', $$('.sheet-wrap').length > 1 && Number(w.dataset.page) === pageNo);
    });
    updatePenTarget();
  }

  /* ───────────── 이동 ───────────── */
  function goToIndex(i, opts) {
    opts = opts || {};
    var len = state.data.pages.length;
    i = Math.max(0, Math.min(len - 1, i));
    state.idx = i;
    state.activePage = state.data.pages[i].page;
    try { localStorage.setItem(lastKey(), String(state.activePage)); } catch (e) { /* noop */ }
    renderBook();
    updateHeader();
    updateChips();
    if (opts.scroll !== false) window.scrollTo({ top: 0, behavior: 'auto' });
  }
  function stepSize() { return (state.spread && window.innerWidth >= SPREAD_MIN) ? 2 : 1; }
  function next() { if (state.idx + stepSize() <= state.data.pages.length - 1) goToIndex(state.idx + stepSize()); }
  function prev() { if (state.idx - stepSize() >= 0) goToIndex(state.idx - stepSize()); }

  /* ───────────── 보기 방식 ───────────── */
  function setViewMode(mode) {
    if (state.viewMode === mode) return;
    state.viewMode = mode;
    if (mode === 'text' && state.penMode) setPenMode(false);
    $('#modeImage').classList.toggle('is-active', mode === 'image');
    $('#modeText').classList.toggle('is-active', mode === 'text');
    $('#modeImage').setAttribute('aria-pressed', mode === 'image');
    $('#modeText').setAttribute('aria-pressed', mode === 'text');
    $('#toolbar').classList.toggle('in-text', mode === 'text');
    renderBook();
    updateChips();
  }
  function setSpread(on) {
    if (on && window.innerWidth < SPREAD_MIN) { toast('두 쪽 펼침은 화면이 넓을 때(900px 이상) 쓸 수 있어요'); return; }
    state.spread = !!on;
    // 펼침에서 짝이 될 수 있도록 왼쪽(홀수 번째) 쪽으로 맞춘다
    if (state.spread && state.idx % 2 === 1 && state.idx > 0) state.idx -= 1;
    $('#btnSpread').setAttribute('aria-pressed', String(state.spread));
    $('#spreadLabel').textContent = state.spread ? '2쪽 펼침' : '한 쪽';
    $('#book').classList.toggle('spread', state.spread);
    goToIndex(state.idx, { scroll: false });
    updateChips();
  }

  /* ───────────── 펜 도구 ───────────── */
  function updateToolButtons() {
    $('#toolView').classList.toggle('is-active', !state.penMode);
    $('#toolPen').classList.toggle('is-active', state.penMode && state.tool === 'pen');
    $('#toolHl').classList.toggle('is-active', state.penMode && state.tool === 'highlighter');
    $('#toolEr').classList.toggle('is-active', state.penMode && state.tool === 'eraser');
    $$('.swatch').forEach(function (b) { b.classList.toggle('is-active', b.dataset.color === state.color); });
    $$('.wbtn').forEach(function (b) { b.classList.toggle('is-active', Number(b.dataset.width) === state.width); });
    var hideBtn = $('#btnHideInk');
    hideBtn.setAttribute('aria-pressed', String(state.inkHidden));
    hideBtn.innerHTML = state.inkHidden
      ? '👁 <span class="lbl-full">필기 보이기</span><span class="lbl-short">보이기</span>'
      : '👁 <span class="lbl-full">필기 숨기기</span><span class="lbl-short">숨기기</span>';
  }
  function setPenMode(on) {
    if (on && state.viewMode === 'text') {
      setViewMode('image');
    }
    state.penMode = !!on;
    document.body.classList.toggle('pen-on', state.penMode);
    if (state.penMode && state.viewMode === 'image') {
      // 펜 모드에서는 쪽이 화면 안에 들어오도록 도구막대 높이만큼 여유를 준다
      syncHeights();
    }
    updateToolButtons();
    updatePenTarget();
  }
  function chooseTool(tool) {
    var goesImage = state.viewMode === 'text';
    if (goesImage) setViewMode('image');
    state.tool = tool;
    if (goesImage) {
      // setViewMode가 펜 모드를 꺼 두므로 다시 켠다
      state.penMode = true;
      document.body.classList.add('pen-on');
      updateToolButtons(); updatePenTarget();
    } else {
      setPenMode(true);
    }
  }
  function undo() {
    var pageNo = state.activePage;
    var rec = loadInk(pageNo);
    var op = rec.history.pop();
    if (!op) { toast('되돌릴 필기가 없어요'); return; }
    if (op.type === 'add') {
      var idx = rec.strokes.indexOf(op.stroke);
      if (idx >= 0) rec.strokes.splice(idx, 1); else rec.strokes.pop();
    } else if (op.type === 'remove') {
      rec.strokes.splice(Math.min(op.index, rec.strokes.length), 0, op.stroke);
    } else if (op.type === 'clear') {
      rec.strokes = op.strokes.slice();
    }
    saveInk(pageNo);
    redrawAll();
  }
  var CLEAR_LABEL_HTML = '🧹 <span class="lbl-full">이 쪽 지우기</span><span class="lbl-short">지우기</span>';
  function clearActivePage() {
    var pageNo = state.activePage;
    var rec = loadInk(pageNo);
    if (!rec.strokes.length) { toast('이 쪽에는 지울 필기가 없어요'); return; }
    var now = Date.now();
    var btn = $('#btnClear');
    if (now > clearArmedUntil) {
      clearArmedUntil = now + 2600;
      btn.textContent = '한 번 더 누르면 지워요';
      setTimeout(function () { btn.innerHTML = CLEAR_LABEL_HTML; clearArmedUntil = 0; }, 2600);
      return;
    }
    clearArmedUntil = 0;
    btn.innerHTML = CLEAR_LABEL_HTML;
    rec.history.push({ type: 'clear', strokes: rec.strokes.slice() });
    rec.strokes = [];
    saveInk(pageNo);
    redrawAll();
    toast(pageNo + '쪽 필기를 지웠어요 (되돌리기 가능)');
  }
  function toggleInkHidden() {
    state.inkHidden = !state.inkHidden;
    document.body.classList.toggle('ink-hidden', state.inkHidden);
    try { localStorage.setItem(HIDE_KEY, state.inkHidden ? '1' : '0'); } catch (e) { /* noop */ }
    updateToolButtons();
  }
  function downloadComposite(pageNo) {
    var pg = pageByNo(pageNo);
    if (!pg || state.viewMode !== 'image') { toast('이미지 보기에서 저장할 수 있어요'); return; }
    var img = new Image();
    img.onload = function () {
      try {
        var c = document.createElement('canvas');
        c.width = img.naturalWidth; c.height = img.naturalHeight;
        var ctx = c.getContext('2d');
        ctx.drawImage(img, 0, 0);
        var rec = loadInk(pageNo);
        for (var i = 0; i < rec.strokes.length; i++) drawStroke(ctx, rec.strokes[i], c.width, c.height);
        c.toBlob(function (blob) {
          if (!blob) { toast('이미지를 만들지 못했어요'); return; }
          var url = URL.createObjectURL(blob);
          var a = document.createElement('a');
          a.href = url;
          a.download = 'ilpum-5-1_p' + pad3(pageNo) + '_ink.png';
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(function () { URL.revokeObjectURL(url); }, 3000);
          toast(pageNo + '쪽 필기 합본 이미지를 내려받았어요');
        }, 'image/png');
      } catch (err) {
        toast('이 환경에서는 합본 저장이 막혀 있어요');
      }
    };
    img.onerror = function () { toast('쪽 이미지를 불러오지 못했어요'); };
    img.src = pg.file;
  }

  /* ───────────── 목차 서랍 ───────────── */
  function buildGrid() {
    var grid = $('#grid');
    grid.innerHTML = '';
    state.data.pages.forEach(function (pg, i) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'thumb';
      b.dataset.page = pg.page;
      b.innerHTML = '<img loading="lazy" src="' + esc(pg.file) + '" alt="' + pg.page + '쪽 미리보기">' +
        '<span class="t-info"><span class="t-page">' + pg.page + '쪽</span>' +
        '<span class="t-sec">' + esc((pg.sections || []).join(' · ')) + '</span>' +
        '<span class="t-ink"' + (hasInk(pg.page) ? '' : ' hidden') + '>● 필기 있음</span></span>';
      b.addEventListener('click', function () { closeDrawer(); goToIndex(i); });
      grid.appendChild(b);
    });
    $('#drawerCount').textContent = state.data.pages.length + '쪽 수록';
  }
  function openDrawer() {
    $('#drawer').hidden = false;
    $$('#grid .thumb').forEach(function (t, i) { t.classList.toggle('is-active', i === state.idx); });
    var act = $('#grid .thumb.is-active');
    if (act) act.scrollIntoView({ block: 'nearest' });
  }
  function closeDrawer() { $('#drawer').hidden = true; }

  /* ───────────── 높이 동기화 ───────────── */
  function syncHeights() {
    var top = $('.topbar').offsetHeight;
    var tb = $('#toolbar').offsetHeight;
    document.documentElement.style.setProperty('--bar-h', top + 'px');
    document.documentElement.style.setProperty('--tb-h', tb + 'px');
  }

  /* ───────────── 이벤트 연결 ───────────── */
  function bindUI() {
    $('#prevBtn').addEventListener('click', prev);
    $('#nextBtn').addEventListener('click', next);
    $('#modeImage').addEventListener('click', function () { setViewMode('image'); });
    $('#modeText').addEventListener('click', function () { setViewMode('text'); });
    $('#btnSpread').addEventListener('click', function () { setSpread(!state.spread); });
    $('#btnGrid').addEventListener('click', openDrawer);

    $('#jumpForm').addEventListener('submit', function (e) {
      e.preventDefault();
      var input = $('#jumpInput');
      var n = parseInt(input.value, 10);
      if (!n) { toast('쪽수를 입력해 주세요'); return; }
      var i = pageIndex(n);
      if (i < 0) {
        toast(n + '쪽은 아직 없어요. 수록된 쪽: ' + rangeText() + '쪽');
        return;
      }
      input.value = '';
      input.blur();
      goToIndex(i);
    });

    // 필기 도구
    $('#toolView').addEventListener('click', function () { setPenMode(false); });
    $('#toolPen').addEventListener('click', function () { chooseTool('pen'); });
    $('#toolHl').addEventListener('click', function () { chooseTool('highlighter'); });
    $('#toolEr').addEventListener('click', function () { chooseTool('eraser'); });
    $$('.swatch').forEach(function (b) {
      b.addEventListener('click', function () {
        state.color = b.dataset.color;
        if (state.tool === 'eraser') state.tool = 'pen';
        if (!state.penMode) chooseTool(state.tool);
        updateToolButtons();
      });
    });
    $$('.wbtn').forEach(function (b) {
      b.addEventListener('click', function () {
        state.width = Number(b.dataset.width);
        updateToolButtons();
      });
    });
    $('#btnUndo').addEventListener('click', undo);
    $('#btnClear').addEventListener('click', clearActivePage);
    $('#btnHideInk').addEventListener('click', toggleInkHidden);
    $('#btnSave').addEventListener('click', function () { downloadComposite(state.activePage); });

    // 서랍
    $('#drawer').addEventListener('click', function (e) {
      if (e.target.closest('[data-close]')) closeDrawer();
    });

    // 텍스트 보기의 정답 토글 (위임)
    $('#book').addEventListener('click', function (e) {
      var btn = e.target.closest('.ans-toggle');
      if (btn) {
        var ans = btn.parentNode.querySelector('.answer');
        var open = btn.getAttribute('aria-expanded') === 'true';
        btn.setAttribute('aria-expanded', String(!open));
        btn.textContent = open ? '정답 · 풀이 보기' : '정답 숨기기';
        ans.hidden = open;
        return;
      }
      var all = e.target.closest('.tx-allbtn');
      if (all) {
        var sheet = all.closest('.text-sheet');
        var toggles = $$('.ans-toggle', sheet);
        var anyClosed = toggles.some(function (t) { return t.getAttribute('aria-expanded') !== 'true'; });
        toggles.forEach(function (t) {
          var ans = t.parentNode.querySelector('.answer');
          t.setAttribute('aria-expanded', String(anyClosed));
          t.textContent = anyClosed ? '정답 숨기기' : '정답 · 풀이 보기';
          ans.hidden = !anyClosed;
        });
        all.textContent = anyClosed ? '이 쪽 정답 모두 숨기기' : '이 쪽 정답 모두 보기';
        return;
      }
    });

    // 키보드 좌우 화살표
    window.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        if (!$('#drawer').hidden) { closeDrawer(); return; }
        if (state.penMode) { setPenMode(false); return; }
      }
      var t = e.target;
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)) return;
      if (e.key === 'ArrowRight') { e.preventDefault(); next(); }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); prev(); }
    });

    // 터치 스와이프 (펜 모드가 아닐 때만)
    var tStart = null;
    $('#book').addEventListener('touchstart', function (e) {
      if (state.penMode || e.touches.length !== 1) { tStart = null; return; }
      var t = e.touches[0];
      tStart = { x: t.clientX, y: t.clientY };
    }, { passive: true });
    $('#book').addEventListener('touchend', function (e) {
      if (!tStart || state.penMode) return;
      var t = e.changedTouches[0];
      var dx = t.clientX - tStart.x, dy = t.clientY - tStart.y;
      tStart = null;
      if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.4) {
        if (dx < 0) next(); else prev();
      }
    }, { passive: true });

    // 화면 크기 변화
    window.addEventListener('resize', function () {
      if (window.innerWidth < SPREAD_MIN && state.spread) {
        state.spread = false;
        $('#btnSpread').setAttribute('aria-pressed', 'false');
        $('#spreadLabel').textContent = '한 쪽';
        goToIndex(state.idx, { scroll: false });
      }
      syncHeights();
      updateHeader();
    });
    if (window.ResizeObserver) {
      var ro = new ResizeObserver(function () { syncHeights(); });
      ro.observe($('.topbar'));
      ro.observe($('#toolbar'));
    }
    window.addEventListener('load', syncHeights);
  }

  /* ───────────── 시작 ───────────── */
  function showLoadError(err) {
    $('#book').innerHTML = '<div class="empty-gap"><p><strong>쪽 정보를 불러오지 못했어요.</strong></p><p>' +
      esc(String(err && err.message || err)) + '</p><p>잠시 뒤 다시 열거나 새로고침해 주세요.</p></div>';
    $('#sectionName').textContent = '불러오기 실패';
  }

  function init() {
    fetch('pages.json', { cache: 'no-store' })
      .then(function (res) {
        if (!res.ok) throw new Error('pages.json HTTP ' + res.status);
        return res.json();
      })
      .then(function (data) {
        if (!data || !Array.isArray(data.pages) || !data.pages.length) throw new Error('pages.json에 쪽이 없습니다');
        state.data = data;
        buildChips();
        buildGrid();
        bindUI();

        try { state.inkHidden = localStorage.getItem(HIDE_KEY) === '1'; } catch (e) { /* noop */ }
        document.body.classList.toggle('ink-hidden', state.inkHidden);
        updateToolButtons();

        var startIdx = 0;
        try {
          var last = Number(localStorage.getItem(lastKey()));
          if (last) { var li = pageIndex(last); if (li >= 0) startIdx = li; }
        } catch (e) { /* noop */ }
        goToIndex(startIdx, { scroll: false });
        syncHeights();
        setTimeout(syncHeights, 60);
        setTimeout(syncHeights, 400);
      })
      .catch(function (err) {
        showLoadError(err);
      });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
