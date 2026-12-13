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
  WebGLRenderer,
} from "three";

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

export function mountTrailScene(canvas: HTMLCanvasElement) {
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

  const explorer = new Group();
  scene.add(explorer);
  explorer.rotation.y = -0.23;
  explorer.scale.setScalar(1.22);
  place(explorer, base, 0xe6b65b, 0, 0.10, 0);
  place(explorer, coat, 0x246349, 0, 0.32, 0);
  place(explorer, pack, 0x965c36, 0, 0.36, -0.16);
  place(explorer, brim, 0xf0c66a, 0, 0.48, 0).scale.setScalar(0.72);
  place(explorer, head, 0xefbd84, 0, 0.60, 0.02);
  place(explorer, brim, 0x64482c, 0, 0.69, 0);
  place(explorer, hat, 0x916b40, 0, 0.75, 0);
  place(explorer, coin, 0xffcb53, 0.22, 0.41, 0.14).rotation.x = Math.PI / 2;

  let width = terrainWidth;
  let frame = 0;
  let current: TrailPoint | undefined;
  let target: TrailPoint | undefined;
  let disposed = false;

  const draw = () => {
    if (disposed || !current) return;
    const [x, y] = current;
    explorer.position.set((x / 100 - 0.5) * width, 0, ((y / 100 - 0.5) * viewHeight - 0.46) / slope);
    renderer.render(scene, camera);
  };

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
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
    renderer.setSize(clientWidth, clientHeight, false);
    draw();
  };
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();

  return {
    redraw: draw,
    move(point: TrailPoint, reduced: boolean) {
      if (target === point && !reduced) return;
      target = point;
      cancelAnimationFrame(frame);
      const from = current;
      if (!from || reduced || (from[0] === point[0] && from[1] === point[1])) {
        current = point;
        draw();
        return;
      }

      const start = performance.now();
      const step = (now: number) => {
        const progress = Math.min((now - start) / 650, 1);
        const eased = 1 - (1 - progress) ** 3;
        current = [
          from[0] + (point[0] - from[0]) * eased,
          from[1] + (point[1] - from[1]) * eased,
        ];
        draw();
        if (progress < 1) frame = requestAnimationFrame(step);
      };
      frame = requestAnimationFrame(step);
    },
    dispose() {
      disposed = true;
      cancelAnimationFrame(frame);
      observer.disconnect();
      geometries.forEach(geometry => geometry.dispose());
      materials.forEach(surface => surface.dispose());
      renderer.dispose();
    },
  };
}
