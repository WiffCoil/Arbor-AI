// The director of the solid stage. It turns the choices for a line (see explain.py) into an acted-out picture, with the same words as play.js:
// {place, night, who, does, feels, thing, thing_does, size, alive, camera, when, shout, also, label, cover}
const cv = document.createElement('canvas'), pen = (cv.width = 1080, cv.height = 1920, cv.getContext('2d')), actGL = document.createElement('canvas');
const actShots = [], actBook = {}, HELD = new Set(['holds', 'eats', 'throws', 'gives', 'looks closely', 'hugs']);
const wob = (T, f, a = 0) => Math.sin(T * f * TAU_ + a), later = (t, E, d = .35) => ease((t - E) / d), hop = k => k <= 0 || k >= 1 ? 0 : 4 * k * (1 - k);

// How a person moves. t is the time in this picture, E when it happens, h the height at which the hands meet a thing beside them.
const POSES = {
  stands(p, t, T) { p.reach(0, -.3, -.02 + .01 * wob(T, .5), .12); p.reach(1, .42, .42 + .03 * wob(T, .7), .38); },
  walks(p, t, T, E, o, w = 1.5, big = .55) { const s = wob(T, w); p.legs.forEach((l, i) => { const q = i ? s : -s; l.rotation.x = q * big; l.k.rotation.x = Math.max(0, -wob(T, w, i ? .9 : .9 + Math.PI)) * big * 1.5; }); p.reach(0, -.3, .02, .1 + .3 * s); p.reach(1, .3, .02, .1 - .3 * s); p.hips.position.y += Math.abs(wob(T, w)) * .04; p.position.x += (t / o.long - .5) * .7; p.rotation.y = 1.05; },
  runs(p, t, T, E, o) { POSES.walks(p, t, T, E, o, 2.5, .95); p.chest.rotation.x = .25; p.position.x += (t / o.long - .5) * .7; const s = wob(T, 2.5); p.reach(0, -.3, .2, .15 + .35 * s); p.reach(1, .3, .2, .15 - .35 * s); },
  jumps(p, t, T, E) { const k = hop((t - E) / .6) + .6 * hop((t - E - .7) / .5); p.position.y += k * .55; p.reach(0, -.5, .3 + k * .6, .1); p.reach(1, .5, .3 + k * .6, .1); p.legs.forEach(l => { l.rotation.x = -k * .7; l.k.rotation.x = k * 1.2; }); },
  falls(p, t, T, E) { const k = later(t, E, .4); p.rotation.x = -k * 1.5; p.position.y += Math.sin(k * 3.1) * .35 + k * .16; p.reach(0, -.55, .5, .25 + .1 * wob(T, 2)); p.reach(1, .55, .5, .25 - .1 * wob(T, 2)); p.legs.forEach((l, i) => l.rotation.x = -k * (.5 + i * .4)); },
  points(p, t, T, E, o) { const k = later(t, E - .15, .25); p.reach(0, -.3, 0, .1); p.reach(1, mix(.35, .62, k), mix(.1, o.h, k), mix(.2, .45, k)); p.head.rotation.y += .25 * k; },
  holds(p, t, T) { p.reach(0, -.15, .24 + .01 * wob(T, .6), .44); p.reach(1, .17, .24 + .01 * wob(T, .6), .44); },
  eats(p, t, T, E) { const k = hop((t - E + .2) % 1.1 / 1.1); p.reach(0, -.13, .26 + k * .34, .44 - k * .06); p.reach(1, .15, .26 + k * .34, .44 - k * .06); p.head.rotation.x += k * .1; },
  throws(p, t, T, E) { const a = later(t, E - .45, .35), b = later(t, E, .12); p.reach(0, -.3, .1, .3); p.reach(1, .4, .3 + a * .55 - b * .35, .2 - a * .45 + b * .85); p.chest.rotation.y = -a * .5 + b * .8; },
  gives(p, t, T, E) { const k = later(t, E, .3); p.reach(0, -.12, .24, .36 + k * .16); p.reach(1, .15, .24, .36 + k * .16); p.chest.rotation.x = k * .15; },
  'looks closely'(p, t, T) { p.reach(0, -.12, .44, .42); p.reach(1, .14, .44, .42); p.head.rotation.x += .1; p.head.rotation.z = .1 * wob(T, .4); },
  hugs(p, t, T) { p.reach(0, .1, .26, .36); p.reach(1, -.08, .2, .38); p.chest.rotation.z = .06 * wob(T, .6); },
  sleeps(p, t, T, E, o) { p.rotation.set(-1.5, o.lie ? o.lie[3] || 0 : 0, 0, 'YXZ'); if (o.lie) { p.position.set(o.lie[0], o.lie[1] + .16, o.lie[2]).add(new THREE.Vector3(0, 0, .82 * p.tall).applyAxisAngle(new THREE.Vector3(0, 1, 0), p.rotation.y)); } else p.position.y += .22; p.reach(0, -.12, .3, .2); p.reach(1, .1, .34, .2); p.chest.scale.setScalar(1 + .02 * wob(T, .3)); p.shut = 1; },
  shakes(p, t, T) { p.position.x += .012 * wob(T, 13); p.reach(0, .05, .34, .24); p.reach(1, -.05, .28, .26); p.head.rotation.z = .04 * wob(T, 11); p.legs.forEach((l, i) => l.rotation.z = (i ? -1 : 1) * .1); },
  cheers(p, t, T, E) { const k = Math.abs(wob(T, 1.4)); p.position.y += k * .12; p.reach(0, -.42, .95 + .06 * wob(T, 2.8), .12); p.reach(1, .42, .95 - .06 * wob(T, 2.8), .12); },
  cries(p, t, T) { p.reach(0, -.1, .74, .3 + .02 * wob(T, 2)); p.reach(1, .1, .74, .3 - .02 * wob(T, 2)); p.head.rotation.x += .25; },
  thinks(p, t, T) { p.reach(0, .1, .2, .3); p.reach(1, .1, .68, .33 + .01 * wob(T, 1)); p.head.rotation.z = -.12; p.gaze = [.5, .9]; },
  panics(p, t, T) { p.reach(0, -.3 + .03 * wob(T, 5), .98, .14); p.reach(1, .3 - .03 * wob(T, 5), .98, .14); p.head.rotation.y += .4 * wob(T, 1.3); p.position.x += .03 * wob(T, 3); p.legs.forEach((l, i) => l.rotation.x = .25 * wob(T, 3, i * 3)); },
  pushes(p, t, T, E, o) { p.rotation.y = 1.25; p.chest.rotation.x = .45; p.reach(0, -.18, .4, .55); p.reach(1, .18, .4, .55); p.legs[0].rotation.x = -.5; p.legs[1].rotation.x = .5 + .05 * wob(T, 2); p.position.x += .06 * wob(T, 1); },
  pulls(p, t, T) { p.rotation.y = 1.1; p.chest.rotation.x = -.3 + .08 * wob(T, 1); p.reach(0, -.08, .3, .5); p.reach(1, .08, .3, .42); p.legs[0].rotation.x = -.45; p.legs[1].rotation.x = .15; },
  knocks(p, t, T, E, o) { p.rotation.y = .9; p.reach(0, -.3, 0, .1); p.reach(1, .3, o.h, .42 + .08 * wob(T, 3.4)); },
  climbs(p, t, T) { p.rotation.y = Math.PI * .85; p.position.y += t * .22; const s = wob(T, .9); p.reach(0, -.2, .72 + .2 * s, .34); p.reach(1, .2, .72 - .2 * s, .34); p.legs.forEach((l, i) => { l.rotation.x = -.7 + (i ? .4 : -.4) * s; l.k.rotation.x = 1.1 - (i ? .4 : -.4) * s; }); },
  laughs(p, t, T) { p.chest.rotation.x = -.12 + .07 * wob(T, 2.6); p.head.rotation.x -= .15; p.reach(0, -.06, .18, .3); p.reach(1, .06, .22, .3); p.position.y += Math.abs(wob(T, 2.6)) * .02; },
  digs(p, t, T) { const s = wob(T, .8); p.chest.rotation.x = .35 + .15 * s; p.reach(0, -.05, .12 + .12 * s, .48); p.reach(1, .16, .42 + .16 * s, .34); p.legs[0].rotation.x = -.3; },
  calls(p, t, T) { p.reach(0, -.28, .02, .14); p.reach(1, .33, .84, .12); p.head.rotation.z = -.1 + .03 * wob(T, .8); },
  'sits down'(p, t, T, E) { const k = later(t, E - .2, .4); p.hips.position.y -= .32 * k; p.legs.forEach(l => { l.rotation.x = -1.5 * k; l.k.rotation.x = 1.4 * k; }); p.reach(0, -.16, .02, .34); p.reach(1, .16, .02, .34); },
  'is stuck'(p, t, T) { POSES.panics(p, t, T); p.position.y -= .5; }, 'locks the door'(p, t, T, E, o) { POSES.points(p, t, T, E, o); },
  hides(p, t, T, E) { const k = later(t, E - .2, .3); p.hips.position.y -= .4 * k; p.legs.forEach(l => { l.rotation.x = -1.2 * k; l.k.rotation.x = 2 * k; }); p.reach(0, -.16, .9, .16); p.reach(1, .16, .9, .16); p.head.rotation.x += .3 * k; }};

// ---- what flies about when something happens ----
function actBits(n, make) { const g = group(); g.bits = Array.from({length: n}, (_, i) => { const m = make(i); g.add(m); return m; }); return g; }
const actBurst = (color, n = 16, r = .05) => { const g = actBits(n, i => i % 2 ? ball(r * (.6 + i % 5 * .16), color) : box(r * 1.4, r, r, color)); g.go = k => g.bits.forEach((m, i) => { const a = i * 2.4, u = .4 + i % 4 * .22; m.visible = k > 0 && k < 1; m.position.set(Math.cos(a) * u * k * 1.5, .3 + (1.9 * k - 2.5 * k * k) * (.7 + i % 3 * .25), Math.sin(a) * u * k * .9); m.rotation.set(k * 9 + i, k * 7, 0); m.scale.setScalar(Math.max(.01, 1 - k * .5)); }); return g; };
const actFire = h => { const g = actBits(13, i => mesh(new THREE.ConeGeometry(.13, .5, 10), i % 3 ? '#ff8a2b' : '#ffd23f', {glow: i % 3 ? '#ff5a1b' : '#ffb01f', light: 1})); g.go = T => g.bits.forEach((m, i) => { const a = i * 2.4, r = .1 + (i % 4) * .08; m.position.set(Math.cos(a) * r * h, .18 * h + h * .55 * (i % 3) / 3, Math.sin(a) * r * h * .6 + .1); m.scale.set(h, h * (.8 + .35 * wob(T, 2.2, i)), h); m.rotation.z = .12 * wob(T, 1.7, i); }); return g; };
const actLines = () => { const g = actBits(9, () => box(.02, .3, .02, '#ffd23f', {glow: '#ffb01f', light: 1})); g.go = (T, k) => g.bits.forEach((m, i) => { const a = -.2 + i / 8 * 3.54; m.visible = k > 0; m.position.set(Math.cos(a) * (.72 + .05 * wob(T, 1.6, i)), .5 + Math.sin(a) * (.72 + .05 * wob(T, 1.6, i)), 0); m.rotation.z = a + 1.57; m.scale.y = .6 + .4 * (i % 2); }); return g; };

// How a thing moves: it changes the thing g, whose place is o.home and whose size is o.big.
const DEEDS = {
  sits(g, t, T, E) { const k = hop((t - E) / .4); g.scale.multiplyScalar(1 + k * .06); }, falls(g, t, T, E) { const k = clamp((t - E + .45) / .45); g.position.y += 3.2 * (1 - k * k) + .16 * hop((t - E) / .3); g.rotation.z = (1 - k) * .7; g.visible = k > 0; },
  'flies in'(g, t, T, E) { const k = ease((t - E + .5) / .5); g.position.x += 2.6 * (1 - k); g.position.y += 1.1 * (1 - k) + .15 * hop((t - E) / .3); g.rotation.y += (1 - k) * 4; }, grows(g, t, T, E) { const k = later(t, E - .1, .5); g.scale.multiplyScalar(mix(.3, 1.35, k) + .12 * hop((t - E - .3) / .35)); },
  shrinks(g, t, T, E) { g.scale.multiplyScalar(mix(1.25, .32, later(t, E - .1, .5))); }, shakes(g, t, T, E) { if (t > E - .1) { g.position.x += .025 * wob(T, 12); g.rotation.z = .05 * wob(T, 10); } }, spins(g, t, T, E, o) { if (g.thing.turns || o.stands) DEEDS.sits(g, t, T, E); /* Its blades turn, not the mast. */ else g.rotation.y += T * 1.2 + Math.max(0, t - E) * 5; },
  'floats away'(g, t, T, E) { const k = Math.max(0, t - E); g.position.y += .5 * k * k + .06 * wob(T, .7); g.rotation.z = .16 * wob(T, .5); }, melts(g, t, T, E, o) { const k = later(t, E - .1, 1.3); g.scale.set(g.scale.x * (1 + k * .6), g.scale.y * (1 - k * .8), g.scale.z * (1 + k * .6)); o.pool(k); },
  hides(g, t, T, E) { const k = later(t, E, .4); g.scale.multiplyScalar(1 - k * .9); g.visible = k < .98; }, multiplies(g, t, T, E, o) { o.more.forEach((m, i) => { const k = later(t, E + i * .09, .22); m.visible = k > 0; m.scale.setScalar(m.big * k * (1 + .2 * hop((t - E - i * .09) / .35))); }); },
  explodes(g, t, T, E, o) { const k = clamp((t - E) / .9); g.scale.multiplyScalar(t < E ? 1 + .1 * clamp(1 - (E - t) / .5) * (1 + wob(T, 12)) : .01); g.visible = t < E; o.burst.go(k); }, breaks(g, t, T, E, o) { const k = clamp((t - E) / .8); g.rotation.z = k ? .5 * ease(k * 3) : .03 * wob(T, 9) * clamp(1 - (E - t) / .4); g.position.y -= .08 * ease(k * 3); o.burst.go(k); if (g.thing.open) g.thing.open(ease(k * 3)); },
  burns(g, t, T, E, o) { o.fire.visible = t > E - .2; o.fire.go(T); }, splashes(g, t, T, E, o) { g.position.y += .2 * hop((t - E) / .4); o.burst.go(((t - E) % 1.1) / 1.1); }, jumps(g, t, T, E) { g.position.y += .75 * hop((t - E) / .55) + .35 * hop((t - E - .6) / .4); g.rotation.z = .2 * hop((t - E) / .55); },
  runs(g, t, T, E, o) { g.position.x += mix(-.1, .7, t / o.long); g.rotation.y = 1.4; if (!g.thing.beast) g.position.y += Math.abs(wob(T, 2.4)) * .06; }, glows(g, t, T, E, o) { g.scale.multiplyScalar(1 + .04 * wob(T, 1.2)); o.rays.go(T, later(t, E, .2)); }, 'climbs on'(g, t, T, E) { g.position.y += .2 * later(t, E, .5); },
  'is cut open'(g, t, T, E) { if (g.thing.open) g.thing.open(later(t, E - .15, .7)); g.scale.multiplyScalar(1.12); }};

function actThing(name) {
  let g = actBook[name] ? actBook[name]() : typeof solidThing == 'function' ? solidThing(name) : null;  // What he drew himself comes first.
  if (!g) { const w = name.split(/[ -]/), k = w.find(q => BEASTS[q]) || w.find(q => BIRDS[q]) || w.find(q => FISH[q]); g = k ? BEASTS[k] ? beast(k) : BIRDS[k] ? bird(k) : fish(k) : null; }
  if (!g) return null;
  const wrap = group(g), beastly = !!g.beast; wrap.thing = g; wrap.high = g.high || 1; if (beastly) { const k = 1 / Math.max(1, g.high); g.scale.multiplyScalar(k); wrap.high = g.high * k; }
  wrap.live = (T, going) => { if (g.act) g.act(T, going); if (g.tick) g.tick(T); }; return wrap;
}
const actPlace = (s) => { const make = typeof WORLD == 'object' && (WORLD[s.place] || WORLD.nowhere); if (make) return make({night: !!s.night});
  const w = TOON.scene({night: s.night}); w.add(mesh(new THREE.BoxGeometry(30, .2, 30), meadow('#8ccb5e', '#5e9c3c', [12, 12]), {at: [0, -.1, 0]})); return {tick: null, stand: [-.5, 0], thing: [.55, 0, .1], cam: {at: [0, 1.5, 6], look: [0, 1.05, 0]}}; };

// What nobody can carry stands on the floor, in front of the furniture, as high as it really is. People are about 1.9 high here.
const FIXED = new Set(['runs', 'jumps', 'flies in', 'floats away', 'grows', 'shrinks', 'spins', 'multiplies', 'splashes']);  // What no fridge does.
const REAL = {refrigerator: 1.8, 'wind turbine': 4.2, 'washing machine': 1.05, toilet: 1, bathtub: .85, shower: 2.1, door: 2.1, bed: .95, 'couch and lamp': 1.35, chair: 1.1, ladder: 2, 'fuel pump': 1.7, 'traffic light': 2.4, 'oil drum': 1.05, engine: 1};

// Two things are never in the same place, and nothing hangs in the air. What stands in the room is taken as the triangles it is made of.
function actRoom(w) {
  const out = [], a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(); w.updateMatrixWorld(true);
  w.traverseVisible(m => { if (!m.isMesh || [m.material].flat()[0].transparent) return; const v = m.geometry.attributes.position, i = m.geometry.index, n = i ? i.count : v.count;
    for (let k = 0; k < n; k += 3) { [a, b, c].forEach((q, j) => q.fromBufferAttribute(v, i ? i.getX(k + j) : k + j).applyMatrix4(m.matrixWorld)); const box = new THREE.Box3().setFromPoints([a, b, c]);
      if (box.max.x > -2.4 && box.min.x < 2.8 && box.max.z > -5 && box.min.z < 2.6 && box.min.y < 4.6 && box.max.y > -.3) out.push({t: new THREE.Triangle(a.clone(), b.clone(), c.clone()), box}); } });
  return out;
}
const actOver = (t, x, z) => { const {a, b, c} = t, d = (b.z - c.z) * (a.x - c.x) + (c.x - b.x) * (a.z - c.z); if (Math.abs(d) < 1e-9) return null; const u = ((b.z - c.z) * (x - c.x) + (c.x - b.x) * (z - c.z)) / d, v = ((c.z - a.z) * (x - c.x) + (a.x - c.x) * (z - c.z)) / d; return u < 0 || v < 0 || u + v > 1 ? null : u * a.y + v * b.y + (1 - u - v) * c.y; };
// The free place nearest to `want` where g fits as big as it gets, and which carries it. `taken` are the boxes of what else is there.
function actSpot(g, want, turn, big, most, room, taken) {
  const door = most.open && g.thing.open; g.position.set(0, 0, 0); g.rotation.set(0, 0, 0); if (door) g.thing.open(1);
  g.scale.setScalar(1); g.updateMatrixWorld(true); const own = new THREE.Box3().setFromObject(g, true); if (door) g.thing.open(0);
  const spots = []; for (let i = -8; i <= 8; i++) for (let j = -7; j <= 17; j++) spots.push([want[0] + i * .1, want[2] + j * .1, Math.hypot(i, j > 0 ? j * 2.5 : j)]);  // Rather beside somebody than in front of them.
  spots.sort((p, q) => p[2] - q[2]); const under = (x, z, y) => room.reduce((top, {t, box}) => { if (box.min.x > x || box.max.x < x || box.min.z > z || box.max.z < z || box.min.y > y) return top; const h = actOver(t, x, z); return h !== null && h <= y && h > top ? h : top; }, -9);
  const c = Math.cos(turn), s = Math.sin(turn), tri = new THREE.Triangle(), box = new THREE.Box3(), round = new THREE.Box3();
  // [how big, only as high up as wanted, whole in the picture, how far away at most]: rather a little smaller in its own place than big in front of everything.
  const eye = !!most.eye, fits = [1, .85, .7, .55], tries = [...(want[1] > .3 ? (g.thing.flat ? [.85, .7, .55, .45] : fits).map(k => [k, true, eye, 9]) : []), ...(eye ? fits.map(k => [k, false, true, 7]) : []), ...(eye ? [...fits, .4].map(k => [k, false, true, 99]) : []), ...[...fits, .4].map(k => [k, false, false, 99])];
  const edge = new THREE.Vector3(), seen = () => [round.min.x, round.max.x].every(q => [round.min.z, round.max.z].every(h => Math.abs(edge.set(q, round.max.y, h).project(most.eye).x) < .97));
  for (const [less, up, whole, reach] of tries) for (const [x, z, away] of spots) {
    if (away > reach || x < -1.3 || x > 1.35 || z > 1.5) continue; const k = big * less, y = under(x, z, want[1] + .3); if (y < -.2 || up && y < want[1] - .15) continue;
    const half = [(own.max.x - own.min.x) * k * .3, (own.max.z - own.min.z) * k * .3]; if ([[1, 1], [1, -1], [-1, 1], [-1, -1]].some(([p, q]) => Math.abs(under(x + c * half[0] * p + s * half[1] * q, z - s * half[0] * p + c * half[1] * q, y + .1) - y) > .06)) continue;
    const m = k * most.size; box.copy(own); box.min.multiplyScalar(m); box.max.multiplyScalar(m); box.min.y = .05; box.expandByVector(new THREE.Vector3(-.015, 0, -.015));
    round.makeEmpty(); for (const p of [box.min.x, box.max.x]) for (const q of [box.min.z, box.max.z]) for (const h of [box.min.y, box.max.y]) round.expandByPoint(new THREE.Vector3(x + c * p + s * q, y + h, z - s * p + c * q));
    if (whole && !seen()) continue;  // Rather smaller than half outside the picture.
    if (taken.some(q => q.intersectsBox(round))) continue;
    const local = (q, to) => to.set(c * (q.x - x) - s * (q.z - z), q.y - y, s * (q.x - x) + c * (q.z - z));
    if (room.some(({t, box: b}) => b.intersectsBox(round) && (local(t.a, tri.a), local(t.b, tri.b), local(t.c, tri.c), box.intersectsTriangle(tri)))) continue;
    return {at: [x, y, z], big: k, round: round.clone()};
  }
  return null;
}

// Everything that is needed for one picture of the film. It is built when its line begins and thrown away after it.
function actBuild(s) {
  TOON.clear(); const r = actPlace(s), w = TOON.world, below = r.thing[1] < -.3, alone = s.who == 'nobody' || !s.who, a = {s, r, below};
  const name = s.thing, real = REAL[name]; if (real && HELD.has(s.does)) s.does = 'points';
  const hold = !alone && HELD.has(s.does) && s.thing_does != 'is cut open', big = {small: .62, big: 1, giant: 1.75}[s.size] || 1;
  if (!alone) { const p = a.p = person(s.who); w.add(p); a.stand = [r.stand[0], 0, r.stand[1]]; a.turn = s.thing && !hold ? .5 : .12; if (r.helmet) p.head.add(ball(.47, '#bfe6ff', {see: .22, at: [0, .28, 0]}), ring(.3, .05, '#e8ecf2', {turn: [1.57, 0, 0], at: [0, -.05, 0]})); }
  if (name && (a.g = actThing(name))) {
    const g = a.g; let size = real ? Math.min(real, below ? .8 : 9) / g.high : hold ? .46 / Math.max(.6, g.high) : below ? Math.min(.8, big) : big; g.big = size; a.home = hold ? null : [...r.thing];
    if (a.home && s.does == 'sleeps' && r.lie && !alone) { const k = new THREE.Vector3(0, 0, .95 * a.p.tall).applyAxisAngle(new THREE.Vector3(0, 1, 0), r.lie[3] || 0); a.home = [r.lie[0] + k.x, r.lie[1], r.lie[2] + k.z]; g.big = Math.min(size, .5 / Math.max(.6, g.high)); }  // At the foot of the bed.
    if (real && a.home && !below) { a.home = [r.thing[0] + .12, 0, r.thing[2] + (real > 3 ? -2.6 : r.thing[1] > .3 ? 1 : 0)]; }  // What is higher than a house door stands behind.
    else if (a.home && s.size == 'giant' && r.thing[1] > .3 && g.high * size < 1.9) g.big = size = Math.min(size, 1.15 / g.high);  // It is on the table, as big as that can carry.
    else if (a.home && s.size == 'giant' && !below) { a.home[1] = 0; a.home[0] += .45; a.home[2] -= .5; } if (g.thing.swims && a.home && !below) a.home[1] += .5; const turn = g.thing.flat ? .12 : a.p ? -.55 : -.4, loose = a.home && !below && !r.sits && !g.thing.swims && s.does != 'sleeps';
    if (loose) {
      let eye = null; if (a.p && !(real > 3)) { eye = TOON.cam.clone(); eye.position.set(...r.cam.at); eye.lookAt(...r.cam.look); eye.updateMatrixWorld(); }  // With nobody there, the camera goes to the thing.
      // Until the first picture, who acts and what moves by itself stand in the middle, which is really free.
      if (r.tick) r.tick(0); if (a.p) a.p.visible = false; a.room = actRoom(w); if (a.p) a.p.visible = true; a.taken = a.p ? [new THREE.Box3(new THREE.Vector3(a.stand[0] - .3, .05, a.stand[2] - .26), new THREE.Vector3(a.stand[0] + (['hugs', 'climbs'].includes(s.does) ? .2 : ['pushes', 'pulls'].includes(s.does) ? .38 : .3), 1.9, a.stand[2] + .26))] : [];
      if (r.busy) a.taken.push(new THREE.Box3(new THREE.Vector3(-9, 0, r.busy[0]), new THREE.Vector3(9, 1.7, r.busy[1])));
      const spot = actSpot(g, a.home, turn, size, {size: {grows: 1.35, 'is cut open': 1.12}[s.thing_does] || 1.06, open: s.thing_does == 'is cut open', eye}, a.room, a.taken); if (spot) { a.home = spot.at; g.big = size = spot.big; a.taken.push(spot.round); }
    } w.add(g);
    if (s.thing_does == 'multiplies' && a.home) a.more = [[-.62, .1], [.62, .05], [-.3, .62], [.36, .6], [0, -.7], [-.8, -.6], [.85, -.65]].map(([x, z], i) => { const m = actThing(name); m.big = size * .62; m.position.set(a.home[0] + x, a.home[1] > .3 ? 0 : a.home[1], a.home[2] + z); const spot = loose && actSpot(m, m.position.toArray(), i * 1.3, m.big, {size: 1.2}, a.room, a.taken); if (spot) { m.position.set(...spot.at); m.big = spot.big; a.taken.push(spot.round); } m.rotation.y = i * 1.3; m.visible = false; w.add(m); return m; });
    a.burst = actBurst(s.thing_does == 'splashes' ? '#6fc6ff' : s.thing_does == 'explodes' ? '#ff9a2b' : '#c9b79c'); a.burst.go(0); w.add(a.burst); a.fire = actFire(g.high * size); a.fire.visible = false; w.add(a.fire); a.rays = actLines(); a.rays.go(0, 0); w.add(a.rays);
    const pool = can(.6, .6, .02, '#9fd8ff', {see: .75}); pool.visible = false; w.add(pool); a.pool = k => { pool.visible = k > .05; pool.scale.set(k * size, 1, k * size); if (a.home) pool.position.set(a.home[0], a.home[1] + .012, a.home[2]); };
  }
  if (s.also && s.also != name && (a.also = actThing(s.also))) { const h = a.home || r.thing; a.also.position.set(h[0] - (real ? alone ? .7 : .42 : alone ? .75 : -.1), h[1], h[2] + (real ? .85 : .35)); let k = real ? .55 : .7; const spot = a.room && actSpot(a.also, a.also.position.toArray(), 0, k, {size: 1}, a.room, a.taken); if (spot) { a.also.position.set(...spot.at); k = spot.big; } a.also.scale.setScalar(k); w.add(a.also); }
  return a;
}

function actCamera(a, t, T, E) {
  const {s, r, p, g} = a, from = new THREE.Vector3(...r.cam.at), look = new THREE.Vector3(...r.cam.look), focus = g && a.home ? new THREE.Vector3(a.home[0], a.home[1] + g.high * g.big * .5, a.home[2]) : p ? new THREE.Vector3(a.stand[0], 1.35 * p.tall, a.stand[2]) : look.clone(), size = g && a.home ? Math.max(.75, g.high * g.big) : .8;
  const near = (v, d, turn, up) => { const q = from.clone().sub(look).normalize().multiplyScalar(d); q.applyAxisAngle(new THREE.Vector3(0, 1, 0), turn); return [v.clone().add(q).add(new THREE.Vector3(0, up, 0)), v.clone()]; };
  if (p && s.does == 'sleeps' && r.lie) { const m = new THREE.Vector3(...r.lie); from.set(m.x + 1.9 * (a.n % 2 ? 1 : -1), m.y + 2.1, m.z + 2.6); look.copy(m).add(new THREE.Vector3(0, .1, -.1)); }  // From above, or only the soles are seen.
  else if (p && !g && !a.below) { const d = (a.stand[0] - look.x) * .75; from.x += d; look.x += d; }  // Whoever is alone stands in the middle.
  if (!p && !a.below) { from.x += (focus.x - look.x) * .8; look.lerp(focus, .8); }  // Nobody stands beside it, so it may fill the picture.
  const far = from.distanceTo(look), wide = !p && !a.below ? Math.min(far, Math.max(2.6, size * 3.3)) : far, late = a.long > 3.6 && t > a.long * .56, half_ = late ? (t - a.long * .56) / (a.long * .44) : a.long > 3.6 ? t / (a.long * .56) : t / a.long;
  let half = half_, kind = s.camera; if (late) kind = {'close on thing': 'push in', 'close on face': 'zoom out', 'push in': g ? 'close on thing' : 'close on face', 'zoom in': 'zoom out', 'zoom out': g ? 'close on thing' : 'close on face', shake: 'close on face'}[kind] || kind;  // Nothing is looked at from one side for long.
  if (kind == 'close on face' && !p) kind = 'close on thing'; if (kind == 'close on thing' && (!g || !a.home)) kind = p ? 'close on face' : 'push in';
  const inside = s.thing_does == 'is cut open' && g && a.home && t > E + .15; if (inside) { kind = 'close on thing'; half = clamp((t - E) / Math.max(1, a.long - E)); }  // What is inside fills the picture.
  const side = (a.n % 2 ? 1 : -1) * (late ? -1 : 1), turn = side * mix(.2, -.06, half);
  let c, l; if (kind == 'close on face') { p.updateMatrixWorld(true); const f = p.head.localToWorld(new THREE.Vector3(0, .27, 0)); [c, l] = near(f, mix(2.5, 2.15, half), turn * .8, .05); } else if (kind == 'close on thing') [c, l] = near(focus, Math.max(inside ? 1.2 : 1.5, size * (inside ? 2.65 : 2.5)) * mix(1.06, .92, half), inside ? side * mix(.12, -.06, half) : turn * 1.7, size * .22);
  else { const k = kind == 'zoom in' ? mix(1, .62, late ? 1 : later(t, E - .1, .3)) : kind == 'zoom out' ? mix(.6, 1.06, late ? 1 : later(t, E - .1, .55)) : mix(1.04, .88, half); [c, l] = near(look.clone().lerp(focus, clamp(1.05 - k) * (a.below ? .5 : .9)), wide * k, turn, 0); }
  if (kind == 'shake' || ['explodes', 'falls', 'breaks'].includes(s.thing_does) && !late) { const k = t > E ? Math.exp(-(t - E) * 5) * .07 : 0; c.x += k * wob(T, 11); c.y += k * wob(T, 13, 1); }
  c.y = Math.max(a.below ? -9 : .25, c.y); TOON.cam.position.copy(c); TOON.cam.lookAt(l); TOON.focus = c.distanceTo(l); TOON.cam.updateMatrixWorld();
}

function actText(text, x, y, size, fill, line = '#111', width = 940) { pen.save(); pen.font = `900 ${size}px "Arial Black", "Archivo Black", Arial, sans-serif`; pen.textAlign = 'center'; pen.textBaseline = 'middle'; const w = pen.measureText(text).width, k = Math.min(1, width / w); pen.translate(x, y); pen.scale(k, k); pen.lineJoin = 'round'; pen.lineWidth = size * .2; pen.strokeStyle = line; pen.strokeText(text, 0, 0); pen.fillStyle = fill; pen.fillText(text, 0, 0); pen.restore(); }

let actNow = null;
function actFrame(n) {
  const T = n / actJob.rate, i = Math.max(0, actJob.timeline.findIndex(q => T < q.end - 1e-6)), at_ = actJob.timeline[i], s = actShots[i], t = T - at_.start, long = at_.end - at_.start;
  if (!actNow || actNow.n != i) { actNow = actBuild(s); actNow.n = i; actNow.long = long; }
  const a = actNow, word = (s.when && at_.words.find(([w]) => w.toLowerCase().replace(/[^\w ']/g, '').startsWith(s.when)) || [0, at_.start + long * .35])[1] - at_.start, E = i ? Math.max(.12, Math.min(word, long * .75)) : .12, {p, g} = a;
  if (a.r.tick) a.r.tick(T);
  if (p) {
    p.position.set(...a.stand); p.rotation.set(0, a.turn, 0, 'XYZ'); p.hips.position.y = .82; p.chest.rotation.set(0, 0, 0); p.head.rotation.set(.03 * wob(T, .4), 0, 0); p.legs.forEach(l => { l.rotation.set(0, 0, 0); l.k.rotation.set(0, 0, 0); }); p.shut = 0; p.gaze = null;
    if (g && a.home) p.head.rotation.y = .18; if (a.r.swims) { p.position.y += .35 + .06 * wob(T, .35); p.legs.forEach((l, j) => l.rotation.x = .3 * wob(T, .7, j * 3)); }
    (POSES[s.does] || POSES.stands)(p, t, T, E, {long, lie: a.r.lie, h: clamp(a.home ? a.home[1] - .5 : .35, .05, .6)});
    if (a.r.sits) { p.hips.position.y = .82; p.rotation.y = 0; p.legs.forEach(l => { l.rotation.x = -1.45; l.k.rotation.x = 1.2; }); if (!g || a.home) { p.reach(0, -.2, .3, .42); p.reach(1, .2, .3, .42); } }
    const before = t < E - .15 && ['scared', 'surprised'].includes(s.feels); p.face(p.shut ? 'asleep' : before ? 'calm' : s.feels, T, p.gaze || (g && a.home ? [.7, a.home[1] < .4 ? -.7 : -.2] : [0, 0]));
  }
  if (g) {
    const o = {long, stands: REAL[s.thing], burst: a.burst, fire: a.fire, rays: a.rays, more: a.more || [], pool: a.pool}, deed = s.thing_does == 'multiplies' && !a.more || REAL[s.thing] && FIXED.has(s.thing_does) ? 'sits' : s.thing_does; g.visible = true; g.scale.setScalar(g.big);
    if (a.home) { g.position.set(...a.home); g.rotation.set(0, g.thing.flat ? .12 : p ? -.55 : -.4, 0); }
    else { p.updateMatrixWorld(true); const l = p.arms[0].hand.getWorldPosition(new THREE.Vector3()), q = p.arms[1].hand.getWorldPosition(new THREE.Vector3()), one = s.does == 'throws'; g.position.copy(one ? q : l.add(q).multiplyScalar(.5)); g.position.y -= g.high * g.big * .32; g.position.z += .06; g.rotation.set(0, a.turn, 0); if (one && t > E) { const k = t - E; g.position.x += k * 2.6; g.position.y += k * 1.9 - k * k * 2.2; g.rotation.z = -k * 7; } if (s.does == 'eats') g.scale.multiplyScalar(1 - .45 * clamp((t - E) / 2)); }
    for (const m of [a.burst, a.fire, a.rays]) m.position.copy(g.position); a.rays.position.z -= .3; (DEEDS[deed] || DEEDS.sits)(g, t, T, E, o); g.live(T, ['runs', 'flies in', 'jumps'].includes(deed)); (a.more || []).forEach(m => m.live(T, false));
  }
  if (a.also) a.also.live(T, false);
  actCamera(a, t, T, E); TOON.draw(); pen.imageSmoothingQuality = 'high'; pen.drawImage(actGL, 0, 0, 1080, 1920);
  if (s.end) { const k = later(t, .1, .3), y = 470; if (s.im) { pen.save(); pen.beginPath(); pen.arc(540, y - 90, 170 * k, 0, TAU_); pen.lineWidth = 22; pen.strokeStyle = '#111'; pen.stroke(); pen.clip(); pen.drawImage(s.im, 540 - 170 * k, y - 90 - 170 * k, 340 * k, 340 * k); pen.restore(); } actText(s.end.toUpperCase(), 540, y + 160, 92 * k + 1, '#ffffff'); pen.save(); pen.translate(540, y + 310); pen.scale(k, k); const q = 1 - .08 * hop((t - .9) / .3); pen.scale(q, q); pen.fillStyle = '#e02f2f'; pen.strokeStyle = '#111'; pen.lineWidth = 12; pen.beginPath(); pen.roundRect(-260, -62, 520, 124, 62); pen.stroke(); pen.fill(); pen.restore(); actText('SUBSCRIBE', 540, y + 314, 58 * k + 1, '#ffffff', '#e02f2f'); return; }
  if (s.cover && t < 1.7) { const k = Math.min(later(t, -.3, .3), 1 - later(t, 1.45, .25)); if (k > .02) { actText(s.cover[0], 540, 430, 118 * k, '#ffffff'); if (s.cover[1]) actText(s.cover[1], 540, 570, 118 * k, '#ffc62e'); } }
  else { const text = s.shout || s.label; if (text && t > E - .05 && t < long - .08) { const k = later(t, E - .05, .16); let x = 540, y = 400; if (!s.shout && g) { const v = g.position.clone().add(new THREE.Vector3(0, g.high * g.big, 0)).project(TOON.cam); x = clamp((v.x + 1) * 540, 260, 820); y = clamp((1 - v.y) * 960 - 80, 240, 1150); }  // A name stands above its thing.
    actText(text, x, y, (s.shout ? 128 : 88) * (k + .12 * hop((t - E) / .3)), s.shout ? '#ffc62e' : '#ffffff'); } }
}
let actJob = null;
async function actOpen(job) {
  actJob = job; TOON.start(actGL); actShots.length = 0; actShots.push(...job.shots);
  for (const [name, d] of Object.entries(job.book || {})) if (d.art && (d.own || !(typeof solidThing == 'function' && solidThing(name)))) { try { actBook[name] = await cushion(d.art); } catch (e) { /* It is left out, which is better than no film. */ } }
  for (const s of job.shots) if (s.picture) { const im = new Image(); await new Promise(k => { im.onload = im.onerror = k; im.src = s.picture; }); if (im.width) s.im = im; }
}
window.open_ = actOpen; window.frame = actFrame;
