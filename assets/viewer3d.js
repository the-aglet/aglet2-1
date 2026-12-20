// 3D avatar viewer. Used by the Avatar editor ("3D" button) and the profile page (2D / 3D toggle).
// POST /api/render3d asks RCC for an OBJ model of the saved avatar (renders/<id>_3d.json). If RCC cannot
// make one, the server answers with the avatar's colors and a plain blocky figure is drawn instead.
import * as THREE from "./vendor/three/three.module.min.js";
import { OrbitControls } from "./vendor/three/OrbitControls.js";
import { OBJLoader } from "./vendor/three/OBJLoader.js";
import { MTLLoader } from "./vendor/three/MTLLoader.js";

const style = document.createElement("style");
style.textContent = `.a3d{position:absolute;inset:0;z-index:2;background:inherit;cursor:grab;touch-action:none}.a3d:active{cursor:grabbing}
.a3d canvas{display:block;width:100%;height:100%}
.a3d-msg{position:absolute;left:0;right:0;bottom:46px;z-index:2;text-align:center;font-size:12px;color:#57606a;pointer-events:none}`;
document.head.append(style);

async function loadModelData() {
  const r = await fetch("/api/render3d", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: "{}" });
  const d = await r.json().catch(() => ({}));
  if (r.status === 404) throw new Error("Server is out of date: close the server window and start server.py again.");
  if (!r.ok) throw new Error(d.error || "3D render failed.");
  if (d.model) {
    const m = await fetch(d.model, { credentials: "same-origin" });
    if (!m.ok) throw new Error("Could not load the 3D model.");
    return { kind: "obj", model: await m.json() };
  }
  return { kind: "blocky", state: d.fallback || {}, note: d.note };
}

function faceTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  g.fillStyle = "rgba(0,0,0,0)"; g.clearRect(0, 0, 128, 128);
  g.fillStyle = "#1b2a34";
  g.beginPath(); g.ellipse(44, 52, 7, 11, 0, 0, 7); g.ellipse(84, 52, 7, 11, 0, 0, 7); g.fill();
  g.strokeStyle = "#1b2a34"; g.lineWidth = 6; g.lineCap = "round";
  g.beginPath(); g.arc(64, 70, 28, 0.25 * Math.PI, 0.75 * Math.PI); g.stroke();
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

// Roblox characters face -Z, so the figure is built facing -Z too.
function blockyAvatar(state) {
  const col = k => new THREE.Color((state.colors && state.colors[k]) || "#EAB892");
  const mat = k => new THREE.MeshLambertMaterial({ color: col(k) });
  const group = new THREE.Group();
  const box = (w, h, d, x, y, k, mats) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mats || mat(k));
    m.position.set(x, y, 0); group.add(m); return m;
  };
  box(2, 2, 1, 0, 3, "torso");
  box(1, 2, 1, 1.5, 3, "leftArm");     // seen from the front the avatar's left arm is on +X
  box(1, 2, 1, -1.5, 3, "rightArm");
  box(1, 2, 1, 0.5, 1, "leftLeg");
  box(1, 2, 1, -0.5, 1, "rightLeg");
  const hm = mat("head");
  const faceMat = new THREE.MeshBasicMaterial({ map: faceTexture(), transparent: true });
  box(1.3, 1.3, 1.3, 0, 4.65, "head", [hm, hm, hm, hm, hm, hm]);
  const front = new THREE.Mesh(new THREE.PlaneGeometry(1.3, 1.3), faceMat);
  front.position.set(0, 4.65, -0.655); front.rotation.y = Math.PI; group.add(front);
  return group;
}

async function objAvatar(model) {
  const manager = new THREE.LoadingManager();
  const tex = model.textures || {};
  manager.setURLModifier(u => tex[u.split("/").pop()] || tex[decodeURIComponent(u.split("/").pop())] || u);
  const obj = new OBJLoader(manager);
  if (model.mtl) {
    // RCC's MTL has map_Ka / map_d lines; three would treat map_d as an alpha map (wrong), so keep only map_Kd.
    const mtl = model.mtl.split(/\r?\n/).filter(l => !/^\s*map_(Ka|d|Ks|bump)\b/i.test(l)).join("\n");
    const mats = new MTLLoader(manager).parse(mtl, "");
    mats.preload();
    for (const m of Object.values(mats.materials)) {
      m.side = THREE.DoubleSide; m.shininess = 5; m.specular && m.specular.setScalar(0.05);
      if (m.map) { m.map.colorSpace = THREE.SRGBColorSpace; m.alphaTest = 0.5; m.transparent = false; }
    }
    obj.setMaterials(mats);
  }
  const g = obj.parse(model.obj);
  g.traverse(o => {
    if (o.isMesh && !model.mtl) o.material = new THREE.MeshLambertMaterial({ color: 0xcccccc, side: THREE.DoubleSide });
    if (o.isMesh && o.material && o.material.isMeshPhongMaterial) o.material.shininess = 5;
  });
  return g;
}

function mount(container, data) {
  const host = document.createElement("div");
  host.className = "a3d";
  container.append(host);
  if (getComputedStyle(container).position === "static") container.style.position = "relative";
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  host.append(renderer.domElement);
  const scene = new THREE.Scene();
  scene.add(new THREE.AmbientLight(0xffffff, 1.0));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6); sun.position.set(-3, 6, -8); scene.add(sun);
  const fill = new THREE.DirectionalLight(0xffffff, 0.6); fill.position.set(6, 2, 6); scene.add(fill);
  const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 1000);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enablePan = false; controls.enableDamping = true; controls.autoRotate = true; controls.autoRotateSpeed = 2.5;
  controls.addEventListener("start", () => { controls.autoRotate = false; });

  const root = data.object;
  scene.add(root);
  const box = new THREE.Box3().setFromObject(root);
  const size = box.getSize(new THREE.Vector3()), center = box.getCenter(new THREE.Vector3());
  root.position.sub(center);                       // center the avatar on the origin
  const fitDist = Math.max(size.y / 2 / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)), size.x * 0.8) * 1.25 + size.z;
  camera.position.set(fitDist * 0.35, size.y * 0.08, -fitDist);   // in front (-Z), a little to the side
  controls.target.set(0, 0, 0);
  controls.minDistance = fitDist * 0.4; controls.maxDistance = fitDist * 2;
  controls.update();

  const resize = () => {
    const w = host.clientWidth || 1, h = host.clientHeight || 1;
    renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
  };
  const ro = new ResizeObserver(resize); ro.observe(host); resize();
  let raf = 0, alive = true;
  const loop = () => { if (!alive) return; raf = requestAnimationFrame(loop); controls.update(); renderer.render(scene, camera); };
  loop();
  return () => { alive = false; cancelAnimationFrame(raf); ro.disconnect(); controls.dispose(); renderer.dispose(); host.remove(); };
}

// One viewer per container. show() resolves once the model is on screen; hide() removes it again.
function makeViewer(container, onState) {
  let unmount = null, token = 0, cache = null;
  return {
    async show() {
      const my = ++token;
      onState("loading");
      const msg = document.createElement("div");
      msg.className = "a3d-msg"; msg.textContent = "Loading 3D...";
      container.append(msg);
      try {
        cache = cache || await loadModelData();
        const object = cache.kind === "obj" ? await objAvatar(cache.model) : blockyAvatar(cache.state);
        if (my !== token) return;
        unmount = mount(container, { object });
        if (cache.kind === "blocky") { msg.textContent = "Basic 3D view"; if (cache.note) console.warn("[3D]", cache.note); }
        else msg.remove();
        onState("on");
      } catch (err) {
        if (my !== token) return;
        msg.textContent = err.message || "3D is unavailable.";
        onState("error");
      }
    },
    hide() {
      token++; if (unmount) unmount(); unmount = null;
      container.querySelectorAll(".a3d-msg").forEach(n => n.remove());
      onState("off");
    },
    refresh() { cache = null; },
  };
}

function wireAvatarEditor() {
  const btn = document.getElementById("dimBtn"), stage = document.getElementById("avStage");
  if (!btn || !stage) return;
  let on = false;
  const v = makeViewer(stage, s => { btn.textContent = s === "off" ? "3D" : "2D"; });
  btn.addEventListener("click", () => { on = !on; on ? v.show() : v.hide(); });
  // Re-render the 3D model after the avatar changed (the editor re-renders the 2D image ~1.5 s after each change).
  let t = 0;
  new MutationObserver(() => { clearTimeout(t); t = setTimeout(() => { if (on) { v.refresh(); v.hide(); v.show(); } }, 400); })
    .observe(stage.querySelector("img[data-avatar-render]") || stage, { attributes: true, attributeFilter: ["src"] });
}

function wireProfile() {
  const buttons = document.querySelectorAll(".dim-toggle button[data-dim]");
  const slot = document.querySelector(".avatar-render.large");
  if (!buttons.length || !slot) return;
  const v = makeViewer(slot, () => {});
  buttons.forEach(b => b.addEventListener("click", () => { b.dataset.dim === "3D" ? v.show() : v.hide(); }));
}

wireAvatarEditor();
wireProfile();
window.Aglet3D = { makeViewer };
