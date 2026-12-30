import { ModelView } from './model.js';
import { distance, offset, norm, turn, compass, dirLabel, parseOrigin } from './geo.js';

const $ = id => document.getElementById(id);
const native = window.Native;
const HOME = [37.4785, 127.1420]; // 위치를 찾기 전 처음 보여 줄 위례 부근
const ALIGNED = 10;

const state = Object.assign({ version: 1, points: [], origin: null, modelName: '', alarm: false },
  JSON.parse(native.loadData() || '{}'));
let shots = JSON.parse(native.loadShots() || '[]');
let me = null;
let pose = null;          // {h, p, r, low}
let fov = { short: 50, long: 64 };
let current = null;       // 촬영 중인 포인트
let dir = 0;
let view = 'live';
let saving = false;
let model = null;
let modelReady = false;
let fileOrigin = null;    // 뼈대 파일에 적혀 있던 기준점

// ---------- 공통 ----------
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  const { data, ...rest } = props;
  Object.assign(node, rest);
  Object.assign(node.dataset, data);
  node.append(...children.filter(c => c != null));
  return node;
}
let toastTimer;
function toast(text) {
  $('toast').textContent = text;
  $('toast').classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $('toast').classList.remove('show'), 3500);
}
const shotDirs = p => new Set(shots.filter(s => s.pointId === p.id).map(s => s.dir));
const isDone = p => { const s = shotDirs(p); return p.dirs.length > 0 && p.dirs.every(d => s.has(d)); };
function save() {
  native.saveData(JSON.stringify({ ...state, doneIds: state.points.filter(isDone).map(p => p.id) }));
}
function openDialog(...children) {
  const d = $('dialog');
  d.replaceChildren(...children);
  if (!d.open) d.showModal();
}
const closeDialog = () => $('dialog').close();
function confirmDialog(text, action, run) {
  openDialog(el('h2', { textContent: text }), el('div', { className: 'actions' },
    el('button', { textContent: '취소', onclick: closeDialog }),
    el('button', { textContent: action, className: 'danger', onclick: () => { closeDialog(); run(); } })));
}
const meters = m => (m < 1000 ? `${Math.round(m)}m` : `${(m / 1000).toFixed(1)}km`);

// ---------- 지도 ----------
function makeMap(id, options) {
  const map = L.map(id, { zoomControl: false, ...options }).setView(HOME, 15);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 21, maxNativeZoom: 19, attribution: '© OpenStreetMap' }).addTo(map);
  map.attributionControl.setPrefix(false);
  return map;
}
const map = makeMap('map');
const mini = makeMap('mini', { dragging: true });
const layers = { map: L.layerGroup().addTo(map), mini: L.layerGroup().addTo(mini) };
const icon = (className, html = '') => L.divIcon({ className, html, iconSize: null });
const mine = [map, mini].map(m => ({
  map: m,
  dot: L.marker(HOME, { icon: icon('me'), interactive: false, zIndexOffset: 500 }),
  circle: L.circle(HOME, { radius: 10, color: '#2468d8', weight: 1, fillOpacity: .1, interactive: false }),
}));
const cone = (from, deg, reach, half) =>
  [from, ...[-half, -half / 2, 0, half / 2, half].map(x => offset(from, deg + x, reach))].map(p => [p.lat, p.lon]);
const liveCone = L.polygon([], { color: '#2468d8', weight: 1, fillOpacity: .3, interactive: false }).addTo(mini);
const goalCone = L.polygon([], { color: '#e4572e', weight: 2, dashArray: '5 4', fillOpacity: .12, interactive: false }).addTo(mini);

function drawPoints() {
  layers.map.clearLayers();
  layers.mini.clearLayers();
  for (const p of state.points) {
    const cls = `pin${isDone(p) ? ' done' : ''}`;
    L.circle([p.lat, p.lon], { radius: p.radius, color: '#e4572e', weight: 1, fillOpacity: .06, interactive: false }).addTo(layers.map);
    const marker = L.marker([p.lat, p.lon], { icon: icon(cls, ''), draggable: true, autoPan: true }).addTo(layers.map);
    marker.getElement().textContent = p.code;
    marker.on('click', () => startShoot(p));
    marker.on('dragend', () => {
      const at = marker.getLatLng();
      Object.assign(p, { lat: at.lat, lon: at.lng });
      save(); refresh();
      toast(`${p.code} 위치를 옮겼습니다`);
    });
    const small = L.marker([p.lat, p.lon], { icon: icon(cls), interactive: false }).addTo(layers.mini);
    small.getElement().textContent = p.code;
  }
}

let moved = false;
map.on('contextmenu', e => editPoint(null, { lat: e.latlng.lat, lon: e.latlng.lng }));

// ---------- 포인트 목록 ----------
function drawList() {
  const groups = new Map();
  for (const p of state.points) groups.set(p.target, [...(groups.get(p.target) || []), p]);
  const list = $('list');
  list.replaceChildren();
  if (!state.points.length) {
    list.append(el('p', { textContent: '지도를 길게 누르면 그 자리에 포인트가 생깁니다. 지금 서 있는 곳이면 "+ 추가"를 누르세요.' }));
  }
  for (const [target, points] of groups) {
    list.append(el('h3', { textContent: `${target} · ${points.filter(isDone).length}/${points.length} 완료` }));
    const far = p => (me ? distance(me, p) : 0);
    for (const p of [...points].sort((a, b) => far(a) - far(b))) {
      const taken = p.dirs.filter(d => shotDirs(p).has(d)).length;
      const near = me && far(p) <= p.radius;
      const facts = `${taken}/${p.dirs.length}방향${me ? ` · ${meters(far(p))}` : ''}`;
      list.append(el('div', { className: `row${isDone(p) ? ' done' : ''}${near ? ' near' : ''}` },
        el('button', { className: 'open', onclick: () => startShoot(p) },
          el('b', { textContent: p.code }), el('span', { textContent: p.hint ? `${facts} · ${p.hint}` : facts })),
        el('button', { textContent: '수정', onclick: () => editPoint(p) })));
    }
  }
  $('alarm').setAttribute('aria-pressed', state.alarm);
  $('alarm').textContent = state.alarm ? '도착 알림 켜짐' : '도착 알림 꺼짐';
}
function refresh() { drawPoints(); drawList(); }

function nextCode(target) {
  const used = state.points.filter(p => p.target === target).map(p => Number(/^P(\d+)$/.exec(p.code)?.[1] || 0));
  return `P${String(Math.max(0, ...used) + 1).padStart(2, '0')}`;
}

function editPoint(p, at) {
  const draft = p ? { ...p, dirs: [...p.dirs] }
    : { ...at, target: state.points.at(-1)?.target || '', code: '', radius: 20, hint: '', dirs: [0, 90, 180, 270] };
  const target = el('input', { value: draft.target, placeholder: '예: 중앙타워', maxLength: 40 });
  const hint = el('input', { value: draft.hint, placeholder: '예: 간판이 가운데 오게', maxLength: 80 });
  const radius = el('input', { value: draft.radius, type: 'number', min: 5, max: 200, inputMode: 'numeric' });
  const chips = el('div', { className: 'chips' });
  const drawChips = () => {
    const all = [...new Set([0, 45, 90, 135, 180, 225, 270, 315, ...draft.dirs])].sort((a, b) => a - b);
    chips.replaceChildren(...all.map(d => el('button', {
      textContent: dirLabel(d), className: draft.dirs.includes(d) ? 'on' : '',
      onclick: () => {
        draft.dirs = draft.dirs.includes(d) ? draft.dirs.filter(x => x !== d) : [...draft.dirs, d].sort((a, b) => a - b);
        drawChips();
      },
    })), el('button', {
      textContent: '+ 지금 보는 방향',
      onclick: () => {
        if (!pose) return toast('방향을 아직 읽지 못했습니다');
        const d = Math.round(pose.h) % 360;
        if (!draft.dirs.includes(d)) draft.dirs = [...draft.dirs, d].sort((a, b) => a - b);
        drawChips();
      },
    }));
  };
  drawChips();
  openDialog(
    el('h2', { textContent: p ? `${p.target} ${p.code}` : '새 촬영 포인트' }),
    el('label', {}, '대상 건물이나 거리', target),
    el('label', { style: 'margin:0' }, '찍을 방향'), chips,
    el('label', {}, '촬영 기준 (선택)', hint),
    el('label', {}, '도착 알림 거리 (m)', radius),
    el('div', { className: 'actions' },
      p && el('button', {
        textContent: '삭제', className: 'danger',
        onclick: () => confirmDialog(`${p.target} ${p.code} 포인트를 삭제할까요? 찍은 사진은 남습니다.`, '삭제', () => {
          state.points = state.points.filter(x => x !== p); save(); refresh();
        }),
      }),
      el('button', { textContent: '취소', onclick: closeDialog }),
      el('button', {
        textContent: '저장', className: 'primary',
        onclick: () => {
          draft.target = target.value.trim();
          if (!draft.target) return toast('대상 이름을 적어 주세요');
          if (!draft.dirs.length) return toast('찍을 방향을 하나 이상 골라 주세요');
          draft.hint = hint.value.trim();
          draft.radius = Math.min(200, Math.max(5, Number(radius.value) || 20));
          if (!p || p.target !== draft.target) draft.code = nextCode(draft.target);
          if (p) Object.assign(p, draft);
          else state.points.push({ id: crypto.randomUUID(), ...draft });
          save(); refresh(); closeDialog();
        },
      })));
}

// ---------- 메뉴 ----------
function menu() {
  const item = (title, note, onclick) => el('button', { onclick }, title, el('small', { textContent: note }));
  const targets = [...new Set(shots.map(s => s.target))];
  openDialog(el('h2', { textContent: '메뉴' }), el('div', { className: 'menu' },
    item('뼈대 파일 넣기 (.glb)', state.modelName || '아직 없음. 임시 상자로 표시합니다', () => { closeDialog(); native.importModel(); }),
    item('뼈대 기준점', fileOrigin ? '뼈대 파일에 적힌 값을 씁니다' : state.origin ? `${state.origin.first}, ${state.origin.second}` : '뼈대의 (0, 0, 0)이 실제로 어디인지 입력합니다', originDialog),
    item('포인트 목록 내보내기', '친구에게 보내거나 백업할 때 씁니다', () => { closeDialog(); native.exportPoints(JSON.stringify({ version: 1, points: state.points }, null, 1)); }),
    item('포인트 목록 가져오기', '받은 목록을 지금 목록에 합칩니다', () => { closeDialog(); native.importPoints(); }),
    ...targets.map(t => item(`${t} 사진 내보내기`, `${shots.filter(s => s.target === t).length}장을 위치와 방향 기록과 함께 압축합니다`, () => { closeDialog(); native.exportPhotos(t); }))),
  el('div', { className: 'actions' }, el('button', { textContent: '닫기', onclick: closeDialog })));
}

function originDialog() {
  const o = state.origin || { first: '', second: '' };
  const first = el('input', { value: o.first, inputMode: 'decimal', placeholder: '위도 또는 동쪽 좌표' });
  const second = el('input', { value: o.second, inputMode: 'decimal', placeholder: '경도 또는 북쪽 좌표' });
  openDialog(el('h2', { textContent: '뼈대 기준점' }),
    el('p', { className: 'sub', textContent: '뼈대 파일의 (0, 0, 0)이 가리키는 실제 위치입니다. 위도와 경도, 또는 EPSG:5186의 동쪽(X)과 북쪽(Y) 좌표를 넣으세요.' }),
    el('label', {}, '위도 또는 동쪽(X)', first), el('label', {}, '경도 또는 북쪽(Y)', second),
    el('div', { className: 'actions' }, el('button', { textContent: '취소', onclick: closeDialog }),
      el('button', {
        textContent: '저장', className: 'primary',
        onclick: () => {
          if (!parseOrigin(first.value, second.value)) return toast('좌표를 확인해 주세요. 위례 부근 값이어야 합니다');
          state.origin = { first: first.value.trim(), second: second.value.trim() };
          save(); closeDialog(); loadModel();
        },
      })));
}

// ---------- 뼈대 ----------
async function loadModel() {
  modelReady = false;
  try {
    model ??= new ModelView($('model'));
  } catch {
    $('modelNote').textContent = '이 폰에서는 3D를 표시할 수 없습니다';
    return;
  }
  const origin = state.origin && parseOrigin(state.origin.first, state.origin.second);
  if (state.modelName) {
    $('modelNote').textContent = '뼈대를 여는 중입니다';
    try {
      const used = await model.load(`${native.modelUrl()}?t=${Date.now()}`, origin);
      modelReady = !!used;
      fileOrigin = used?.embedded ? used : null;
    } catch {
      $('modelNote').textContent = '뼈대 파일을 열지 못했습니다. 압축 없이 내보낸 .glb인지 확인해 주세요';
      toast('뼈대 파일을 열지 못했습니다');
      return;
    }
  }
  noteModel();
  return !!state.modelName && !modelReady;
}
function noteModel() {
  if (!model || !current) return;
  if (!modelReady) {
    model.usePlaceholder(current);
    $('modelNote').textContent = state.modelName ? '임시 모형 · 뼈대 기준점을 입력해 주세요' : '임시 모형 · 실제 건물 아님';
  } else {
    $('modelNote').textContent = model.covers(current) ? '' : '이 위치에는 뼈대가 없습니다';
  }
}

// ---------- 촬영 ----------
function startShoot(p) {
  current = p;
  view = 'live';
  const taken = shotDirs(p);
  dir = p.dirs.find(d => !taken.has(d)) ?? p.dirs[0];
  $('home').hidden = true;
  $('shoot').hidden = false;
  $('shootTitle').textContent = `${p.target} ${p.code}`;
  $('hint').textContent = p.hint;
  goalCone.bringToBack();
  mini.invalidateSize();
  mini.setView([p.lat, p.lon], 18, { animate: false });
  drawDirs();
  if (model) noteModel(); else loadModel();
  requestAnimationFrame(() => { placeCamera(); native.startCamera(); });
  requestAnimationFrame(frame);
}
function stopShoot() {
  document.querySelector('figure.big')?.classList.remove('big');
  current = null;
  native.stopCamera();
  $('shoot').hidden = true;
  $('home').hidden = false;
  map.invalidateSize();
  refresh();
}
function placeCamera() {
  if (!current) return;
  const r = $('camera').getBoundingClientRect();
  native.setCameraRect(r.left, r.top, r.width, r.height);
}
function drawDirs() {
  const taken = shotDirs(current);
  $('dirs').replaceChildren(...current.dirs.map(d => el('button', {
    textContent: dirLabel(d), className: `${d === dir ? 'on ' : ''}${taken.has(d) ? 'shot' : ''}`,
    onclick: () => { dir = d; drawDirs(); },
  })));
  $('dirs').querySelector('.on')?.scrollIntoView({ inline: 'center', block: 'nearest' });
  $('count').textContent = `${current.dirs.filter(d => taken.has(d)).length}/${current.dirs.length}`;
  $('undo').disabled = !shots.some(s => s.pointId === current.id);
  goalCone.setLatLngs(cone(current, dir, 45, 25));
  for (const b of document.querySelectorAll('.seg button')) b.classList.toggle('on', b.dataset.view === view);
}
function verticalFov(aspect) {
  const D = Math.PI / 180, portrait = innerHeight >= innerWidth;
  const w = Math.tan((portrait ? fov.short : fov.long) * D / 2), h = Math.tan((portrait ? fov.long : fov.short) * D / 2);
  return 2 * Math.atan(Math.max(h, w / aspect)) / D; // 사진에 담기는 범위가 창 안에 모두 들어오게
}
let shown = null;
function frame() {
  if (!current) return;
  requestAnimationFrame(frame);
  if (pose) {
    shown ??= { ...pose };
    shown.h = norm(shown.h + turn(shown.h, pose.h) * .25);
    shown.p += (pose.p - shown.p) * .25;
    shown.r += turn(shown.r, pose.r) * .25;
  }
  const away = me ? distance(me, current) : null;
  const facts = [away == null ? '위치 찾는 중' : away <= current.radius ? '포인트 도착' : `포인트까지 ${meters(away)}`];
  if (me) facts.push(`위치 오차 약 ${Math.round(me.acc)}m`);
  $('shootSub').textContent = facts.join(' · ');
  if (shown) {
    const t = turn(shown.h, dir), ok = Math.abs(t) <= ALIGNED;
    $('aim').classList.toggle('ok', ok);
    $('aimText').textContent = ok ? `${dirLabel(dir)} 맞음` : t > 0 ? `오른쪽으로 ${Math.round(t)}° →` : `← 왼쪽으로 ${Math.round(-t)}°`;
    $('aimSub').textContent = pose.low ? '나침반이 부정확합니다. 폰을 8자로 돌려 주세요' : `지금 ${compass(shown.h)} ${Math.round(shown.h)}° · 목표 ${dirLabel(dir)}`;
    liveCone.setLatLngs(cone(me || current, shown.h, 45, 25));
  } else {
    $('aim').classList.remove('ok');
    $('aimText').textContent = `목표 ${dirLabel(dir)}`;
    $('aimSub').textContent = '방향을 읽는 중입니다';
  }
  if (model?.root) {
    const c = $('model'), f = verticalFov(c.clientWidth / Math.max(1, c.clientHeight));
    const live = view === 'live' && shown;
    // 가까이 있으면 실제 위치에서, 멀리 있으면 포인트에서 본 모습을 보여 줍니다.
    const pos = live && me && me.acc <= 30 && away <= 150 ? me : current;
    model.render(pos, live ? shown.h : dir, live ? shown.p : 0, live ? shown.r : 0, f);
  }
}
function shoot() {
  if (saving || !current) return;
  saving = true;
  $('shutter').disabled = true;
  native.capture(JSON.stringify({
    pointId: current.id, target: current.target, code: current.code, dir, label: dirLabel(dir),
    pointLat: current.lat, pointLon: current.lon,
    lat: me?.lat ?? null, lon: me?.lon ?? null, acc: me?.acc ?? null,
    heading: pose ? Math.round(pose.h * 10) / 10 : null, pitch: pose ? Math.round(pose.p * 10) / 10 : null,
    roll: pose ? Math.round(pose.r * 10) / 10 : null, compassLow: pose?.low ?? null,
  }));
}

// ---------- 폰에서 오는 소식 ----------
const handlers = {
  location(x) {
    const first = !me;
    me = x;
    for (const m of mine) {
      m.dot.setLatLng([x.lat, x.lon]).addTo(m.map);
      m.circle.setLatLng([x.lat, x.lon]).setRadius(x.acc).addTo(m.map);
    }
    $('gps').textContent = `위치 오차 약 ${Math.round(x.acc)}m`;
    if (first && !moved) map.setView([x.lat, x.lon], 17);
    if (!current) drawList();
  },
  pose(x) { pose = x; },
  fov(x) { fov = x; },
  cameraReady() { $('shutter').disabled = saving; },
  cameraError() { toast('카메라를 열지 못했습니다. 다른 카메라 앱이 켜져 있으면 닫아 주세요'); },
  captured(x) {
    saving = false;
    $('shutter').disabled = false;
    shots.push(x);
    save();
    if (!current) return refresh();
    const off = x.heading == null ? 0 : Math.abs(turn(x.heading, x.dir));
    const taken = shotDirs(current), rest = current.dirs.find(d => !taken.has(d));
    if (x.pointId === current.id && rest != null) dir = rest;
    toast(rest == null ? '이 포인트를 모두 찍었습니다' : off > 25 ? `${x.label}으로 저장했지만 방향이 ${Math.round(off)}° 다릅니다` : `${x.file} 저장`);
    drawDirs();
  },
  captureError() { saving = false; $('shutter').disabled = false; toast('사진을 저장하지 못했습니다. 저장 공간을 확인해 주세요'); },
  deleted(x) {
    shots = shots.filter(s => s.uri !== x.uri);
    save();
    if (current) { dir = x.dir; drawDirs(); }
    toast('사진을 삭제했습니다');
  },
  modelImported(x) {
    state.modelName = x.name;
    save();
    toast(`${x.name}을 넣었습니다`);
    loadModel().then(needsOrigin => { if (needsOrigin) originDialog(); });
  },
  pointsImported(x) {
    let list;
    try { list = JSON.parse(x.text).points; } catch { list = null; }
    const valid = (Array.isArray(list) ? list : []).filter(p => typeof p?.id === 'string' && typeof p.target === 'string'
      && typeof p.code === 'string' && Math.abs(p.lat) <= 90 && Math.abs(p.lon) <= 180 && Array.isArray(p.dirs)
      && p.dirs.length && p.dirs.every(Number.isFinite));
    if (!valid.length) return toast('포인트 목록 파일이 아닙니다');
    for (const p of valid) {
      const clean = { id: p.id, target: p.target.slice(0, 40), code: p.code.slice(0, 8), lat: +p.lat, lon: +p.lon,
        radius: Math.min(200, Math.max(5, +p.radius || 20)), hint: String(p.hint || '').slice(0, 80), dirs: [...new Set(p.dirs.map(norm))] };
      const i = state.points.findIndex(q => q.id === p.id);
      if (i < 0) state.points.push(clean); else state.points[i] = clean;
    }
    save(); refresh(); toast(`포인트 ${valid.length}개를 가져왔습니다`);
  },
  openPoint(x) {
    const p = state.points.find(q => q.id === x.id);
    if (p) { if ($('dialog').open) closeDialog(); if (current) stopShoot(); startShoot(p); }
  },
  alarm(x) { state.alarm = x.on; save(); drawList(); },
  toast(x) { toast(x.text); },
  back() {
    const big = document.querySelector('figure.big');
    if ($('dialog').open) closeDialog();
    else if (big) grow(big);
    else if (current) stopShoot();
    else native.leave();
  },
};
window.onNative = (type, payload) => handlers[type]?.(payload);

// ---------- 버튼 ----------
function grow(figure) {
  figure.classList.toggle('big');
  mini.invalidateSize();
}
for (const b of document.querySelectorAll('.grow')) b.onclick = () => grow($(b.dataset.grow));
for (const b of document.querySelectorAll('.seg button')) b.onclick = () => { view = b.dataset.view; drawDirs(); };
$('menuBtn').onclick = menu;
$('back').onclick = stopShoot;
$('shutter').onclick = shoot;
$('undo').onclick = () => {
  const last = shots.filter(s => s.pointId === current.id).at(-1);
  if (last) confirmDialog(`${last.file} 사진을 삭제할까요?`, '삭제', () => native.deleteShot(last.uri));
};
$('addHere').onclick = () => {
  if (!me) return toast('위치를 찾은 뒤에 다시 눌러 주세요. 지도를 길게 눌러 추가할 수도 있습니다');
  editPoint(null, { lat: me.lat, lon: me.lon });
};
$('locate').onclick = () => { if (me) map.setView([me.lat, me.lon], 18); else toast('위치를 찾는 중입니다'); };
$('alarm').onclick = () => native.setAlarm(!state.alarm);
map.on('dragstart', () => { moved = true; });
new ResizeObserver(() => { map.invalidateSize(); mini.invalidateSize(); placeCamera(); }).observe($('camera'));
addEventListener('resize', () => { map.invalidateSize(); mini.invalidateSize(); placeCamera(); });

refresh();
if (state.points.length) map.fitBounds(L.latLngBounds(state.points.map(p => [p.lat, p.lon])).pad(.3), { maxZoom: 17 });
native.ready();
