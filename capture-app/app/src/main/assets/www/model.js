import * as THREE from 'three';
import { GLTFLoader } from './vendor/addons/loaders/GLTFLoader.js';
import { to5186 } from './geo.js';

const EYE = 1.6;
const MAX_EDGE_TRIANGLES = 400000;

/** 뼈대 창. glTF 좌표(+X 동쪽, +Y 위, -Z 북쪽, 1단위 1m)를 씁니다. */
export class ModelView {
  constructor(canvas) {
    this.canvas = canvas;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0xd3dcda);
    this.scene.fog = new THREE.Fog(0xd3dcda, 300, 1800);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x8b8672, 2.2));
    const sun = new THREE.DirectionalLight(0xfff2dc, 2.2);
    sun.position.set(-0.6, 1, 0.5);
    this.scene.add(sun);
    this.camera = new THREE.PerspectiveCamera(60, 1, 0.3, 4000);
    this.camera.rotation.order = 'YXZ';
    this.root = null;
    this.origin = null;
    this.placeholder = false;
    this.ray = new THREE.Raycaster();
    this.groundKey = '';
    this.ground = 0;
  }

  setRoot(root, origin, placeholder) {
    if (this.root) {
      this.scene.remove(this.root);
      this.root.traverse(o => { o.geometry?.dispose(); });
    }
    this.root = root;
    this.origin = origin;
    this.placeholder = placeholder;
    this.groundKey = '';
    root.updateMatrixWorld(true);
    this.box = new THREE.Box3().setFromObject(root);
    this.scene.add(root);
  }

  async load(url, origin) {
    const { scene } = await new GLTFLoader().loadAsync(url);
    const clay = new THREE.MeshLambertMaterial({ color: 0xc9c2ae, side: THREE.DoubleSide });
    const line = new THREE.LineBasicMaterial({ color: 0x2c3f39 });
    const meshes = [];
    let triangles = 0;
    scene.traverse(o => {
      if (!o.isMesh) return;
      meshes.push(o);
      triangles += (o.geometry.index?.count ?? o.geometry.attributes.position.count) / 3;
    });
    if (!meshes.length) throw new Error('empty');
    for (const m of meshes) {
      if (!m.geometry.attributes.normal) m.geometry.computeVertexNormals();
      m.material = clay;
      if (triangles <= MAX_EDGE_TRIANGLES) m.add(new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry, 30), line));
    }
    this.setRoot(scene, origin, false);
  }

  /** 뼈대가 오기 전 동작 확인용 상자들. 실제 건물이 아닙니다. */
  usePlaceholder(point) {
    const root = new THREE.Group();
    const clay = new THREE.MeshLambertMaterial({ color: 0xc9c2ae });
    const line = new THREE.LineBasicMaterial({ color: 0x2c3f39 });
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(1200, 1200), new THREE.MeshLambertMaterial({ color: 0xa9b0a0 }));
    ground.rotation.x = -Math.PI / 2;
    root.add(ground);
    for (let i = 0; i < 16; i++) {
      const a = i / 16 * Math.PI * 2, r = 45 + (i * 37 % 60), h = 12 + (i * 29 % 50), w = 14 + (i * 13 % 10);
      const g = new THREE.BoxGeometry(w, h, w);
      const m = new THREE.Mesh(g, clay);
      m.position.set(Math.sin(a) * r, h / 2, -Math.cos(a) * r);
      m.add(new THREE.LineSegments(new THREE.EdgesGeometry(g), line));
      root.add(m);
    }
    const o = to5186(point.lat, point.lon);
    this.setRoot(root, o, true);
  }

  local(pos) {
    const p = to5186(pos.lat, pos.lon);
    return { x: p.e - this.origin.e, z: -(p.n - this.origin.n) };
  }

  covers(pos, margin = 150) {
    if (!this.root) return false;
    const { x, z } = this.local(pos), b = this.box;
    return x > b.min.x - margin && x < b.max.x + margin && z > b.min.z - margin && z < b.max.z + margin;
  }

  groundAt(x, z) {
    const key = `${Math.round(x)},${Math.round(z)}`;
    if (key !== this.groundKey) {
      this.groundKey = key;
      this.ray.set(new THREE.Vector3(x, this.box.max.y + 10, z), new THREE.Vector3(0, -1, 0));
      const hits = this.ray.intersectObject(this.root, true).filter(h => h.object.isMesh);
      // 가장 낮은 면을 지면으로 봅니다. 지붕 위에 서지 않게 하기 위해서입니다.
      this.ground = hits.length ? hits[hits.length - 1].point.y : Math.max(this.box.min.y, Math.min(0, this.box.max.y));
    }
    return this.ground;
  }

  render(pos, heading, pitch, roll, vfov) {
    if (!this.root) return;
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    if (!w || !h) return;
    const size = this.renderer.getSize(new THREE.Vector2());
    if (size.x !== w || size.y !== h) this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.fov = vfov;
    this.camera.updateProjectionMatrix();
    const { x, z } = this.local(pos), D = Math.PI / 180;
    this.camera.position.set(x, this.groundAt(x, z) + EYE, z);
    this.camera.rotation.set(pitch * D, -heading * D, -roll * D);
    this.renderer.render(this.scene, this.camera);
  }
}
