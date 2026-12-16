// SPDX-License-Identifier: MIT
'use strict';
const $ = (id) => document.getElementById(id);
const all = (q) => [...document.querySelectorAll(q)];
const icons = {
  screen: 'M3 4h18v13H3z M8 21h8m-4 0v-4M7 12l3-3 3 3 4-4',
  list: 'M8 4h12v16H4V4h4m0 5h8m-8 4h8m-8 4h5M9 3h6v3H9z',
  scope: 'M2 12h5l3-8 4 16 3-8h5',
  stop: 'M8 2h8l6 6v8l-6 6H8l-6-6V8z M9 9h6v6H9z',
  map: 'M2 6l7-3 6 3 7-3v15l-7 3-6-3-7 3zM9 3v15m6-12v15',
  play: 'M6 4l13 8-13 8z',
  center: 'M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5M8 12a4 4 0 1 1 8 0a4 4 0 1 1-8 0',
  camera: 'M3 7h4l2-3h6l2 3h4v13H3z M8 13a4 4 0 1 1 8 0a4 4 0 1 1-8 0',
  air: 'M3 8h10a3 3 0 1 0-3-3M2 12h17a2 2 0 1 0-2-2M5 16h9a3 3 0 1 1-3 3',
  ear: 'M4 11a8 8 0 1 1 15 4l-3 3c-1 2-2 4-5 4-2 0-4-1-4-3m1-8a4 4 0 1 1 8 0c0 2-2 3-3 5',
  pin: 'M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 0 1 16 0M9 10a3 3 0 1 0 6 0a3 3 0 1 0-6 0',
  game: 'M7 6h10c3 0 4 4 5 11-1 4-4 2-7-2H9c-3 4-6 6-7 2C3 10 4 6 7 6M6 11h4M8 9v4m7-2h.5m2-2h.5',
  up: 'M5 15l7-7 7 7',
  left: 'M15 5l-7 7 7 7',
  down: 'M5 9l7 7 7-7',
  right: 'M9 5l7 7-7 7',
  pause: 'M9 6v12m6-12v12',
  forward: 'M3 12h17M13 5l7 7-7 7',
  wave: 'M2 17C5 17 5 7 9 7s4 10 7 10 3-10 6-10',
  power: 'M12 2v10M7 5a9 9 0 1 0 10 0',
  reel: 'M2 11a9 9 0 1 1 9 9H3M8 11a3 3 0 1 0 6 0a3 3 0 1 0-6 0M11 20h11',
  plug: 'M7 3v6m10-6v6M4 9h16M6 9v3a6 6 0 0 0 12 0V9m-6 9v4',
  alert: 'M12 3l10 17H2z M12 9v4m0 3v.5',
  download: 'M4 15v5h16v-5m-8-12v12m-5-5 5 5 5-5',
};
all('[data-i]').forEach(
  (el) =>
    (el.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[el.dataset.i]}"/></svg>`),
);
const shapes = [
  'H',
  'YP',
  'PYD',
  'YY',
  'YP',
  'PY',
  'YYD',
  'YP',
  'PY',
  'YY',
  'YPD',
  'PY',
  'YY',
  'YP',
  'PYD',
  'T',
];
const pictures = Object.fromEntries(
  [...new Set(shapes)].map((k) => {
    const im = new Image();
    im.src = `/static/links/${k}.png`;
    return [k, im];
  }),
);
const modeNames = [
  '未使能',
  '已使能 · 待命',
  '行进中',
  '停驻采样',
  '静听模式',
  '回收中',
  '故障锁定',
  '复位中',
  '急停',
];
let state = null,
  ws,
  intent = 0,
  gait = 0,
  keys = new Set(),
  last = 0,
  alarmTimer,
  wasOffline = true,
  activePad = false;
let zoom = 1,
  dx = 0,
  dy = 0,
  drag = null,
  fitAll = false,
  prevImage = -1,
  rgb = false;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const fmt = (v, d = 2) => (v == null ? '—' : Number(v).toFixed(d));
const sign = (v, d = 2) => {
  const n = Number(fmt(v, d));
  return (n > 0 ? '+' : '') + fmt(n, d);
};
const clock = (ms) =>
  [Math.floor(ms / 3600000), Math.floor(ms / 60000) % 60, Math.floor(ms / 1000) % 60]
    .map((v) => String(v).padStart(2, '0'))
    .join(':');
const put = (id, text) => {
  $(id).textContent = text;
};
function notify(text) {
  clearTimeout(alarmTimer);
  put('toast', text);
  $('toast').hidden = false;
  alarmTimer = setTimeout(() => ($('toast').hidden = true), 2600);
}
function send(msg) {
  if (ws?.readyState === 1) ws.send(JSON.stringify(msg));
}
function connect() {
  ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  ws.onmessage = ({ data }) => {
    const packet = JSON.parse(data);
    if (packet.notice) {
      notify(packet.notice);
      return;
    }
    if (!packet.operator || packet.error || packet.t.faults || wasOffline) {
      intent = 0;
      keys.clear();
    }
    state = packet;
    last = performance.now();
    wasOffline = false;
    update();
  };
  ws.onclose = () => {
    offline();
    setTimeout(connect, 1300);
  };
}
function offline() {
  wasOffline = true;
  intent = 0;
  keys.clear();
  $('link').className = 'link offline';
  put('link', '连接中断');
  $('enable').disabled = true;
  $('demo').disabled = true;
  put('lastEvent', '遥测中断 · 等待重新连接');
}
function operable() {
  return state?.operator && !state.error && !wasOffline && !state.t.faults && state.demo == null;
}
function armed() {
  return operable() && intent !== 0 && state.t.mode > 0 && state.t.mode < 6;
}
function release() {
  intent = 0;
  keys.clear();
  send({ action: 'release' });
}
function stop() {
  intent = 0;
  keys.clear();
  send({ action: 'stop' });
  $('modal').close();
}
function setMode(mode) {
  intent = mode;
  keys.clear();
  heartbeat();
}
function heartbeat() {
  if (last && performance.now() - last > 750) {
    if (!wasOffline) offline();
    return;
  }
  if (!state?.operator || wasOffline) return;
  let mode = intent,
    speed = 0,
    steer = 0;
  const pad = [...(navigator.getGamepads?.() || [])].find((p) => p && p.mapping === 'standard');
  activePad = !!pad;
  if (pad?.buttons[1]?.pressed) {
    stop();
    return;
  }
  if (armed() && !$('modal').open) {
    const limit = +$('velocity').value;
    if (keys.has('r')) mode = 5;
    else if (keys.size) {
      mode = 2;
      speed = keys.has('s') ? -Math.min(limit, 110) : keys.has('w') ? limit : Math.min(limit, 100);
      steer = 2100 * (Number(keys.has('d')) - Number(keys.has('a')));
    } else if (pad?.buttons[5]?.pressed) {
      const axis = pad.axes[1];
      if (Math.abs(axis) > 0.14) {
        mode = 2;
        speed = Math.round(-axis * (axis < 0 ? limit : 110));
        steer = Math.round(2500 * pad.axes[0]);
      }
    }
  }
  send({ action: 'control', mode, speed, steer, gait });
  for (const b of all('[data-dir]')) b.classList.toggle('pressed', keys.has(b.dataset.dir));
}
setInterval(heartbeat, 80);
$('enable').onclick = () => {
  if (operable()) intent ? release() : setMode(1);
};
$('stop').onclick = stop;
$('clear').onclick = () => {
  intent = 0;
  send({ action: 'clear' });
};
$('demo').onclick = () => {
  if (state.demo != null) release();
  else if (operable()) send({ action: 'demo' });
};
$('velocity').oninput = () => put('velocityValue', fmt(+$('velocity').value / 1000));
$('optical').onclick = () => {
  rgb = !rgb;
  prevImage = -1;
  update();
};
$('hold').onclick = () => setMode(1);
all('[data-gait]').forEach(
  (b) =>
    (b.onclick = () => {
      gait = +b.dataset.gait;
      all('[data-gait]').forEach((k) => k.classList.toggle('active', k === b));
      heartbeat();
    }),
);
all('[data-op]').forEach((b) => (b.onclick = () => setMode(intent === +b.dataset.op ? 1 : +b.dataset.op)));
function press(k) {
  if (!armed()) return;
  intent = 1;
  keys.add(k);
  heartbeat();
}
function lift(k) {
  if (keys.delete(k)) heartbeat();
}
all('[data-dir]').forEach((b) => {
  b.onpointerdown = (e) => {
    if (e.button !== 0) return;
    b.setPointerCapture(e.pointerId);
    press(b.dataset.dir);
  };
  b.onpointerup = b.onpointercancel = b.onlostpointercapture = () => lift(b.dataset.dir);
  b.oncontextmenu = (e) => e.preventDefault();
});
document.addEventListener('keydown', (event) => {
  const key = event.key.toLowerCase();
  if (key === 'escape') {
    event.preventDefault();
    stop();
    return;
  }
  if ($('modal').open || event.repeat || event.ctrlKey || event.altKey || event.metaKey) return;
  if (['w', 's', 'a', 'd', 'r'].includes(key)) {
    event.preventDefault();
    press(key);
  }
});
document.addEventListener('keyup', (e) => lift(e.key.toLowerCase()));
window.addEventListener('blur', () => {
  keys.clear();
  if (intent === 1) heartbeat();
});
document.addEventListener('visibilitychange', () => {
  if (document.hidden && state?.operator) release();
});
window.addEventListener('pagehide', () => {
  if (state?.operator) release();
});

function dimensions(canvas) {
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    ratio = Math.min(2, window.devicePixelRatio || 1);
  if (w < 1 || h < 1) return null;
  if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, w, h);
  return [ctx, w, h];
}
function plot(id, idx, floor, span, color) {
  const dims = dimensions($(id));
  if (!dims) return;
  const [ctx, w, h] = dims;
  const values = state.trace.slice(-160).map((a) => a[idx]);
  if (!values.length) return;
  const low = Math.min(floor, ...values),
    high = Math.max(floor + span, ...values);
  const py = (x) => h - 3 - ((h - 6) * (x - low)) / (high - low);
  ctx.lineWidth = 1.55;
  ctx.strokeStyle = color;
  ctx.beginPath();
  ctx.moveTo(0, py(values[0]));
  values.forEach((v, i) => ctx.lineTo(((i + 1) / values.length) * w, py(v)));
  ctx.stroke();
  ctx.lineTo(w, h);
  ctx.lineTo(0, h);
  ctx.closePath();
  let fade = ctx.createLinearGradient(0, 0, 0, h);
  fade.addColorStop(0, color + '55');
  fade.addColorStop(1, color + '03');
  ctx.fillStyle = fade;
  ctx.fill();
}
function mapView() {
  if (!state?.t.joints) return;
  const t = state.t,
    box = dimensions($('map'));
  if (!box) return;
  const [c, w, h] = box;
  const x = t.x_mm / 1000,
    y = t.y_mm / 1000,
    yaw = (t.yaw_mdeg * Math.PI) / 180000;
  const go = (p, d, a) => [p[0] + Math.cos(a) * d, p[1] + Math.sin(a) * d];
  const joint = (i) => (t.joints[i - 1] * Math.PI) / 180000;
  const head = yaw - joint(1),
    p0 = go([x, y], 0.156, yaw),
    nose = go(p0, 0.164, head);
  let pivot = p0,
    phi = yaw;
  const segments = [[go(p0, 0.082, head), head, 0]];
  for (let i = 1; i <= 15; i++) {
    if (i > 2 && i % 3 !== 2) phi += joint(i);
    const len = i === 15 ? 0.196 : 0.104;
    segments.push([go(pivot, -len / 2, phi), phi, i]);
    pivot = go(pivot, -len, phi);
  }
  const bounds = [...segments.map((a) => a[0]), nose, pivot, go(nose, 0.46, head)];
  if (fitAll)
    bounds.push(
      [0, 0],
      ...state.markers.map((m) => [m.x, m.y]),
      ...state.route.map((a) => [a[0] / 1000, a[1] / 1000]),
    );
  const xs = bounds.map((v) => v[0]),
    ys = bounds.map((v) => v[1]);
  const minX = Math.min(...xs),
    maxX = Math.max(...xs),
    minY = Math.min(...ys),
    maxY = Math.max(...ys);
  const scale =
    Math.min(
      (w - 48) / (Math.max(2.2, maxX - minX) + 0.42),
      (h - 48) / (Math.max(0.32, maxY - minY) + 0.35),
    ) * zoom;
  const cx = (minX + maxX) / 2 - dx / scale,
    cy = (minY + maxY) / 2 + dy / scale;
  const at = ([a, b]) => [w / 2 + (a - cx) * scale, h / 2 - (b - cy) * scale];
  function line(a, b, color, width = 1, dash = []) {
    c.beginPath();
    c.moveTo(...a);
    c.lineTo(...b);
    c.strokeStyle = color;
    c.lineWidth = width;
    c.setLineDash(dash);
    c.stroke();
    c.setLineDash([]);
  }
  function label(str, a, b, color, align = 'left', sz = 11) {
    c.font = `${sz}px Menlo, Consolas, monospace`;
    c.fillStyle = color;
    c.textAlign = align;
    c.fillText(str, a, b);
  }
  function circle(p, r, fill, stroke = 'transparent', width = 1) {
    c.beginPath();
    c.arc(...p, r, 0, Math.PI * 2);
    c.fillStyle = fill;
    c.fill();
    c.strokeStyle = stroke;
    c.lineWidth = width;
    c.stroke();
  }
  const vignette = c.createRadialGradient(w * 0.49, h * 0.5, 0, w * 0.49, h * 0.5, w * 0.64);
  vignette.addColorStop(0, '#1d3944');
  vignette.addColorStop(1, '#0e1d27');
  c.fillStyle = vignette;
  c.fillRect(0, 0, w, h);
  const unit = scale > 610 ? 0.05 : scale > 150 ? 0.1 : scale > 65 ? 0.2 : 0.5;
  for (let i = Math.floor((cx - w / 2 / scale) / unit); i <= (cx + w / 2 / scale) / unit; i++) {
    const u = Math.round(at([i * unit, 0])[0]) + 0.5;
    line([u, 0], [u, h], i % 5 ? '#243d4785' : '#36535f9c');
    if (i % 5 === 0 && u > 32 && u < w - 34 && w > 530) label(fmt(i * unit, 1), u + 4, h - 46, '#74909e');
  }
  for (let i = Math.floor((cy - h / 2 / scale) / unit); i <= (cy + h / 2 / scale) / unit; i++) {
    const v = Math.round(at([0, i * unit])[1]) + 0.5;
    line([0, v], [w, v], i % 5 ? '#243d4785' : '#36535f9c');
  }
  const origin = at([0, 0]);
  line([0, origin[1]], [w, origin[1]], '#6a8994', 1, [7, 8]);
  const pEnd = at(pivot);
  const anchor = at([-1.9, 0]);
  line(anchor, pEnd, '#eeb455', 2, [8, 5]);
  circle(anchor, 4, '#ffb546');
  const [nx, ny] = at(nose);
  const r = scale * 0.53;
  const sector = c.createRadialGradient(nx, ny, 0, nx, ny, r);
  sector.addColorStop(0, '#51e1cb65');
  sector.addColorStop(1, '#4ed5bc04');
  c.fillStyle = sector;
  c.beginPath();
  c.moveTo(nx, ny);
  c.arc(nx, ny, r, -head - 0.497, -head + 0.497);
  c.closePath();
  c.fill();
  for (let j = 1; j <= 3; j++) {
    c.strokeStyle = '#6be4ca5a';
    c.beginPath();
    c.arc(nx, ny, (r * j) / 3, -head - 0.497, -head + 0.497);
    c.stroke();
  }
  for (let j of [-0.497, 0.497]) line([nx, ny], at(go(nose, 0.53, head + j)), '#4f998e', 1, [4, 5]);
  const route = state.route.map(([a, b]) => at([a / 1000, b / 1000]));
  c.lineWidth = 2.6;
  c.strokeStyle = '#52dac3';
  c.lineJoin = 'round';
  c.beginPath();
  route.forEach((v) => c.lineTo(...v));
  c.stroke();
  c.save();
  c.shadowColor = '#0009';
  c.shadowOffsetY = 4;
  c.shadowBlur = 5;
  for (const [pos, angle, i] of segments) {
    c.save();
    c.translate(...at(pos));
    c.rotate(-angle);
    const img = pictures[shapes[i]];
    if (img.complete && img.naturalWidth)
      c.drawImage(img, -0.14 * scale, -0.08 * scale, 0.28 * scale, 0.16 * scale);
    else {
      c.fillStyle = i % 4 === 2 ? '#ffba38' : '#516a7c';
      c.fillRect(-0.05 * scale, -0.032 * scale, 0.1 * scale, 0.064 * scale);
    }
    c.restore();
  }
  c.restore();
  const p = at([x, y]),
    front = at(nose);
  const yDock = clamp(p[1] - scale * 0.05 - 36, 44, h - 45);
  line([p[0], p[1] - 0.03 * scale], [p[0], yDock], '#82d8ca', 1);
  circle([p[0], yDock], 3, '#52e4ca');
  label('B02', p[0], yDock - 8, '#a8e8df', 'center');
  if (w > 480) {
    const b = clamp(front[1] + scale * 0.052 + 30, 46, h - 28);
    line([front[0], front[1] + 0.037 * scale], [front[0], b - 12], '#89aab8');
    label('H00  探头', front[0], b, '#c2d6de', 'center', 11);
  }
  if (Math.abs(origin[0] - p[0]) > 30) {
    circle(origin, 5, '#132d38', '#66e5cd', 2);
    label('起点', origin[0], origin[1] + 22, '#79decc', 'center');
  }
  for (const m of state.markers) {
    const pt = at([m.x, m.y]);
    const u = clamp(pt[0], 20, w - 24),
      v = clamp(pt[1], 45, h - 28);
    line(at([m.origin_x, m.origin_y]), pt, '#ffba5899', 1.5, [5, 4]);
    circle([u, v], 11, '#ffbb55', '#472d16', 1.3);
    label(m.id, u, v + 4, '#241907', 'center', 12);
  }
  const ruler = unit * (w > 520 ? 5 : 2) * scale;
  line([20, h - 18], [20 + ruler, h - 18], '#8daab6', 1.4);
  for (const a of [20, 20 + ruler]) line([a, h - 23], [a, h - 16], '#8daab6');
  label(`${Number((ruler / scale).toFixed(2))} m`, 20, h - 27, '#acc6d0');
  label('+Y', w - 36, 20, '#a2c0ce', 'center');
  line([w - 36, 28], [w - 36, 47], '#a2c0ce');
  line([w - 36, 47], [w - 17, 47], '#a2c0ce');
  label('+X', w - 16, 41, '#a2c0ce', 'center', 10);
}
function magnify(mult) {
  zoom = clamp(zoom * mult, 0.38, 3.5);
  mapView();
}
$('zIn').onclick = () => magnify(1.22);
$('zOut').onclick = () => magnify(0.82);
$('zFit').onclick = () => {
  zoom = 1;
  dx = dy = 0;
  fitAll = !fitAll;
  mapView();
};
$('map').onwheel = (e) => {
  e.preventDefault();
  magnify(e.deltaY > 0 ? 0.92 : 1.08);
};
$('map').onpointerdown = (e) => {
  drag = [e.clientX - dx, e.clientY - dy];
  $('map').setPointerCapture(e.pointerId);
  $('map').classList.add('dragging');
};
$('map').onpointermove = (e) => {
  if (!drag) return;
  dx = e.clientX - drag[0];
  dy = e.clientY - drag[1];
  mapView();
};
$('map').onlostpointercapture = () => {
  drag = null;
  $('map').classList.remove('dragging');
};
window.addEventListener('resize', mapView);

function update() {
  const s = state,
    t = s.t;
  $('link').className = 'link ' + (s.error ? 'offline' : 'online');
  put('link', s.error ? '遥测中断' : s.sim ? 'QEMU · 联机' : '实机 · 联机');
  $('demo').hidden = !s.sim;
  $('arrayLab').hidden = !s.has_lab || t.mode !== 0 || s.demo != null;
  if (s.error || !t.joints) {
    put('lastEvent', s.error || '固件初始化');
    return;
  }
  $('fault').hidden = !t.faults;
  put('reason', '保护已锁定  /  ' + t.causes.join(' · '));
  $('clear').disabled = !s.operator || !!s.alarm;
  $('demo').disabled = !s.operator || !!t.faults || (s.demo == null && t.mode !== 0);
  $('demo').querySelector('span').textContent = s.demo == null ? '运行演练' : '结束演练';
  $('mode').className = 'chip ' + (t.faults ? 'tripped' : t.mode ? 'running' : '');
  put('mode', (t.flags & 32 ? '收缆到位' : modeNames[t.mode]) + (t.flags & 16 ? ' · 降速' : ''));
  $('enable').disabled = !operable();
  $('enable').classList.toggle('armed', intent !== 0);
  $('enable').querySelector('span').textContent = intent ? '解除使能' : '使能驱动';
  for (const b of all('[data-dir],[data-op],#hold')) b.disabled = !armed();
  for (const b of all('[data-op]')) b.classList.toggle('active', +b.dataset.op === t.mode);
  $('mark').disabled = !s.operator || ![1, 3, 4].includes(t.mode) || Math.abs(t.speed) > 10 || s.demo != null;
  put('padStatus', activePad ? '手柄 · RB + 左摇杆' : '键盘 / 屏幕');
  put('origin', s.sim ? '合成信号' : '硬件采集');
  put(
    'tip',
    !s.operator
      ? '只读窗口，控制权在其他连接'
      : s.demo != null
        ? '演练中：前进 → 采气 → 标记 → 静听 → 回收'
        : t.faults
          ? '故障已锁定，检查原因后清除'
          : armed()
            ? '按住 W / A / S / D 行进，松开停稳。R 协同倒车收缆。'
            : '使能后按住方向键行进，松开停稳。',
  );
  put('speed', fmt(t.speed / 1000, 3));
  put('posx', sign(t.x_mm / 1000));
  put('posy', sign(t.y_mm / 1000));
  put('heading', sign(t.yaw_mdeg / 1000, 1));
  put('posNote', `里程余量 ±${fmt(t.sigma_mm / 1000, 2)} m  ·  指令姿态`);
  put('co2', t.ppm == null ? '—' : fmt(t.ppm, 0));
  put('temp', t.temp_centi == null ? '—' : fmt(t.temp_centi / 100, 1));
  put('rh', t.rh_centi == null ? '—' : fmt(t.rh_centi / 100, 1));
  put('sampling', t.flags & 4 ? '泵开' : t.flags & 8 ? '静听' : '');
  put('volts', fmt(t.bus_mv / 1000));
  put('amps', fmt(t.current_ma / 1000));
  put('tension', fmt(t.pull_cn / 100));
  put('length', fmt(t.payout_mm / 1000));
  $('progress').style.width = clamp(t.payout_mm / 100, 0, 100) + '%';
  put('reelState', t.winch > 0 ? `放缆 ${t.winch} mm/s` : t.winch < 0 ? `收缆 ${-t.winch} mm/s` : '卷盘静止');
  plot('voltsLine', 3, 22500, 1450, '#55e0c4');
  plot('ampsLine', 1, -50, 280, '#80c6f1');
  plot('tensionLine', 2, 0, 160, '#ffbd57');
  const ir = rgb ? t.visible : t.thermal;
  $('optical').disabled = !t.visible && !rgb;
  put('optical', rgb ? '热像' : '可见光');
  put('viewTag', rgb ? 'RGB' : 'IR 160 × 120');
  put('level', t.rms_dbfs == null ? '' : fmt(t.rms_dbfs, 1) + ' dBFS');
  put('missing', rgb ? '未接入可见光信号' : '未接入热像信号');
  $('legend').hidden = rgb;
  $('heat').hidden = $('overlay').hidden = !ir;
  $('missing').hidden = !!ir;
  if (ir) {
    if (prevImage !== t.frame) {
      prevImage = t.frame;
      $('heat').src = '/image?kind=' + (rgb ? 'rgb' : 'ir') + '&f=' + t.frame;
    }
    const pt = ir.spot;
    $('spot').hidden = !pt;
    $('hot').hidden = !pt;
    if (pt) {
      const w = $('overlay').clientWidth,
        h = $('overlay').clientHeight,
        ratio = Math.min(w / 160, h / 120);
      const a = 50 + ((pt.u - 79.5) * 100 * ratio) / w,
        b = 50 + ((pt.v - 59.5) * 100 * ratio) / h;
      Object.assign($('spot').style, { left: a + '%', top: b + '%' });
      Object.assign($('hot').style, { left: clamp(a + 8, 9, 62) + '%', top: clamp(b - 17, 10, 76) + '%' });
      put('hot', fmt(ir.peak, 1) + ' °C');
    }
    put('bearing', rgb ? '可见光' : pt ? `方位 ${sign(pt.bearing, 1)}°` : '未提取热斑');
  }
  put('lastEvent', s.events.length ? clock(s.events[0][0]) + '  ' + s.events[0][1] : '固件就绪');
  put(
    'footerData',
    `STM32F405   /   ${s.sim ? 'QEMU · MuJoCo' : 'USART1'}    ${fmt(t.latency, 1)} ms    ·    ${clock(t.ms)}`,
  );
  mapView();
  if ($('modal').open && !$('cue').hidden) return;
  if ($('modal').open) refreshDialog();
}
function row(parent, tag, text) {
  const item = document.createElement('div');
  item.className = 'logrow';
  const a = document.createElement('time'),
    b = document.createElement('span');
  a.textContent = tag;
  b.textContent = text;
  item.append(a, b);
  parent.append(item);
}
function refreshDialog() {
  if (!state?.t.joints) return;
  if (!$('records').hidden) {
    const m = $('markers'),
      e = $('timeline');
    m.replaceChildren();
    e.replaceChildren();
    for (const p of state.markers)
      row(
        m,
        `#${p.id}`,
        `${p.label}  ·  X ${sign(p.x)} m   Y ${sign(p.y)} m   ·   估算余量 ${fmt(p.allowance_m)} m`,
      );
    if (!state.markers.length) row(m, '—', '尚未记录线索');
    for (const [t, txt] of state.events) row(e, clock(t), txt);
  }
  if (!$('service').hidden) {
    const t = state.t;
    put(
      'hardware',
      `${t.source}   /   协议 v1 · USART1 115200   /   丢弃帧 ${t.dropped}   /   PWM ${t.pwm} ‰   /   卷盘指令 ${t.winch} mm/s   /   有效位 0x${t.valid.toString(16)}   /   ${t.causes.join('、') || '无锁定故障'} ${t.outside_calibration.length ? ' · 超出标定：' + t.outside_calibration.join(', ') : ''}`,
    );
    $('injectBox').hidden = !state.sim;
    $('joints').replaceChildren(
      ...t.joints.map((v, i) => {
        const el = document.createElement('div');
        el.textContent = `J${String(i + 1).padStart(2, '0')} ${fmt(v * 0.001, 1)}`;
        return el;
      }),
    );
    for (const b of all('[data-fault]')) b.disabled = !state.operator || !!state.alarm;
  }
}
function show(id, title) {
  if (intent && armed()) setMode(1);
  for (const q of ['records', 'service', 'cue']) $(q).hidden = id !== q;
  put('modalTitle', title);
  refreshDialog();
  $('modal').showModal();
}
$('close').onclick = () => $('modal').close();
$('live').onclick = () => {
  zoom = 1;
  dx = dy = 0;
  fitAll = false;
  mapView();
};
$('diagnose').onclick = () => show('service', '联调诊断');
$('logs').onclick = () => show('records', '任务记录');
$('mark').onclick = () => {
  const spot = state.t.thermal?.spot;
  $('angle').value = spot ? fmt(spot.bearing) : '';
  $('range').value = '';
  show('cue', '标记线索 · 入口相对坐标');
};
$('cue').onsubmit = (e) => {
  e.preventDefault();
  send({ action: 'mark', label: $('note').value, distance: +$('range').value, bearing: +$('angle').value });
  $('modal').close();
  fitAll = true;
  zoom = 1;
  dx = dy = 0;
};
for (const [fault, name] of Object.entries({
  link: '串口中断',
  sag: '欠压',
  overcurrent: '过流',
  leak: '漏水',
  imu: 'IMU 失效',
  pull: '过张力',
  jam: '卷盘卡滞',
  sht: '温湿度 CRC',
  gas: 'CO₂ 异常',
})) {
  const el = document.createElement('button');
  el.textContent = name;
  el.dataset.fault = fault;
  el.onclick = () => {
    send({ action: 'inject', fault });
    $('modal').close();
    if (fault === 'jam') notify('请立即按住前进，观察卷盘反馈');
  };
  $('injections').append(el);
}
connect();
