import type { BoardPiece } from "../lib/board-pieces";
import {
  BoxGeometry,
  type BufferGeometry,
  CylinderGeometry,
  DirectionalLight,
  ExtrudeGeometry,
  Group,
  HemisphereLight,
  Mesh,
  MeshStandardMaterial,
  OrthographicCamera,
  Scene,
  Shape,
  SphereGeometry,
  Vector2,
  Vector3,
  WebGLRenderer,
} from "three";

export type LandmarkPiece = BoardPiece & { landmark: number };
export type TrailPoint = readonly [number, number];

const viewHeight = 7;
const terrainWidth = 16;
const terrainOutline: TrailPoint[] = [
  [1, 64], [6, 41], [20, 21], [37, 14], [62, 19], [77, 12],
  [92, 26], [99, 49], [96, 72], [87, 88], [66, 92], [48, 86],
  [28, 93], [11, 83],
];
const ridges: TrailPoint[][] = [
  [[7, 42], [20, 25], [34, 20], [44, 29], [28, 48], [12, 54]],
  [[53, 29], [71, 19], [78, 16], [91, 30], [94, 42], [77, 35], [64, 42]],
  [[26, 86], [40, 66], [55, 63], [67, 76], [58, 85], [47, 81]],
  [[67, 85], [77, 70], [98, 53], [92, 74], [82, 86]],
];
const trees: TrailPoint[] = [
  [7, 50], [10, 46], [13, 43], [24, 25], [29, 23], [31, 28],
  [43, 33], [46, 32], [53, 38], [63, 30], [65, 25], [82, 25],
  [87, 30], [89, 35], [92, 45], [94, 48], [92, 76], [88, 80],
  [73, 82], [69, 81], [55, 85], [38, 75], [36, 80], [22, 80], [9, 74],
];

export function mountTrailScene(canvas: HTMLCanvasElement, landmarks: number[][],
  positionSpeech: (x: number, y: number) => void) {
  const context = canvas.getContext("webgl2", { alpha: true, antialias: true });
  if (!context) return;

  const renderer = new WebGLRenderer({ canvas, context, alpha: true });
  renderer.setClearColor(0x000000, 0);
  const scene = new Scene();
  const camera = new OrthographicCamera(0, 0, viewHeight / 2, -viewHeight / 2, 0.1, 60);
  camera.position.set(0, 13, 11);
  camera.lookAt(0, 0, 0);
  const slope = camera.position.y / camera.position.length();
  const terrain = new Group();
  const forest = new Group();
  scene.add(terrain, forest, new HemisphereLight(0xfff1c6, 0x4a7168, 2.1));
  const sun = new DirectionalLight(0xffeccb, 2.2);
  sun.position.set(-5, 9, 7);
  scene.add(sun);

  const materials = new Map<number, MeshStandardMaterial>();
  const geometries = new Set<BufferGeometry>();
  const material = (color: number) => {
    let surface = materials.get(color);
    if (!surface) {
      surface = new MeshStandardMaterial({ color, roughness: 0.85 });
      materials.set(color, surface);
    }
    return surface;
  };

  function land(points: TrailPoint[], depth: number, color: number, edge: number, height: number) {
    const outline = new Shape(points.map(([x, y]) =>
      new Vector2((x / 100 - 0.5) * terrainWidth, (0.5 - y / 100) * viewHeight / slope)
    ));
    const geometry = new ExtrudeGeometry(outline, { depth, bevelEnabled: false });
    geometries.add(geometry);
    const mesh = new Mesh(geometry, [material(color), material(edge)]);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.y = height - depth;
    terrain.add(mesh);
  }

  land(terrainOutline, 0.35, 0x759d60, 0x455b43, -0.04);
  ridges.forEach((ridge, index) => {
    land(ridge, 0.045, index % 2 === 0 ? 0x88a86a : 0x81a064, 0x678451, 0);
  });

  const trunk = new CylinderGeometry(0.045, 0.052, 0.25, 6);
  const branches = new CylinderGeometry(0, 0.19, 0.46, 6);
  const rock = new SphereGeometry(0.17, 5, 3);
  const base = new CylinderGeometry(0.29, 0.35, 0.12, 18);
  const coat = new CylinderGeometry(0.17, 0.23, 0.34, 9);
  const head = new SphereGeometry(0.15, 10, 7);
  const hat = new CylinderGeometry(0.14, 0.16, 0.13, 10);
  const brim = new CylinderGeometry(0.23, 0.23, 0.045, 14);
  const pack = new BoxGeometry(0.25, 0.24, 0.13);
  const coin = new CylinderGeometry(0.12, 0.12, 0.06, 16);
  [trunk, branches, rock, base, coat, head, hat, brim, pack, coin].forEach(geometry => geometries.add(geometry));

  function place(parent: Group, geometry: CylinderGeometry | SphereGeometry | BoxGeometry, color: number, x: number, y: number, z: number) {
    const mesh = new Mesh(geometry, material(color));
    mesh.position.set(x, y, z);
    parent.add(mesh);
    return mesh;
  }

  trees.forEach(([x, y], i) => {
    const tree = new Group();
    tree.position.z = (y / 100 - 0.5) * viewHeight / slope;
    tree.scale.setScalar(0.78 + (i % 4) * 0.16);
    place(tree, trunk, 0x715339, 0, 0.12, 0);
    place(tree, branches, i % 2 === 0 ? 0x39694d : 0x497b51, 0, 0.32, 0);
    place(tree, branches, 0x659259, 0, 0.48, 0).scale.setScalar(0.73);
    if (i % 3 === 0) place(tree, rock, 0xa5ac85, 0.22, 0.04, 0.08).scale.y = 0.56;
    forest.add(tree);
  });

  // Small buildings sit above their HTML signposts in the same camera coordinates.
  const wall = new BoxGeometry(0.48, 0.36, 0.38);
  const roof = new CylinderGeometry(0, 0.43, 0.27, 4);
  const door = new BoxGeometry(0.12, 0.20, 0.025);
  const tower = new CylinderGeometry(0.12, 0.16, 0.49, 8);
  [wall, roof, door, tower].forEach(shape => geometries.add(shape));
  const roofColors = [0x974e39, 0x486e66, 0x596d85, 0xa86348, 0x637989, 0x636b86,
    0xb0773d, 0x44745b, 0xa95845, 0x667584, 0xba6248, 0x597a62];
  const buildings = landmarks.map((_, index) => {
    const group = new Group();
    place(group, wall, index === 9 ? 0xafb9a5 : 0xf1d9a3, 0, 0.18, 0);
    const cap = place(group, roof, roofColors[index], 0, 0.48, 0);
    cap.rotation.y = Math.PI / 4;
    place(group, door, 0x483e32, 0, 0.1, 0.20);
    if ([2, 4, 5, 9].includes(index)) place(group, tower, 0xcfbd96, 0.22, 0.25, -0.06);
    if ([1, 6, 8, 10].includes(index)) {
      place(group, wall, 0xd1ac78, -0.30, 0.13, 0.04).scale.setScalar(0.75);
      place(group, roof, roofColors[index], -0.30, 0.36, 0.04).scale.setScalar(0.75);
    }
    group.rotation.y = -0.31;
    scene.add(group);
    return group;
  });

  const explorer = new Group();
  scene.add(explorer);
  explorer.rotation.y = -0.23;
  explorer.scale.setScalar(1.22);
  place(explorer, base, 0xe6b65b, 0, 0.10, 0);
  place(explorer, coat, 0x246349, 0, 0.32, 0);
  const pouch = place(explorer, pack, 0xd99b36, -0.09, 0.30, 0.18);
  const sash = place(explorer, pack, 0xe8bc54, 0, 0.42, 0.15);
  sash.scale.set(0.30, 1.22, 0.45);
  sash.rotation.z = -0.62;
  const hand = place(explorer, head, 0xefbd84, 0.24, 0.43, 0.14);
  hand.scale.setScalar(0.48);
  place(explorer, brim, 0xf0c66a, 0, 0.48, 0).scale.setScalar(0.72);
  place(explorer, head, 0xefbd84, 0, 0.60, 0.02);
  place(explorer, brim, 0x64482c, 0, 0.69, 0);
  const hatTop = place(explorer, hat, 0x916b40, 0, 0.75, 0);
  const idleCoin = place(explorer, coin, 0xffcb53, 0.22, 0.41, 0.14);
  idleCoin.rotation.x = Math.PI / 2;

  let width = terrainWidth;
  let frame = 0;
  let motion = false;
  let visible = false;
  let lastDraw = -Infinity;
  // Keep the waiting explorer alive while the board is on screen.
  function idleFrame(now: number) {
    if (now - lastDraw >= 1000 / 24) draw(now);
    else frame = requestAnimationFrame(idleFrame);
  }
  let current: TrailPoint | undefined;
  let target: TrailPoint | undefined;
  let onArrival: (() => void) | undefined;
  let disposed = false;

  type Token = {
    mesh: Group; landmark: number; phase: BoardPiece["phase"];
    started: number; duration: number; slot: number; depositAt?: number;
  };
  const tokens = new Map<string, Token>();
  let firstInventory = true;
  const previouslyPocketed = new Set<string>();
  const palm = new Vector3();
  const screenPoint = new Vector3();
  const pocket = new Vector3();
  type Walk = {from: TrailPoint; to: TrailPoint; started: number};
  let walk: Walk | undefined;
  const pickups: Walk[] = [];

  function draw(now = performance.now()) {
    if (disposed || !current) return;
    cancelAnimationFrame(frame);
    lastDraw = now;
    while (pickups.length && now >= pickups[0].started + 1100) {
      current = pickups.shift()!.to;
      if (!pickups.length && target) walk = {from: current, to: target, started: now};
    }
    const leg = pickups[0] ?? walk;
    let stepHeight = 0;
    if (leg) {
      const t = Math.max(0, Math.min(1, (now - leg.started) / (pickups.length ? 550 : 650)));
      const ease = 1 - (1 - t) ** 3;
      current = [leg.from[0] + (leg.to[0] - leg.from[0]) * ease,
        leg.from[1] + (leg.to[1] - leg.from[1]) * ease];
      stepHeight = Math.abs(Math.sin(t * Math.PI * 4)) * 0.09;
      if (t >= 1 && !pickups.length) walk = undefined;
    }
    if (!leg && motion) stepHeight = (1 + Math.sin(now / 400)) * 0.055;
    idleCoin.rotation.z = motion ? now / 550 : 0;
    const [x, y] = current;
    explorer.position.set((x / 100 - 0.5) * width, stepHeight, ((y / 100 - 0.5) * viewHeight - 0.46) / slope);
    hand.getWorldPosition(palm);
    pouch.getWorldPosition(pocket);
    let inTransit = false;
    for (const token of tokens.values()) {
      if (!token.mesh.visible) continue;
      if (token.depositAt !== undefined && now >= token.depositAt) {
        token.phase = "pocketed";
        token.started = token.depositAt;
        token.depositAt = undefined;
        token.duration = token.duration === 0 ? 0 : 750;
      }
      const t = token.duration ? Math.max(0, Math.min(1, (now - token.started) / token.duration)) : 1;
      const ease = t * t * (3 - 2 * t);
      if (token.phase === "carrying") {
        token.mesh.position.copy(buildings[token.landmark].position).lerp(palm, ease);
        token.mesh.position.x += (0.08 + token.slot * 0.17) * ease;
        token.mesh.position.y += Math.sin(t * Math.PI) * 0.90 + 0.05 * ease;
        token.mesh.scale.setScalar(1 - 0.47 * ease);
      } else {
        token.mesh.position.copy(palm);
        token.mesh.position.x += 0.08 + token.slot * 0.17;
        token.mesh.position.lerp(pocket, ease);
        token.mesh.position.y += Math.sin(t * Math.PI) * 0.30;
        token.mesh.scale.setScalar(0.53 * (1 - ease));
        if (t >= 1) token.mesh.visible = false;
      }
      inTransit ||= t < 1 || token.depositAt !== undefined;
    }
    renderer.render(scene, camera);
    hatTop.getWorldPosition(screenPoint).project(camera);
    positionSpeech((screenPoint.x + 1) * 50, (1 - screenPoint.y) * 50);
    if (walk || pickups.length || inTransit) frame = requestAnimationFrame(draw);
    else if (motion && visible) frame = requestAnimationFrame(idleFrame);
    if (!walk && !pickups.length && onArrival) {
      const complete = onArrival;
      onArrival = undefined;
      complete();
    }
  }

  const resize = () => {
    const { clientWidth, clientHeight } = canvas;
    if (!clientWidth || !clientHeight) return;
    width = viewHeight * clientWidth / clientHeight;
    camera.left = -width / 2;
    camera.right = width / 2;
    camera.updateProjectionMatrix();
    terrain.scale.x = width / terrainWidth;
    forest.children.forEach((tree, index) => {
      tree.position.x = (trees[index][0] / 100 - 0.5) * width;
    });
    const offset = window.matchMedia("(max-width: 760px)").matches ? 2 : 0;
    buildings.forEach((building, index) => {
      const coords = landmarks[index];
      building.position.set((coords[offset] / 100 - 0.5) * width, 0,
        ((coords[offset + 1] / 100 - 0.5) * viewHeight - 0.20) / slope);
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
    renderer.setSize(clientWidth, clientHeight, false);
    draw();
  };
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  const visibility = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    draw();
  });
  visibility.observe(canvas);
  resize();

  return {
    redraw: draw,
    move(point: TrailPoint, reduced: boolean, arrive?: () => void) {
      const motionChanged = motion !== !reduced;
      motion = !reduced;
      onArrival = arrive;
      if (target && target[0] === point[0] && target[1] === point[1] && !reduced) {
        if (motionChanged || (arrive && !walk && !pickups.length)) draw();
        return;
      }
      target = point;
      if (reduced) pickups.length = 0;
      walk = current && !reduced && (current[0] !== point[0] || current[1] !== point[1])
        ? { from: current, to: point, started: performance.now() }
        : undefined;
      if (!walk) current = point;
      draw();
    },
    carry(pieces: LandmarkPiece[], reduced: boolean) {
      for (const [key, token] of tokens) {
        if (!pieces.some(piece => piece.key === key)) {
          scene.remove(token.mesh);
          tokens.delete(key);
        }
      }
      let slot = 0;
      for (const piece of pieces) {
        let token = tokens.get(piece.key);
        if (!token) {
          // A completed item loaded from history already lives in the sash.
          if (firstInventory && piece.phase === "pocketed") previouslyPocketed.add(piece.key);
          if (previouslyPocketed.has(piece.key) && piece.phase === "pocketed") continue;
          previouslyPocketed.delete(piece.key);
          const mesh = buildings[piece.landmark].clone();
          scene.add(mesh);
          let liftAt = performance.now();
          if (!reduced && current) {
            const previous = pickups.at(-1);
            const coords = landmarks[piece.landmark];
            const offset = window.matchMedia("(max-width: 760px)").matches ? 2 : 0;
            const started = previous ? previous.started + 1100 : liftAt;
            pickups.push({from: previous?.to ?? current, to: [coords[offset] + 2, coords[offset + 1] + 6], started});
            liftAt = started + 550;
          }
          token = { mesh, landmark: piece.landmark, phase: "carrying", slot,
            started: liftAt, duration: reduced ? 0 : 500 };
          tokens.set(piece.key, token);
        }
        if (piece.phase === "pocketed" && token.phase === "carrying") {
          // A fast merchant response can arrive before the character reaches the landmark.
          token.depositAt ??= Math.max(performance.now(), token.started + token.duration + 180);
        }
        if (reduced) {
          token.duration = 0;
          if (token.depositAt !== undefined) token.depositAt = performance.now();
        }
        if (token.phase === "carrying") token.slot = slot++;
      }
      firstInventory = false;
      idleCoin.visible = slot === 0;
      draw();
    },
    dispose() {
      disposed = true;
      cancelAnimationFrame(frame);
      observer.disconnect();
      visibility.disconnect();
      geometries.forEach(geometry => geometry.dispose());
      materials.forEach(surface => surface.dispose());
      renderer.dispose();
    },
  };
}
