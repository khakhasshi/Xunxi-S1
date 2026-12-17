// SPDX-License-Identifier: MIT
'use strict';
const store = JSON.parse(document.getElementById('data').textContent);
const $ = (id) => document.getElementById(id),
  put = (id, text) => {
    $(id).textContent = text;
  };
let names = ['H00', 'B03', 'B09', 'B13'];
const colors = ['#ffbe57', '#52e4c6', '#84bfff', '#ff93b2'];
const ink = '#e6f3f6',
  soft = '#95afbd',
  mint = '#61e1c2',
  orange = '#ffbe57',
  red = '#ff8b77';
const explanations = {
  below_threshold: '直列初筛未见稳定增量。无方向建议。',
  single_point: '单点提示浓度异常，但一次直列采样无法区分左右。',
  poor_geometry: '有效测点接近共线，或阵列数据不足。保留异常记录，不给出左右方向。',
  weak_gradient: '横向变化没有超过噪声门槛。建议换位后再测。',
  low_nose_signal: '鼻端信号不足，无法可靠外推到端墙。',
  ambiguous: '局部增浓方向可见，但端墙两侧的候选权重接近。',
  inconsistent_wind: '各节点风速不一致，直线外推不可靠。',
  wind_shear: '反向采样时实测风矢量变化过大，暂停外推。',
  conflict: '热斑与气流修正后的气体线索相互冲突，保留两份证据。',
  missing_nose: '缺少鼻端读数。',
  missing_nodes: '有效测点不足，先检查数据再复测。',
  missing_wind: '缺少风速数据。',
  bad_bearing: '方位角无效。',
  cancelled: '演练已停止。',
  narrow: '可用净宽小于 360 mm，保留初筛数据，取消摆动。',
};
let closed = true,
  near = false,
  path,
  samples,
  run,
  answer,
  fieldImage,
  field,
  series,
  key,
  n = 315,
  playing = false,
  last = 0,
  speed = 2,
  until = 0;
const canRun = document.documentElement.dataset.stream === 'true';
const supportsDocks = document.documentElement.dataset.docks === 'true';
$('dock').parentElement.hidden = !supportsDocks;
$('liveMethod').parentElement.hidden = !supportsDocks;
let socket = null,
  inTrial = false,
  archive = null,
  timeline = null,
  summaryView = true;
const scenarioControls = ['scene', 'side', 'first', 'seed', 'method'];
const pics = {};
for (const [k, url] of Object.entries(store.sprites)) {
  const image = new Image();
  image.src = url;
  pics[k] = image;
  image.onload = () => path && drawMap();
}
const fill = (el, entries) => {
  for (const [val, label] of Object.entries(entries)) el.add(new Option(label, val));
};
fill($('scene'), store.scenes);
fill($('method'), Object.fromEntries(Object.entries(store.labels).map(([k, v]) => [k, k + ' · ' + v])));
fill($('group'), {
  comparison: '开发组总计',
  holdout: '留出组总计',
  wind: '交叉风向总计',
  refined: '细网格总计',
});
for (const chamber of new Set(store.summary.map((r) => r.chamber))) {
  const group = chamber.startsWith('wind_')
    ? '交叉风向 · '
    : chamber.startsWith('refined_')
      ? '细网格 · '
      : '';
  const tag = chamber.replace(/^(wind_|refined_)/, '');
  if (store.scenes[tag]) $('group').add(new Option(group + store.scenes[tag], chamber));
}
function labelSites(labels) {
  names = labels;
  $('chips').replaceChildren(...names.map((name,i)=>{
    const span=document.createElement('span');
    span.textContent=name;
    span.style.color=colors[i];
    return span;
  }));
}
const isHead = () => ['A', 'A*'].includes($('method').value);
const fmt = (v, d = 2) => (v == null ? '—' : Number(v).toFixed(d));
const sign = (v, d = 2) => (v == null ? '—' : (v > 0 ? '+' : '') + fmt(v, d));
const side = (v) => (v > 0 ? '左侧 ↑' : v < 0 ? '右侧 ↓' : '不判断');
function choose(recorded) {
  labelSites(['H00','B03','B09','B13']);
  pause();
  closed = recorded;
  summaryView = true;
  if (archive) {
    URL.revokeObjectURL(archive);
    archive = null;
  }
  $('raw').hidden = true;
  $('liveStatus').hidden = true;
  if (recorded) {
    const [a, b, c] = store.closed.key.split('/');
    $('scene').value = a;
    $('side').value = b;
    $('seed').value = c;
    $('first').value = '1';
    $('method').value = 'E';
  }
  const method = $('method').value,
    scene = $('scene').value;
  $('first').disabled = method === 'A' || method === 'B';
  $('side').disabled = scene === 'common' || scene === 'clean';
  if ($('side').disabled) $('side').value = '1';
  key = [scene, $('side').value, $('seed').value].join('/');
  field = store.maps[key];
  run = closed ? store.closed : store.runs[key + '/' + $('first').value];
  const arm = closed ? { path: 'closed', result: run.result } : run.answers[method];
  answer = arm.result;
  path = store.paths[arm.path];
  samples = closed ? run.samples : run.samples[arm.path];
  fieldImage = new Image();
  fieldImage.onload = drawMap;
  fieldImage.src = field.image;
  until = answer.anomaly && method !== 'A' ? 315 : 100;
  $('seek').max = path.nodes.length - 1;
  n = until;
  put('closed', closed ? '✓ 闭环记录' : '闭环记录');
  put('where', closed ? '4 × QEMU · 闭环记录' : '配对回放 · ' + method);
  put(
    'provenance',
    `${closed ? '4 个 ARM 实例 · 50 Hz 原始记录' : 'MuJoCo 轨迹 + 测点模型'} / OpenFOAM v2606 · 种子 ${run.seed} · 显示 10 Hz`,
  );
  series = names.map((_, i) => samples.map((row) => row[i]));
  render();
}
function canvas(id) {
  const el = $(id),
    dpr = Math.min(2, window.devicePixelRatio || 1),
    w = el.clientWidth,
    h = el.clientHeight;
  if (el.width !== Math.round(w * dpr) || el.height !== Math.round(h * dpr)) {
    el.width = Math.round(w * dpr);
    el.height = Math.round(h * dpr);
  }
  const c = el.getContext('2d');
  c.setTransform(dpr, 0, 0, dpr, 0, 0);
  c.clearRect(0, 0, w, h);
  const line = (x, y, x1, y1, col, width = 1, dash = []) => {
    c.strokeStyle = col;
    c.lineWidth = width;
    c.setLineDash(dash);
    c.beginPath();
    c.moveTo(x, y);
    c.lineTo(x1, y1);
    c.stroke();
    c.setLineDash([]);
  };
  const text = (s, x, y, col = soft, align = 'left', size = 11) => {
    c.font = `${size}px Menlo, Consolas, monospace`;
    c.fillStyle = col;
    c.textAlign = align;
    c.fillText(s, x, y);
  };
  const dot = (x, y, r, col, stroke) => {
    c.fillStyle = col;
    c.beginPath();
    c.arc(x, y, r, 0, Math.PI * 2);
    c.fill();
    if (stroke) {
      c.lineWidth = 1.5;
      c.strokeStyle = stroke;
      c.stroke();
    }
  };
  const arrow = (x, y, xe, ye, col, width = 1.3, head = 6) => {
    line(x, y, xe, ye, col, width);
    const theta = Math.atan2(ye - y, xe - x);
    for (const a of [theta - 0.49, theta + 0.49])
      line(xe, ye, xe - head * Math.cos(a), ye - head * Math.sin(a), col, width);
  };
  return { c, w, h, line, text, dot, arrow };
}
function drawMap() {
  if (!path || $('work').hidden) return;
  const { c, w, h, line, text, dot, arrow } = canvas('map');
  const show = $('show').checked,
    s = Math.min((w - 30) / (near ? 2.3 : 5.4), (h - 24) / (near ? 1.14 : 2.04));
  const headX = path.nodes[n][0][0] / 1000;
  const cx = near ? headX - 0.73 : 0.3,
    x = (a) => w / 2 + (a - cx) * s,
    y = (b) => h * 0.5 - b * s;
  const pt = (q) => [x(q[0] * 0.001), y(q[1] * 0.001)];
  const minX = Math.max(14, x(-2.4)),
    maxX = Math.min(w - 14, x(3));
  const minY = Math.max(9, y(1.44)),
    maxY = Math.min(h - 14, y(-1.44));
  if (!Number.isFinite(s) || s <= 0) return;
  c.save();
  c.beginPath();
  c.rect(minX, minY, maxX - minX, maxY - minY);
  c.clip();
  c.fillStyle = '#152f3b';
  c.fillRect(0, 0, w, h);
  if (show && fieldImage?.naturalWidth) {
    c.drawImage(fieldImage, x(-2.4), y(1.44), 5.4 * s, 2.88 * s);
  }
  for (let a = -24; a <= 30; a++) {
    line(x(a / 10), minY, x(a / 10), maxY, a % 5 ? '#a3dae00b' : '#a3dae025');
  }
  for (let a = -14; a <= 14; a++) {
    line(minX, y(a / 10), maxX, y(a / 10), a % 5 ? '#a3dae00b' : '#a3dae025');
  }
  line(minX, y(0), maxX, y(0), '#ffffff63', 1, [4, 5]);
  const dir = +$('side').value;
  if (show) {
    for (const [px, py, u, v] of field.vectors) {
      const a = x(px),
        b = y(py),
        l = Math.min(320, s * 2.4);
      if (b > minY + 31 && b < maxY - 25 && Math.abs(b - y(0)) > 30)
        arrow(a, b, a + u * l, b - v * l, '#d2fbff65', 1, 4);
    }
    if (['baffle', 'low_slab'].includes($('scene').value)) {
      const top = y(dir === 1 ? 0.96 : -0.12);
      c.fillStyle = '#263743';
      c.fillRect(x(1.56), top, s * 0.24, s * 0.84);
      c.strokeStyle = '#c5d1d6';
      c.strokeRect(x(1.56), top, s * 0.24, s * 0.84);
      for (let j = 0; j < 4; j++)
        line(x(1.56), top + s * (0.2 * j + 0.2), x(1.8), top + s * (0.2 * j + 0.02), '#9baeb8aa');
    }
    if (!$('side').disabled) {
      const a = x(3) - 3;
      line(a, y(0.24 * dir), a, y(0.72 * dir), '#ffca64', 5);
      if (!near) {
        const v = y(0.48 * dir) - (dir > 0 ? 16 : -23);
        c.fillStyle = '#11222bc9';
        c.fillRect(a - 64, v - 13, 59, 18);
        text('参考入口', a - 11, v, '#fff7e8', 'right', 11);
      }
    }
  }
  const ready = n >= until && answer;
  if (ready && answer.hint_y_m != null) {
    const u = x(3) - 4,
      v = y(answer.hint_y_m);
    line(...pt(path.xy[94][0]), u, v, '#92ffe1be', 1.7, [5, 5]);
    dot(u, v, 6, mint, '#083b39');
    if (!near) {
      const yy = v + (v < y(0) ? 19 : -12);
      c.fillStyle = '#0b3337d9';
      c.fillRect(u - 64, yy - 13, 59, 18);
      text('建议复核', u - 11, yy, '#baffee', 'right', 11);
    }
  }
  if (!isHead() && path.pose[n]) {
    for (const at of [165, 238, 313]) {
      if (at >= n) continue;
      const points = path.links[at].map(pt);
      for (let i = 0; i < 16; i++) line(...points[i], ...points[i + 1], '#a6d5e746', 2, [4, 3]);
    }
  }
  const body = path.links[n].map(pt);
  c.save();
  c.shadowColor = '#00141fba';
  c.shadowBlur = 4;
  c.shadowOffsetY = 2;
  for (let i = 0; i < 16; i++) {
    const [a, b] = body[i],
      [u, v] = body[i + 1],
      sprite = pics[store.body[i]];
    if (!sprite?.naturalWidth) continue;
    c.save();
    c.translate((a + u) / 2, (b + v) / 2);
    c.rotate(Math.atan2(b - v, a - u));
    c.drawImage(sprite, -s * 0.14, -s * 0.08, s * 0.28, s * 0.16);
    c.restore();
  }
  c.restore();
  const positions = path.nodes[n].map(pt);
  for (let i = 0; i < (isHead() ? 1 : 4); i++) {
    const [a, b] = positions[i],
      sign = i % 2 === 0 ? -1 : 1;
    const v = b + sign * Math.min(h * 0.158, 57);
    line(a, b, a, v, colors[i], 1.2);
    dot(a, b, 4.6, colors[i], '#10232e');
    c.fillStyle = '#0a1a25ee';
    c.beginPath();
    c.roundRect(a - 19, v - 10, 38, 20, 5);
    c.fill();
    text(names[i], a, v + 4, colors[i], 'center', 11);
  }
  if (ready && answer.gradient_side) {
    const [a, b] = positions[0],
      q = answer.gradient_side;
    const av = a + 20,
      bv = b - q * Math.min(44, h * 0.16);
    arrow(av, b, av, bv, red, 2.4, 8);
    if (w > 450 || near) text('增浓', av + 7, bv + 3, '#fec0ae', 'left', 11);
  }
  if (show) {
    c.fillStyle = '#0c1e29dd';
    c.beginPath();
    c.roundRect(minX + 8, minY + 8, Math.min(maxX - minX - 16, 226), 24, 5);
    c.fill();
    text('参考切片  z = 30 mm  /  仅供复核', minX + 16, minY + 24, '#d7edef', 'left', 11);
  } else text('参考场已隐藏', minX + 12, minY + 23, soft);
  if (show && w > 400) {
    const u = maxX - 158,
      v = maxY - 19,
      bar = c.createLinearGradient(u, v, u + 80, v);
    store.palette.forEach((col, i) => bar.addColorStop(i / 8, col));
    c.fillStyle = bar;
    c.fillRect(u, v, 80, 6);
    text('Δ0', u - 6, v + 7, ink, 'right', 10);
    text('1000 ppm', u + 86, v + 7, ink, 'left', 10);
  }
  const ruler = near ? 0.25 : 0.5;
  line(minX + 12, maxY - 15, minX + 12 + ruler * s, maxY - 15, ink, 1.8);
  text(ruler + ' m', minX + 12, maxY - 22, ink);
  c.restore();
  if (w > 410) text('Y ↑    X →', maxX - 9, minY + 23, ink, 'right', 11);
}
function drawLines() {
  const { c, w, h, line, text, dot } = canvas('lines');
  const left = 37,
    right = w - 13,
    bottom = h - 22,
    top = 12;
  const values = (isHead() ? series.slice(0, 1) : series).flat().filter((a) => a != null);
  const lo = Math.floor(Math.min(420, ...values) / 20) * 20,
    hi = Math.ceil(Math.max(480, ...values) / 20) * 20;
  const span = Math.max(inTrial ? 360 : 10, samples.length - 1);
  const x = (i) => left + (i * (right - left)) / span,
    y = (v) => top + ((hi - v) * (bottom - top)) / (hi - lo);
  for (const t of store.ends) {
    if (10 * t > span) break;
    const a = x(10 * t);
    c.fillStyle = '#68cfb214';
    c.fillRect(x(10 * t - 12), top, a - x(10 * t - 12), bottom - top);
    line(a, top, a, bottom, '#70adab80', 1, [3, 4]);
  }
  for (let k = 0; k <= 2; k++) {
    const val = lo + ((hi - lo) * k) / 2;
    line(left, y(val), right, y(val), '#304653');
    text(val, left - 7, y(val) + 4, soft, 'right', 10);
  }
  for (let t = 0; t * 10 <= span; t += w < 410 && span > 370 ? 10 : 5)
    text(t + 's', x(t * 10), h - 5, soft, 'center', 10);
  series.forEach((values, j) => {
    if (isHead() && j) return;
    for (let i = 1; i < values.length; i++) {
      if (values[i] == null || values[i - 1] == null) continue;
      line(x(i - 1), y(values[i - 1]), x(i), y(values[i]), colors[j] + (i > n ? '33' : 'ee'), 1.7);
    }
    if (values[n] != null) dot(x(n), y(values[n]), 3.3, colors[j], '#10212d');
  });
  line(x(n), top - 4, x(n), bottom, ink, 1.2);
}
function weights(result) {
  const { c, w, h, line, text } = canvas('weights');
  const values = result?.profile;
  const mid = w / 2,
    base = h - 19;
  line(0, base, w, base, '#628696');
  line(mid, 3, mid, base + 3, '#68818f', 1, [2, 3]);
  text('右  −Y', 0, h - 4, soft, 'left', 10);
  text('左  +Y', w, h - 4, soft, 'right', 10);
  if (!values) {
    text(result ? '未形成候选分布' : '等待有效证据', mid, base * 0.59, soft, 'center', 11);
    return;
  }
  const peak = Math.max(...values),
    u = w / values.length;
  for (let k = 0; k < values.length; k++) {
    const height = ((base - 4) * values[k]) / peak;
    c.fillStyle = k > 54 ? mint : orange;
    c.fillRect(k * u, base - height, Math.max(0.8, u - 0.7), height);
  }
}
function render() {
  const t = n / 10,
    ready = n >= until,
    ans = ready ? answer : null;
  $('seek').value = n;
  put(
    'time',
    inTrial ? fmt(t, 1) + ' s · 直播' : fmt(t, 1) + ' / ' + fmt((samples.length - 1) / 10, 1) + ' s',
  );
  const action = run.events?.filter(([at]) => at <= t).at(-1)?.[1];
  const phase = {
    verify_left: '左转复核',
    verify_right: '右转复核',
    hold: '保持',
    no_turn: '保持',
    heading_reached: '航向到位',
    turn_limit: '试探上限',
    recover: '按计长收缆',
    off: '已解除使能',
    cancelled: '已停止',
  };
  const step =
    phase[action] ??
    (t < 0.6
      ? '初始静置'
      : t < 1
        ? '使能'
        : t < 4.2
          ? '接近测区'
          : t < 4.8
            ? '停稳'
            : t < 10
              ? '直列初筛'
              : t < 31.5
                ? path.pose[n] === 2
                  ? '向左采样'
                  : path.pose[n] === 3
                    ? '向右采样'
                    : '直列观测'
                : '回中');
  put('phase', step);
  const ps = path.nodes[n],
    p = ps[0],
    q = ps[3],
    d = Math.hypot(p[0] - q[0], p[1] - q[1]);
  const trans = ps.map((a) => ((a[1] - q[1]) * (p[0] - q[0]) - (a[0] - q[0]) * (p[1] - q[1])) / d);
  const span = isHead() ? '单测点' : `跨度 ${Math.round(Math.max(...trans) - Math.min(...trans))} mm`;
  put('span', `${span} · 航向 ${sign(path.yaw[n], 1)}°` + (closed ? ` · 缆 ${path.payout[n]} mm` : ''));
  put(
    'judge',
    ans
      ? ans.side
        ? '方向建议'
        : ans.reason === 'below_threshold'
          ? '未检出'
          : ans.reason === 'cancelled'
            ? '已停止'
            : '证据不足'
      : '采样中',
  );
  put('gradient', ans ? side(ans.gradient_side) : '—');
  put('choice', ans ? side(ans.side) : '—');
  $('gradient').style.color = ans?.gradient_side ? red : soft;
  $('choice').style.color = ans?.side ? mint : soft;
  let reason = ans
    ? explanations[ans.reason]
    : inTrial
      ? '采集四路串口读数。浅色条为取样窗口。'
      : '浅色条为取样窗口，后续读数以暗色显示。';
  if (ans?.side) {
    reason =
      ans.gradient_side !== ans.side
        ? '局部增浓与入口分处两侧。按风速回溯，优先复核' + (ans.side > 0 ? '左侧。' : '右侧。')
        : '候选位于已知端墙 X = 3 m 上。' +
          (ans.wind_used ? '已按气流修正。' : '仅按气体梯度估计，未校正侧风。');
    if (ans.thermal_used) reason += '热斑方位支持该侧。';
  }
  put('reason', reason);
  const method = $('method').value,
    fused = ['E', 'Ew', 'E0'].includes(method);
  const u = run.wind[0]?.map((x) => x[1]).sort((a, b) => a - b),
    wind = u ? (u[1] + u[2]) / 2 : null;
  const details = [
    ['横向梯度', ans?.gradient ? `${sign(ans.gradient[1], 1)} ppm/m` : '—'],
    ['直列横向风速', fused && t >= 9.4 && wind != null ? `${sign(wind * 1000, 1)} mm/s` : '—'],
    [
      '热斑方位',
      fused && method !== 'Ew' && t >= 9.4 && run.ray != null
        ? sign((run.ray * 180) / Math.PI, 1) + '°'
        : '—',
    ],
    ['候选横向位置', ans?.hint_y_m != null ? sign(ans.hint_y_m, 3) + ' m' : '—'],
  ];
  $('details').innerHTML = details.map(([k, v]) => `<div>${k}<b>${v}</b></div>`).join('');
  const mirrored = ['D', 'E', 'A*', 'E0', 'Ew'].includes(method) && t >= 31.5;
  $('values').innerHTML = path.xy[n]
    .map(
      (v, i) =>
        `<tr><td style="color:${colors[i]}" class="${isHead() && i ? 'inactive' : ''}">${names[i]}</td><td>${sign(v[0] / 1000)}</td><td>${sign(v[1] / 1000, 3)}</td><td style="color:${colors[i]}">${isHead() && i ? '未用' : (samples[n][i] ?? '—')}</td><td>${mirrored && !(isHead() && i) ? sign(run.delta[i], 1) : '—'}</td></tr>`,
    )
    .join('');
  drawMap();
  drawLines();
  weights(ans);
}
function pause() {
  playing = false;
  cancelAnimationFrame(timeline);
  put('play', '▶');
}
function animate(t) {
  if (!playing) return;
  if (!last) last = t;
  let delta = Math.floor(((t - last) * speed) / 100);
  if (delta > 0) {
    last += (delta * 100) / speed;
    n = Math.min(n + delta, samples.length - 1);
    render();
  }
  if (n >= samples.length - 1) pause();
  else timeline = requestAnimationFrame(animate);
}
$('play').onclick = () => {
  if (playing) {
    pause();
    return;
  }
  if (summaryView || n === samples.length - 1) n = 0;
  summaryView = false;
  last = 0;
  playing = true;
  put('play', 'Ⅱ');
  timeline = requestAnimationFrame(animate);
};
$('reset').onclick = () => {
  pause();
  summaryView = false;
  n = 0;
  render();
};
$('rate').onchange = () => {
  speed = +$('rate').value;
  last = 0;
};
$('seek').oninput = () => {
  pause();
  summaryView = false;
  n = +$('seek').value;
  render();
};
$('lines').onclick = (e) => {
  if (inTrial) return;
  pause();
  summaryView = false;
  const box = e.target.getBoundingClientRect();
  n = Math.min(
    samples.length - 1,
    Math.max(
      0,
      Math.round(((e.clientX - box.left - 37) / (box.width - 50)) * Math.max(10, samples.length - 1)),
    ),
  );
  render();
};
$('closed').onclick = () => choose(true);
for (const name of scenarioControls) $(name).onchange = () => choose(false);
$('show').onchange = drawMap;
$('zoom').onclick = () => {
  near = !near;
  put('zoom', near ? '全景' : '阵列近景');
  drawMap();
};
function compare() {
  const set = $('group').value,
    filtered = store.summary.filter((r) => r.chamber === set),
    negative = ['clean', 'common'].includes(set);
  const headers = negative
    ? ['方法', '无定向源对照', '未指', '误指', '记录', '误指率', '异常数']
    : ['方法', '有源配对结果', '正确', '错误', '不判', '正确率', '误差中位'];
  const header = headers
    .map(
      (h, i) =>
        `<div class="${i === 2 ? 'key good' : i === 3 ? 'key bad' : i === 4 ? 'key' : ''}">${h}</div>`,
    )
    .join('');
  $('scores').innerHTML =
    `<div class="scores-row">${header}</div>` +
    filtered
      .map((r) => {
        const total = +(negative ? r.negative : r.positive),
          a = negative ? total - r.false_side : +r.correct,
          b = +(negative ? r.false_side : r.wrong);
        const val = negative ? fmt((100 * b) / total, 1) : fmt(r.success_pct, 1);
        const label = negative
          ? r.false_anomaly
          : r.median_wall_error_m
            ? `${fmt(100 * r.median_wall_error_m, 1)} cm`
            : '—';
        return `<div class="scores-row"><strong><em>${r.method}</em>${store.labels[r.method]}</strong><div class="sbar"><div style="width:${(100 * a) / total}%;background:${mint}"></div><div style="width:${(100 * b) / total}%;background:${red}"></div></div><b class="good">${a}</b><b class="bad">${b}</b><b class="muted">${negative ? total : r.abstain}</b><b>${val}%</b><b>${label}</b></div>`;
      })
      .join('');
}
$('group').onchange = compare;
function tab(stats) {
  pause();
  $('simulate').hidden = stats || !canRun;
  $('stats').hidden = !stats;
  $('work').hidden = stats;
  $('compare').classList.toggle('on', stats);
  $('replay').classList.toggle('on', !stats);
  stats ? compare() : render();
}
$('compare').onclick = () => tab(true);
$('replay').onclick = () => tab(false);
$('save').onclick = () => {
  const a = document.createElement('a');
  let rows;
  if ($('stats').hidden) {
    rows = [
      [
        'source',
        'scene',
        'reference_side',
        'first',
        'seed',
        'method',
        'sec',
        'yaw_deg',
        'payout_mm',
        ...names.flatMap((s) => ['est_x_' + s + '_mm', 'est_y_' + s + '_mm', 'display_ppm_' + s]),
        'gy_ppm_m',
        'hint_side',
        'reason',
      ],
      ...samples.map((s, i) => [
        closed ? 'QEMU_SIL_4' : 'REPLAY',
        $('scene').value,
        $('side').disabled ? 0 : $('side').value,
        $('first').value,
        run.seed,
        $('method').value,
        fmt(i / 10, 1),
        path.yaw[i],
        path.payout[i],
        ...s.flatMap((v, k) => [...path.xy[i][k], isHead() && k ? '' : (v ?? '')]),
        ...(i >= until && answer ? [answer.gradient?.[1] ?? '', answer.side, answer.reason] : ['', '', '']),
      ]),
    ];
  } else rows = [Object.keys(store.summary[0]), ...store.summary.map(Object.values)];
  a.href = URL.createObjectURL(
    new Blob(['\ufeff' + rows.map((v) => v.join(',')).join('\n')], { type: 'text/csv' }),
  );
  a.download = $('stats').hidden ? 'S1-DSA-view-10Hz.csv' : 'S1-DSA-scores.csv';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
};
function statusLine(text, error = false) {
  $('liveStatus').hidden = false;
  $('liveStatus').classList.toggle('error', error);
  put('liveText', text);
}
function toggleRun(active) {
  inTrial = active;
  for (const k of [...scenarioControls, 'play', 'rate', 'reset', 'seek', 'closed', 'compare', 'save'])
    $(k).disabled = active;
  if (!active) $('side').disabled = ['clean', 'common'].includes($('scene').value);
  $('simulate').classList.toggle('running', active);
  $('simulate').disabled = false;
  put('simulate', active ? '停止仿真' : '运行闭环');
}
function begin() {
  $('method').value = $('liveMethod').value;
  choose(false);
  toggleRun(true);
  const options = {
    scene: $('scene').value,
    side: +$('side').value,
    first: +$('first').value,
    sample: +$('seed').value,
    width: +$('space').value,
    recover: $('recover').checked,
    ...(supportsDocks ? {dock: +$('dock').value, method: $('method').value} : {}),
  };
  statusLine('正在启动四个独立的 ARM 仿真实例…');
  const ws = new WebSocket('ws://' + location.host + '/trial');
  socket = ws;
  let started = false,
    done = false, binding='';
  ws.onopen = () => ws.send(JSON.stringify(options));
  ws.onmessage = (e) => {
    if (e.data instanceof Blob) {
      archive = URL.createObjectURL(e.data);
      $('raw').href = archive;
      $('raw').hidden = false;
      return;
    }
    const frame = JSON.parse(e.data);
    if(frame.inventory){
      labelSites(frame.sites);
      binding=frame.inventory.map(v=>`${v.site}: ${v.rom}`).join(' / ');
      return;
    }
    if (frame.error) {
      statusLine(frame.error, true);
      if (started) put('where', '联调中断');
      done = true;
      return;
    }
    if (frame.end) {
      done = true;
      answer = frame.result;
      run.events = frame.events;
      if (!Number.isFinite(until) || answer.reason === 'cancelled') until = n;
      const end = answer.reason === 'cancelled' ? '已停止' : '已完成';
      const home = run.events.some((v) => v[1] === 'cable_home')
        ? ' · 计长归零'
        : run.events.some((v) => v[1] === 'recovery_limit')
          ? ' · 回撤超时'
          : '';
      statusLine(
        `${end} · 每节点 ${frame.frames} 帧 · 末航向 ${sign(frame.heading, 2)}° · 峰值 ${fmt(frame.peak, 2)} N·m${home} · ${frame.neutral ? '输出已关闭' : '输出状态未知'}`,
      );
      put('where', '本次闭环 · 可回放');
      return;
    }
    if (!started) {
      started = true;
      closed = true;
      answer = null;
      until = Infinity;
      path = { links: [], nodes: [], xy: [], pose: [], yaw: [], payout: [] };
      samples = [];
      series = names.map(() => []);
      run = { seed: run.seed };
      put('closed', '示例记录');
      put('where', '4 × QEMU · 运行中');
      put('provenance', binding || `本机闭环 · 4 × ARM / 50 Hz · 种子 ${run.seed} · 显示 10 Hz`);
      statusLine(
        `四节点采集中 · 净宽 ${options.width} mm · ${options.recover ? '启用收缆回撤' : '复核后停车'}`,
      );
    }
    for (const k of Object.keys(path)) path[k].push(frame[k]);
    samples.push(frame.sample);
    series.forEach((v, j) => v.push(frame.sample[j]));
    n = samples.length - 1;
    for (const k of ['wind', 'ray', 'delta', 'events']) run[k] = frame[k];
    if (frame.result) {
      answer = frame.result;
      until = n;
    }
    $('seek').max = n;
    render();
  };
  ws.onclose = () => {
    socket = null;
    toggleRun(false);
    if (!done) {
      statusLine('联调连接中断，请检查本机实验台服务。', true);
      put('where', '联调中断');
    }
    render();
  };
}
$('simulate').hidden = !canRun;
$('edition').hidden = canRun;
$('simulate').onclick = () => {
  if (inTrial) {
    $('simulate').disabled = true;
    put('simulate', '停止中…');
    if (socket.readyState === WebSocket.OPEN) socket.send('stop');
    else socket.close();
    return;
  }
  pause();
  put(
    'scenario',
    [
      store.scenes[$('scene').value],
      $('side').disabled ? '无定向源' : $('side').selectedOptions[0].text,
      $('first').selectedOptions[0].text + '首扫',
      $('seed').selectedOptions[0].text,
    ].join(' · '),
  );
  $('setup').showModal();
};
$('cancel').onclick = () => $('setup').close();
$('settings').onsubmit = (e) => {
  e.preventDefault();
  $('setup').close();
  begin();
};
window.addEventListener('resize', () => {
  if (!$('work').hidden) render();
});
choose(true);
