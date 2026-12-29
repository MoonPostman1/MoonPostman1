import * as THREE from '../vendor/three-0.186.0/three.module.js';
import { OrbitControls } from '../vendor/three-0.186.0/OrbitControls.js';
import { RoomEnvironment } from '../vendor/three-0.186.0/RoomEnvironment.js';

const wrap = document.getElementById('gl-wrap');

// Transparent WebGLRenderer so the <Galaxy /> WebGL2 background shines cleanly through!
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(wrap.clientWidth, wrap.clientHeight);
renderer.setClearColor(0x000000, 0);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.02;
wrap.appendChild(renderer.domElement);

const scene = new THREE.Scene();

const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.55;

const camera = new THREE.PerspectiveCamera(34, wrap.clientWidth / wrap.clientHeight, 0.1, 120);
const BASE_CAM = new THREE.Vector3(0, 0.12, 11.4);
camera.position.copy(BASE_CAM);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.06;
controls.enableZoom = false;
controls.enablePan = false;
controls.minAzimuthAngle = -0.45;
controls.maxAzimuthAngle = 0.45;
controls.minPolarAngle = Math.PI * 0.38;
controls.maxPolarAngle = Math.PI * 0.62;

// Cinematic Three-Point + Terminator Lighting
scene.add(new THREE.HemisphereLight(0xffcfb8, 0x16122c, 0.45));

const keyLight = new THREE.DirectionalLight(0xffd2b0, 2.35);
keyLight.position.set(-4.5, 6.5, 7.5);
scene.add(keyLight);

const pinkRim = new THREE.DirectionalLight(0xe84ca2, 1.9);
pinkRim.position.set(8.5, -3.5, -2.0);
scene.add(pinkRim);

const cyanFill = new THREE.DirectionalLight(0x6bdbf2, 1.2);
cyanFill.position.set(-8.0, -1.5, 4.5);
scene.add(cyanFill);

// Perspective Grid & Mountain Silhouette
const grid = new THREE.GridHelper(24, 28, 0x62468f, 0x332b5e);
grid.position.set(2.0, -2.35, -2.8);
grid.material.transparent = true;
grid.material.opacity = 0.42;
scene.add(grid);

const ridgeShape = new THREE.Shape();
const ridgePts = [
  [-6.5, -2.35], [-4.8, -1.65], [-3.2, -1.95], [-1.6, -1.25], [-0.2, -1.72],
  [1.2, -1.12], [2.6, -1.55], [4.1, -0.95], [5.8, -1.45], [7.6, -0.85],
  [9.5, -1.35], [11.0, -2.35]
];
ridgeShape.moveTo(ridgePts[0][0], ridgePts[0][1]);
for (let i = 1; i < ridgePts.length; i++) ridgeShape.lineTo(ridgePts[i][0], ridgePts[i][1]);
ridgeShape.closePath();
const ridgeMesh = new THREE.Mesh(
  new THREE.ExtrudeGeometry(ridgeShape, { depth: 0.35, bevelEnabled: false }),
  new THREE.MeshStandardMaterial({ color: 0x151126, roughness: 0.94, metalness: 0.05, transparent: true, opacity: 0.88 })
);
ridgeMesh.position.set(0.6, 0, -2.6);
scene.add(ridgeMesh);

const ridgeLinePts = ridgePts.slice(0, -1).map(([x, y]) => new THREE.Vector3(x + 0.6, y, -2.23));
scene.add(new THREE.Line(
  new THREE.BufferGeometry().setFromPoints(ridgeLinePts),
  new THREE.LineBasicMaterial({ color: 0x7650a6, transparent: true, opacity: 0.55 })
));

// 1. Studio-Grade 2K Volumetric Planet Sphere
function makePlanetTextures() {
  const w = 2048, h = 1024;
  const colC = document.createElement('canvas'); colC.width = w; colC.height = h;
  const c = colC.getContext('2d');
  const bumpC = document.createElement('canvas'); bumpC.width = w; bumpC.height = h;
  const b = bumpC.getContext('2d');
  const roughC = document.createElement('canvas'); roughC.width = w; roughC.height = h;
  const rCtx = roughC.getContext('2d');

  const g = c.createLinearGradient(0, 0, 0, h);
  g.addColorStop(0.0, '#f5c7a3');
  g.addColorStop(0.28, '#e390a4');
  g.addColorStop(0.62, '#ab4d8d');
  g.addColorStop(1.0, '#4f1e62');
  c.fillStyle = g; c.fillRect(0, 0, w, h);
  b.fillStyle = '#808080'; b.fillRect(0, 0, w, h);
  rCtx.fillStyle = '#b8b8b8'; rCtx.fillRect(0, 0, w, h);

  const maria = [
    [420, 380, 260, 170], [1100, 520, 340, 210], [1620, 410, 240, 160],
    [780, 680, 290, 150], [190, 620, 210, 140], [1420, 740, 260, 150],
  ];
  maria.forEach(([mx, my, rx, ry]) => {
    const mg = c.createRadialGradient(mx, my, rx * 0.1, mx, my, rx);
    mg.addColorStop(0, 'rgba(66, 20, 78, 0.34)');
    mg.addColorStop(1, 'rgba(66, 20, 78, 0)');
    c.save(); c.translate(mx, my); c.scale(1, ry / rx);
    c.fillStyle = mg; c.beginPath(); c.arc(0, 0, rx, 0, Math.PI * 2); c.fill();
    c.restore();
  });

  for (let y = 16; y < h; y += 18) {
    c.beginPath(); b.beginPath();
    for (let x = 0; x <= w; x += 16) {
      const longitude = x / w * Math.PI * 2;
      const wy = y + Math.sin(3 * longitude + y * 0.015) * 16 + Math.cos(7 * longitude - y * 0.01) * 7;
      if (x === 0) { c.moveTo(x, wy); b.moveTo(x, wy); }
      else { c.lineTo(x, wy); b.lineTo(x, wy); }
    }
    c.strokeStyle = 'rgba(255, 228, 210, 0.22)'; c.lineWidth = 1.6; c.stroke();
    b.strokeStyle = 'rgba(175, 175, 175, 0.32)'; b.lineWidth = 2.0; b.stroke();
  }

  const craters = [
    [380, 320, 108], [620, 240, 54], [890, 450, 128], [1220, 340, 86],
    [1520, 560, 112], [280, 610, 74], [1040, 710, 68], [1740, 360, 88],
    [560, 580, 50], [1340, 690, 62], [180, 400, 58], [1880, 520, 76],
    [740, 360, 34], [1120, 490, 40], [1420, 380, 36], [460, 470, 30],
  ];
  craters.forEach(([cx, cy, r]) => {
    const cg = c.createRadialGradient(cx - r * 0.18, cy - r * 0.18, r * 0.08, cx, cy, r);
    cg.addColorStop(0.0, 'rgba(38, 12, 48, 0.62)');
    cg.addColorStop(0.65, 'rgba(84, 28, 86, 0.42)');
    cg.addColorStop(0.90, 'rgba(255, 216, 194, 0.40)');
    cg.addColorStop(1.0, 'rgba(255, 216, 194, 0)');
    c.fillStyle = cg; c.beginPath(); c.arc(cx, cy, r, 0, Math.PI * 2); c.fill();

    c.strokeStyle = 'rgba(255, 232, 214, 0.38)';
    c.lineWidth = Math.max(1.5, r * 0.035);
    c.beginPath(); c.arc(cx, cy, r * 0.92, -Math.PI * 0.85, Math.PI * 0.15); c.stroke();

    const bg = b.createRadialGradient(cx, cy, r * 0.08, cx, cy, r * 1.18);
    bg.addColorStop(0.0, '#101010'); bg.addColorStop(0.70, '#2a2a2a');
    bg.addColorStop(0.88, '#f4f4f4'); bg.addColorStop(1.0, '#808080');
    b.fillStyle = bg; b.beginPath(); b.arc(cx, cy, r * 1.18, 0, Math.PI * 2); b.fill();

    rCtx.fillStyle = '#909090';
    rCtx.beginPath(); rCtx.arc(cx, cy, r * 0.78, 0, Math.PI * 2); rCtx.fill();
  });

  const colorTex = new THREE.CanvasTexture(colC);
  colorTex.colorSpace = THREE.SRGBColorSpace;
  colorTex.wrapS = THREE.RepeatWrapping;
  colorTex.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
  const bumpTex = new THREE.CanvasTexture(bumpC); bumpTex.wrapS = THREE.RepeatWrapping;
  const roughTex = new THREE.CanvasTexture(roughC); roughTex.wrapS = THREE.RepeatWrapping;
  return { colorTex, bumpTex, roughTex };
}

const planetSystem = new THREE.Group();
planetSystem.position.set(3.45, 0.16, -0.35);
scene.add(planetSystem);

const { colorTex, bumpTex, roughTex } = makePlanetTextures();
const planetMesh = new THREE.Mesh(
  new THREE.SphereGeometry(1.88, 96, 64),
  new THREE.MeshStandardMaterial({
    map: colorTex, bumpMap: bumpTex, bumpScale: 0.22,
    roughnessMap: roughTex, roughness: 0.78, metalness: 0.06,
    emissive: new THREE.Color(0x3a1242), emissiveIntensity: 0.24,
  })
);
planetSystem.add(planetMesh);

const atmoFrontMat = new THREE.ShaderMaterial({
  transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  vertexShader: `
    varying vec3 vN; varying vec3 vV;
    void main() {
      vec4 mv = modelViewMatrix * vec4(position, 1.0);
      vN = normalize(normalMatrix * normal);
      vV = normalize(-mv.xyz);
      gl_Position = projectionMatrix * mv;
    }
  `,
  fragmentShader: `
    varying vec3 vN; varying vec3 vV;
    void main() {
      float fres = pow(1.0 - max(dot(vN, vV), 0.0), 3.4);
      vec3 col = mix(vec3(0.95, 0.36, 0.74), vec3(1.0, 0.80, 0.62), clamp(vN.y * 0.55 - vN.x * 0.35 + 0.5, 0.0, 1.0));
      gl_FragColor = vec4(col, fres * 0.72);
    }
  `,
});
planetSystem.add(new THREE.Mesh(new THREE.SphereGeometry(1.91, 64, 48), atmoFrontMat));

const atmoOuterMat = new THREE.ShaderMaterial({
  transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.BackSide,
  vertexShader: `
    varying vec3 vN; varying vec3 vV;
    void main() {
      vec4 mv = modelViewMatrix * vec4(position, 1.0);
      vN = normalize(normalMatrix * normal);
      vV = normalize(-mv.xyz);
      gl_Position = projectionMatrix * mv;
    }
  `,
  fragmentShader: `
    varying vec3 vN; varying vec3 vV;
    void main() {
      float rim = pow(clamp(1.0 + dot(vN, vV), 0.0, 1.0), 3.6);
      vec3 col = mix(vec3(0.86, 0.30, 0.72), vec3(1.0, 0.78, 0.60), clamp(vN.y * 0.5 + 0.5, 0.0, 1.0));
      gl_FragColor = vec4(col, rim * 0.62);
    }
  `,
});
planetSystem.add(new THREE.Mesh(new THREE.SphereGeometry(2.2, 64, 48), atmoOuterMat));

// 2. Dual-Layer Luminous Orbital Ring + Sculpted Aerospace Starfighter
const orbitGroup = new THREE.Group();
orbitGroup.rotation.set(0.32, -0.18, 0.34);
planetSystem.add(orbitGroup);

const ORBIT_RX = 3.12, ORBIT_RZ = 2.34;
const orbitPts = [];
for (let i = 0; i < 160; i++) {
  const a = (i / 160) * Math.PI * 2;
  orbitPts.push(new THREE.Vector3(Math.cos(a) * ORBIT_RX, 0, Math.sin(a) * ORBIT_RZ));
}
const orbitCurve = new THREE.CatmullRomCurve3(orbitPts, true);
orbitGroup.add(new THREE.Mesh(
  new THREE.TubeGeometry(orbitCurve, 160, 0.018, 8, true),
  new THREE.MeshBasicMaterial({ color: 0xffe6f2 })
));
orbitGroup.add(new THREE.Mesh(
  new THREE.TubeGeometry(orbitCurve, 160, 0.062, 8, true),
  new THREE.MeshBasicMaterial({ color: 0xf48cc4, transparent: true, opacity: 0.30, blending: THREE.AdditiveBlending, depthWrite: false })
));

function makeHullTexture() {
  const c = document.createElement('canvas'); c.width = 512; c.height = 512;
  const ctx = c.getContext('2d');
  const g = ctx.createLinearGradient(0, 0, 512, 512);
  g.addColorStop(0, '#c8ecf4'); g.addColorStop(0.5, '#72b8cc'); g.addColorStop(1, '#3b6d88');
  ctx.fillStyle = g; ctx.fillRect(0, 0, 512, 512);
  ctx.strokeStyle = 'rgba(18, 32, 52, 0.32)'; ctx.lineWidth = 2;
  for (let i = 64; i < 512; i += 64) {
    ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, 512); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, i); ctx.lineTo(512, i); ctx.stroke();
  }
  ctx.fillStyle = 'rgba(165, 245, 255, 0.65)';
  ctx.fillRect(0, 236, 512, 18);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function createSleekStarfighter() {
  const ship = new THREE.Group();
  const hullTex = makeHullTexture();
  const matHull = new THREE.MeshPhysicalMaterial({
    map: hullTex, color: 0xdaf6fc, metalness: 0.78, roughness: 0.24,
    clearcoat: 1.0, clearcoatRoughness: 0.14,
  });
  const matGunmetal = new THREE.MeshStandardMaterial({ color: 0x1c273b, metalness: 0.82, roughness: 0.30 });
  const matCanopy = new THREE.MeshPhysicalMaterial({
    color: 0x0a1426, emissive: 0x2299c8, emissiveIntensity: 0.35,
    metalness: 0.15, roughness: 0.05, clearcoat: 1.0, ior: 1.5,
  });
  const matNavGlow = new THREE.MeshBasicMaterial({ color: 0xa8f8ff });
  const matCorePlume = new THREE.MeshBasicMaterial({ color: 0xe6feff, transparent: true, opacity: 0.95, blending: THREE.AdditiveBlending, depthWrite: false });
  const matOuterPlume = new THREE.MeshBasicMaterial({ color: 0x4ad4ff, transparent: true, opacity: 0.45, blending: THREE.AdditiveBlending, depthWrite: false });

  const lathePts = [
    new THREE.Vector2(0.001, 0.92), new THREE.Vector2(0.032, 0.72),
    new THREE.Vector2(0.088, 0.42), new THREE.Vector2(0.135, 0.14),
    new THREE.Vector2(0.148, -0.18), new THREE.Vector2(0.125, -0.48),
    new THREE.Vector2(0.085, -0.60),
  ];
  const fuselageGeo = new THREE.LatheGeometry(lathePts, 24);
  fuselageGeo.rotateX(Math.PI * 0.5);
  const fuselage = new THREE.Mesh(fuselageGeo, matHull);
  fuselage.scale.set(1.18, 0.72, 1.0);
  ship.add(fuselage);

  const spine = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.07, 0.72), matGunmetal);
  spine.position.set(0, 0.085, -0.18); ship.add(spine);

  const canopy = new THREE.Mesh(new THREE.SphereGeometry(0.10, 24, 16), matCanopy);
  canopy.scale.set(0.86, 0.58, 2.55); canopy.position.set(0, 0.085, 0.16); ship.add(canopy);

  const mainWingShape = new THREE.Shape();
  mainWingShape.moveTo(0.06, 0.24); mainWingShape.lineTo(0.84, -0.26);
  mainWingShape.lineTo(0.78, -0.44); mainWingShape.lineTo(0.32, -0.34);
  mainWingShape.lineTo(0.06, -0.42); mainWingShape.closePath();
  const mainWingGeo = new THREE.ExtrudeGeometry(mainWingShape, {
    depth: 0.022, bevelEnabled: true, bevelThickness: 0.012, bevelSize: 0.014, bevelSegments: 3
  });
  mainWingGeo.rotateX(Math.PI * 0.5);
  const wingR = new THREE.Mesh(mainWingGeo, matHull); wingR.position.set(0.02, 0.01, -0.02); ship.add(wingR);
  const wingL = wingR.clone(); wingL.scale.x = -1; wingL.position.x = -0.02; ship.add(wingL);

  const canardShape = new THREE.Shape();
  canardShape.moveTo(0.05, 0.44); canardShape.lineTo(0.30, 0.24);
  canardShape.lineTo(0.24, 0.18); canardShape.lineTo(0.05, 0.26); canardShape.closePath();
  const canardGeo = new THREE.ExtrudeGeometry(canardShape, {
    depth: 0.014, bevelEnabled: true, bevelThickness: 0.006, bevelSize: 0.006, bevelSegments: 2
  });
  canardGeo.rotateX(Math.PI * 0.5);
  const canardR = new THREE.Mesh(canardGeo, matGunmetal); ship.add(canardR);
  const canardL = canardR.clone(); canardL.scale.x = -1; ship.add(canardL);

  [-0.81, 0.81].forEach((wx) => {
    const tip = new THREE.Mesh(new THREE.BoxGeometry(0.022, 0.018, 0.22), matNavGlow);
    tip.position.set(wx, 0.0, -0.34); ship.add(tip);
  });

  const tailShape = new THREE.Shape();
  tailShape.moveTo(0, 0); tailShape.lineTo(0.04, 0.30);
  tailShape.lineTo(-0.18, 0.34); tailShape.lineTo(-0.28, 0); tailShape.closePath();
  const tailGeo = new THREE.ExtrudeGeometry(tailShape, {
    depth: 0.014, bevelEnabled: true, bevelThickness: 0.005, bevelSize: 0.005, bevelSegments: 2
  });
  tailGeo.rotateY(Math.PI * 0.5);
  [-1, 1].forEach((side) => {
    const tail = new THREE.Mesh(tailGeo, matGunmetal);
    tail.position.set(side * 0.12, 0.04, -0.34);
    tail.rotation.z = side * -0.44;
    ship.add(tail);
  });

  [-0.12, 0.12].forEach((ex) => {
    const pod = new THREE.Mesh(new THREE.CylinderGeometry(0.058, 0.072, 0.42, 16), matGunmetal);
    pod.rotation.x = Math.PI * 0.5; pod.position.set(ex, -0.02, -0.40); ship.add(pod);
    const core = new THREE.Mesh(new THREE.ConeGeometry(0.046, 0.55, 14), matCorePlume);
    core.rotation.x = -Math.PI * 0.5; core.position.set(ex, -0.02, -0.85); ship.add(core);
    const outer = new THREE.Mesh(new THREE.ConeGeometry(0.09, 0.96, 14), matOuterPlume);
    outer.rotation.x = -Math.PI * 0.5; outer.position.set(ex, -0.02, -1.04); ship.add(outer);
  });

  ship.scale.setScalar(1.12);
  return ship;
}

const starfighter = createSleekStarfighter();
orbitGroup.add(starfighter);

// 3. Soft-Lit 3D Extruded Headline ("Welcome to" / "my profile!")
function makeHeadlineTexture(fillStyle, strokeStyle = null, strokeWidth = 0) {
  const c = document.createElement('canvas');
  c.width = 1600; c.height = 700;
  const ctx = c.getContext('2d');
  ctx.clearRect(0, 0, c.width, c.height);
  ctx.font = '900 226px "Arial Black", "Helvetica Neue", "SF Pro Display", Impact, sans-serif';
  ctx.textBaseline = 'alphabetic';
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  const drawLine = (txt, x, y) => {
    if (strokeStyle && strokeWidth > 0) {
      ctx.strokeStyle = strokeStyle; ctx.lineWidth = strokeWidth; ctx.strokeText(txt, x, y);
    }
    ctx.fillStyle = fillStyle; ctx.fillText(txt, x, y);
  };
  drawLine('Welcome to', 40, 295);
  drawLine('my profile!', 40, 565);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
  return tex;
}

const textGroup = new THREE.Group();
textGroup.position.set(-3.7, 0.04, 0.72);
textGroup.rotation.y = 0.09;
scene.add(textGroup);

const PLANE_W = 7.6;
const PLANE_H = PLANE_W * (700 / 1600);
const textPlaneGeo = new THREE.PlaneGeometry(PLANE_W, PLANE_H);

const shadowTex = makeHeadlineTexture('rgba(5, 7, 16, 0.68)', 'rgba(5, 7, 16, 0.5)', 22);
const shadowMesh = new THREE.Mesh(
  textPlaneGeo,
  new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false, opacity: 0.65 })
);
shadowMesh.position.set(0.16, -0.16, -0.42);
textGroup.add(shadowMesh);

const sideTexDark = makeHeadlineTexture('#6b1b4a', '#55123a', 8);
const sideTexMid = makeHeadlineTexture('#a33474', '#8e2863', 8);
const sideTexBright = makeHeadlineTexture('#c95898', '#b84686', 6);

const LAYERS = 20, DEPTH = 0.34;
for (let i = 0; i < LAYERS; i++) {
  const t = i / (LAYERS - 1);
  const tex = t < 0.35 ? sideTexDark : t < 0.78 ? sideTexMid : sideTexBright;
  const slice = new THREE.Mesh(
    textPlaneGeo,
    new THREE.MeshStandardMaterial({
      map: tex, transparent: true, alphaTest: 0.35,
      roughness: 0.55, metalness: 0.12, side: THREE.DoubleSide,
    })
  );
  slice.position.set((1 - t) * 0.10, -(1 - t) * 0.09, -DEPTH * (1 - t));
  textGroup.add(slice);
}

const frontTex = makeHeadlineTexture('#dcd3c8', '#e6ded4', 3);
const frontMesh = new THREE.Mesh(
  textPlaneGeo,
  new THREE.MeshStandardMaterial({
    map: frontTex, transparent: true, alphaTest: 0.35,
    roughness: 0.54, metalness: 0.04, side: THREE.DoubleSide,
  })
);
frontMesh.position.set(0, 0, 0.015);
textGroup.add(frontMesh);

// Mouse Parallax & Reset
let mx = 0, my = 0, userDragging = false;
controls.addEventListener('start', () => { userDragging = true; });
wrap.addEventListener('pointermove', (e) => {
  const bounds = wrap.getBoundingClientRect();
  mx = (e.clientX - bounds.left) / bounds.width * 2 - 1;
  my = (e.clientY - bounds.top) / bounds.height * 2 - 1;
});
wrap.addEventListener('pointerleave', () => { mx = 0; my = 0; });
document.getElementById('btnReset').addEventListener('click', () => {
  userDragging = false;
  camera.position.copy(BASE_CAM);
  controls.target.set(0, 0, 0);
  controls.update();
});

const shipPos = new THREE.Vector3();
const shipNext = new THREE.Vector3();
const shipTargetWorld = new THREE.Vector3();
const targetCam = new THREE.Vector3();

const slowDust = document.getElementById('slow-dust');
const nearDust = document.getElementById('near-dust');
const motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)');
const timer = new THREE.Timer();
timer.connect(document);

function animate() {
  timer.update();
  const dt = Math.min(timer.getDelta(), 0.05);
  const elapsed = timer.getElapsed();
  const driftPhase = motionPreference.matches ? 0 : (elapsed % 20) / 20;
  slowDust.setAttribute('x', -390 * driftPhase);
  nearDust.setAttribute('x', -1160 * driftPhase);
  const damp = 1 - Math.exp(-4.0 * dt);

  planetMesh.rotation.y = elapsed * (Math.PI * 2 / 20);

  const u = (elapsed * 0.10 + 0.42) % 1;
  const uNext = (u + 0.008) % 1;
  orbitCurve.getPointAt(u, shipPos);
  orbitCurve.getPointAt(uNext, shipNext);
  starfighter.position.copy(shipPos);
  shipTargetWorld.copy(shipNext);
  orbitGroup.localToWorld(shipTargetWorld);
  starfighter.lookAt(shipTargetWorld);
  starfighter.rotateZ(0.32);

  textGroup.position.y = 0.04 + Math.sin(elapsed * (Math.PI * 2 / 5)) * 0.04;
  textGroup.rotation.y = THREE.MathUtils.lerp(textGroup.rotation.y, 0.09 + mx * 0.14, damp);
  textGroup.rotation.x = THREE.MathUtils.lerp(textGroup.rotation.x, -my * 0.07, damp);

  if (!userDragging) {
    targetCam.set(BASE_CAM.x + mx * 0.72, BASE_CAM.y - my * 0.38, BASE_CAM.z);
    camera.position.lerp(targetCam, damp);
  }

  controls.update();
  renderer.render(scene, camera);
}

animate();
document.getElementById('deck-poster').hidden = true;
document.querySelector('.controls-hint').hidden = false;
new IntersectionObserver(([entry]) => {
  renderer.setAnimationLoop(entry.isIntersecting ? animate : null);
}).observe(wrap);

window.addEventListener('resize', () => {
  const w = wrap.clientWidth, h = wrap.clientHeight;
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h);
});
