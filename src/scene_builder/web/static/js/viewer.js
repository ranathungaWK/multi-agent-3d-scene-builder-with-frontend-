/** The 3D view. Shows the parts of a scene in their own colours, also while the scene is being built. */

import * as THREE from "../vendor/three.module.js";
import { OrbitControls } from "../vendor/OrbitControls.js";

const calm = matchMedia("(prefers-reduced-motion: reduce)");
const VIEWS = { corner: [0.62, -1, 0.62], front: [0, -1, 0.0001], left: [-1, 0, 0.0001], top: [0, -0.0001, 1] };

export class Viewer {
  /** onPick: called with the name of a clicked part. size: fixed width and height, for pictures that are not on the page. */
  constructor(canvas, { onPick = () => {}, size, labels, covered = 0, turns = false } = {}) {
    this.size = size;
    this.labels = labels;
    this.turns = turns; // A scene that turns needs room on every side.
    this.covered = covered; // Pixels at the bottom that lie under the controls.
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    this.renderer.setPixelRatio(size ? 1 : Math.min(devicePixelRatio, 2));
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.VSMShadowMap;
    this.renderer.localClippingEnabled = true;
    this.canvas = canvas;
    this.scene = new THREE.Scene();
    this.scene.environment = softLight(this.renderer);
    this.scene.environmentIntensity = 0.62;
    this.camera = new THREE.PerspectiveCamera(28, 1, 1, 5000);
    this.camera.up.set(0, 0, 1);
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enableDamping = !calm.matches;
    this.controls.dampingFactor = 0.09;
    this.controls.addEventListener("change", () => this.draw());
    this.controls.addEventListener("start", () => { this.flight = null; this.spin = false; });
    this.knife = new THREE.Plane(new THREE.Vector3(0, 1, 0), 1e6); // Hides everything in front of it.
    this.parts = new Map();
    this.world = new THREE.Group();
    this.sun = new THREE.DirectionalLight(0xfff4e6, 2.3);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(1024, 1024);
    this.sun.shadow.radius = 7;
    this.sun.shadow.blurSamples = 16;
    this.floor = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShadowMaterial({ opacity: 0.17 }));
    this.floor.receiveShadow = true;
    this.scene.add(this.world, this.floor, this.sun, this.sun.target);
    this.ruler = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0xf0643c, depthTest: false, transparent: true }));
    this.ruler.renderOrder = 9;
    this.ruler.visible = false;
    this.scene.add(this.ruler);
    this.watch = new ResizeObserver(() => this.resize());
    if (!size) this.watch.observe(canvas);
    this.listen(onPick);
    this.resize();
  }

  listen(onPick) {
    let start;
    this.canvas.addEventListener("pointerdown", (e) => { start = [e.clientX, e.clientY]; });
    this.canvas.addEventListener("pointerup", (e) => {
      if (!start || Math.hypot(e.clientX - start[0], e.clientY - start[1]) > 5) return;
      const box = this.canvas.getBoundingClientRect(), ray = new THREE.Raycaster();
      ray.setFromCamera(new THREE.Vector2(((e.clientX - box.left) / box.width) * 2 - 1, 1 - ((e.clientY - box.top) / box.height) * 2), this.camera);
      const hit = ray.intersectObjects([...this.parts.values()].map((p) => p.mesh).filter((m) => m.visible)).find((x) => this.knife.distanceToPoint(x.point) >= 0);
      onPick(hit ? hit.object.name : null);
    });
    this.canvas.addEventListener("keydown", (e) => {
      const turn = { ArrowLeft: [-0.15, 0], ArrowRight: [0.15, 0], ArrowUp: [0, -0.12], ArrowDown: [0, 0.12] }[e.key];
      const zoom = { "+": 0.88, "=": 0.88, "-": 1.14 }[e.key];
      if (!turn && !zoom) return;
      e.preventDefault();
      const arm = this.camera.position.clone().sub(this.controls.target), s = new THREE.Spherical().setFromVector3(new THREE.Vector3(arm.x, arm.z, -arm.y));
      if (turn) { s.theta += turn[0]; s.phi = Math.min(3.1, Math.max(0.03, s.phi + turn[1])); } else s.radius *= zoom;
      const v = new THREE.Vector3().setFromSpherical(s);
      this.camera.position.copy(this.controls.target).add(new THREE.Vector3(v.x, -v.z, v.y));
      this.controls.update();
      this.draw();
    });
  }

  /** wanted: [{ name, colour, version, url, place }]. Only parts that changed are loaded again. */
  async show(wanted) {
    const names = new Set(wanted.map((w) => w.name));
    for (const name of [...this.parts.keys()]) if (!names.has(name)) this.remove(name);
    await Promise.all(wanted.map(async (w) => {
      const known = this.parts.get(w.name);
      if (known?.version === w.version) return;
      const answer = await fetch(w.url);
      if (!answer.ok || this.gone) return;
      const geometry = readStl(await answer.arrayBuffer());
      const material = new THREE.MeshStandardMaterial({ color: w.colour, roughness: 0.55, clippingPlanes: [this.knife], clipShadows: true });
      const mesh = new THREE.Mesh(geometry, material);
      mesh.name = w.name;
      // Seen from inside, a solid shows one flat colour. So a cut through solid material looks filled, not hollow.
      const filling = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ color: w.colour, side: THREE.BackSide, clippingPlanes: [this.knife] }));
      filling.raycast = () => {};
      mesh.add(filling);
      mesh.castShadow = mesh.receiveShadow = true;
      mesh.visible = known ? known.mesh.visible : true;
      this.remove(w.name);
      this.parts.set(w.name, { mesh, version: w.version });
      this.world.add(mesh);
    }));
    if (this.gone) return;
    const ground = wanted.find((w) => w.name === "base")?.size[2] || 0;
    let side = 0; // Parts without a place yet stand in a row, until the assembler has placed them.
    for (const w of wanted) {
      const mesh = this.parts.get(w.name)?.mesh;
      if (!mesh) continue;
      mesh.material.color.set(w.colour);
      mesh.children[0].material.color.set(w.colour).multiplyScalar(0.82);
      const [x, y, z, turn] = w.place || [0, 0, 0, 0];
      if (!w.place) { mesh.geometry.computeBoundingBox(); const wide = mesh.geometry.boundingBox.max.x; side += wide; mesh.position.set(side, 0, ground); side += wide + 8; }
      else mesh.position.set(x, y, z);
      mesh.rotation.z = (turn * Math.PI) / 180;
    }
    this.measure();
  }

  remove(name) {
    const part = this.parts.get(name);
    if (!part) return;
    this.world.remove(part.mesh);
    part.mesh.geometry.dispose();
    part.mesh.material.dispose();
    part.mesh.children[0].material.dispose();
    this.parts.delete(name);
  }

  measure() {
    this.world.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(this.world);
    if (box.isEmpty()) return this.draw();
    const ball = box.getBoundingSphere(new THREE.Sphere());
    const moved = !this.ball || ball.center.distanceTo(this.ball.center) > 0.5 || Math.abs(ball.radius - this.ball.radius) > 0.5;
    this.box = box;
    this.ball = ball;
    this.mark(this.marked);
    if (moved) {
      const r = ball.radius;
      this.floor.scale.setScalar(r * 30);
      this.floor.position.set(ball.center.x, ball.center.y, box.min.z - 0.05);
      this.sun.position.copy(ball.center).add(new THREE.Vector3(-0.9, -1.3, 2.4).multiplyScalar(r * 2));
      this.sun.target.position.copy(ball.center);
      Object.assign(this.sun.shadow.camera, { left: -r * 1.6, right: r * 1.6, top: r * 1.6, bottom: -r * 1.6, near: r * 0.5, far: r * 10 });
      this.sun.shadow.normalBias = r * 0.012;
      this.sun.shadow.camera.updateProjectionMatrix();
      this.look(this.view || "corner");
    }
    this.draw();
  }

  /** The distance at which every part just fits into the picture. */
  closest(view, high, wide) {
    const back = new THREE.Vector3(...VIEWS[view]).normalize(), right = new THREE.Vector3(0, 0, 1).cross(back).normalize(), up = back.clone().cross(right);
    let far = this.ball.radius * 0.5;
    for (const { mesh } of this.parts.values()) {
      const { min, max } = new THREE.Box3().setFromObject(mesh);
      for (let i = 0; i < 8; i++) {
        const p = new THREE.Vector3(i & 1 ? max.x : min.x, i & 2 ? max.y : min.y, i & 4 ? max.z : min.z).sub(this.ball.center);
        far = Math.max(far, p.dot(back) + Math.max(Math.abs(p.dot(right)) / wide, Math.abs(p.dot(up)) / high));
      }
    }
    return far;
  }

  look(view) {
    this.view = view;
    if (!this.ball) return;
    const half = (this.camera.fov * Math.PI) / 360, high = this.size?.[1] || this.canvas.clientHeight || 1, free = 1 - Math.min(0.5, this.covered / high);
    const narrow = Math.min(free, this.camera.aspect);
    const far = this.turns ? (this.ball.radius / Math.sin(Math.atan(Math.tan(half) * narrow))) * 1.02 : this.closest(view, Math.tan(half) * free, Math.tan(half) * this.camera.aspect) * 1.14;
    Object.assign(this.camera, { near: far / 50, far: far * 12 });
    this.camera.updateProjectionMatrix();
    const to = this.ball.center.clone().add(new THREE.Vector3(...VIEWS[view]).normalize().multiplyScalar(far));
    this.flight = { from: this.camera.position.clone(), to, target: this.controls.target.clone(), end: this.ball.center.clone(), start: performance.now() };
    if (calm.matches || !this.seen) { this.flight.start = -1e9; this.seen = true; }
    this.draw();
  }

  /** 0 shows everything, 1 cuts the scene away from the front to the back. */
  cut(share) {
    if (!this.box) return;
    const { min, max } = this.box;
    this.knife.constant = share <= 0 ? 1e6 : -(min.y + (max.y - min.y) * Math.min(share, 0.98));
    this.draw();
  }

  setVisible(name, on) { const p = this.parts.get(name); if (p) { p.mesh.visible = on; this.measurePart(); this.draw(); } }

  mark(name) {
    this.marked = this.parts.has(name) ? name : null;
    for (const [key, { mesh }] of this.parts) {
      const faded = !!this.marked && key !== name && key !== "base"; // Everything stands on the base, so it stays.
      if (mesh.material.transparent !== faded) mesh.material.needsUpdate = true;
      Object.assign(mesh.material, { transparent: faded, opacity: faded ? 0.22 : 1, depthWrite: !faded });
      mesh.children[0].visible = mesh.castShadow = !faded;
    }
    this.measurePart();
    this.draw();
  }

  /** Lines along the width, depth and height of the marked part, with the sizes measured in its own file. */
  measurePart() {
    const mesh = this.parts.get(this.marked)?.mesh;
    this.ruler.visible = !!mesh?.visible;
    this.spots = [];
    if (this.labels) this.labels.replaceChildren();
    if (!this.ruler.visible) return;
    mesh.geometry.computeBoundingBox();
    mesh.updateMatrixWorld(true);
    const { min, max } = mesh.geometry.boundingBox, gap = this.ball.radius * 0.045, at = (...p) => new THREE.Vector3(...p).applyMatrix4(mesh.matrixWorld);
    const lines = [
      [at(min.x, min.y - gap, min.z), at(max.x, min.y - gap, min.z), max.x - min.x],
      [at(max.x + gap, min.y, min.z), at(max.x + gap, max.y, min.z), max.y - min.y],
      [at(min.x - gap, min.y - gap, min.z), at(min.x - gap, min.y - gap, max.z), max.z - min.z],
    ];
    this.ruler.geometry.dispose();
    this.ruler.geometry = new THREE.BufferGeometry().setFromPoints(lines.flatMap(([a, b]) => [a, b]));
    if (!this.labels) return;
    this.spots = lines.map(([a, b, long]) => {
      const label = document.createElement("span");
      label.textContent = `${Number(long.toFixed(1))} mm`;
      this.labels.append(label);
      return { label, point: a.lerp(b, 0.5) };
    });
  }

  /** Width, depth and height of a part, measured in its file. */
  sizeOf(name) {
    const geometry = this.parts.get(name)?.mesh.geometry;
    if (!geometry) return null;
    geometry.computeBoundingBox();
    return geometry.boundingBox.getSize(new THREE.Vector3()).toArray();
  }

  placeLabels() {
    for (const { label, point } of this.spots || []) {
      const p = point.clone().project(this.camera);
      label.style.transform = `translate(-50%, -50%) translate(${((p.x + 1) / 2) * this.canvas.clientWidth}px, ${((1 - p.y) / 2) * this.canvas.clientHeight}px)`;
    }
  }

  resize() {
    const [w, hgt] = this.size || [this.canvas.clientWidth, this.canvas.clientHeight];
    if (!w || !hgt) return;
    this.renderer.setSize(w, hgt, false);
    const turned = this.camera.aspect < 1 !== w < hgt;
    this.camera.aspect = w / hgt;
    if (this.covered) this.camera.setViewOffset(w, hgt, 0, Math.min(hgt / 2, this.covered) / 2, w, hgt);
    this.camera.updateProjectionMatrix();
    if (turned && this.ball) this.look(this.view || "corner");
    this.draw();
  }

  /** Tells how much of the bottom lies under the controls. */
  cover(pixels) {
    if (pixels === this.covered) return;
    this.covered = pixels;
    this.resize();
    this.look(this.view || "corner");
  }

  /** Turns the scene slowly, once around, until somebody touches it. */
  turn() {
    if (calm.matches) return;
    this.spin = performance.now();
    this.draw();
  }

  /** One finished picture as a file in memory. */
  picture() {
    cancelAnimationFrame(this.waiting);
    this.waiting = 0;
    this.paint(performance.now());
    return new Promise((done) => this.canvas.toBlob(done, "image/webp", 0.9));
  }

  /** Draws one picture, and goes on only while something moves. */
  draw() {
    if (this.waiting || this.gone) return;
    this.waiting = requestAnimationFrame((now) => { this.waiting = 0; this.paint(now); });
  }

  paint(now) {
    if (this.flight) {
      const f = this.flight, t = Math.min(1, (now - f.start) / 550), ease = 1 - (1 - t) ** 3;
      this.controls.target.lerpVectors(f.target, f.end, ease);
      const from = f.from.clone().sub(f.target), to = f.to.clone().sub(f.end);
      const length = from.length() + (to.length() - from.length()) * ease;
      this.camera.position.copy(from.lerp(to, ease).setLength(length || 1)).add(this.controls.target);
      if (t === 1) this.flight = null;
      else this.draw();
    }
    this.controls.autoRotate = !!this.spin && !this.flight;
    this.controls.autoRotateSpeed = 0.9;
    const passed = Math.min(0.1, (now - (this.last || now)) / 1000);
    this.last = now;
    this.controls.update(passed);
    this.renderer.render(this.scene, this.camera);
    this.placeLabels();
    if (this.spin && now - this.spin < 67000) this.draw();
  }

  close() {
    this.gone = true;
    cancelAnimationFrame(this.waiting);
    this.watch.disconnect();
    for (const name of [...this.parts.keys()]) this.remove(name);
    this.controls.dispose();
    this.ruler.geometry.dispose();
    this.scene.environment.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
  }
}

/** Light like in a photo studio: a bright ceiling, a large lamp on each side and a pale floor. */
function softLight(renderer) {
  const room = new THREE.Scene(), box = new THREE.BoxGeometry();
  const add = (level, size, place, side = THREE.FrontSide) => {
    const mesh = new THREE.Mesh(box, new THREE.MeshBasicMaterial({ color: new THREE.Color(level, level, level), side }));
    mesh.scale.set(...size);
    mesh.position.set(...place);
    room.add(mesh);
  };
  add(0.62, [20, 20, 20], [0, 0, 0], THREE.BackSide);
  add(4, [9, 9, 0.2], [0, 0, 9]);
  add(2.6, [0.2, 9, 7], [-9, -3, 3]);
  add(1.3, [9, 0.2, 6], [3, -9, 3]);
  const maker = new THREE.PMREMGenerator(renderer), light = maker.fromScene(room, 0.05).texture;
  maker.dispose();
  return light;
}

/** Reads a binary STL. Corners between nearly flat triangles are smoothed, sharp edges stay sharp. */
function readStl(buffer) {
  const data = new DataView(buffer), count = data.getUint32(80, true), points = new Float32Array(count * 9), faces = new Float32Array(count * 3);
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), corners = new Map();
  for (let i = 0; i < count; i++) {
    for (let k = 0; k < 9; k++) points[9 * i + k] = data.getFloat32(96 + 50 * i + 4 * k, true);
    a.fromArray(points, 9 * i); b.fromArray(points, 9 * i + 3); c.fromArray(points, 9 * i + 6);
    b.sub(a).cross(c.sub(a)).normalize().toArray(faces, 3 * i);
    for (let k = 0; k < 3; k++) {
      const key = `${points[9 * i + 3 * k].toFixed(3)},${points[9 * i + 3 * k + 1].toFixed(3)},${points[9 * i + 3 * k + 2].toFixed(3)}`;
      const list = corners.get(key);
      list ? list.push(3 * i + k) : corners.set(key, [3 * i + k]);
    }
  }
  const normals = new Float32Array(count * 9);
  for (const list of corners.values()) for (const own of list) {
    a.fromArray(faces, 3 * Math.floor(own / 3));
    b.set(0, 0, 0);
    for (const other of list) { c.fromArray(faces, 3 * Math.floor(other / 3)); if (a.dot(c) > 0.86) b.add(c); }
    (b.lengthSq() ? b.normalize() : a).toArray(normals, 3 * own);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(points, 3));
  geometry.setAttribute("normal", new THREE.BufferAttribute(normals, 3));
  return geometry;
}
