#!/usr/bin/env node
// Real-world assets for Better Modelling, downloaded once into ~/.claude/bettermodel/assets and reused. All CC0 (free for any use):
//   Poly Haven (polyhaven.com): photographed textures, sky panoramas, scanned props and trees
//   Gazebo Fuel, Open Robotics (fuel.gazebosim.org): cars, a bus and clothed people (simulator grade, in assets/fuel)
//
//   node assets.js list            what the set contains and how big it is (downloads nothing)
//   node assets.js get             download whatever is missing
//   node assets.js get <name>...   download only these (any Poly Haven asset name works)
//   node assets.js have            what is on disk
//
// Downloading needs the user's yes first: say the source and the total size that `list` prints.

const fs = require('fs');
const https = require('https');
const os = require('os');
const path = require('path');

const ROOT = path.join(os.homedir(), '.claude', 'bettermodel', 'assets');
const AGENT = 'bettermodel-skill';

// The standard set: enough for streets, buildings and their surroundings. Names are Poly Haven's.
const SET = {
  textures: [
    'asphalt_02', 'asphalt_04',                                                   // roads
    'concrete_floor_worn_001', 'concrete_tiles_02',                                // pavements
    'red_brick_03', 'brick_wall_001', 'brick_4',                                   // brick walls
    'beige_wall_001', 'plastered_wall', 'grey_plaster', 'red_plaster_weathered', 'concrete_wall_008',   // rendered walls
    'gravel_concrete_03', 'corrugated_iron', 'painted_metal_shutter', 'rectangular_facade_tiles', 'rusty_metal_02',    // roofs, metal, cladding
  ],
  hdris: ['kloofendal_48d_partly_cloudy_puresky', 'kloppenheim_06_puresky', 'belfast_sunset_puresky'],
  models: [
    'street_lamp_01', 'street_lamp_02', 'fire_hydrant', 'metal_trash_can', 'concrete_road_barrier', 'utility_box_01', 'utility_box_02', 'water_manhole_cover',
    'modular_electricity_poles', 'modular_fire_escape', 'modular_street_seating', 'modular_urban_apartments_facade', 'rollershutter_door', 'rollershutter_window_01',
    'painted_wooden_bench', 'trashbag', 'standing_chalkboard_01', 'CoffeeCart_01', 'covered_car',
    'island_tree_02',
  ],
  fuel: ['Hatchback', 'Hatchback red', 'Hatchback blue', 'SUV', 'Prius Hybrid', 'Pickup', 'Bus',
    'Standing person', 'Walking person', 'Casual female', 'Male visitor', 'Survivor Male', 'Survivor Female'],
};
// Good but heavy or spare, fetched only by name: jacaranda_tree (230 MB), tree_small_02 (115 MB), island_tree_01 (80 MB),
// worn_asphalt, pavement_02, factory_brick, plastered_wall_05, painted_concrete, kloofendal_overcast_puresky, qwantani_dusk_2_puresky.
const RES = { textures: '2k', hdris: '4k', models: '2k' };
const MAPS = ['Diffuse', 'nor_gl', 'Rough', 'Displacement'];                      // what a surface needs; the rest is left on the server

function get(url) {
  return new Promise((resolve, reject) => {
    https.get(url, { headers: { 'User-Agent': AGENT } }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) return resolve(get(res.headers.location));
      if (res.statusCode !== 200) return reject(new Error(`${res.statusCode} ${url}`));
      const parts = [];
      res.on('data', (chunk) => parts.push(chunk));
      res.on('end', () => resolve(Buffer.concat(parts)));
    }).on('error', reject);
  });
}

// Every file one asset needs, as { to, url, size }.
async function filesOf(kind, name) {
  if (kind === 'fuel') {                                                          // meshes and textures only: no thumbnails, no simulator files
    const base = `https://fuel.gazebosim.org/1.0/OpenRobotics/models/${encodeURIComponent(name)}/tip/files`;
    const tree = JSON.parse(await get(base)).file_tree, list = [];
    const walk = (nodes) => nodes.forEach((n) => (n.children ? walk(n.children) : list.push(n.path)));
    walk(tree);
    return list.filter((f) => /\.(obj|mtl|dae|png|jpe?g)$/i.test(f) && !/thumbnails/i.test(f)).map((f) => ({
      to: path.join(ROOT, 'fuel', name.replace(/ /g, '_'), path.basename(f)), url: base + f.split('/').map(encodeURIComponent).join('/'), size: 0,
    }));
  }
  const info = JSON.parse(await get(`https://api.polyhaven.com/files/${name}`));
  const dir = path.join(ROOT, kind, name), res = RES[kind], out = [];
  if (kind === 'hdris') {
    const f = info.hdri[res].hdr;
    out.push({ to: path.join(dir, `${name}.hdr`), url: f.url, size: f.size });
  } else if (kind === 'textures') {
    for (const map of MAPS) {
      const f = info[map] && info[map][res] && (info[map][res].jpg || info[map][res].png);
      if (f) out.push({ to: path.join(dir, `${map}${path.extname(f.url)}`), url: f.url, size: f.size });
    }
  } else {
    const levels = info.gltf || {};
    const g = (levels[res] || levels['1k'] || levels[Object.keys(levels)[0]] || {}).gltf;
    if (!g) throw new Error(`${name}: no glTF version`);
    out.push({ to: path.join(dir, `${name}.gltf`), url: g.url, size: g.size });
    for (const [rel, f] of Object.entries(g.include || {})) out.push({ to: path.join(dir, rel), url: f.url, size: f.size });
  }
  return out;
}

const wanted = (names) => {
  const all = Object.entries(SET).flatMap(([kind, list]) => list.map((name) => ({ kind, name })));
  return names.length ? names.map((name) => all.find((a) => a.name === name) || { kind: null, name }) : all;
};

async function kindOf(name) {                                                     // for names outside the standard set
  const info = JSON.parse(await get(`https://api.polyhaven.com/info/${name}`));
  return ['hdris', 'textures', 'models'][info.type];
}

async function main() {
  const [command, ...names] = process.argv.slice(2);
  if (command === 'have') {
    for (const kind of Object.keys(SET)) {
      const dir = path.join(ROOT, kind);
      console.log(`${kind}: ${fs.existsSync(dir) ? fs.readdirSync(dir).join(', ') : '-'}`);
    }
    return;
  }
  if (command !== 'list' && command !== 'get') {
    console.error('usage: node assets.js list | get [name...] | have');
    process.exit(1);
  }
  let total = 0, missing = 0, done = 0;
  const jobs = [];
  for (const item of wanted(names)) {
    const kind = item.kind || (await kindOf(item.name));
    let files;
    try {
      files = await filesOf(kind, item.name);
    } catch (error) {
      console.log(`${item.name}: ${error.message}`);
      continue;
    }
    const size = files.reduce((sum, f) => sum + f.size, 0);
    const need = files.filter((f) => !fs.existsSync(f.to) || (f.size && fs.statSync(f.to).size !== f.size));
    total += size;
    missing += need.reduce((sum, f) => sum + f.size, 0);
    if (command === 'list') console.log(`${kind.padEnd(9)}${item.name.padEnd(40)}${(size / 1e6).toFixed(1).padStart(7)} MB${need.length ? '' : '  (on disk)'}`);
    jobs.push(...need);
  }
  console.log(`TOTAL ${(total / 1e6).toFixed(0)} MB, to download ${(missing / 1e6).toFixed(0)} MB in ${jobs.length} files`);
  if (command === 'list') return;
  const worker = async () => {
    for (let job = jobs.shift(); job; job = jobs.shift()) {
      fs.mkdirSync(path.dirname(job.to), { recursive: true });
      const data = await get(job.url);
      fs.writeFileSync(job.to, data);
      done += data.length;
    }
  };
  await Promise.all([worker(), worker(), worker(), worker()]);
  console.log(`ASSETS downloaded=${(done / 1e6).toFixed(0)} MB into=${ROOT}`);
}

main().catch((error) => {
  console.error(error.message);
  process.exit(1);
});
