/* PDF 切割台 —— 前端交互 */

const $ = (s) => document.querySelector(s);
const PT2MM = 25.4 / 72;
const t = (key, vars) => (window.PPCutI18n ? window.PPCutI18n.t(key, vars) : key);
const currentLang = () => (window.PPCutI18n ? window.PPCutI18n.getLang() : 'zh-CN');

function applyI18n() {
  if (!window.PPCutI18n) return;
  document.documentElement.lang = t('htmlLang');
  document.title = t('pageTitle');
  document.body.dataset.dropText = t('dropOverlay');

  document.querySelectorAll('[data-i18n]').forEach((el) => {
    el.textContent = t(el.dataset.i18n);
  });
  document.querySelectorAll('[data-i18n-html]').forEach((el) => {
    el.innerHTML = t(el.dataset.i18nHtml);
  });
  document.querySelectorAll('[data-i18n-title]').forEach((el) => {
    el.title = t(el.dataset.i18nTitle);
  });

  const sel = $('#langSelect');
  if (sel) sel.value = currentLang();

  document.querySelectorAll('.thumb').forEach((el) => {
    const idx = Number(el.dataset.page);
    const img = el.querySelector('img');
    if (img) img.alt = t('thumbAlt', { n: idx + 1 });
    const chk = el.querySelector('.thumb-chk');
    if (chk) chk.title = t('thumbChkTitle');
  });

  if (state.doc) {
    syncSelectAllState();
    render();
    updateStatus();
  }
}

async function initI18n() {
  if (!window.PPCutI18n) return;
  try {
    const res = await fetch('/api/prefs');
    if (res.ok) {
      const data = await res.json();
      if (data && data.lang) {
        window.PPCutI18n.setLang(data.lang);
      }
    }
  } catch (_) { /* ignore */ }
  applyI18n();
}

async function switchLang(lang) {
  if (!window.PPCutI18n) return;
  const chosen = window.PPCutI18n.setLang(lang);
  applyI18n();
  try {
    await fetch('/api/prefs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lang: chosen }),
    });
  } catch (_) { /* ignore */ }
}

const state = {
  doc: null,      // {id, name, isImage, pageCount, pages:[{w,h}]}
  page: 0,
  cuts: {},       // pageIndex -> { v:[], h:[], off:{} }
  chosen: new Set(), // 参与切割/导出的页（缩略图勾选）
  scale: 1,       // 显示像素 / 页面点
  selected: null, // {type:'v'|'h', idx}
  busy: false,
};

/* ------------------------------------------------------------ 小工具 */
let toastTimer = null;
function toast(msg, ms = 1800, isErr = false) {
  const el = $('#toast');
  el.textContent = msg;
  el.className = 'toast show' + (isErr ? ' err' : '');
  clearTimeout(toastTimer);
  if (ms > 0) {
    toastTimer = setTimeout(() => { el.className = 'toast'; }, ms);
  }
}

function getCut(i) {
  if (!state.cuts[i]) state.cuts[i] = { crop: null, v: [], h: [], off: {} };
  const c = state.cuts[i];
  if (!c.crop && state.doc && state.doc.pages[i]) {
    const p = state.doc.pages[i];
    c.crop = { x0: 0, y0: 0, x1: p.w, y1: p.h };
  }
  return c;
}

function pageInfo(i) { return state.doc.pages[i]; }

/* 原页完整区域（去白边后用于展示与提示） */
function frameOf(i) {
  const p = pageInfo(i);
  const c = state.cuts[i];
  return (state.doc.isImage || !c || !c.crop)
    ? { x0: 0, y0: 0, x1: p.w, y1: p.h }
    : c.crop;
}

function cellKey(x0, y0, x1, y1) {
  return [x0, y0, x1, y1].map((v) => v.toFixed(1)).join(',');
}

function isA4(mmW, mmH) {
  const near = (a, b) => Math.abs(a - b) <= 3;
  return (near(mmW, 210) && near(mmH, 297)) || (near(mmW, 297) && near(mmH, 210));
}

function sizeText(w, h) {
  if (state.doc.isImage) {
    return Math.round(w) + ' × ' + Math.round(h) + ' px';
  }
  const mmW = w * PT2MM, mmH = h * PT2MM;
  const tag = isA4(mmW, mmH) ? ' <span class="a4">A4 ✓</span>' : '';
  return mmW.toFixed(1) + ' × ' + mmH.toFixed(1) + ' mm' + tag;
}

function unitText(pt) {
  if (state.doc.isImage) return Math.round(pt) + 'px';
  return (pt * PT2MM).toFixed(1) + 'mm';
}

function gridOf(i) {
  const p = pageInfo(i);
  const c = getCut(i);
  const cr = c.crop || { x0: 0, y0: 0, x1: p.w, y1: p.h };
  const xs = [cr.x0, ...c.v.filter((x) => x > cr.x0 + 0.6 && x < cr.x1 - 0.6).sort((a, b) => a - b), cr.x1];
  const ys = [cr.y0, ...c.h.filter((y) => y > cr.y0 + 0.6 && y < cr.y1 - 0.6).sort((a, b) => a - b), cr.y1];
  return { xs, ys, crop: cr };
}

/* ------------------------------------------------------------ 打开文件 */
async function openFile(file) {
  if (!file || state.busy) return;
  const okExt = /\.(pdf|png|jpe?g|webp|bmp|tiff?)$/i.test(file.name);
  if (!okExt) return toast(t('openInvalidExt'), 2600, true);

  state.busy = true;
  toast(t('opening', { name: file.name }), 0);

  try {
    const res = await fetch('/api/open?name=' + encodeURIComponent(file.name), {
      method: 'POST',
      body: file,
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || t('openFail'));

    state.doc = Object.assign({}, data, { id: data.doc });
    state.page = 0;
    state.cuts = {};
    state.chosen = new Set(Array.from({ length: data.pageCount }, (_, i) => i));
    state.selected = null;

    $('#welcome').classList.add('hidden');
    $('#workspace').classList.remove('hidden');
    $('#sidebarEmpty').classList.add('hidden');
    const btnClear = $('#btnClear');
    if (btnClear) btnClear.disabled = false;

    buildThumbs();
    showPage(0);
    if ($('#chkAuto').checked) {
      doAutoCut(Array.from(state.chosen).sort((a, b) => a - b));
    }

    const p = data.pages[0];
    const dims = data.isImage
      ? `${Math.round(p.w)} × ${Math.round(p.h)} px`
      : `${(p.w * PT2MM).toFixed(0)} × ${(p.h * PT2MM).toFixed(0)} mm`;
    toast(t('openedMsg', { name: data.name, count: data.pageCount, dims }), 2600);
  } catch (err) {
    toast(err.message || t('openFail'), 3000, true);
  } finally {
    state.busy = false;
  }
}

function clearDocument() {
  if (!state.doc || state.busy) return;
  const oldId = state.doc.id;
  state.doc = null;
  state.page = 0;
  state.cuts = {};
  state.chosen = new Set();
  state.selected = null;
  state.lastClick = null;

  $('#thumbs').innerHTML = '';
  $('#cellsLayer').innerHTML = '';
  $('#cropLayer').innerHTML = '';
  $('#linesLayer').innerHTML = '';
  $('#previewGrid').innerHTML = '';
  const img = $('#pageImg');
  if (img) {
    img.onerror = null;
    img.onload = null;
    img.removeAttribute('src');
  }
  hidePreviewError();
  $('#previewModal').classList.add('hidden');

  const allChk = $('#chkAllPages');
  if (allChk) {
    allChk.checked = true;
    allChk.indeterminate = false;
  }
  const cnt = $('#selCount');
  if (cnt) cnt.textContent = '';
  const wmSel = $('#watermarkMode');
  if (wmSel) wmSel.value = 'off';

  $('#workspace').classList.add('hidden');
  $('#welcome').classList.remove('hidden');
  $('#sidebarEmpty').classList.remove('hidden');
  const btnClear = $('#btnClear');
  if (btnClear) btnClear.disabled = true;

  updateStatus();
  toast(t('clearedMsg'), 1800);

  fetch('/api/close', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ doc: oldId }),
  }).catch(() => { /* ignore */ });
}

function buildThumbs() {
  const box = $('#thumbs');
  box.innerHTML = '';
  const n = state.doc.pageCount;
  const many = n > 1;

  for (let i = 0; i < n; i++) {
    const d = document.createElement('div');
    d.className = 'thumb';
    d.dataset.page = i;

    const img = document.createElement('img');
    img.loading = 'lazy';
    img.src = `/api/preview?doc=${state.doc.id}&page=${i}&w=190`;
    img.alt = t('thumbAlt', { n: i + 1 });
    d.appendChild(img);

    if (many) {
      const num = document.createElement('span');
      num.className = 'num';
      num.textContent = i + 1;
      d.appendChild(num);
    }

    const mark = document.createElement('span');
    mark.className = 'mark';
    d.appendChild(mark);

    const chk = document.createElement('input');
    chk.type = 'checkbox';
    chk.className = 'thumb-chk';
    chk.checked = state.chosen.has(i);
    chk.title = t('thumbChkTitle');
    d.classList.toggle('skip', !chk.checked);
    chk.addEventListener('pointerdown', (e) => e.stopPropagation());
    chk.addEventListener('click', (e) => e.stopPropagation());
    chk.addEventListener('change', (e) => {
      e.stopPropagation();
      if (chk.checked) state.chosen.add(i);
      else state.chosen.delete(i);
      d.classList.toggle('skip', !chk.checked);
      syncSelectAllState();
    });
    d.appendChild(chk);

    d.addEventListener('click', () => showPage(i));
    box.appendChild(d);
  }
  syncSelectAllState();
}

function syncSelectAllState() {
  if (!state.doc) return;
  const n = state.doc.pageCount;
  const all = $('#chkAllPages');
  if (all) {
    all.checked = state.chosen.size === n && n > 0;
    all.indeterminate = state.chosen.size > 0 && state.chosen.size < n;
  }
  const cnt = $('#selCount');
  if (cnt) cnt.textContent = t('selCount', { chosen: state.chosen.size, total: n });
}

function setAllChosen(on) {
  if (!state.doc) return;
  state.chosen = on
    ? new Set(Array.from({ length: state.doc.pageCount }, (_, i) => i))
    : new Set();
  document.querySelectorAll('.thumb').forEach((el) => {
    const i = Number(el.dataset.page);
    const c = el.querySelector('.thumb-chk');
    if (c) c.checked = on;
    el.classList.toggle('skip', !on);
  });
  syncSelectAllState();
}

function showPage(i) {
  if (!state.doc || i < 0 || i >= state.doc.pageCount) return;
  state.page = i;
  state.selected = null;

  document.querySelectorAll('.thumb').forEach((el) => {
    el.classList.toggle('active', Number(el.dataset.page) === i);
  });

  const p = pageInfo(i);
  const img = $('#pageImg');

  layout();
  const dpr = window.devicePixelRatio || 1;
  let pxW = Math.round(p.w * state.scale * dpr);
  if (!Number.isFinite(pxW) || pxW < 200) pxW = 1500;
  pxW = Math.min(2600, Math.max(300, pxW));
  loadPreview(i, pxW);

  render();
  updateStatus();
  updateThumbMarks();
}

function getWatermarkMode() {
  const el = $('#watermarkMode');
  return el ? el.value : 'off';
}

/* 预览图加载，带一次重试与失败提示 */
let previewRetry = 0;
function loadPreview(i, pxW) {
  const img = $('#pageImg');
  const wm = encodeURIComponent(getWatermarkMode());
  previewRetry = 0;
  img.onerror = () => {
    if (previewRetry++ === 0) {
      img.src = `/api/preview?doc=${state.doc.id}&page=${i}&w=1200&wm=${wm}&r=1`;
    } else {
      showPreviewError();
    }
  };
  img.onload = () => hidePreviewError();
  img.src = `/api/preview?doc=${state.doc.id}&page=${i}&w=${pxW}&wm=${wm}`;
}

function showPreviewError() {
  let el = document.getElementById('previewError');
  if (!el) {
    el = document.createElement('div');
    el.id = 'previewError';
    el.className = 'preview-error';
    $('#pageBox').appendChild(el);
  }
  el.innerHTML =
    `<div>${t('previewErrTitle')}</div>` +
    `<span>${t('previewErrHint')}</span>`;
  el.style.display = 'flex';
}

function hidePreviewError() {
  const el = document.getElementById('previewError');
  if (el) el.style.display = 'none';
}

/* ------------------------------------------------------------ 布局与标尺 */
function layout() {
  if (!state.doc) return;
  const p = pageInfo(state.page);
  const area = $('#scrollArea');
  const availW = Math.max(120, area.clientWidth - 92);
  const availH = Math.max(120, area.clientHeight - 82);

  let s = Math.min(availW / p.w, availH / p.h);
  s = Math.max(0.03, Math.min(s, 5));
  state.scale = s;

  const box = $('#pageBox');
  box.style.width = Math.round(p.w * s) + 'px';
  box.style.height = Math.round(p.h * s) + 'px';

  drawRulers(p, s);
}

function drawRulers(p, s) {
  const isImg = state.doc.isImage;
  const factor = isImg ? 1 : PT2MM;   // 点 -> 显示单位
  const pxPerUnit = s / factor;

  const box = $('#pageBox');
  const rh = $('#rulerH');
  const rv = $('#rulerV');
  const W = parseFloat(box.style.width) || 0;
  const H = parseFloat(box.style.height) || 0;

  rh.style.left = box.offsetLeft + 'px';
  rh.style.top = (box.offsetTop - 22) + 'px';
  rh.style.width = W + 'px';
  rh.style.height = '22px';

  rv.style.left = (box.offsetLeft - 22) + 'px';
  rv.style.top = box.offsetTop + 'px';
  rv.style.width = '22px';
  rv.style.height = H + 'px';

  const dpr = window.devicePixelRatio || 1;
  paintRuler(rh.querySelector('canvas'), W, 22, 'h', pxPerUnit, dpr);
  paintRuler(rv.querySelector('canvas'), 22, H, 'v', pxPerUnit, dpr);
}

function paintRuler(cv, w, h, dir, pxPerUnit, dpr) {
  if (w <= 0 || h <= 0) return;
  cv.width = Math.round(w * dpr);
  cv.height = Math.round(h * dpr);
  cv.style.width = w + 'px';
  cv.style.height = h + 'px';

  const ctx = cv.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  const len = dir === 'h' ? w : h;
  const steps = [1, 2, 5, 10, 20, 25, 50, 100, 200, 500];
  const step = steps.find((v) => v * pxPerUnit >= 46) || 500;

  ctx.font = '9px -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif';
  ctx.fillStyle = '#98a0ad';
  ctx.strokeStyle = '#c8ced8';
  ctx.lineWidth = 1;
  ctx.textBaseline = 'top';

  const total = len / pxPerUnit;
  for (let u = 0; u <= total + 0.0001; u += step) {
    const px = u * pxPerUnit;
    if (px > len) break;
    const rp = Math.round(px) + 0.5;
    if (dir === 'h') {
      ctx.beginPath(); ctx.moveTo(rp, h - 6); ctx.lineTo(rp, h); ctx.stroke();
      ctx.fillText(String(u), px + 2, 2);
    } else {
      ctx.beginPath(); ctx.moveTo(w - 6, rp); ctx.lineTo(w, rp); ctx.stroke();
      ctx.save();
      ctx.translate(3, px + 2);
      ctx.rotate(Math.PI / 2);
      ctx.fillText(String(u), 0, 0);
      ctx.restore();
    }
  }

  ctx.strokeStyle = '#dfe3ea';
  ctx.beginPath();
  if (dir === 'h') { ctx.moveTo(0, h - 0.5); ctx.lineTo(w, h - 0.5); }
  else { ctx.moveTo(w - 0.5, 0); ctx.lineTo(w - 0.5, h); }
  ctx.stroke();
}

/* ------------------------------------------------------------ 渲染 */
function render() {
  if (!state.doc) return;
  const p = pageInfo(state.page);
  const s = state.scale;
  const cut = getCut(state.page);
  const { xs, ys, crop } = gridOf(state.page);

  const cellsLayer = $('#cellsLayer');
  const cropLayer = $('#cropLayer');
  const linesLayer = $('#linesLayer');
  cellsLayer.innerHTML = '';
  cropLayer.innerHTML = '';
  linesLayer.innerHTML = '';

  /* 裁切框：四周变暗 + 虚线边 + 四条可拖拽的边 */
  const shadeRects = [
    [0, 0, p.w, crop.y0],
    [0, crop.y1, p.w, p.h],
    [0, crop.y0, crop.x0, crop.y1],
    [crop.x1, crop.y0, p.w, crop.y1],
  ];
  shadeRects.forEach(([a, b, c, d]) => {
    if (c - a <= 0.2 || d - b <= 0.2) return;
    const el = document.createElement('div');
    el.className = 'crop-shade';
    el.style.left = a * s + 'px';
    el.style.top = b * s + 'px';
    el.style.width = (c - a) * s + 'px';
    el.style.height = (d - b) * s + 'px';
    cropLayer.appendChild(el);
  });

  const cropBox = document.createElement('div');
  cropBox.className = 'crop-box';
  cropBox.style.left = crop.x0 * s + 'px';
  cropBox.style.top = crop.y0 * s + 'px';
  cropBox.style.width = (crop.x1 - crop.x0) * s + 'px';
  cropBox.style.height = (crop.y1 - crop.y0) * s + 'px';
  cropLayer.appendChild(cropBox);

  // 未去白边时淡化，避免干扰
  cropLayer.classList.toggle('idle', !cropActive(state.page));

  const edges = [
    ['top', 0, crop.y0 - 5, p.w, 10],
    ['bottom', 0, crop.y1 - 5, p.w, 10],
    ['left', crop.x0 - 5, 0, 10, p.h],
    ['right', crop.x1 - 5, 0, 10, p.h],
  ];
  edges.forEach(([edge, left, top, width, height]) => {
    const el = document.createElement('div');
    el.className = 'crop-handle ' + (edge === 'top' || edge === 'bottom' ? 'h' : 'v');
    el.style.left = left * s + 'px';
    el.style.top = top * s + 'px';
    el.style.width = width * s + 'px';
    el.style.height = height * s + 'px';
    el.addEventListener('pointerdown', (e) => startCropDrag(e, edge));
    cropLayer.appendChild(el);
  });

  /* 格子 */
  for (let j = 0; j < ys.length - 1; j++) {
    for (let i = 0; i < xs.length - 1; i++) {
      const x0 = xs[i], y0 = ys[j], x1 = xs[i + 1], y1 = ys[j + 1];
      const key = cellKey(x0, y0, x1, y1);
      const el = document.createElement('div');
      el.className = 'cell' + (cut.off[key] ? ' off' : '');
      el.style.left = (x0 * s) + 'px';
      el.style.top = (y0 * s) + 'px';
      el.style.width = ((x1 - x0) * s) + 'px';
      el.style.height = ((y1 - y0) * s) + 'px';

      if ((x1 - x0) * s > 74 && (y1 - y0) * s > 26) {
        const lab = document.createElement('div');
        lab.className = 'cell-label';
        lab.innerHTML = sizeText(x1 - x0, y1 - y0);
        el.appendChild(lab);
      }

      el.addEventListener('click', (e) => {
        e.stopPropagation();
        toggleCell(key);
      });
      cellsLayer.appendChild(el);
    }
  }

  /* 切割线 */
  cut.v.forEach((x, idx) => linesLayer.appendChild(makeLine('v', idx, x)));
  cut.h.forEach((y, idx) => linesLayer.appendChild(makeLine('h', idx, y)));

  updateStatus();
}

function makeLine(type, idx, pos) {
  const s = state.scale;
  const el = document.createElement('div');
  el.className = 'line ' + type;
  if (type === 'v') el.style.left = (pos * s) + 'px';
  else el.style.top = (pos * s) + 'px';

  if (state.selected && state.selected.type === type && state.selected.idx === idx) {
    el.classList.add('active');
  }

  const hit = document.createElement('div');
  hit.className = 'hit';
  el.appendChild(hit);

  const grip = document.createElement('div');
  grip.className = 'grip';
  grip.title = t('lineToggleTitle');
  grip.style.cursor = 'pointer';
  grip.addEventListener('pointerdown', (e) => e.stopPropagation());
  grip.addEventListener('click', (e) => {
    e.stopPropagation();
    toggleLineOrientation(type, idx);
  });
  el.appendChild(grip);

  const tag = document.createElement('div');
  tag.className = 'tag';
  tag.textContent = unitText(pos);
  tag.style.pointerEvents = 'auto';
  tag.style.cursor = 'pointer';
  tag.title = t('lineToggleTitle');
  tag.addEventListener('pointerdown', (e) => e.stopPropagation());
  tag.addEventListener('click', (e) => {
    e.stopPropagation();
    toggleLineOrientation(type, idx);
  });
  el.appendChild(tag);

  el.addEventListener('pointerdown', (e) => startDrag(e, type, idx));
  el.addEventListener('click', (e) => e.stopPropagation());

  return el;
}

/* ------------------------------------------------------------ 交互 */
function toggleLineOrientation(type, idx) {
  if (!state.doc) return;
  const p = pageInfo(state.page);
  const cut = getCut(state.page);
  const src = type === 'v' ? cut.v : cut.h;
  if (idx < 0 || idx >= src.length) return;
  const pos = src[idx];
  src.splice(idx, 1);
  if (type === 'v') {
    const frac = pos / p.w;
    cut.h.push(Math.max(0, Math.min(p.h, frac * p.h)));
    state.selected = { type: 'h', idx: cut.h.length - 1 };
  } else {
    const frac = pos / p.h;
    cut.v.push(Math.max(0, Math.min(p.w, frac * p.w)));
    state.selected = { type: 'v', idx: cut.v.length - 1 };
  }
  render();
  updateThumbMarks();
  toast(type === 'v' ? t('lineToH') : t('lineToV'), 1400);
}

function startDrag(e, type, idx) {
  if (e.button !== 0) return;
  e.preventDefault();

  // 手动识别双击（重绘会替换元素，原生 dblclick 不可靠）
  const now = Date.now();
  const lc = state.lastClick;
  if (lc && lc.type === type && lc.idx === idx && now - lc.t < 420) {
    state.lastClick = null;
    removeLine(type, idx);
    return;
  }
  state.lastClick = { type, idx, t: now };

  state.selected = { type, idx };
  render();

  const p = pageInfo(state.page);
  const box = $('#pageBox');
  const lim = type === 'v' ? p.w : p.h;
  document.body.style.cursor = type === 'v' ? 'ew-resize' : 'ns-resize';

  const onMove = (ev) => {
    const r = box.getBoundingClientRect();
    let v = type === 'v'
      ? (ev.clientX - r.left) / state.scale
      : (ev.clientY - r.top) / state.scale;
    v = Math.max(0, Math.min(lim, v));
    const cut = getCut(state.page);
    (type === 'v' ? cut.v : cut.h)[idx] = v;
    render();
    updateCursor(ev);
  };

  const onUp = () => {
    window.removeEventListener('pointermove', onMove);
    window.removeEventListener('pointerup', onUp);
    document.body.style.cursor = '';
    applySync();
    updateThumbMarks();
  };

  window.addEventListener('pointermove', onMove);
  window.addEventListener('pointerup', onUp);
}

function toggleCell(key) {
  const cut = getCut(state.page);
  if (cut.off[key]) delete cut.off[key];
  else cut.off[key] = true;
  render();
  applySync();
}

/* 拖拽裁切框的四条边（逐页独立，不参与「同步所有页」） */
function startCropDrag(e, edge) {
  if (e.button !== 0) return;
  e.preventDefault();
  e.stopPropagation();

  const p = pageInfo(state.page);
  const box = $('#pageBox');
  const crop = getCut(state.page).crop;
  const MIN = 8;
  document.body.style.cursor =
    edge === 'top' || edge === 'bottom' ? 'ns-resize' : 'ew-resize';

  const onMove = (ev) => {
    const r = box.getBoundingClientRect();
    const x = (ev.clientX - r.left) / state.scale;
    const y = (ev.clientY - r.top) / state.scale;
    if (edge === 'top') crop.y0 = Math.max(0, Math.min(crop.y1 - MIN, y));
    else if (edge === 'bottom') crop.y1 = Math.min(p.h, Math.max(crop.y0 + MIN, y));
    else if (edge === 'left') crop.x0 = Math.max(0, Math.min(crop.x1 - MIN, x));
    else crop.x1 = Math.min(p.w, Math.max(crop.x0 + MIN, x));
    render();
    updateCursor(ev);
  };

  const onUp = () => {
    window.removeEventListener('pointermove', onMove);
    window.removeEventListener('pointerup', onUp);
    document.body.style.cursor = '';
    updateThumbMarks();
  };

  window.addEventListener('pointermove', onMove);
  window.addEventListener('pointerup', onUp);
}

function removeLine(type, idx) {
  const cut = getCut(state.page);
  const arr = type === 'v' ? cut.v : cut.h;
  if (idx < 0 || idx >= arr.length) return;
  arr.splice(idx, 1);
  state.selected = null;
  render();
  applySync();
  updateThumbMarks();
}

function addLine(type) {
  if (!state.doc) return;
  const p = pageInfo(state.page);
  const cut = getCut(state.page);
  const arr = type === 'v' ? cut.v : cut.h;
  const cr = cut.crop || { x0: 0, y0: 0, x1: p.w, y1: p.h };
  const lo = type === 'v' ? cr.x0 : cr.y0;
  const lim = type === 'v' ? cr.x1 : cr.y1;

  // 从中间开始找空位，避免新线和旧线重叠在一起
  let pos = lo + (lim - lo) / 2;
  const gap = (lim - lo) * 0.04;
  for (let guard = 0; guard < 40; guard++) {
    const clash = arr.some((v) => Math.abs(v - pos) < gap);
    if (!clash) break;
    pos += gap;
    if (pos > lim - gap) pos = lo + (lim - lo) * 0.15;
  }

  arr.push(pos);
  state.selected = { type, idx: arr.length - 1 };
  render();
  applySync();
  updateThumbMarks();
}

function applySync() {
  // 「同步所有页」功能已移除：每页切割互相独立，不再跨页复制。
}

/* ------------------------------------------------------------ 预设 */
function applyPreset(name) {
  if (!state.doc) return;
  const p = pageInfo(state.page);
  const c = getCut(state.page);
  c.v = [];
  c.h = [];
  c.off = {};
  if (name === 'clear') {
    c.crop = { x0: 0, y0: 0, x1: p.w, y1: p.h };
  }
  state.selected = null;

  const landscape = p.w >= p.h;
  const cr = c.crop || { x0: 0, y0: 0, x1: p.w, y1: p.h };
  const cw = cr.x1 - cr.x0;
  const ch = cr.y1 - cr.y0;
  const cx = cr.x0 + cw / 2;
  const cy = cr.y0 + ch / 2;
  // 判断依据是原始页面尺寸，不是裁剪后的内容尺寸
  const alreadyA4 = isA4(p.w * PT2MM, p.h * PT2MM);

  if (name === 'a4') {
    if (alreadyA4) {
      // 内容本身已是 A4：多半是两栏报纸/试卷，竖着切才符合直觉
      c.v.push(cx);
      toast(t('alreadyA4Preset'), 2600);
    } else if (landscape) {
      c.v.push(cx);
    } else {
      c.h.push(cy);
    }
  } else if (name === 'v3') {
    if (landscape) c.v.push(cr.x0 + cw / 3, cr.x0 + (cw * 2) / 3);
    else c.h.push(cr.y0 + ch / 3, cr.y0 + (ch * 2) / 3);
  } else if (name === 'grid4') {
    c.v.push(cx);
    c.h.push(cy);
  }

  render();
  applySync();
  updateThumbMarks();
}

/* ------------------------------------------------------------ 状态栏 */
function updateStatus() {
  if (!state.doc) {
    $('#statFile').textContent = t('statNoFile');
    $('#statPage').textContent = '—';
    $('#statCursor').textContent = '—';
    return;
  }
  const p = pageInfo(state.page);
  const dims = state.doc.isImage
    ? `${Math.round(p.w)} × ${Math.round(p.h)} px`
    : `${(p.w * PT2MM).toFixed(1)} × ${(p.h * PT2MM).toFixed(1)} mm`;

  $('#statFile').textContent = state.doc.name;
  const cropTag = cropActive(state.page) ? t('croppedTag') : '';
  $('#statPage').textContent = t('pageStatus', {
    cur: state.page + 1,
    total: state.doc.pageCount,
    dims,
    cropTag,
  });
}

function updateCursor(ev) {
  if (!state.doc) return;
  const r = $('#pageBox').getBoundingClientRect();
  const x = (ev.clientX - r.left) / state.scale;
  const y = (ev.clientY - r.top) / state.scale;
  if (state.doc.isImage) {
    $('#statCursor').textContent = t('cursorPx', { x: Math.round(x), y: Math.round(y) });
  } else {
    $('#statCursor').textContent = t('cursorMm', {
      x: (x * PT2MM).toFixed(1),
      y: (y * PT2MM).toFixed(1),
    });
  }
}

function updateThumbMarks() {
  if (!state.doc) return;
  document.querySelectorAll('.thumb').forEach((el) => {
    const i = Number(el.dataset.page);
    const c = state.cuts[i];
    const has =
      c && (c.v.length || c.h.length || Object.keys(c.off).length || cropActive(i));
    el.classList.toggle('has-cut', !!has);
  });
}

function cropActive(i) {
  const c = state.cuts[i];
  if (!c || !c.crop || !state.doc) return false;
  const p = pageInfo(i);
  const cr = c.crop;
  return cr.x0 > 0.5 || cr.y0 > 0.5 || cr.x1 < p.w - 0.5 || cr.y1 < p.h - 0.5;
}

/* ------------------------------------------------------------ 自动切 */
async function doAutoCut(idxs) {
  if (!state.doc || !idxs.length) return;
  toast(t('autoCutRunning'), 0);
  try {
    const res = await fetch('/api/autocut', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ doc: state.doc.id, pages: idxs }),
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || t('autoCutFail'));
    let n = 0, lines = 0;
    Object.keys(data.pages || {}).forEach((k) => {
      const i = Number(k);
      const c = getCut(i);
      const info = data.pages[k] || {};
      c.v = (info.v || []).slice();
      c.h = (info.h || []).slice();
      if (info.crop && info.crop.length === 4) {
        c.crop = { x0: info.crop[0], y0: info.crop[1], x1: info.crop[2], y1: info.crop[3] };
      }
      c.off = {};
      n++;
      lines += c.v.length + c.h.length;
    });
    render();
    updateThumbMarks();
    toast(t('autoCutDone', { pages: n, lines }), 3000);
  } catch (err) {
    toast(err.message || t('autoCutFail'), 3200, true);
  }
}

/* ------------------------------------------------------------ 去白边 */
async function doAutocrop() {
  if (!state.doc) return toast(t('needOpenFile'), 2200, true);

  const all = $('#exportScope').value === 'all';
  const idxs = all
    ? Array.from(state.chosen).filter((i) => i >= 0 && i < state.doc.pageCount).sort((a, b) => a - b)
    : [state.page];

  const btn = $('#btnCrop');
  btn.disabled = true;
  toast(t('cropRunning'), 0);

  try {
    const res = await fetch('/api/autocrop', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ doc: state.doc.id, pages: idxs, tol: 10 }),
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || t('cropFail'));

    let n = 0;
    Object.keys(data.boxes || {}).forEach((k) => {
      const b = data.boxes[k];
      const c = getCut(Number(k));
      c.crop = { x0: b[0], y0: b[1], x1: b[2], y1: b[3] };
      n++;
    });

    render();
    updateThumbMarks();

    if (n === 0) {
      toast(t('cropNone'), 2600);
    } else {
      const p = pageInfo(state.page);
      const cr = getCut(state.page).crop;
      const w = cr.x1 - cr.x0;
      const h = cr.y1 - cr.y0;
      toast(t('cropDone', { n, size: sizeText(w, h).replace(/<[^>]+>/g, '') }), 3200);
    }
  } catch (err) {
    toast(err.message || t('cropFail'), 3200, true);
  } finally {
    btn.disabled = false;
  }
}

/* ------------------------------------------------------------ 导出 */
function collectPages() {
  const scope = $('#exportScope').value;
  const idxs = scope === 'all'
    ? Array.from(state.chosen).filter((i) => i >= 0 && i < state.doc.pageCount).sort((a, b) => a - b)
    : [state.page];

  const pages = [];
  let totalCells = 0;
  for (const i of idxs) {
    const c = getCut(i);
    const { xs, ys } = gridOf(i);
    const cells = [];
    for (let j = 0; j < ys.length - 1; j++) {
      for (let k = 0; k < xs.length - 1; k++) {
        if (c.off[cellKey(xs[k], ys[j], xs[k + 1], ys[j + 1])]) continue;
        cells.push([xs[k], ys[j], xs[k + 1], ys[j + 1]]);
      }
    }
    if (cells.length) {
      pages.push({ page: i, cells });
      totalCells += cells.length;
    }
  }
  return { pages, totalCells };
}

function makeExportBody(pages) {
  const fill = $('#exportFill').value;
  return {
    doc: state.doc.id,
    format: $('#exportFormat').value,
    dpi: 300,
    fitA4: fill !== 'keep',
    fill,
    pageNum: $('#chkPageNum').checked,
    watermark: getWatermarkMode(),
    lang: currentLang(),
    pages,
  };
}

async function doExport() {
  if (!state.doc) return toast(t('needOpenFile'), 2200, true);
  const fill = $('#exportFill').value;
  const { pages, totalCells } = collectPages();
  if (!pages.length) return toast(t('noCells'), 2600, true);

  toast(t('exportGenerating', { n: totalCells }), 0);
  const btn = $('#btnExport');
  btn.disabled = true;

  try {
    const res = await fetch('/api/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(makeExportBody(pages)),
    });

    if (!res.ok) {
      const j = await res.json().catch(() => null);
      throw new Error((j && j.error) || t('exportFail'));
    }

    const blob = await res.blob();
    const cd = res.headers.get('Content-Disposition') || '';
    let name = 'output';
    const m = /filename\*=UTF-8''([^;]+)/.exec(cd);
    if (m) {
      try { name = decodeURIComponent(m[1]); } catch (_) { /* ignore */ }
    }
    const saved = await downloadBlob(blob, name);
    if (saved && saved.cancelled) {
      toast(t('exportCancelled'), 2000);
      return;
    }

    const tip = fill === 'keep' ? '' : '　' + fillHint(pages, fill);
    const outLabel = (saved && saved.path) ? saved.path : name;
    toast(t('exportDone', { n: totalCells, name: outLabel, tip }), 4200);
  } catch (err) {
    toast(err.message || t('exportFail'), 3200, true);
  } finally {
    btn.disabled = false;
  }
}

async function doPreview() {
  if (!state.doc) return toast(t('needOpenFile'), 2200, true);
  const fill = $('#exportFill').value;
  const { pages, totalCells } = collectPages();
  if (!pages.length) return toast(t('noCells'), 2600, true);

  const btn = $('#btnPreview');
  btn.disabled = true;
  toast(t('previewGenerating', { n: totalCells }), 0);
  try {
    const body = makeExportBody(pages);
    body.format = 'pdf';  // 预览统一按 PDF 页面渲染
    const res = await fetch('/api/previewcrop', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const j = await res.json().catch(() => null);
      throw new Error((j && j.error) || t('previewFail'));
    }
    const data = await res.json();
    const hint = fill === 'keep' ? '' : '　' + fillHint(pages, fill);
    renderPreview(data, hint);
    toast(t('previewReady', { count: data.count }), 2200);
  } catch (err) {
    toast(err.message || t('previewFail'), 3200, true);
  } finally {
    btn.disabled = false;
  }
}

function renderPreview(data, hint) {
  const grid = $('#previewGrid');
  grid.innerHTML = '';
  (data.pages || []).forEach((p) => {
    const item = document.createElement('div');
    item.className = 'preview-item';
    const img = document.createElement('img');
    img.src = p.img;
    img.alt = t('thumbAlt', { n: p.i + 1 });
    const cap = document.createElement('div');
    cap.className = 'cap';
    cap.textContent = t('previewCap', { n: p.i + 1, w: p.w_mm, h: p.h_mm });
    item.appendChild(img);
    item.appendChild(cap);
    grid.appendChild(item);
  });
  let title = t('previewTitleCount', { count: data.count });
  if (data.shown < data.count) title += t('previewTitleShown', { shown: data.shown });
  if (hint) title += hint;
  $('#previewTitle').textContent = title;
  $('#previewModal').classList.remove('hidden');
}

function fillHint(pages, fill) {
  if (!pages.length || state.doc.isImage) return t('fillHintA4');
  const A4W = 595.28, A4H = 841.89;
  const scs = [];
  for (const item of pages) {
    for (const cell of item.cells) {
      const w = cell[2] - cell[0];
      const h = cell[3] - cell[1];
      if (w < 1 || h < 1) continue;
      if (fill === 'a4crop') {
        scs.push(Math.max(A4W / w, A4H / h));
      } else if (fill === 'a4rot') {
        scs.push(Math.max(Math.min(A4W / w, A4H / h), Math.min(A4W / h, A4H / w)));
      } else {
        scs.push(Math.min(A4W / w, A4H / h));
      }
    }
  }
  if (!scs.length) return '';
  const lo = Math.min(...scs), hi = Math.max(...scs);
  const fmt = (v) => Math.round(v * 100) + '%';
  if (Math.abs(lo - hi) < 0.015) return t('fillHintScale', { v: fmt(lo) });
  return t('fillHintScaleRange', { lo: fmt(lo), hi: fmt(hi) });
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const res = String(reader.result || '');
      const idx = res.indexOf(',');
      resolve(idx >= 0 ? res.slice(idx + 1) : res);
    };
    reader.onerror = () => reject(reader.error || new Error(t('readBlobFail')));
    reader.readAsDataURL(blob);
  });
}

async function downloadBlob(blob, name) {
  const desktopApi = window.pywebview && window.pywebview.api;
  if (desktopApi && typeof desktopApi.save_file === 'function') {
    const b64 = await blobToBase64(blob);
    const ret = await desktopApi.save_file(name, b64, currentLang());
    if (ret && ret.cancelled) return { cancelled: true };
    if (!ret || !ret.ok) throw new Error((ret && ret.error) || t('saveFileFail'));
    return { path: ret.path };
  }

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => {
    URL.revokeObjectURL(url);
    a.remove();
  }, 1500);
  return { path: name };
}

/* ------------------------------------------------------------ 事件绑定 */
function bind() {
  $('#btnOpen').addEventListener('click', () => $('#fileInput').click());
  $('#btnOpenBig').addEventListener('click', () => $('#fileInput').click());
  const btnClear = $('#btnClear');
  if (btnClear) btnClear.addEventListener('click', clearDocument);

  $('#fileInput').addEventListener('change', (e) => {
    const f = e.target.files && e.target.files[0];
    if (f) openFile(f);
    e.target.value = '';
  });

  document.querySelectorAll('[data-preset]').forEach((b) => {
    b.addEventListener('click', () => applyPreset(b.dataset.preset));
  });

  $('#btnAddV').addEventListener('click', () => addLine('v'));
  $('#btnAddH').addEventListener('click', () => addLine('h'));
  $('#btnCrop').addEventListener('click', doAutocrop);
  $('#btnPreview').addEventListener('click', doPreview);
  $('#btnExport').addEventListener('click', doExport);
  $('#btnPreviewClose').addEventListener('click', () => {
    $('#previewModal').classList.add('hidden');
  });
  $('#btnPreviewSave').addEventListener('click', () => {
    $('#previewModal').classList.add('hidden');
    doExport();
  });
  $('#previewModal').addEventListener('click', (e) => {
    if (e.target.id === 'previewModal') e.currentTarget.classList.add('hidden');
  });

  $('#chkAuto').addEventListener('change', () => {
    if ($('#chkAuto').checked) {
      const all = Array.from(state.chosen).sort((a, b) => a - b);
      doAutoCut(all);
    } else {
      toast(t('manualSwitched'), 1600);
    }
  });
  const langSel = $('#langSelect');
  if (langSel) {
    langSel.addEventListener('change', (e) => switchLang(e.target.value));
  }
  const topTools = $('.topbar-tools');
  if (topTools) {
    topTools.addEventListener('wheel', (e) => {
      if (topTools.scrollWidth > topTools.clientWidth && Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
        e.preventDefault();
        topTools.scrollLeft += e.deltaY;
      }
    }, { passive: false });
  }
  const wmSel = $('#watermarkMode');
  if (wmSel) {
    wmSel.addEventListener('change', () => {
      const opt = wmSel.options[wmSel.selectedIndex];
      toast(t('wmChanged', { mode: opt ? opt.textContent : wmSel.value }), 1800);
      if (state.doc) {
        const p = pageInfo(state.page);
        const dpr = window.devicePixelRatio || 1;
        let pxW = Math.round(p.w * state.scale * dpr);
        if (!Number.isFinite(pxW) || pxW < 200) pxW = 1500;
        pxW = Math.min(2600, Math.max(300, pxW));
        loadPreview(state.page, pxW);
      }
    });
  }
  $('#chkAllPages').addEventListener('click', (e) => {
    e.preventDefault();
    const allSelected = state.doc && state.chosen.size === state.doc.pageCount;
    setAllChosen(!allSelected);
  });

  // 拖拽打开
  let dragDepth = 0;
  window.addEventListener('dragenter', (e) => {
    e.preventDefault();
    dragDepth++;
    document.body.classList.add('dragover');
  });
  window.addEventListener('dragover', (e) => e.preventDefault());
  window.addEventListener('dragleave', (e) => {
    e.preventDefault();
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) document.body.classList.remove('dragover');
  });
  window.addEventListener('drop', (e) => {
    e.preventDefault();
    dragDepth = 0;
    document.body.classList.remove('dragover');
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) openFile(f);
  });

  // 光标位置
  $('#pageBox').addEventListener('pointermove', (e) => {
    if (!state.doc) return;
    updateCursor(e);
  });

  // 键盘微调
  window.addEventListener('keydown', (e) => {
    if (!state.doc || !state.selected) return;
    const { type, idx } = state.selected;
    const cut = getCut(state.page);
    const arr = type === 'v' ? cut.v : cut.h;
    if (arr[idx] === undefined) return;

    const step = e.shiftKey ? 10 : 1;
    let changed = true;

    if (e.key === 'ArrowLeft' && type === 'v') arr[idx] -= step;
    else if (e.key === 'ArrowRight' && type === 'v') arr[idx] += step;
    else if (e.key === 'ArrowUp' && type === 'h') arr[idx] -= step;
    else if (e.key === 'ArrowDown' && type === 'h') arr[idx] += step;
    else if (e.key === 'Delete' || e.key === 'Backspace') {
      e.preventDefault();
      removeLine(type, idx);
      return;
    } else changed = false;

    if (!changed) return;
    e.preventDefault();

    const p = pageInfo(state.page);
    const lim = type === 'v' ? p.w : p.h;
    arr[idx] = Math.max(0, Math.min(lim, arr[idx]));
    render();
    applySync();
    updateThumbMarks();
  });

  // 窗口尺寸变化
  let rzTimer = null;
  window.addEventListener('resize', () => {
    if (!state.doc) return;
    clearTimeout(rzTimer);
    rzTimer = setTimeout(() => {
      layout();
      render();
    }, 120);
  });
}

document.addEventListener('DOMContentLoaded', () => {
  initI18n();
  bind();
});
