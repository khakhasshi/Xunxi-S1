import * as T from './vendor/three.module.min.js';

const $ = (id) => document.getElementById(id);
const presets = {
  intro: {
    name: '物资搜索',
    target: [1.7, 0.06],
    objects: [
      { kind: 'crate', xy: [2.8, 0.86], rot: 0 },
      { kind: 'pipe', xy: [4.35, -0.95], rot: 1 },
      { kind: 'rubble', xy: [4.9, 0.54], rot: 0 },
    ],
  },
  detour: {
    name: '障碍绕行',
    target: [4.45, 0.42],
    objects: [
      { kind: 'crate', xy: [2.65, 0], rot: 0 },
      { kind: 'wall', xy: [3.65, -0.95], rot: 0 },
      { kind: 'rubble', xy: [5.1, 1.1], rot: 0 },
    ],
  },
  blocked: {
    name: '封堵断墙',
    target: [2.4, 0],
    objects: [
      { kind: 'wall', xy: [1.6, -0.7], rot: 0 },
      { kind: 'wall', xy: [1.6, 0.7], rot: 0 },
      { kind: 'pipe', xy: [1.6, -1.62], rot: 1 },
      { kind: 'pipe', xy: [1.6, 1.62], rot: 1 },
      { kind: 'crate', xy: [2.9, 0.95], rot: 0 },
    ],
  },
  staggered: {
    name: '错位断墙',
    target: [3.4, 0.7],
    objects: [
      { kind: 'wall', xy: [1.5, -0.2], rot: 0 },
      { kind: 'pipe', xy: [2.4, 1.3], rot: 0 },
      { kind: 'crate', xy: [2.1, -0.6], rot: 0 },
      { kind: 'wall', xy: [2.8, -0.6], rot: 0 },
    ],
  },
  empty: { name: '自定义场景', target: [2.2, 0], objects: [] },
};
const clone = (x) => JSON.parse(JSON.stringify(x));
let level = clone(presets.intro),
  catalog,
  tool = 'select',
  selected = null,
  rotation = 0;
let running = false,
  ready = false,
  ws = null,
  history = [],
  cursor = 0,
  playing = false,
  last = 0,
  eventsKey = '';
const phaseNames = {
  boot: '启动自检',
  armed: '使能',
  scan0: '直列采样',
  scan2: '左摆采样',
  scan3: '右摆采样',
  survey: '判断方向',
  drive: '自主搜索',
  prepare: '预转向',
  reverse: '倒车调姿',
  confirm: '目标复核',
  found: '找到目标',
  blocked: '局部规划停车',
  model_wait: '等待模型',
  model_action: '模型驾驶',
  model_error: '模型调用失败',
  model_stop: '模型主动停止',
  collision: '发生碰撞',
  boundary: '越过边界',
  fault: '保护停机',
  timeout: '任务超时',
  stopped: '已停止',
  lost: '目标丢失',
};
const container = $('viewport'),
  scene = new T.Scene();
scene.background = new T.Color(0xbacace);
scene.fog = new T.FogExp2(0xbacace, 0.035);
const camera = new T.PerspectiveCamera(39, 1, 0.015, 90);
camera.up.set(0, 0, 1);
let renderer, software;
try {
  renderer = new T.WebGLRenderer({ antialias: true, alpha: false, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.7));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  renderer.outputColorSpace = T.SRGBColorSpace;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  container.prepend(renderer.domElement);
} catch {
  const canvas = document.createElement('canvas');
  container.prepend(canvas);
  software = canvas.getContext('2d');
}
const surface = renderer?.domElement || software.canvas;
const focus = new T.Vector3(1.8, 0, 0.03);
let az = -1.32,
  el = 0.79,
  distance = 7.9,
  following = false;
function setCamera() {
  camera.position.set(
    focus.x + distance * Math.cos(el) * Math.cos(az),
    focus.y + distance * Math.cos(el) * Math.sin(az),
    focus.z + distance * Math.sin(el),
  );
  camera.lookAt(focus);
  camera.updateMatrixWorld();
}
function cameraView(mode) {
  following = mode === 'follow';
  if (following) {
    focus.copy(links[0]?.position || new T.Vector3(0, 0, 0.06));
    distance = 2.25;
    az = -1.26;
    el = 0.5;
  } else {
    focus.set(2, 0, 0.03);
    distance = 7;
    az = mode === 'overhead' ? -Math.PI / 2 : -1.32;
    el = mode === 'overhead' ? 1.568 : 0.79;
    for (let i = 0; i < 70; i++) {
      setCamera();
      if (
        [
          [-2.15, -1.95],
          [-2.15, 1.95],
          [6.15, -1.95],
          [6.15, 1.95],
        ].every(([x, y]) => {
          const v = new T.Vector3(x, y, 0).project(camera);
          return Math.abs(v.x) < 0.96 && Math.abs(v.y) < 0.8;
        })
      )
        break;
      distance *= 1.04;
    }
  }
  for (const id of ['overview', 'follow', 'overhead']) $(id).classList.toggle('active', id === mode);
  setCamera();
}
const sun = new T.DirectionalLight(0xfff1da, 3.0);
sun.position.set(-1.5, -3.2, 7);
sun.castShadow = true;
Object.assign(sun.shadow.camera, { left: -7, right: 7, top: 5, bottom: -5, near: 0.1, far: 20 });
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.normalBias = 0.006;
scene.add(sun, new T.HemisphereLight(0xf1fbff, 0x8c887d, 2));
const materials = new Map();
function mat(color, metal = 0.04) {
  const id = color + ':' + metal;
  if (!materials.has(id))
    materials.set(id, new T.MeshStandardMaterial({ color, roughness: 0.7, metalness: metal }));
  return materials.get(id);
}
function box(parent, size, pos, color, metal = 0) {
  const mesh = new T.Mesh(new T.BoxGeometry(...size), mat(color, metal));
  mesh.position.set(...pos);
  parent.add(mesh);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}
box(scene, [8.22, 3.82, 0.13], [2, 0, -0.095], 0x516a6d);
const ground = box(scene, [8, 3.6, 0.04], [2, 0, -0.02], 0xadbbb7);
const grid = new T.Group();
function line(points, color, parent = grid) {
  const geo = new T.BufferGeometry().setFromPoints(points.map((p) => new T.Vector3(...p)));
  const l = new T.Line(geo, new T.LineBasicMaterial({ color }));
  parent.add(l);
  return l;
}
for (let i = -8; i <= 24; i++)
  line(
    [
      [i / 4, -1.8, 0.002],
      [i / 4, 1.8, 0.002],
    ],
    i % 4 === 0 ? 0x708b89 : 0x96a9a5,
  );
for (let i = -7; i <= 7; i++)
  line(
    [
      [-2, i / 4, 0.002],
      [6, i / 4, 0.002],
    ],
    i % 4 === 0 ? 0x708b89 : 0x96a9a5,
  );
scene.add(grid);
for (let i = 0; i < 32; i++)
  for (const side of [-1, 1])
    box(scene, [0.16, 0.06, 0.01], [-1.85 + i * 0.247, side * 1.837, -0.015], i % 2 ? 0x40575c : 0xe0ae56);
function patch(x, y, w, h, color) {
  const m = new T.Mesh(
    new T.PlaneGeometry(w, h),
    new T.MeshBasicMaterial({ color, transparent: true, opacity: 0.24, depthWrite: false }),
  );
  m.position.set(x, y, 0.003);
  scene.add(m);
}
patch(-0.56, 0, 1.97, 0.39, 0x287e86);
function boardText(str, x, y, w, h) {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 96;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#375c60';
  ctx.font = 'bold 46px monospace';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(str, 256, 48);
  const mesh = new T.Mesh(
    new T.PlaneGeometry(w, h),
    new T.MeshBasicMaterial({ map: new T.CanvasTexture(c), transparent: true, depthWrite: false }),
  );
  mesh.position.set(x, y, 0.006);
  scene.add(mesh);
}
boardText('S1 / ENTRY', -0.65, -0.34, 0.93, 0.17);
boardText('FIELD  01   //   8.0 x 3.6 m', 3.95, -1.55, 2.3, 0.2);
for (let x = 0; x <= 5; x++) boardText(`${x}m`, x, 1.59, 0.35, 0.12);
const objects = new T.Group(),
  markers = new T.Group(),
  robot = new T.Group();
scene.add(objects, markers, robot);
let links = [],
  rest = [],
  bodyNames = [],
  assetMeshes = [],
  objectMeshes = [],
  beacon = null,
  halo = null,
  ghost = null,
  highlight = null,
  trail = null,
  planned = null;
const ray = new T.Raycaster(),
  floorPlane = new T.Plane(new T.Vector3(0, 0, 1), 0);
function cleanup(g) {
  g.traverse((o) => {
    o.geometry?.dispose();
    if (o.material && !Array.from(materials.values()).includes(o.material)) o.material.dispose();
  });
  g.removeFromParent();
}
function obstacle(o, index) {
  const g = new T.Group();
  g.position.set(...o.xy, 0);
  g.rotation.z = (o.rot * Math.PI) / 2;
  for (const [type, [dx, dy, z], size, tilt, angle] of catalog[o.kind].parts) {
    let m;
    if (type === 'box') {
      m = box(
        g,
        size.map((v) => 2 * v),
        [dx, dy, z],
        { crate: 0x997d51, wall: 0x879397, rubble: 0x777d81 }[o.kind],
      );
      m.rotation.z = (angle * Math.PI) / 180;
    } else {
      m = new T.Mesh(new T.CylinderGeometry(size[0], size[0], 2 * size[1], 28, 1), mat(0x697e84, 0.55));
      m.position.set(dx, dy, z);
      m.castShadow = true;
      g.add(m);
      for (const sign of [-1, 1]) {
        const rim = new T.Mesh(
          new T.CylinderGeometry(size[0] + 0.008, size[0] + 0.008, 0.035, 28),
          mat(0x516268, 0.6),
        );
        rim.position.set(dx, dy + sign * (size[1] - 0.025), z);
        g.add(rim);
      }
    }
  }
  if (o.kind === 'crate') {
    for (const x of [-0.13, 0.13]) {
      box(g, [0.034, 0.445, 0.012], [x, 0, 0.435], 0x51493e);
      for (const s of [-1, 1]) box(g, [0.034, 0.01, 0.43], [x, s * 0.219, 0.215], 0x51493e);
    }
    box(g, [0.16, 0.009, 0.087], [0, -0.225, 0.26], 0xe0ce93);
  }
  if (o.kind === 'wall')
    for (let i = 0; i < 8; i++)
      box(g, [0.012, 0.145, 0.065], [0.131, -0.6 + i * 0.171, 0.32], i % 2 ? 0x41484a : 0xe9b552);
  g.userData.index = index;
  return g;
}
function makeBeacon(xy) {
  const g = new T.Group();
  g.position.set(...xy, 0);
  box(g, [0.13, 0.13, 0.06], [0, 0, 0.03], 0x28454b);
  const lens = new T.Mesh(new T.OctahedronGeometry(0.085), mat(0x00c697, 0.25));
  lens.position.z = 0.15;
  g.add(lens);
  for (const radius of [0.14, 0.27]) {
    const ring = new T.Mesh(
      new T.RingGeometry(radius - 0.008, radius, 64),
      new T.MeshBasicMaterial({ color: 0x008a77, side: T.DoubleSide }),
    );
    ring.position.z = 0.008;
    g.add(ring);
  }
  halo = lens;
  return g;
}
function rebuild() {
  for (const o of [...objects.children]) cleanup(o);
  objectMeshes = level.objects.map((o, i) => obstacle(o, i));
  if (objectMeshes.length) objects.add(...objectMeshes);
  if (beacon) cleanup(beacon);
  beacon = makeBeacon(level.target);
  beacon.visible = $('signal').value !== 'absent';
  scene.add(beacon);
  if (highlight) cleanup(highlight);
  highlight = null;
  if (Number.isInteger(selected) && objectMeshes[selected]) {
    highlight = new T.BoxHelper(objectMeshes[selected], 0xffa01b);
    scene.add(highlight);
  }
  $('sceneTitle').textContent = level.name;
  $('selection').textContent =
    selected === 'target'
      ? '已选目标 · 点空地移动'
      : Number.isInteger(selected)
        ? `已选 ${catalog[level.objects[selected].kind].label} #${selected + 1} · 点空地移动`
        : `障碍 ${level.objects.length} / 36 · 未选择`;
  $('rotate').disabled = running || (!Number.isInteger(selected) && !catalog[tool]);
  $('delete').disabled = running || !Number.isInteger(selected);
}
function setPose(frame) {
  frame.bodies.forEach((a, i) => {
    links[i].position.set(a[0], a[1], a[2]);
    links[i].quaternion.set(a[4], a[5], a[6], a[3]);
  });
  frame.ports?.forEach((p, i) => markers.children[i].position.set(...p));
  if (following) {
    focus.lerp(links[0].position, 0.2);
    setCamera();
  }
}
function restPose() {
  if (!rest.length) return;
  const names = ['H00', `B0${$('slot').value}`, 'B09', 'B13'];
  const ports = names.map((s, i) => {
    const a = rest[bodyNames.indexOf(s)],
      v = i ? new T.Vector3(0.047, -0.0024, 0.0377) : new T.Vector3(-0.16142, 0, -0.016);
    return v
      .applyQuaternion(new T.Quaternion(a[4], a[5], a[6], a[3]))
      .add(new T.Vector3(...a.slice(0, 3)))
      .toArray();
  });
  setPose({ bodies: rest, ports });
  nodes(names, [null, null, null, null]);
}
async function loadRobot() {
  const response = await fetch('/robot');
  if (!response.ok) throw Error('机器人网格加载失败');
  const bytes = await response.arrayBuffer(),
    len = new DataView(bytes).getUint32(0, true);
  const meta = JSON.parse(new TextDecoder().decode(new Uint8Array(bytes, 4, len)));
  const base = len + 4;
  rest = meta.rest;
  bodyNames = meta.bodies;
  links = rest.map(() => {
    const g = new T.Group();
    robot.add(g);
    return g;
  });
  assetMeshes = meta.meshes.map(([offset, nv, nf]) => {
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.BufferAttribute(new Float32Array(bytes, base + offset, nv * 3), 3));
    g.setIndex(new T.BufferAttribute(new Uint32Array(bytes, base + offset + nv * 12, nf * 3), 1));
    g.computeVertexNormals();
    return g;
  });
  for (const [body, geom, p, q, rgb] of meta.parts) {
    const color = new T.Color().setRGB(...rgb, T.SRGBColorSpace);
    const m = new T.Mesh(assetMeshes[geom], mat(color.getHex(), 0.22));
    m.position.set(...p);
    m.quaternion.set(q[1], q[2], q[3], q[0]);
    m.castShadow = true;
    m.receiveShadow = true;
    links[body].add(m);
  }
  for (let i = 0; i < 4; i++)
    markers.add(new T.Mesh(new T.SphereGeometry(0.014, 10, 8), mat(i ? 0x00bdaa : 0xffb11f)));
}
function project(v) {
  const p = v.clone().project(camera);
  return [((p.x + 1) * surface.clientWidth) / 2, ((1 - p.y) * surface.clientHeight) / 2];
}
function cpuPaint() {
  const ctx = software,
    w = surface.clientWidth,
    h = surface.clientHeight;
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = '#c1cfd0';
  ctx.fillRect(0, 0, w, h);
  function poly(points, fill, stroke) {
    ctx.beginPath();
    points
      .map((p) => project(new T.Vector3(...p)))
      .forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    if (fill) {
      ctx.closePath();
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (stroke) {
      ctx.strokeStyle = stroke;
      ctx.stroke();
    }
  }
  poly(
    [
      [-2, -1.8, 0],
      [6, -1.8, 0],
      [6, 1.8, 0],
      [-2, 1.8, 0],
    ],
    '#afbfba',
    '#475e63',
  );
  for (let x = -2; x <= 6; x += 0.25)
    poly(
      [
        [x, -1.8, 0],
        [x, 1.8, 0],
      ],
      null,
      '#98aba6',
    );
  for (let y = -1.75; y <= 1.8; y += 0.25)
    poly(
      [
        [-2, y, 0],
        [6, y, 0],
      ],
      null,
      '#98aba6',
    );
  const faces = [];
  function solid(parent, hx, hy, hz, color) {
    const vs = [];
    for (const z of [-hz, hz])
      for (const [x, y] of [
        [-hx, -hy],
        [hx, -hy],
        [hx, hy],
        [-hx, hy],
      ])
        vs.push(parent.localToWorld(new T.Vector3(x, y, z)));
    for (const idx of [
      [0, 1, 5, 4],
      [1, 2, 6, 5],
      [2, 3, 7, 6],
      [3, 0, 4, 7],
      [4, 5, 6, 7],
    ]) {
      const f = idx.map((i) => vs[i]);
      faces.push([f.reduce((s, v) => s + v.distanceToSquared(camera.position), 0) / 4, f, color]);
    }
  }
  objects.traverse((o) => {
    if (o.isMesh) {
      o.geometry.computeBoundingBox();
      const s = o.geometry.boundingBox.getSize(new T.Vector3()).multiplyScalar(0.5);
      solid(o, s.x, s.y, s.z, '#' + o.material.color.getHexString());
    }
  });
  links.forEach((g, i) => {
    const name = bodyNames[i];
    if (!name?.includes('_')) {
      const c = new T.Object3D();
      g.add(c);
      c.position.x = name === 'H00' ? -0.075 : 0.052;
      solid(c, name === 'H00' ? 0.08 : 0.047, 0.039, 0.035, '#dc892a');
      g.remove(c);
    }
  });
  if (beacon?.visible) {
    const c = new T.Object3D();
    beacon.add(c);
    c.position.z = 0.09;
    solid(c, 0.065, 0.065, 0.09, '#18aa96');
    beacon.remove(c);
  }
  faces
    .sort((a, b) => b[0] - a[0])
    .forEach(([, f, c]) =>
      poly(
        f.map((v) => v.toArray()),
        c,
        '#52656a',
      ),
    );
  for (const [track, color] of [
    [trail, '#009788'],
    [planned, '#b98626'],
  ]) {
    if (!track) continue;
    const arr = track.geometry.attributes.position.array;
    const pts = [];
    for (let i = 0; i < arr.length; i += 3) pts.push([arr[i], arr[i + 1], arr[i + 2]]);
    poly(pts, null, color);
  }
  if (ghost) {
    const [x, y] = project(ghost.position);
    ctx.strokeStyle = '#008576';
    ctx.strokeRect(x - 8, y - 8, 16, 16);
  }
}
function resize() {
  const w = container.clientWidth,
    h = container.clientHeight;
  if (renderer) renderer.setSize(w, h, false);
  else {
    surface.width = w;
    surface.height = h;
  }
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  setCamera();
}
new ResizeObserver(resize).observe(container);
function pointer(e) {
  const r = surface.getBoundingClientRect();
  ray.setFromCamera(
    new T.Vector2((2 * (e.clientX - r.left)) / r.width - 1, 1 - (2 * (e.clientY - r.top)) / r.height),
    camera,
  );
  return ray.ray.intersectPlane(floorPlane, new T.Vector3());
}
function ghostAt(p) {
  if (ghost) cleanup(ghost);
  ghost = null;
  if (running || !p || tool === 'select') return;
  const xy = snap(p);
  ghost = new T.Mesh(
    tool === 'target'
      ? new T.RingGeometry(0.21, 0.23, 48)
      : new T.PlaneGeometry(2 * catalog[tool].size[0], 2 * catalog[tool].size[1]),
    new T.MeshBasicMaterial({ color: 0x0c8578, transparent: true, opacity: 0.48, side: T.DoubleSide }),
  );
  ghost.rotation.z = (rotation * Math.PI) / 2;
  ghost.position.set(...xy, 0.01);
  scene.add(ghost);
}
const snap = (p) => [Math.round(p.x * 10) / 10, Math.round(p.y * 10) / 10];
function validate(candidate) {
  const [tx, ty] = candidate.target;
  if (tx < 0.65 || tx > 5.6 || Math.abs(ty) > 1.45) return '目标请放在前方搜索区：X 0.65–5.60 m，Y ±1.45 m。';
  if (candidate.objects.length > 36) return '最多可放置 36 个障碍。';
  const boxes = [];
  for (const o of candidate.objects) {
    let [a, b] = catalog[o.kind].size;
    if (o.rot % 2) [a, b] = [b, a];
    const [x, y] = o.xy;
    if (x - a < -2 || x + a > 6 || y - b < -1.8 || y + b > 1.8) return '障碍不能超出场界。';
    if (x - a < 0.4 && x + a > -1.55 && Math.abs(y) < b + 0.18) return '请留出入口和机器人启动空间。';
    if (Math.abs(x - tx) < a + 0.1 && Math.abs(y - ty) < b + 0.1) return '目标不能与障碍重叠。';
    if (
      boxes.some(([px, py, pa, pb]) => Math.abs(x - px) < a + pa - 0.001 && Math.abs(y - py) < b + pb - 0.001)
    )
      return '障碍重叠，请另选位置。';
    boxes.push([x, y, a, b]);
  }
  return '';
}
function note(msg, error = false) {
  $('notice').textContent = msg;
  $('notice').classList.toggle('error', error);
}
function resetRun() {
  $('gaitReadout').textContent =
    $('motion').value === 'wave'
      ? '开阔处启用 22° 行进波，速度设定不变。'
      : '原基准：直列轮驱，单关节转向偏置不超过 3°。';
  $('verdict').hidden = true;
  playing = false;
  history = [];
  cursor = 0;
  eventsKey = '';
  if (trail) {
    cleanup(trail);
    trail = null;
  }
  if (planned) {
    cleanup(planned);
    planned = null;
  }
  $('mode').textContent = '场景编辑';
  $('clock').textContent = '0.0 s';
  $('phase').textContent = '准备布场';
  $('speed').textContent = $('pull').textContent = '—';
  $('frames').textContent = '运行后可回放';
  $('seek').max = 0;
  $('seek').value = 0;
  $('seek').disabled = $('play').disabled = true;
  $('stamp').textContent = '0.0 s';
  $('play').textContent = '▶ 回放';
  events([[0, '等待任务开始']]);
  restPose();
}
function commit(candidate, msg) {
  const err = validate(candidate);
  if (err) {
    note(err, true);
    return false;
  }
  level = candidate;
  resetRun();
  rebuild();
  note(msg);
  persist();
  return true;
}
function persist() {
  try {
    localStorage.setItem(
      's1play.v1',
      JSON.stringify({
        level,
        slot: $('slot').value,
        method: $('method').value,
        signal: $('signal').value,
        motion: $('motion').value,
      }),
    );
  } catch {}
}
function toolMode(id) {
  tool = id;
  rotation = 0;
  selected = null;
  document
    .querySelectorAll('[data-tool]')
    .forEach((b) => b.classList.toggle('active', b.dataset.tool === id));
  container.dataset.edit = String(id !== 'select');
  $('tip').textContent =
    id === 'select'
      ? '点选物件，再点空地移动 · 拖动旋转 · 滚轮缩放'
      : `点击地面放置${id === 'target' ? '目标' : catalog[id].label} · R 旋转 · Esc 选择`;
  if (ghost) cleanup(ghost);
  ghost = null;
  rebuild();
}
let drag = null;
surface.addEventListener('pointerdown', (e) => {
  if (!ready) return;
  drag = { x: e.clientX, y: e.clientY, startX: e.clientX, startY: e.clientY, moved: false };
  surface.setPointerCapture(e.pointerId);
});
surface.addEventListener('pointermove', (e) => {
  if (!ready) return;
  if (drag) {
    if (Math.hypot(e.clientX - drag.startX, e.clientY - drag.startY) > 4) drag.moved = true;
    if (drag.moved) {
      az -= (e.clientX - drag.x) * 0.008;
      el = T.MathUtils.clamp(el + (e.clientY - drag.y) * 0.007, 0.18, 1.568);
      setCamera();
    }
    drag.x = e.clientX;
    drag.y = e.clientY;
  }
  ghostAt(pointer(e));
});
surface.addEventListener('pointercancel', () => {
  drag = null;
});
surface.addEventListener('pointerup', (e) => {
  if (!drag) return;
  const moved = drag.moved;
  drag = null;
  if (moved || running) return;
  const p = pointer(e);
  if (!p) return;
  const xy = snap(p),
    c = clone(level);
  if (tool === 'target') {
    c.target = xy;
    commit(c, '目标位置已更新。');
    return;
  }
  if (tool !== 'select') {
    c.objects.push({ kind: tool, xy, rot: rotation });
    commit(c, `已放置${catalog[tool].label}。`);
    return;
  }
  const hits = ray.intersectObjects(beacon.visible ? [...objectMeshes, beacon] : objectMeshes, true);
  if (hits.length) {
    let obj = hits[0].object;
    while (obj && obj !== beacon && !objectMeshes.includes(obj)) obj = obj.parent;
    selected = obj === beacon ? 'target' : objectMeshes.indexOf(obj);
    rebuild();
    return;
  }
  if (selected === 'target') {
    c.target = xy;
    commit(c, '目标已移动。');
  } else if (Number.isInteger(selected)) {
    c.objects[selected].xy = xy;
    commit(c, '障碍已移动。');
  }
});
surface.addEventListener('pointerleave', () => {
  if (ghost) cleanup(ghost);
  ghost = null;
});
surface.addEventListener(
  'wheel',
  (e) => {
    e.preventDefault();
    distance = T.MathUtils.clamp(distance * Math.exp(e.deltaY * 0.0012), 0.6, 16);
    setCamera();
  },
  { passive: false },
);
surface.addEventListener('contextmenu', (e) => e.preventDefault());
for (const id of ['overview', 'follow', 'overhead']) $(id).onclick = () => cameraView(id);
document.querySelectorAll('[data-tool]').forEach((b) => (b.onclick = () => toolMode(b.dataset.tool)));
$('rotate').onclick = () => {
  if (Number.isInteger(selected)) {
    const c = clone(level);
    c.objects[selected].rot = (c.objects[selected].rot + 1) % 4;
    commit(c, '朝向已更新。');
  } else {
    rotation = (rotation + 1) % 4;
    note(`下一件障碍朝向 ${rotation * 90}°`);
  }
};
$('delete').onclick = () => {
  if (Number.isInteger(selected)) {
    const c = clone(level);
    c.objects.splice(selected, 1);
    selected = null;
    commit(c, '障碍已删除。');
  }
};
$('clear').onclick = () => {
  selected = null;
  commit({ ...level, objects: [] }, '已清空障碍，目标保留。');
};
$('preset').onchange = () => {
  selected = null;
  commit(clone(presets[$('preset').value]), '预设已载入，可继续布置。');
  toolMode('select');
  cameraView('overview');
};
const driverMode = () =>
  $('driver').querySelector('input:checked').value === 'classic' ? 'classic' : $('authority').value;
let modelCatalog = {},
  loadingModels = false;
function driverInfo() {
  const key = $('drivingModel').value,
    entry = modelCatalog[key];
  $('driverInfo').textContent =
    driverMode() === 'classic'
      ? '本地规划器，不调用模型。'
      : entry
        ? `Bedrock · ${entry.name} / ${entry.variant || '模型默认档'}，按用量计费。`
        : loadingModels
          ? '正在读取 Bedrock 模型目录…'
          : '模型目录不可用；可重选「大模型」重试。';
  $('start').disabled = running || !ready || (driverMode() !== 'classic' && !entry);
}
async function loadModels() {
  if (loadingModels || $('drivingModel').length) return;
  loadingModels = true;
  driverInfo();
  try {
    const res = await fetch('/models');
    if (!res.ok) throw Error('模型目录不可用');
    const data = await res.json();
    modelCatalog = data.models;
    for (const [id, m] of Object.entries(modelCatalog).sort((a, b) => a[1].name.localeCompare(b[1].name))) {
      $('drivingModel').add(new Option(m.name, id));
    }
    let preferred = data.default;
    try {
      preferred = localStorage.getItem('s1play.model') || preferred;
    } catch {}
    $('drivingModel').value = modelCatalog[preferred] ? preferred : data.default;
  } catch {
    note('读取 Bedrock 模型失败，纯算法仍可使用。', true);
  } finally {
    loadingModels = false;
    driverInfo();
  }
}
for (const k of ['slot', 'method', 'driver', 'signal', 'motion', 'authority', 'drivingModel'])
  $(k).onchange = () => {
    resetRun();
    const modelDriving = driverMode() !== 'classic';
    $('authorityLabel').hidden = !modelDriving;
    $('modelLabel').hidden = !modelDriving;
    $('motion').disabled = driverMode() === 'model-vector';
    $('pilotPanel').hidden = !modelDriving;
    if (modelDriving) loadModels();
    if (k === 'drivingModel') {
      try {
        localStorage.setItem('s1play.model', $('drivingModel').value);
      } catch {}
    }
    driverInfo();
    $('pilotTrace').textContent = '只发送传感器观测与动作历史。';
    rebuild();
    persist();
    note('配置已更新，下次启动生效。');
  };
document.addEventListener('keydown', (e) => {
  if (running || !ready || e.target.matches('select,input')) return;
  if (e.key === 'Escape') toolMode('select');
  if (e.key.toLowerCase() === 'r' && !$('rotate').disabled) $('rotate').click();
  if (e.key === 'Delete' && !$('delete').disabled) $('delete').click();
});
function nodes(names, ppm) {
  $('nodes').replaceChildren(
    ...names.map((n, i) => {
      const d = document.createElement('div'),
        b = document.createElement('b');
      d.textContent = n;
      b.textContent = ppm[i] ?? '—';
      d.append(b);
      return d;
    }),
  );
}
function events(list) {
  $('events').replaceChildren(
    ...list.map(([t, s]) => {
      const li = document.createElement('li'),
        time = document.createElement('time');
      time.textContent = t.toFixed(1) + ' s';
      li.append(time, document.createTextNode(s));
      return li;
    }),
  );
  $('events').scrollTop = $('events').scrollHeight;
}
function show(i) {
  cursor = i;
  const f = history[i];
  if (!f) return;
  $('gaitReadout').textContent = `当前：${f.gait} · 最大偏航关节角 ${f.yaw_peak_deg}°`;
  $('pilotPanel').hidden = !f.pilot;
  if (f.pilot) {
    const p = f.pilot,
      row = p.last,
      obs = row?.observation;
    $('pilotTrace').textContent = [
      `${modelCatalog[p.model.id]?.name || p.model.id} / ${p.model.variant || '模型默认档'} · 已调用 ${p.count} 次`,
      row ? `模型动作：${JSON.stringify(row.decision ?? '无有效动作')}` : '等待首个决策…',
      `发送 MCU：[模式, mm/s, mdeg, 姿态] ${JSON.stringify(p.command)}`,
      p.ack?.joints_deg
        ? `逐轴回读 J01…J15 (°)：${p.ack.joints_deg.join(' / ')}\n四轮轴 PWM (‰)：${p.ack.wheel_pwm.join(' / ')} · 卷盘 ${p.ack.winch_mm_s} mm/s\n采气泵：${JSON.stringify(p.ack.pumps)}`
        : '',
      p.ack
        ? `MCU 遥测：模式 ${p.ack.mode} · 轮速 ${p.ack.wheel_speed_mm_s} mm/s · 泵${p.ack.pump_on ? '开' : '关'} · J01 目标 ${p.ack.j01_target_deg}°`
        : '',
      row ? `本次推理 ${row.latency_s}s · ${row.result ?? '执行中'}` : '',
      obs ? `发给模型的观测：\n${JSON.stringify(obs, null, 2)}` : '',
    ].join('\n');
  }
  $('verdict').hidden = !f.status;
  if (f.status) {
    $('verdict').classList.toggle('failed', f.status !== 'found');
    $('verdict').querySelector('b').textContent = phaseNames[f.status];
    $('verdict').querySelector('span').textContent = f.detail;
  }
  if (!running) $('mode').textContent = f.status ? phaseNames[f.status] : '历史回放';
  setPose(f);
  nodes(f.sites, f.ppm);
  $('clock').textContent = f.t.toFixed(1) + ' s';
  $('speed').textContent = f.speed + ' mm/s';
  $('pull').textContent = f.pull.toFixed(2) + ' N';
  $('phase').textContent = phaseNames[f.phase] ?? f.phase;
  $('stamp').textContent = f.t.toFixed(1) + ' s';
  $('seek').value = i;
  const key = f.events.length + ':' + f.events.at(-1)?.[1];
  if (key !== eventsKey) {
    eventsKey = key;
    events(f.events);
  }
  if (trail) cleanup(trail);
  trail = null;
  if (planned) cleanup(planned);
  planned =
    f.plan?.length > 1
      ? line(
          f.plan.map(([x, y]) => [x, y, 0.012]),
          0xb98626,
          scene,
        )
      : null;
  if (i > 0)
    trail = line(
      history
        .slice(0, i + 1)
        .filter((v, j) => j % 2 === 0)
        .map((v) => [...v.bodies[0].slice(0, 2), 0.009]),
      0x008b80,
      scene,
    );
}
function lock(yes) {
  running = yes;
  $('start').disabled = yes || !ready;
  $('stop').disabled = !yes;
  for (const id of [
    'preset',
    'slot',
    'method',
    'driver',
    'signal',
    'motion',
    'authority',
    'drivingModel',
    'clear',
  ])
    $(id).disabled = yes;
  if (!yes && driverMode() === 'model-vector') $('motion').disabled = true;
  driverInfo();
  document.querySelectorAll('[data-tool]').forEach((b) => (b.disabled = yes));
  if (yes) {
    $('rotate').disabled = $('delete').disabled = true;
  } else rebuild();
}
let activeRun = null,
  reconnectTimer = null,
  retries = 0,
  stopPending = false,
  modelPaused = false;
const storageKey = 's1play.mission.v1';
function saveRun(run) {
  try {
    if (run) sessionStorage.setItem(storageKey, JSON.stringify(run));
    else sessionStorage.removeItem(storageKey);
  } catch {}
}
function relayButton(message) {
  $('relay').hidden = !message;
  $('relay').textContent = message || '';
}
function attachRun(start = false) {
  if (!activeRun || ws) return;
  clearTimeout(reconnectTimer);
  const run = activeRun;
  let ended = false,
    backlog = 0;
  const socket = new WebSocket(`ws://${location.host}/mission`);
  ws = socket;
  socket.onopen = () =>
    socket.send(
      JSON.stringify({ ticket: run.ticket, after: history.length, ...(start ? { start: run.cfg } : {}) }),
    );
  socket.onmessage = (e) => {
    if (ws !== socket) return;
    const f = JSON.parse(e.data);
    if (f.attached === run.ticket) {
      backlog = f.available;
      modelPaused = Boolean(f.retry_reason);
      relayButton(modelPaused ? '↻　重新请求模型，续接原任务' : '');
      if (!start) note(modelPaused ? f.retry_reason : '已续接原任务，正在补回记录。');
      if (stopPending) socket.send('stop');
      return;
    }
    if (f.error) {
      ended = true;
      note(f.error, true);
      $('phase').textContent = '运行错误';
      $('mode').textContent = '任务中断';
      return;
    }
    if (f.seq <= history.length) return;
    if (f.seq !== history.length + 1) {
      socket.close();
      return;
    }
    history.push(f);
    if (f.seq < backlog && !f.status) return;
    retries = 0;
    $('seek').max = history.length - 1;
    show(history.length - 1);
    $('frames').textContent = `${history.length} 帧 · 仿真 10 Hz`;
    if (f.seq > backlog) modelPaused = Boolean(f.retry_reason);
    relayButton(modelPaused && !f.status ? '↻　重新请求模型，续接原任务' : '');
    note(
      modelPaused
        ? f.retry_reason || '模型等待续接，输出关闭。'
        : f.detail || f.events.at(-1)?.[1] || '搜索中',
      modelPaused || (!!f.status && f.status !== 'found' && f.status !== 'stopped'),
    );
    if (f.status) {
      ended = true;
      $('mode').textContent = phaseNames[f.status];
      $('tip').textContent = f.detail + ` · ${f.off ? '输出已关闭' : '未确认输出归零'}`;
      saveRun(null);
    }
  };
  socket.onclose = () => {
    if (ws !== socket) return;
    ws = null;
    if (ended) {
      saveRun(null);
      activeRun = null;
      stopPending = false;
      modelPaused = false;
      relayButton('');
      lock(false);
      $('seek').disabled = $('play').disabled = history.length < 2;
      $('start').textContent = '▶　重新开始';
      return;
    }
    $('mode').textContent = '等待续接';
    note('连接中断，保留原任务与已收帧。', true);
    relayButton('↻　续接原任务');
    if (++retries <= 8) reconnectTimer = setTimeout(() => attachRun(), Math.min(500 * 2 ** retries, 10000));
  };
}
$('relay').onclick = () => {
  if (ws?.readyState === 1 && modelPaused) {
    ws.send('retry');
    modelPaused = false;
    relayButton('');
    note('保持输出关闭，重新请求同一模型。');
  } else {
    retries = 0;
    attachRun();
  }
};
$('start').onclick = () => {
  const err = validate(level);
  if (err) {
    note(err, true);
    return;
  }
  resetRun();
  toolMode('select');
  lock(true);
  note('正在连接四个 QEMU 节点…');
  $('mode').textContent = '实时任务';
  $('tip').textContent = '运行中 · 拖动旋转视角，滚轮缩放';
  activeRun = {
    ticket: crypto.randomUUID().replaceAll('-', ''),
    name: level.name,
    cfg: {
      target: level.target,
      objects: level.objects,
      slot: +$('slot').value,
      method: $('method').value,
      motion: $('motion').value,
      driver: driverMode(),
      ...(driverMode() !== 'classic' ? { model: $('drivingModel').value } : {}),
      signal: $('signal').value,
    },
  };
  saveRun(activeRun);
  retries = 0;
  attachRun(true);
};
$('stop').onclick = () => {
  stopPending = true;
  if (ws?.readyState === 1) {
    ws.send('stop');
    $('stop').disabled = true;
    note('正在解除使能…');
  } else attachRun();
};
$('seek').oninput = () => {
  playing = false;
  $('play').textContent = '▶ 回放';
  show(+$('seek').value);
};
$('play').onclick = () => {
  playing = !playing;
  if (playing && cursor >= history.length - 1) show(0);
  last = 0;
  $('play').textContent = playing ? 'Ⅱ 暂停' : '▶ 回放';
};
function animate(t) {
  if (playing && t - last >= 100) {
    last = t;
    if (cursor < history.length - 1) show(cursor + 1);
    else {
      playing = false;
      $('play').textContent = '▶ 回放';
    }
  }
  if (halo) halo.rotation.z = t * 0.001;
  if (renderer) renderer.render(scene, camera);
  else if (ready) cpuPaint();
  requestAnimationFrame(animate);
}
async function init() {
  catalog = await (await fetch('/catalog')).json();
  try {
    const saved = JSON.parse(localStorage.getItem('s1play.v1'));
    if (saved?.level && !validate(saved.level)) {
      level = saved.level;
      if (['3', '5'].includes(saved.slot)) $('slot').value = saved.slot;
      if (['E', 'Ew'].includes(saved.method)) $('method').value = saved.method;
      if (['wave', 'straight'].includes(saved.motion)) $('motion').value = saved.motion;
      if (['normal', 'absent', 'decoy'].includes(saved.signal)) $('signal').value = saved.signal;
      $('preset').value = Object.keys(presets).find((k) => presets[k].name === level.name) || 'empty';
    }
  } catch {
    /* Ignore obsolete saved scenes. */
  }
  await loadRobot();
  ready = true;
  restPose();
  toolMode('select');
  cameraView('overview');
  resize();
  lock(false);
  let pending;
  try {
    pending = JSON.parse(sessionStorage.getItem(storageKey));
  } catch {}
  if (pending?.ticket && pending.cfg) {
    const cfg = pending.cfg;
    level = { name: pending.name, target: cfg.target, objects: cfg.objects };
    $('slot').value = cfg.slot;
    $('method').value = cfg.method;
    $('signal').value = cfg.signal;
    $('motion').value = cfg.motion;
    if (cfg.driver !== 'classic') {
      $('driver').querySelector('input[value=model]').checked = true;
      $('authority').value = cfg.driver;
      $('modelLabel').hidden = $('authorityLabel').hidden = false;
      await loadModels();
      $('drivingModel').value = cfg.model;
    }
    activeRun = pending;
    resetRun();
    rebuild();
    lock(true);
    note('正在续接此标签页的原任务…');
    attachRun();
  }
  if (software) note('当前使用 CPU 三维预览；物理与任务仍由 MuJoCo 执行。');
  requestAnimationFrame(animate);
}
init().catch((e) => {
  note('加载失败：' + e.message, true);
  $('tip').textContent = '请检查本机服务后刷新';
});
