// Tiger Mk III web viewer: orbit camera, texture / relief / plain looks, LOD switch, paint schemes.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

// Files of each level. A model file is JSON: { gltf: <glTF document, textures as tex/*.jpg|png>, bin: <geometry, base64> }.
// `bytes` is the size of the original GLB; `skins` maps a material name to its alternative base-colour textures.
const LEVELS = {
  master: {
    file: 'models/master.json', bytes: 19771228,
    skins: {
      Tiger_Airframe: { nato: 'tex/master_airframe_nato.jpg', sand: 'tex/master_airframe_sand.jpg' },
      Tiger_Equipment: { nato: 'tex/master_equipment_nato.jpg', sand: 'tex/master_equipment_sand.jpg' },
    },
  },
  lod0: { file: 'models/lod0.json', bytes: 7991836, skins: { Tiger_LOD0: { nato: 'tex/lod0_nato.jpg', sand: 'tex/lod0_sand.jpg' } } },
  lod1: { file: 'models/lod1.json', bytes: 2644340, skins: { Tiger_LOD1: { nato: 'tex/lod1_nato.jpg', sand: 'tex/lod1_sand.jpg' } } },
  lod2: { file: 'models/lod2.json', bytes: 941300, skins: { Tiger_LOD2: { nato: 'tex/lod2_nato.jpg', sand: 'tex/lod2_sand.jpg' } } },
};

const state = { level: 'lod0', look: 'textured', skin: 'default', wire: false, grid: true };

const $ = (id) => document.getElementById(id);
const canvas = $('view');
const statusEl = $('status');
const fmt = (n) => n.toLocaleString('uk-UA');
const mb = (b) => (b / 1e6).toLocaleString('uk-UA', { minimumFractionDigits: 1, maximumFractionDigits: 1 });

// ---------- renderer, scene, camera ----------
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.setClearAlpha(0);                                  // the CSS backdrop of .stage shows through
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;

const scene = new THREE.Scene();
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
const sun = new THREE.DirectionalLight(0xffffff, 2.2);
sun.position.set(6, 10, 7);
scene.add(sun);

const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 400);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.minDistance = 0.6;
controls.maxDistance = 90;

let grid = null;
function buildGrid() {
  if (grid) { scene.remove(grid); grid.geometry.dispose(); grid.material.dispose(); }
  const c = new THREE.Color(getComputedStyle(document.documentElement).getPropertyValue('--grid').trim() || '#7d8677');
  grid = new THREE.GridHelper(40, 40, c, c);                // 1 m cells, ground plane y = 0
  grid.material.transparent = true;
  grid.material.opacity = 0.35;
  grid.visible = state.grid;
  scene.add(grid);
}
buildGrid();

let dirty = true;
const redraw = () => { dirty = true; };

function resize() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  redraw();
}
new ResizeObserver(resize).observe(canvas);

// ---------- materials for the looks without textures ----------
const CLAY = { color: 0x858b81, roughness: 0.70, metalness: 0.0, envMapIntensity: 0.6 };   // weaker fill light: form reads better
const clay = new THREE.MeshStandardMaterial({ ...CLAY, side: THREE.DoubleSide });
const reliefCache = new Map();                              // original material -> clay with its normal + AO maps

function reliefOf(orig) {
  if (!reliefCache.has(orig)) {
    const m = new THREE.MeshStandardMaterial({ ...CLAY, side: THREE.DoubleSide });
    if (orig.normalMap) {
      m.normalMap = orig.normalMap;
      m.normalScale.copy(orig.normalScale);
    }
    if (orig.aoMap) {
      m.aoMap = orig.aoMap;
      m.aoMapIntensity = orig.aoMapIntensity;
    }
    reliefCache.set(orig, m);
  }
  return reliefCache.get(orig);
}

// ---------- model ----------
let current = null;                                         // { root, meshes, mats, level }
let framed = false;
let loadId = 0;
const loader = new GLTFLoader();
const texLoader = new THREE.TextureLoader();
const skinCache = new Map();

const isGlass = (m) => m.transparent || /Glass/i.test(m.name);

function disposeModel(model) {
  scene.remove(model.root);
  model.root.traverse((o) => { if (o.isMesh) o.geometry.dispose(); });
  for (const m of model.mats) {
    for (const k of ['map', 'normalMap', 'aoMap', 'roughnessMap', 'metalnessMap', 'emissiveMap']) {
      if (m[k]) m[k].dispose();
    }
    if (m.userData.baseMap) m.userData.baseMap.dispose();
    m.dispose();
  }
  for (const m of reliefCache.values()) m.dispose();
  reliefCache.clear();
  for (const t of skinCache.values()) t.dispose();
  skinCache.clear();
}

function frame(box) {
  const size = box.getSize(new THREE.Vector3());
  const centre = box.getCenter(new THREE.Vector3());
  const radius = 0.5 * size.length();
  const vFov = THREE.MathUtils.degToRad(camera.fov);
  const hFov = 2 * Math.atan(Math.tan(vFov / 2) * camera.aspect);
  const dist = (radius * (camera.aspect < 1 ? 0.8 : 0.62)) / Math.sin(Math.min(vFov, hFov) / 2);
  const dir = new THREE.Vector3(0.78, 0.42, 0.80).normalize();   // nose (+X) towards the viewer, starboard side
  camera.position.copy(centre).addScaledVector(dir, dist);
  controls.target.copy(centre);
  controls.update();
  redraw();
}

function applyLook() {
  if (!current) return;
  for (const mesh of current.meshes) {
    const orig = mesh.userData.orig;
    if (isGlass(orig) || state.look === 'textured') mesh.material = orig;
    else mesh.material = state.look === 'relief' ? reliefOf(orig) : clay;
    if (!isGlass(mesh.material)) mesh.material.wireframe = state.wire;
  }
  redraw();
}

function applySkin() {
  if (!current) return;
  const table = LEVELS[current.level].skins;
  for (const m of current.mats) {
    const files = table[m.name];
    if (!files) continue;
    const base = m.userData.baseMap;
    if (state.skin === 'default') {
      m.map = base;
      redraw();
      continue;
    }
    const url = files[state.skin];
    let tex = skinCache.get(url);
    if (!tex) {
      tex = texLoader.load(url, redraw, undefined, () => setStatus('Не вдалося завантажити розмальовку. Спробуйте ще раз.'));
      tex.flipY = false;                                    // glTF texture orientation
      tex.colorSpace = THREE.SRGBColorSpace;
      if (base) {
        tex.wrapS = base.wrapS;
        tex.wrapT = base.wrapT;
        tex.anisotropy = base.anisotropy;
        tex.channel = base.channel;
      }
      skinCache.set(url, tex);
    }
    m.map = tex;
    redraw();
  }
}

function setStatus(text) {
  statusEl.hidden = !text;
  statusEl.textContent = text || '';
}

function setStats(model) {
  let tris = 0;
  for (const mesh of model.meshes) {
    const g = mesh.geometry;
    tris += (g.index ? g.index.count : g.attributes.position.count) / 3;
  }
  const s = model.box.getSize(new THREE.Vector3());
  const d = (v) => v.toLocaleString('uk-UA', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  $('st-tris').textContent = fmt(Math.round(tris));
  $('st-meshes').textContent = fmt(model.meshes.length);
  $('st-size').textContent = mb(LEVELS[model.level].bytes) + ' МБ';
  $('st-dims').textContent = `${d(s.x)} × ${d(s.z)} × ${d(s.y)}`;       // length × width × height, rotors included
}

// Rebuilds a binary glTF (GLB) in memory from the JSON document and the base64 geometry buffer.
function toGlb(gltf, b64) {
  const raw = atob(b64);
  const binLen = (raw.length + 3) & ~3;
  const json = new TextEncoder().encode(JSON.stringify(gltf));
  const jsonLen = (json.length + 3) & ~3;
  const out = new Uint8Array(12 + 8 + jsonLen + 8 + binLen);
  const dv = new DataView(out.buffer);
  dv.setUint32(0, 0x46546c67, true);                        // "glTF"
  dv.setUint32(4, 2, true);
  dv.setUint32(8, out.length, true);
  dv.setUint32(12, jsonLen, true);
  dv.setUint32(16, 0x4e4f534a, true);                       // "JSON"
  out.fill(0x20, 20, 20 + jsonLen);
  out.set(json, 20);
  dv.setUint32(20 + jsonLen, binLen, true);
  dv.setUint32(24 + jsonLen, 0x004e4942, true);             // "BIN"
  const bin = out.subarray(28 + jsonLen);
  for (let i = 0; i < raw.length; i++) bin[i] = raw.charCodeAt(i);
  return out.buffer;
}

function showModel(gltf, level) {
  if (current) disposeModel(current);
  const root = gltf.scene;
  const meshes = [];
  const mats = new Set();
  root.traverse((o) => {
    if (!o.isMesh) return;
    meshes.push(o);
    o.userData.orig = o.material;
    mats.add(o.material);
  });
  const aniso = renderer.capabilities.getMaxAnisotropy();
  for (const m of mats) {
    m.userData.baseMap = m.map || null;
    for (const k of ['map', 'normalMap']) if (m[k]) m[k].anisotropy = Math.min(8, aniso);
  }
  scene.add(root);
  const box = new THREE.Box3().setFromObject(root);
  current = { root, meshes, mats: [...mats], level, box };
  if (!framed) { frame(box); framed = true; }
  applyLook();
  applySkin();
  setStats(current);
  setStatus('');
  redraw();
}

async function loadLevel(level) {
  const id = ++loadId;
  const info = LEVELS[level];
  const fail = () => {
    if (id === loadId) setStatus('Не вдалося завантажити модель. Оновіть сторінку або виберіть інший рівень.');
  };
  setStatus('Завантаження моделі…');
  try {
    const res = await fetch(info.file);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const doc = await res.json();
    if (id !== loadId) return;                              // a newer choice replaced this one
    setStatus('Завантаження текстур…');
    loader.parse(toGlb(doc.gltf, doc.bin), './', (gltf) => { if (id === loadId) showModel(gltf, level); }, fail);
  } catch (e) {
    console.error(e);
    fail();
  }
}

// ---------- controls ----------
function press(group, value) {
  for (const b of group.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.value === value));
}

for (const group of document.querySelectorAll('.seg[data-key]')) {
  group.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b || b.disabled) return;
    const key = group.dataset.key;
    if (state[key] === b.dataset.value) return;
    state[key] = b.dataset.value;
    press(group, b.dataset.value);
    if (key === 'level') loadLevel(state.level);
    if (key === 'look') { applyLook(); syncSkinButtons(); }
    if (key === 'skin') applySkin();
  });
}

function syncSkinButtons() {
  const off = state.look !== 'textured';                    // paint schemes only show with textures on
  for (const b of document.querySelectorAll('.seg[data-key="skin"] button')) b.disabled = off;
}

$('btn-wire').addEventListener('click', (e) => {
  state.wire = !state.wire;
  e.currentTarget.setAttribute('aria-pressed', String(state.wire));
  if (current) for (const m of current.mats) if (!isGlass(m)) m.wireframe = state.wire;
  clay.wireframe = state.wire;
  for (const m of reliefCache.values()) m.wireframe = state.wire;
  redraw();
});
$('btn-grid').addEventListener('click', (e) => {
  state.grid = !state.grid;
  e.currentTarget.setAttribute('aria-pressed', String(state.grid));
  grid.visible = state.grid;
  redraw();
});
$('btn-reset').addEventListener('click', () => { if (current) frame(current.box); });

// the grid colour follows the page theme
new MutationObserver(() => { buildGrid(); redraw(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { buildGrid(); redraw(); });

renderer.setAnimationLoop(() => {
  const moved = controls.update();
  if (moved || dirty) {
    dirty = false;
    renderer.render(scene, camera);
  }
});

resize();
loadLevel(state.level);
