// Generates committed data assets for explainer components:
//   src/icons/icons.json     Lucide (ISC) SVG bodies for the explainer icon vocabulary
//   src/data/worldDots.json  land dot grid sampled from Natural Earth 110m land (public domain)
// Usage: node scripts/build-assets.mjs <path to ne_110m_land.geojson>
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const ICON_MAP = {
  router: 'router', laptop: 'laptop', phone: 'smartphone', server: 'server', database: 'database', cloud: 'cloud',
  user: 'user', lock: 'lock', globe: 'globe', firewall: 'brick-wall', cache: 'layers', queue: 'list-ordered',
  api: 'webhook', mail: 'mail', bell: 'bell', cart: 'shopping-cart', cpu: 'cpu', disk: 'hard-drive', plug: 'plug',
  // scene kit: vehicles and places
  train: 'train-front', car: 'car', bike: 'bike', bus: 'bus', truck: 'truck', plane: 'plane', walker: 'footprints',
  city: 'building-2', office: 'building', shop: 'store', home: 'house', station: 'train-front', school: 'school',
  factory: 'factory', hospital: 'hospital',
};
const icons = {};
for (const [name, file] of Object.entries(ICON_MAP)) {
  const svg = fs.readFileSync(path.join(root, 'node_modules/lucide-static/icons', `${file}.svg`), 'utf8');
  const body = svg.replace(/^[\s\S]*?<svg[^>]*>/, '').replace(/<\/svg>\s*$/, '').replace(/\s+/g, ' ').trim();
  icons[name] = body;
}
fs.writeFileSync(path.join(root, 'src/icons/icons.json'), JSON.stringify(icons, null, 1) + '\n');

const geo = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const rings = [];
for (const f of geo.features) {
  const g = f.geometry;
  const polys = g.type === 'Polygon' ? [g.coordinates] : g.coordinates;
  for (const p of polys) rings.push(p); // [outer, ...holes]
}
const inRing = (x, y, ring) => {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
};
const isLand = (x, y) => rings.some(([outer, ...holes]) => inRing(x, y, outer) && !holes.some((h) => inRing(x, y, h)));
const step = 2.5;
const dots = [];
for (let lat = -57.5; lat <= 82.5; lat += step) {
  for (let lon = -180 + step / 2; lon < 180; lon += step) {
    if (isLand(lon, lat)) dots.push([Math.round(lon * 100) / 100, Math.round(lat * 100) / 100]);
  }
}
fs.writeFileSync(path.join(root, 'src/data/worldDots.json'),
  JSON.stringify({source: 'Natural Earth 110m land (public domain)', step, dots}) + '\n');
console.log(`icons: ${Object.keys(icons).length}, dots: ${dots.length}`);
