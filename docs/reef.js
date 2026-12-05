"use strict";
/* The Reef Code — web version.
   The same living reef as the app window, running entirely in the
   browser: no server, no sidecar. The clownfish and his school of
   minnows are procedural 3D models projected onto a character grid.
   The fish is a free entity, not a recording: it steers itself,
   wanders, visits the anemone, chooses whether to hunt a morsel when
   one appears, and turns back at the room's edge. Nothing is forced:
   it chooses from what it sees (vision) and what it remembers
   (memory), and every choice is recorded as a memory. The minnows
   school together and share ONE memory bank for the whole school.
   Memory lives in this browser's local storage, so close the tab and
   come back tomorrow and they pick up where they left off.
   Nothing is precomputed, nothing loops. */

const TAU = Math.PI * 2;
const CW = 12, CH = 18;                 // glyph cell, px
const CAM_D = 7.0;
const LIGHT = (() => { const v = [-0.45, 0.75, -0.48];
  const n = Math.hypot(...v); return v.map((x) => x / n); })();
const RAMP = "$QB%8&0#@oauenjzt[]{}<>rcvx+=1il!;:,";
const FISH = 1, FIN = 2, BACK = 4;
const HANDLE = "@ascii.lab";
const STEP = 1 / 60;                    // the clock of the swimmer
const FLOOR = -1.42;
const PIVOT = [0.05, -0.55, 0.40], ORBIT = 0.24, TILT = 0.22;
const REF = 22.0, PECT_HZ = 1.3;
const W1 = 3 * TAU / REF, W2 = 4 * TAU / REF, W3 = 8 * TAU / REF;
const DEPTH_NEAR = 1.0, DEPTH_FAR = 3.5, DEPTH_DARK = 0.30;

const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const ease = (x) => { x = clamp(x, 0, 1); return (3 - 2 * x) * x * x; };
const rgb = (r, g, b) => [r / 255, g / 255, b / 255];
const glyphId = (ch) => ch.charCodeAt(0) - 32;
const dist3 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const angWrap = (x) => ((x + Math.PI) % TAU + TAU) % TAU - Math.PI;

/* Seeded dice, so the room itself (motes, arms, coral) is the same
   room every visit; the swim is free and never repeats. */
function mulberry(seed) {
  let s = seed >>> 0;
  const next = () => {
    s = (s + 0x6D2B79F5) >>> 0;
    let z = s;
    z = Math.imul(z ^ (z >>> 15), z | 1);
    z ^= z + Math.imul(z ^ (z >>> 7), z | 61);
    return ((z ^ (z >>> 14)) >>> 0) / 4294967296;
  };
  next.uniform = (a, b) => a + (b - a) * next();
  next.normal = () => {
    let u = 0, v = 0;
    while (!u) u = next();
    while (!v) v = next();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(TAU * v);
  };
  next.int = (n) => Math.floor(next() * n);
  return next;
}

/* Far things go a little darker and softer: a heavy letter steps
   down to a lighter one, a sharp line breaks into dots. The fish is
   near, so its letters never change. */
const SOFT_G = (() => {
  const table = new Uint8Array(96);
  for (let i = 0; i < 96; i++) table[i] = i;
  for (const [a, b] of [["|", ":"], ["-", "."], ["/", "."], ["\\", "."],
      ["_", "."], ["(", ":"], [")", ":"], ["*", "."], ["~", "."], [";", "."]])
    table[glyphId(a)] = glyphId(b);
  for (let i = 0; i < RAMP.length; i++)
    table[glyphId(RAMP[i])] = glyphId(RAMP[Math.min(i + 3, RAMP.length - 1)]);
  return table;
})();

/* glyph ids resolved once: charCodeAt in the stamp loops was pure
   overhead, and the ramp is indexed by luminance every point */
const G_PIPE = glyphId("|"), G_DASH = glyphId("-"), G_SLASH = glyphId("/"),
  G_BACKSLASH = glyphId("\\"), G_DOT = glyphId("."), G_PLUS = glyphId("+"),
  G_STAR = glyphId("*"), G_TILDE = glyphId("~"), G_UNDER = glyphId("_"),
  G_LPAREN = glyphId("("), G_RPAREN = glyphId(")"), G_LT = glyphId("<"),
  G_GT = glyphId(">"), G_EQ = glyphId("="), G_O = glyphId("o");
const RAMP_G = Uint8Array.from(RAMP, (ch) => glyphId(ch));

function lineGlyph(dx, dy) {
  dx /= CW; dy /= CH;
  if (Math.abs(dy) > 2 * Math.abs(dx)) return G_PIPE;
  if (Math.abs(dx) > 2 * Math.abs(dy)) return G_DASH;
  return dx * dy < 0 ? G_SLASH : G_BACKSLASH;
}

/* ---- memory: the life files, kept in this browser -------------------
   The clownfish keeps his OWN memory (food spots, favourite rest,
   what he chose and whether it paid off). The minnows share ONE bank
   for the whole school. Both persist in local storage. */
const STORE_KEY = "reef-code-web-v1";
const store = (() => {
  let data = null;
  try { data = JSON.parse(localStorage.getItem(STORE_KEY) || "null"); }
  catch (e) { data = null; }
  if (!data || typeof data !== "object") data = {};
  data.life = data.life || { age: 0, memories: 0, food: {}, rests: {},
    stats: { hunt: { n: 0, paid: 0 }, ignore: { n: 0 }, rest: { n: 0 },
             pass: { n: 0 }, give_up: { n: 0 } } };
  data.bank = data.bank || { food: {}, plankton: {}, safe: {}, threats: {} };
  data.settings = data.settings || {};
  let dirty = false, lastSave = 0;
  return {
    data,
    mark() { dirty = true; },
    save(now, force) {
      if (!dirty && !force) return;
      if (!force && now - lastSave < 2) return;
      lastSave = now; dirty = false;
      try { localStorage.setItem(STORE_KEY, JSON.stringify(data)); }
      catch (e) { /* private mode: memory lasts the visit */ }
    },
  };
})();
const spotKey = (p) => p.map((x) => Math.round(x * 10) / 10).join(",");
const spotPos = (k) => k.split(",").map(Number);
function pruneSpots(map, keep) {
  const keys = Object.keys(map);
  if (keys.length <= keep) return;
  keys.sort((a, b) => (map[a].lt || 0) - (map[b].lt || 0));
  for (const k of keys.slice(0, keys.length - keep)) delete map[k];
}

/* [swimmer]
   LIVE: the fish is a free entity, not a recording. It has a heading,
   a speed and an effort, and it steers itself. It wanders on a heading
   that drifts, it visits the anemone and rests among the arms, it
   chooses whether to hunt a morsel when one appears — it can ignore
   it and keep swimming — and it turns back when it reaches the room's
   edge. Nothing repeats, and nothing is forced: it chooses from what
   it sees and what it remembers. */
const THRUST = 2.1, DRAG2 = 2.2, DRAG1 = 0.6;
const PREY_BITE = 0.12, MOUTH = 0.45;
const PREY_DRIFT = [-0.020, -0.055, 0.0];
const PREY_PAUSE = 0.55;
const PREY_MIN_GAP = 14.0, PREY_MAX_GAP = 30.0;
const PREY_LIFE = 25.0;
const PREY_INK = [1.0, 0.84, 0.42];

class Clownfish {
  static SOFT_MIN = [-2.0, -0.8, -1.3];
  static SOFT_MAX = [2.0, 0.9, 0.8];
  static BOX_MIN = [-2.2, -0.9, -1.4];
  static BOX_MAX = [2.2, 1.0, 0.9];
  static HOME = [0.05, -0.1, 0.0];
  static ANEMONE_REST = [0.16, 0.05, 0.27];
  constructor(rng, life) {
    this.rng = rng; this.life = life;
    this.p = [1.05, 0.30, 0.20];
    this.prev_p = [...this.p];
    this.a = Math.PI + 0.5;
    this.th = 0.0;
    this.v = 0.0; this.e = 0.0; this.phi = 0.0; this.hz = 0.70;
    this.spin = 0.0; this.slowing = 0.0;
    this.mode = "cruise";
    this.mode_t = rng.uniform(4.0, 9.0);
    this.want = rng.uniform(0.5, 0.8);
    this.cruise_a = this.a; this.cruise_th = 0.0;
    this.stare_t = 0.0; this.rest_t = 0.0;
    this.choice = "nothing yet"; this.choice_why = "";
    this.ignore_until = 0.0;
    this.last_rest_end = -999.0; this.last_rest_start = 0.0;
  }
  pose() {
    const wag = 0.05 * (0.4 + this.e) * Math.sin(this.phi + 0.8);
    return { place: [...this.p], yaw: Math.PI - this.a + wag, pitch: -this.th };
  }
  /* same pose, written into a reused {place, yaw, pitch} scratch */
  poseInto(out) {
    const wag = 0.05 * (0.4 + this.e) * Math.sin(this.phi + 0.8);
    out.place[0] = this.p[0]; out.place[1] = this.p[1];
    out.place[2] = this.p[2];
    out.yaw = Math.PI - this.a + wag;
    out.pitch = -this.th;
    return out;
  }
  restTarget() { return this.life.favoriteRest() || Clownfish.ANEMONE_REST; }
  speed() { return Math.abs(this.v); }
  setMode(sim, mode) {
    if (this.mode === mode) return;
    const old = this.mode;
    this.mode = mode;
    if (mode === "cruise") {
      this.mode_t = this.rng.uniform(4.0, 9.0);
      this.want = this.rng.uniform(0.5, 0.8);
      this.cruise_a = this.a + this.rng.uniform(-0.6, 0.6);
      this.cruise_th = this.rng.uniform(-0.2, 0.2);
    } else if (mode === "to_anemone") { this.mode_t = 25.0; this.want = 0.6; }
    else if (mode === "rest") { this.mode_t = 30.0; this.want = 0.0; }
    else if (mode === "hunt") {
      this.mode_t = 20.0; this.stare_t = PREY_PAUSE; this.want = 2.1;
    }
    if (mode === "rest")
      sim.record("fish_mode", { frm: old, to: mode,
        pos: this.p.map((x) => Math.round(x * 100) / 100) });
    else sim.record("fish_mode", { frm: old, to: mode });
  }
  /* choice: at each decision moment the fish picks what to do from
     what it sees (its eye view, 100 degrees wide) and what it
     remembers (its life). Every pick is recorded as a memory, so its
     choices shape its future choices. The weights are the fish's
     judgement, not a rule: a probability, never a must. */
  seesMorsel(sim) {
    if (!sim.morsel) return null;
    const to = [sim.morsel.pos[0] - this.p[0], sim.morsel.pos[1] - this.p[1],
                sim.morsel.pos[2] - this.p[2]];
    const d = Math.hypot(...to);
    if (d > 5.0) return null;
    const fwd = [Math.cos(this.a), Math.sin(this.a)];
    const side = [-Math.sin(this.a), Math.cos(this.a)];
    const b = Math.atan2(to[0] * side[0] + to[2] * side[1],
                         to[0] * fwd[0] + to[2] * fwd[1]) * 180 / Math.PI;
    if (Math.abs(b) > 50.0) return null;
    return { target: "morsel", dist: d, center: Math.abs(b) < 6.0 ? 1 : 0,
             sector: clamp(Math.floor((b + 50) / 100 * 7), 0, 6) };
  }
  recordChoice(sim, chose, why, p) {
    this.choice = chose; this.choice_why = why;
    sim.choices[chose] = (sim.choices[chose] || 0) + 1;
    const rec = { chose, why };
    if (p !== undefined) rec.p = Math.round(p * 100) / 100;
    sim.record("choice", rec);
  }
  decideMorsel(sim, restFactor = 1.0) {
    const seen = this.seesMorsel(sim);
    if (!seen) return false;
    sim.choices.sightings = (sim.choices.sightings || 0) + 1;
    let p = 0.50, foodHere = false;
    const spot = this.life.foodSpot();
    if (spot && sim.morsel && dist3(sim.morsel.pos, spot) < 0.5) {
      foodHere = true; p += 0.20;
    }
    if (seen.center) p += 0.10;
    const sr = this.life.huntSuccessRate();
    if (sr !== null) p += 0.20 * (sr - 0.5);
    p = clamp(p * restFactor, 0.15, 0.90);
    const dTxt = Math.round(seen.dist * 100) / 100;
    if (this.rng() < p) {
      this.recordChoice(sim, "hunt",
        `saw morsel ${dTxt}m` + (foodHere ? ", food was here before" : ""), p);
      this.setMode(sim, "hunt");
      return true;
    }
    this.recordChoice(sim, "ignore",
      `ignored morsel ${dTxt}m, kept swimming`, p);
    this.ignore_until = sim.time + this.rng.uniform(3.0, 8.0);
    return false;
  }
  decideCruise(sim) {
    const spot = this.life.foodSpot();
    const options = [["wander", 0.45]];
    if (spot) options.push(["food_spot", 0.30]);
    options.push(["anemone", 0.25]);
    const total = options.reduce((s, o) => s + o[1], 0);
    let r = this.rng() * total, pick = options[options.length - 1][0];
    for (const [name, w] of options) { r -= w; if (r <= 0) { pick = name; break; } }
    if (pick === "wander" || pick === "food_spot") {
      this.recordChoice(sim, pick, pick === "wander"
        ? "no place in mind, just swimming"
        : "checking where food showed up before");
      this.setMode(sim, "cruise");
      this.mode_t = this.rng.uniform(4.0, 9.0);
      this.want = this.rng.uniform(0.5, 0.8);
      if (pick === "wander") {
        this.cruise_a = this.a + this.rng.uniform(-0.6, 0.6);
        this.cruise_th = this.rng.uniform(-0.2, 0.2);
      } else {
        const to = [spot[0] - this.p[0], spot[1] - this.p[1], spot[2] - this.p[2]];
        const d = Math.max(Math.hypot(...to), 1e-6);
        this.cruise_a = Math.atan2(to[2], to[0]);
        this.cruise_th = Math.asin(clamp(to[1] / d, -0.6, 0.6));
      }
    } else {
      this.recordChoice(sim, "anemone", "going to visit the anemone");
      this.setMode(sim, "to_anemone");
    }
  }
  decideRest(sim) {
    const fav = this.life.favoriteRest();
    const target = this.restTarget();
    let p = 0.50, isFav = false;
    if (fav && dist3(target, fav) < 0.3) { isFav = true; p += 0.20; }
    if (sim.time - this.last_rest_end > 60.0) p += 0.10;
    p = clamp(p, 0.20, 0.85);
    if (this.rng() < p) {
      this.recordChoice(sim, "rest",
        "resting here" + (isFav ? ", its favourite spot" : ""), p);
      this.last_rest_start = sim.time;
      this.setMode(sim, "rest");
      this.rest_t = this.rng.uniform(2.0, 5.0);
      return true;
    }
    this.recordChoice(sim, "pass", "passed the anemone by, kept swimming", p);
    this.decideCruise(sim);
    return false;
  }
  giveUp(sim, why) {
    this.recordChoice(sim, "give_up", why);
    if (this.mode === "hunt")
      sim.record("choice_outcome", { chose: "hunt", paid: false });
    this.decideCruise(sim);
  }
  step(dt, sim) {
    const rng = this.rng;
    this.cruise_a += 0.45 * Math.sqrt(dt) * rng.normal();
    this.cruise_th = clamp(
      this.cruise_th - 0.30 * this.cruise_th * dt +
        0.25 * Math.sqrt(dt) * rng.normal(), -0.45, 0.45);
    this.mode_t -= dt;
    const morselReady = sim.morsel && sim.morsel.age > PREY_PAUSE &&
      sim.time >= this.ignore_until;
    if (this.mode === "cruise") {
      if (morselReady) this.decideMorsel(sim);
      else if (this.mode_t <= 0) this.decideCruise(sim);
    } else if (this.mode === "to_anemone") {
      if (morselReady) this.decideMorsel(sim, 0.8);
      else if (dist3(this.p, this.restTarget()) < 0.25) this.decideRest(sim);
      else if (this.mode_t <= 0) {
        this.recordChoice(sim, "give_up", "gave up going to the anemone");
        this.decideCruise(sim);
      }
    } else if (this.mode === "rest") {
      this.rest_t -= dt;
      if (morselReady) {
        if (this.decideMorsel(sim, 0.6)) this.last_rest_end = sim.time;
      } else if (this.rest_t <= 0 || this.mode_t <= 0) {
        this.recordChoice(sim, "leave_rest", "rested enough, moving on");
        this.last_rest_end = sim.time;
        this.decideCruise(sim);
      }
    } else if (this.mode === "hunt") {
      if (!sim.morsel) this.decideCruise(sim);
      else if (this.mode_t <= 0) this.giveUp(sim, "had enough of this hunt");
      else if (!this.seesMorsel(sim) && rng() < 0.08 * dt)
        this.giveUp(sim, "lost sight of the morsel");
    }
    let want_a, want_th, want;
    if (this.mode === "cruise") {
      want_a = this.cruise_a; want_th = this.cruise_th; want = this.want;
    } else if (this.mode === "to_anemone") {
      const t = this.restTarget();
      const to = [t[0] - this.p[0], t[1] - this.p[1], t[2] - this.p[2]];
      const d = Math.max(Math.hypot(...to), 1e-6);
      want_a = Math.atan2(to[2], to[0]);
      want_th = Math.asin(clamp(to[1] / d, -0.6, 0.6));
      want = this.want;
    } else if (this.mode === "rest") {
      want_a = this.a; want_th = this.th; want = 0.0;
    } else {
      const to = [sim.morsel.pos[0] - this.p[0], sim.morsel.pos[1] - this.p[1],
                  sim.morsel.pos[2] - this.p[2]];
      const d = Math.max(Math.hypot(...to), 1e-6);
      want_a = Math.atan2(to[2], to[0]);
      want_th = Math.asin(clamp(to[1] / d, -0.6, 0.6));
      if (this.stare_t > 0) { this.stare_t -= dt; want = 0.05; }
      else want = d > 0.5 ? 2.1 : 0.9;
    }
    /* near a wall: turn home (the further out, the harder the pull) */
    const out0 = Math.max(Clownfish.SOFT_MIN[0] - this.p[0], 0) +
                 Math.max(this.p[0] - Clownfish.SOFT_MAX[0], 0);
    const out1 = Math.max(Clownfish.SOFT_MIN[1] - this.p[1], 0) +
                 Math.max(this.p[1] - Clownfish.SOFT_MAX[1], 0);
    const out2 = Math.max(Clownfish.SOFT_MIN[2] - this.p[2], 0) +
                 Math.max(this.p[2] - Clownfish.SOFT_MAX[2], 0);
    const pull = clamp(Math.hypot(out0, out1, out2) / 0.4, 0, 1);
    if (pull > 0) {
      const thx = Clownfish.HOME[0] - this.p[0];
      const thy = Clownfish.HOME[1] - this.p[1];
      const thz = Clownfish.HOME[2] - this.p[2];
      const d = Math.max(Math.hypot(thx, thy, thz), 1e-6);
      const home_a = Math.atan2(thz, thx);
      const home_th = Math.asin(clamp(thy / d, -0.6, 0.6));
      want_a += angWrap(home_a - want_a) * pull;
      want_th = want_th * (1 - pull) + home_th * pull;
    }
    const swing = angWrap(want_a - this.a);
    const eager = this.mode === "rest" ? 0.35 : 0.5 + 2.4 * this.e;
    want *= 0.40 + 0.60 * Math.max(Math.cos(swing), 0) ** 2;
    const prev_a = this.a;
    this.a += clamp(swing * eager, -1.9, 1.9) * dt;
    this.th = clamp(this.th + (want_th - this.th) * 0.7 * eager * dt, -0.6, 0.6);
    this.e = clamp(this.e + (want - this.e) *
      (want < this.e ? 2.2 : 1.1 + 2.2 * Math.max(want - 1.2, 0)) * dt, 0, 2.1);
    this.hz = 0.70 + 1.05 * this.e;
    this.phi += TAU * this.hz * dt;
    const push = THRUST * this.e * (0.30 + 0.70 * Math.sin(this.phi - 0.9) ** 2);
    const v_old = this.v;
    this.v += (push - DRAG2 * this.v * Math.abs(this.v) - DRAG1 * this.v) * dt;
    this.slowing = Math.max(-(this.v - v_old) / dt, 0);
    this.spin = (this.a - prev_a) / dt;
    this.prev_p[0] = this.p[0]; this.prev_p[1] = this.p[1];
    this.prev_p[2] = this.p[2];
    const dirx = Math.cos(this.a) * Math.cos(this.th);
    const diry = Math.sin(this.th);
    const dirz = Math.sin(this.a) * Math.cos(this.th);
    this.p[0] += this.v * dt * dirx;
    this.p[1] += this.v * dt * diry;
    this.p[2] += this.v * dt * dirz;
    let hitWall = false;
    for (let i = 0; i < 3; i++) {
      const c = clamp(this.p[i], Clownfish.BOX_MIN[i],
                      Clownfish.BOX_MAX[i]);
      if (c !== this.p[i]) { this.p[i] = c; hitWall = true; }
    }
    if (hitWall) this.v *= 0.5;
  }
}

class Life {
  constructor(data) { this.data = data; this.base = data.age || 0; }
  get count() { return this.data.memories || 0; }
  record(lt, event, kw) {
    this.data.memories = (this.data.memories || 0) + 1;
    if (event === "morsel_spawn" && kw.pos) {
      const k = spotKey(kw.pos);
      const slot = this.data.food[k] || { n: 0, lt: 0 };
      slot.n += 1; slot.lt = Math.max(slot.lt, lt);
      this.data.food[k] = slot; pruneSpots(this.data.food, 60);
    } else if (event === "fish_mode" && kw.to === "rest" && kw.pos) {
      const k = spotKey(kw.pos);
      const slot = this.data.rests[k] || { n: 0, lt: 0 };
      slot.n += 1; slot.lt = Math.max(slot.lt, lt);
      this.data.rests[k] = slot; pruneSpots(this.data.rests, 60);
    } else if (event === "choice" && kw.chose) {
      const slot = this.data.stats[kw.chose] ||
        (this.data.stats[kw.chose] = { n: 0, paid: 0 });
      slot.n += 1;
    } else if (event === "choice_outcome" && kw.chose === "hunt" && kw.paid) {
      this.data.stats.hunt.paid += 1;
    }
    store.mark();
  }
  foodSpot() {
    let best = null, bestLt = -1;
    for (const [k, v] of Object.entries(this.data.food))
      if (v.lt > bestLt) { bestLt = v.lt; best = k; }
    return best ? spotPos(best) : null;
  }
  favoriteRest() {
    let best = null, bestN = 0;
    for (const [k, v] of Object.entries(this.data.rests))
      if (v.n > bestN) { bestN = v.n; best = k; }
    return best ? spotPos(best) : null;
  }
  huntSuccessRate() {
    const h = this.data.stats.hunt;
    return h && h.n ? h.paid / h.n : null;
  }
  ageNow(t) { return this.base + t; }
}
function fmtAge(seconds) {
  seconds = Math.max(0, Math.round(seconds));
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  if (seconds < 86400)
    return `${Math.floor(seconds / 3600)}h${String(Math.floor(seconds % 3600 / 60)).padStart(2, "0")}m`;
  return `${Math.floor(seconds / 86400)}d ${Math.floor(seconds % 86400 / 3600)}h`;
}

/* ---- the minnows: fast, darting, schooling --------------------------
   Seven fish, black and white stripes, real schooling (cohesion +
   alignment + separation), skittish (darts away from the clownfish,
   hides in the coral), memory via the school's ONE bank. Feeding:
   the fish food piece is devoured COLLECTIVELY — the whole school
   must ping a nibble on it to devour the whole, nobody finishes it
   alone. A minnow that has not nibbled food eats PLANKTON instead
   (the glow motes): whoever missed the piece grazes the glow, nobody
   goes hungry. Fed minnows leave the plankton alone. Devour spots
   and plankton spots both go in the bank: the school learns together.
   Only the minnows are collective; the clownfish keeps his own memory. */
const MINNOW_WHITE = rgb(250, 248, 240);
const MINNOW_BLACK = rgb(25, 25, 30);

class MinnowBank {
  constructor(data) { this.data = data; }
  note(kind, pos, by, lt) {
    const map = this.data[kind];
    const k = spotKey(pos);
    const slot = map[k] || { n: 0, by, lt: 0 };
    slot.n += 1; slot.by = by; slot.lt = Math.max(slot.lt || 0, lt || 0);
    map[k] = slot; pruneSpots(map, 80);
    if (kind === "plankton") this._planktonSpots = null;
    store.mark();
  }
  favoriteFoodEntry() {
    let best = null, bestScore = null;
    for (const [k, v] of Object.entries(this.data.food)) {
      const score = [v.n, v.lt || 0];
      if (!bestScore || score[0] > bestScore[0] ||
          (score[0] === bestScore[0] && score[1] > bestScore[1])) {
        best = k; bestScore = score;
      }
    }
    return best ? [spotPos(best), this.data.food[best]] : [null, null];
  }
  favoriteSafe() {
    let best = null, bestN = 0;
    for (const [k, v] of Object.entries(this.data.safe))
      if (v.n > bestN) { bestN = v.n; best = k; }
    return best ? spotPos(best) : null;
  }
  counts() {
    return { food_spots: Object.keys(this.data.food).length,
             safe_spots: Object.keys(this.data.safe).length,
             threats: Object.keys(this.data.threats).length,
             plankton_spots: Object.keys(this.data.plankton).length };
  }
}

class Minnow {
  constructor(rng, pos, vel, idx) {
    this.rng = rng; this.idx = idx;
    this.p = [...pos]; this.v = [...vel];
    this.a = Math.hypot(...vel) > 1e-6 ? Math.atan2(vel[2], vel[0]) : 0.0;
    this.th = 0.0;
    this.burst_t = 0.0;
    this.dart_t = rng.uniform(2.5, 7.0);
    this.fed_until = -1.0;      // a ping feeds ~25 s, a mote ~12 s
    this.mote_idx = null;
    this.mote_t = 0.0;          // re-pick a mote at most twice a second
  }
  steer(dt, school, sim) {
    const centre = school.centre();
    const avg_v = school.avgVel(this);
    let ax = 0, ay = 0, az = 0;
    const tcx = centre[0] - this.p[0], tcy = centre[1] - this.p[1],
          tcz = centre[2] - this.p[2];
    const d = Math.hypot(tcx, tcy, tcz);
    if (d > 0.05) {
      const w = 0.5 / d;
      ax += w * tcx; ay += w * tcy; az += w * tcz;
    }
    ax += 0.7 * (avg_v[0] - this.v[0]);
    ay += 0.7 * (avg_v[1] - this.v[1]);
    az += 0.7 * (avg_v[2] - this.v[2]);
    for (const other of school.fish) {
      if (other === this) continue;
      const dx = this.p[0] - other.p[0], dy = this.p[1] - other.p[1],
            dz = this.p[2] - other.p[2];
      const dd = Math.hypot(dx, dy, dz);
      if (dd > 0.01 && dd < 0.25) {
        const w = Math.min(1.5 / dd, 3.0) / dd;
        ax += dx * w; ay += dy * w; az += dz * w;
      }
    }
    /* lean towards a target point, scalar: no array per call */
    const lean = (tx, ty, tz, w) => {
      const dx = tx - this.p[0], dy = ty - this.p[1], dz = tz - this.p[2];
      const dd = Math.max(Math.hypot(dx, dy, dz), 1e-6);
      const k = w / dd;
      ax += k * dx; ay += k * dy; az += k * dz;
    };
    if (school.mode === "food") {
      if (sim.morsel) {
        const mp = sim.morsel.pos;
        lean(mp[0], mp[1], mp[2], school.pings.has(this.idx) ? 0.35 : 1.7);
      } else if (school.food_target) {
        const ft = school.food_target;
        lean(ft[0], ft[1], ft[2], 0.9);
      }
    } else if (school.mode === "hide") {
      const hs = school.hide_spot;
      lean(hs[0], hs[1], hs[2], 1.1);
    } else if (school.mode === "school" && this.mote_idx !== null) {
      const mp = school.motePos(sim, this.mote_idx);
      lean(mp[0], mp[1], mp[2], 0.9);
    }
    ax += 0.25 * this.rng.normal();
    ay += 0.25 * 0.3 * this.rng.normal();
    az += 0.25 * this.rng.normal();
    const outx = Math.max(Clownfish.SOFT_MIN[0] - this.p[0], 0) +
                 Math.max(this.p[0] - Clownfish.SOFT_MAX[0], 0);
    const outy = Math.max(Clownfish.SOFT_MIN[1] - this.p[1], 0) +
                 Math.max(this.p[1] - Clownfish.SOFT_MAX[1], 0);
    const outz = Math.max(Clownfish.SOFT_MIN[2] - this.p[2], 0) +
                 Math.max(this.p[2] - Clownfish.SOFT_MAX[2], 0);
    const pull = clamp(Math.hypot(outx, outy, outz) / 0.4, 0, 1);
    if (pull > 0)
      lean(Clownfish.HOME[0], Clownfish.HOME[1], Clownfish.HOME[2],
           2.0 * pull);
    this.dart_t -= dt;
    if (this.dart_t <= 0) {
      this.v[0] += Math.cos(this.a) * 1.0;
      this.v[2] += Math.sin(this.a) * 1.0;
      this.burst_t = 0.45;
      this.dart_t = this.rng.uniform(2.5, 7.0);
      sim.noteDart();
    }
    const targetSpeed = this.burst_t > 0 ? 1.6 : 0.55;
    if (this.burst_t > 0) this.burst_t -= dt;
    this.v[0] += ax * dt; this.v[1] += ay * dt; this.v[2] += az * dt;
    const speed = Math.hypot(this.v[0], this.v[1], this.v[2]);
    if (speed > 1e-6) {
      let want = speed < targetSpeed ? targetSpeed : speed;
      want = Math.min(want, 1.7);
      const scaled = (speed + (want - speed) *
        Math.min(1.0, 2.0 * dt)) / speed;
      this.v[0] *= scaled; this.v[1] *= scaled; this.v[2] *= scaled;
    }
    let clamped = false;
    for (let i = 0; i < 3; i++) {
      this.v[i] = clamp(this.v[i], -1.7, 1.7);
      this.p[i] += this.v[i] * dt;
      const c = clamp(this.p[i], Clownfish.BOX_MIN[i],
                      Clownfish.BOX_MAX[i]);
      if (c !== this.p[i]) { this.p[i] = c; clamped = true; }
    }
    if (clamped) { this.v[0] *= 0.5; this.v[1] *= 0.5; this.v[2] *= 0.5; }
    const sp = Math.hypot(this.v[0], this.v[1], this.v[2]);
    if (sp > 0.05) {
      this.a = Math.atan2(this.v[2], this.v[0]);
      this.th = clamp(Math.asin(clamp(this.v[1] / Math.max(sp, 1e-6),
        -0.6, 0.6)), -0.6, 0.6);
    }
    if (sim.morsel) {
      school.trackPiece(sim);
      if (!school.pings.has(this.idx) &&
          dist3(sim.morsel.pos, this.p) < 0.17)
        school.ping(this, sim);
    }
  }
}

class MinnowSchool {
  static HIDE_SPOT = [-2.25, FLOOR + 0.45, 0.85];   // in the coral
  constructor(rng, n, bankData) {
    this.rng = rng;
    this.bank = new MinnowBank(bankData);   // ONE bank, whole school
    this.fish = [];
    this._next_idx = 0;
    this._centre = [0.3, 0.1, -0.2];
    this.food_target = null;
    for (let i = 0; i < n; i++) this.spawn();
    this.mode = "school";                   // school | food | hide
    this.piece_id = null;
    this.pings = new Set();
    this.devoured = 0;
    this.plankton_eaten = new Map();        // mote idx -> regrow time
    this.plankton_total = 0;
    this.plankton_by_fed = 0;               // must stay 0
    this.decide_t = 0.0;
    this.startle_cooldown = 0.0;
    this.startles = [];
    this.hide_t = 0.0;
    this.hide_spot = MinnowSchool.HIDE_SPOT;
  }
  spawn() {
    const centre = [0.3, 0.1, -0.2];
    const pos = centre.map((c, i) => clamp(
      c + this.rng.normal() * 0.15,
      Clownfish.BOX_MIN[i] + 0.1, Clownfish.BOX_MAX[i] - 0.1));
    const vel = [0, 1, 2].map(() => this.rng.normal() * 0.2);
    const f = new Minnow(this.rng, pos, vel, this._next_idx++);
    this.fish.push(f);
    return f;
  }
  addFish(k) { for (let i = 0; i < k; i++) this.spawn(); }
  removeFish(k) {
    for (let i = 0; i < Math.min(k, this.fish.length); i++) this.fish.pop();
  }
  /* centre/avgVel write into reused scratch: steer() asks for both
     per fish per step, and the map/reduce versions allocated
     several arrays every ask. Callers read values immediately. */
  centre() {
    const c = this._centre, n = this.fish.length;
    if (!n) return c;
    let x = 0, y = 0, z = 0;
    for (const f of this.fish) { x += f.p[0]; y += f.p[1]; z += f.p[2]; }
    c[0] = x / n; c[1] = y / n; c[2] = z / n;
    return c;
  }
  avgVel(skip) {
    if (!this._avgV) this._avgV = [0, 0, 0];
    const out = this._avgV;
    let x = 0, y = 0, z = 0, n = 0;
    for (const f of this.fish) {
      if (f === skip) continue;
      x += f.v[0]; y += f.v[1]; z += f.v[2]; n++;
    }
    if (!n) { out[0] = out[1] = out[2] = 0; return out; }
    out[0] = x / n; out[1] = y / n; out[2] = z / n;
    return out;
  }
  spread() {
    if (!this.fish.length) return [0, 0];
    const c = this.centre();
    const ds = this.fish.map((f) => dist3(f.p, c));
    return [Math.sqrt(ds.reduce((s, d) => s + d * d, 0) / ds.length),
            Math.max(...ds)];
  }
  motePos(sim, idx) {
    if (!this._moteP) this._moteP = [0, 0, 0];
    const m = MOTES[idx], o = sim.anemone.off, out = this._moteP;
    out[0] = m[0] + o[idx * 3];
    out[1] = m[1] + o[idx * 3 + 1];
    out[2] = m[2] + o[idx * 3 + 2];
    return out;
  }
  ping(fish, sim) {
    const m = sim.morsel;
    this.pings.add(fish.idx);
    fish.fed_until = sim.time + 25.0;
    fish.mote_idx = null;
    this.bank.note("food", m.pos, fish.idx, sim.time);
    sim.events.push({ t: sim.time, event: "minnow_nibble", by: fish.idx });
    if (this.fish.length && this.fish.every((f) => this.pings.has(f.idx)))
      this.devour(fish, sim);
  }
  devour(lastFish, sim) {
    const pos = [...sim.morsel.pos];
    sim.morsel_eaten = { pos, t: sim.time };
    sim.morsel = null;
    sim.next_morsel_at = this.rng.uniform(PREY_MIN_GAP, PREY_MAX_GAP);
    this.devoured += 1;
    this.bank.note("food", pos, lastFish.idx, sim.time);
    sim.events.push({ t: sim.time, event: "minnow_devour" });
    this.piece_id = null; this.pings = new Set();
  }
  chooseMote(sim, fish) {
    let best = null, bestD = Infinity;
    const off = sim.anemone.off;
    if (!this.bank._planktonSpots)
      this.bank._planktonSpots =
        Object.keys(this.bank.data.plankton).map(spotPos);
    const bankSpots = this.bank._planktonSpots;
    for (let idx = 0; idx < MOTES.length; idx++) {
      if (this.plankton_eaten.has(idx)) continue;
      const m = MOTES[idx], oo = idx * 3;
      const px = m[0] + off[oo], py = m[1] + off[oo + 1],
            pz = m[2] + off[oo + 2];
      let d = Math.hypot(px - fish.p[0], py - fish.p[1], pz - fish.p[2]);
      for (const spot of bankSpots) {
        if (Math.hypot(px - spot[0], py - spot[1], pz - spot[2]) < 0.5) {
          d -= 0.15; break;
        }
      }
      if (d < bestD) { bestD = d; best = idx; }
    }
    return bestD < 1.2 ? best : null;
  }
  eatMote(sim, fish) {
    const idx = fish.mote_idx;
    const pos = this.motePos(sim, idx);
    if (sim.time <= fish.fed_until) this.plankton_by_fed += 1;
    this.plankton_eaten.set(idx, sim.time + this.rng.uniform(30.0, 60.0));
    this.plankton_total += 1;
    fish.fed_until = sim.time + 12.0;
    fish.mote_idx = null;
    this.bank.note("plankton", pos, fish.idx, sim.time);
    sim.events.push({ t: sim.time, event: "minnow_plankton", by: fish.idx });
  }
  trackPiece(sim) {
    if (!sim.morsel) {
      if (this.piece_id !== null) { this.piece_id = null; this.pings = new Set(); }
    } else if (sim.morsel.id !== this.piece_id) {
      this.piece_id = sim.morsel.id; this.pings = new Set();
    }
  }
  feedingStep(sim) {
    this.trackPiece(sim);
    const m = sim.morsel;
    if (m && this.mode !== "hide" && this.fish.length) {
      let near = this.pings.size > 0;
      if (!near)
        for (const f of this.fish)
          if (dist3(m.pos, f.p) < 1.2) { near = true; break; }
      if (near) { this.mode = "food"; this.food_target = null; }
    }
    for (const [idx, t] of this.plankton_eaten)
      if (sim.time >= t) this.plankton_eaten.delete(idx);
    for (const f of this.fish) {
      if (sim.time <= f.fed_until || this.mode !== "school") {
        f.mote_idx = null; continue;
      }
      f.mote_t -= STEP;
      if ((f.mote_idx === null && f.mote_t <= 0) ||
          this.plankton_eaten.has(f.mote_idx)) {
        f.mote_idx = this.chooseMote(sim, f);
        f.mote_t = 0.5;
      }
      if (f.mote_idx !== null &&
          dist3(this.motePos(sim, f.mote_idx), f.p) < 0.07)
        this.eatMote(sim, f);
    }
  }
  seesMorsel(sim) {
    if (!this.fish.length || !sim.morsel) return null;
    const c = this.centre();
    const to = sim.morsel.pos.map((x, i) => x - c[i]);
    const d = Math.hypot(...to);
    if (d > 5.0) return null;
    const heading = this.fish.reduce((s, f) => s + f.a, 0) / this.fish.length;
    const fwd = [Math.cos(heading), Math.sin(heading)];
    const side = [-Math.sin(heading), Math.cos(heading)];
    const b = Math.atan2(to[0] * side[0] + to[2] * side[1],
                         to[0] * fwd[0] + to[2] * fwd[1]) * 180 / Math.PI;
    if (Math.abs(b) > 50.0) return null;
    return { dist: d, bearing: b };
  }
  step(dt, sim) {
    this.decide_t -= dt;
    this.startle_cooldown -= dt;
    this.hide_t -= dt;
    if (this.hide_t <= 0 && this.mode === "hide") {
      this.mode = "school"; this.food_target = null;
    }
    const clown = sim.fish.p;
    if (this.startle_cooldown <= 0 && this.fish.length &&
        dist3(clown, this.centre()) < 0.45) {
      let away = this.centre().map((c, i) => c - clown[i]);
      const n = Math.max(Math.hypot(...away), 1e-6);
      away = away.map((x) => x / n);
      for (const f of this.fish) {
        f.v = f.v.map((x, i) => x + away[i] * 1.2);
        f.burst_t = 0.5;
      }
      this.startle_cooldown = 5.0;
      this.startles.push(sim.time);
      this.startles = this.startles.filter((t) => sim.time - t < 20.0);
      const nearest = this.fish.reduce((a, f) =>
        dist3(f.p, clown) < dist3(a.p, clown) ? f : a);
      this.bank.note("threats", clown, nearest.idx, sim.time);
      sim.events.push({ t: sim.time, event: "minnow_startle" });
      if (this.startles.length >= 2) {
        const safe = this.bank.favoriteSafe();
        this.hide_spot = safe || MinnowSchool.HIDE_SPOT;
        this.bank.note("safe", this.hide_spot, nearest.idx, sim.time);
        this.mode = "hide"; this.hide_t = 6.0;
      }
    }
    if (this.decide_t <= 0) {
      this.decide_t = 2.0;
      const seen = this.seesMorsel(sim);
      if (this.mode !== "hide" && sim.morsel && this.pings.size) {
        this.mode = "food"; this.food_target = null;
      } else if (this.mode === "hide") {
        /* startled twice, hiding in the coral */
      } else if (seen) {
        this.mode = "food"; this.food_target = null;
      } else {
        const [spot, info] = this.bank.favoriteFoodEntry();
        if (spot && this.rng() < 0.5) {
          this.mode = "food"; this.food_target = spot;
          sim.events.push({ t: sim.time, event: "minnow_bank_food",
                            learned_by: info.by });
        } else {
          if (this.mode !== "hide") this.mode = "school";
          this.food_target = null;
        }
      }
    }
    this.feedingStep(sim);
    for (const f of this.fish) f.steer(dt, this, sim);
  }
}

/* ---- plankton + wake -------------------------------------------------
   Plankton hangs in the water, glow motes that flash brighter as a
   fish rushes by, and the clownfish sheds a wake of sparks behind
   his tail when he swims fast. */
const MOTES = (() => {
  const m = mulberry(23), out = [];
  for (let i = 0; i < 300; i++)
    out.push([m.uniform(-3.0, 3.1), m.uniform(-1.25, 1.0), m.uniform(-1.7, 1.2)]);
  for (let i = 0; i < 170; i++)
    out.push([m.uniform(-1.9, 1.9), m.uniform(-0.85, -0.10), m.uniform(-1.55, -0.70)]);
  return out;
})();
const MOTE_FADE = 1.6, MOTE_INK = [0.50, 0.92, 1.0];
const WAKE = 460, WAKE_RATE = 130.0, WAKE_LIFE = 2.6;
const GLOW_FADE = 0.7, GLOW_RUN = 13.0, GLOW_INK = [0.80, 1.0, 0.97];

/* [anemone]
   Every arm is a chain of nodes rooted on a mound. Each step:
   water drags a node towards the local current (the surge + the wake
   of the fish), the arm bends itself a little, its springiness pulls
   each node back towards its rest place, no node may be inside the
   fish, and the links keep their length. An arm the fish has touched
   lights up where it was touched; the light runs out to the tip. */
const ARMS = 50, NODES = 14;
const MOUND = [1.10, 0.36, 0.80];
const LAYOUT_WEED = [0.05, -1.02, 0.40];
const TIP = rgb(186, 228, 236), STEM = rgb(112, 94, 160);
const ARM_R = 0.043;
const FISH_C = [0.08, 0.0, 0.0], FISH_R = [0.60, 0.30, 0.17];

function currentAt(x, y, z, t, out) {
  out[0] = 0.62 * Math.sin(W1 * t - 1.3 * x) + 0.16 * Math.sin(W3 * t + 2.0 * z);
  out[1] = 0.10 * Math.cos(W1 * t - 1.3 * x);
  out[2] = 0.08 * Math.cos(W2 * t + 3.0 * x);
}

class Anemone {
  static LIFE_U = Array.from({ length: NODES },
    (_, j) => (j / (NODES - 1)) ** 0.7);
  static COS_5U = Array.from({ length: NODES },
    (_, j) => Math.cos(5.0 * j / (NODES - 1)));
  static SIN_5U = Array.from({ length: NODES },
    (_, j) => Math.sin(5.0 * j / (NODES - 1)));
  constructor(centre) {
    this.centre = centre;
    const a = mulberry(11), b = mulberry(31);
    const lon = [], lat = [], len = [], curl = [], beat = [], phase = [];
    for (let i = 0; i < ARMS; i++) {
      lon.push(a() * TAU);
      lat.push(0.06 + 1.12 * a() ** 1.15);
      len.push(0.60 + 0.42 * a());
      a();                                    // kept so the dice roll alike
      curl.push([a.normal() * 0.42, a.normal() * 0.42]);
      beat.push([4 + b.int(5), 4 + b.int(5)]);
      phase.push([b() * TAU, b() * TAU]);
    }
    this.beat = beat; this.phase = phase;
    const N = ARMS * NODES;
    this.rest = new Float32Array(N * 3);
    this.x = new Float32Array(N * 3);
    this.v = new Float32Array(N * 3);
    this.offset = new Float32Array(ARMS * (NODES - 1) * 3);
    this.link = new Float32Array(ARMS * (NODES - 1));
    this.side = []; this.fore = []; this.back = new Float32Array(ARMS);
    for (let i = 0; i < ARMS; i++) {
      const normal = [Math.sin(lat[i]) * Math.cos(lon[i]), Math.cos(lat[i]),
                      Math.sin(lat[i]) * Math.sin(lon[i])];
      const root = centre.map((c, k) => c + normal[k] * MOUND[k]);
      let aim = [normal[0] * 1.05, Math.max(normal[1] * 0.7 + 0.42, 0.30),
                 normal[2] * 1.0];
      const an = Math.hypot(...aim); aim = aim.map((v) => v / an);
      let side = [aim[1] * 1 - aim[2] * 0, aim[2] * 0 - aim[0] * 1,
                  aim[0] * 0 - aim[1] * 0];   // cross(aim, [0,0,1]) negated below
      side = [aim[1], -aim[0], 0];
      const sn = Math.max(Math.hypot(...side), 1e-9);
      side = side.map((v) => v / sn);
      const fore = [aim[1] * side[2] - aim[2] * side[1],
                    aim[2] * side[0] - aim[0] * side[2],
                    aim[0] * side[1] - aim[1] * side[0]];
      this.side.push(side); this.fore.push(fore);
      this.back[i] = clamp((root[2] - centre[2] + MOUND[2]) / (2 * MOUND[2]), 0, 1);
      for (let j = 0; j < NODES; j++) {
        const u = j / (NODES - 1);
        const bend = 2.2 * (u * u - 0.55 * u ** 3);
        const o = (i * NODES + j) * 3;
        for (let k = 0; k < 3; k++) {
          this.rest[o + k] = root[k] + len[i] * (aim[k] * u +
            bend * (side[k] * curl[i][0] + fore[k] * curl[i][1]));
        }
        this.rest[o + 1] += 0.20 * len[i] * u * u;
      }
      for (let j = 0; j < NODES - 1; j++) {
        const o = (i * NODES + j) * 3, oo = (i * (NODES - 1) + j) * 3;
        let d = 0;
        for (let k = 0; k < 3; k++) {
          this.offset[oo + k] = this.rest[o + 3 + k] - this.rest[o + k];
          d += this.offset[oo + k] ** 2;
        }
        this.link[i * (NODES - 1) + j] = Math.sqrt(d);
      }
    }
    this.x.set(this.rest);
    this.stiff = new Float32Array(NODES - 1);
    this.drag = new Float32Array(NODES);
    for (let j = 0; j < NODES; j++) {
      const u = j / (NODES - 1);
      this.drag[j] = 1.2 + 4.2 * u ** 1.2;
      if (j < NODES - 1) {
        const uu = (j + 1) / (NODES - 1);
        this.stiff[j] = 0.20 * (1 - uu) ** 2.2 + 0.012;
      }
    }
    this.glow = new Float32Array(N);
    this.lit = new Float32Array(MOTES.length);
    this.off = new Float32Array(MOTES.length * 3);
    this.wake = new Float32Array(WAKE * 3);
    this.born = new Float32Array(WAKE).fill(-99);
    this.owed = 0.0;
    this.dice = mulberry(7);
    this.now = 0.0;
  }
  step(place, yaw, roll, earlier, t) {
    const x = this.x, v = this.v;
    /* reused scratch: copying the whole arm state into fresh
       buffers every 1/60 s was steady GC pressure for nothing */
    if (!this._prev) {
      this._prev = new Float32Array(x.length);
      this._touched = new Uint8Array(ARMS * NODES);
      this._flow = [0, 0, 0];
    }
    const prev = this._prev; prev.set(x);
    const touched = this._touched; touched.fill(0);
    const flow = this._flow;
    const fv0 = (place[0] - earlier[0]) / STEP;
    const fv1 = (place[1] - earlier[1]) / STEP;
    const fv2 = (place[2] - earlier[2]) / STEP;
    for (let i = 0; i < ARMS; i++) {
      /* beat phase per arm; sin(base - 5u) from the per-node table
         instead of two sin() per node */
      const base0 = this.beat[i][0] * TAU / REF * t + this.phase[i][0];
      const base1 = this.beat[i][1] * TAU / REF * t + this.phase[i][1];
      const sinB0 = Math.sin(base0), cosB0 = Math.cos(base0);
      const sinB1 = Math.sin(base1), cosB1 = Math.cos(base1);
      for (let j = 0; j < NODES; j++) {
        const o = (i * NODES + j) * 3;
        currentAt(x[o], x[o + 1], x[o + 2], t, flow);
        const dx = x[o] - place[0], dy = x[o + 1] - place[1],
              dz = x[o + 2] - place[2];
        const near = Math.exp(-(dx * dx + dy * dy + dz * dz) / 0.10);
        const life = 0.34 * Anemone.LIFE_U[j];
        const cos5u = Anemone.COS_5U[j], sin5u = Anemone.SIN_5U[j];
        const sb0 = life * (sinB0 * cos5u - cosB0 * sin5u);
        const sb1 = 0.7 * life * (sinB1 * cos5u - cosB1 * sin5u);
        const side = this.side[i], fore = this.fore[i], dragJ = this.drag[j];
        flow[0] += 0.9 * near * fv0 + sb0 * side[0] + sb1 * fore[0];
        flow[1] += 0.9 * near * fv1 + sb0 * side[1] + sb1 * fore[1];
        flow[2] += 0.9 * near * fv2 + sb0 * side[2] + sb1 * fore[2];
        v[o] += dragJ * (flow[0] - v[o]) * STEP;
        v[o + 1] += dragJ * (flow[1] - v[o + 1]) * STEP;
        v[o + 2] += dragJ * (flow[2] - v[o + 2]) * STEP;
        if (j === 0) { v[o] = v[o + 1] = v[o + 2] = 0; }
        x[o] += v[o] * STEP; x[o + 1] += v[o + 1] * STEP; x[o + 2] += v[o + 2] * STEP;
      }
    }
    const cy = Math.cos(yaw), sy = Math.sin(yaw);
    const cz = Math.cos(roll), sz = Math.sin(roll);
    const fy = Math.cos(yaw), fyy = Math.sin(yaw);
    const fz = Math.cos(roll), fzz = Math.sin(roll);
    for (let pass = 0; pass < 2; pass++) {
      for (let i = 0; i < ARMS; i++) {
        for (let j = 1; j < NODES; j++) {
          const o = (i * NODES + j) * 3, oo = (i * (NODES - 1) + j - 1) * 3;
          const stiff = this.stiff[j - 1];
          for (let k = 0; k < 3; k++)
            x[o + k] += stiff * (x[o - 3 + k] + this.offset[oo + k] - x[o + k]);
        }
        /* no node inside the fish: pushed out to the fish's skin */
        for (let j = 0; j < NODES; j++) {
          const o = (i * NODES + j) * 3;
          let px = x[o] - place[0], py = x[o + 1] - place[1], pz = x[o + 2] - place[2];
          /* rot_y(-yaw) then rot_z(-roll) */
          let lx = cy * px - sy * pz, lz = sy * px + cy * pz, ly = py;
          const rx = cz * lx + sz * ly, ry = -sz * lx + cz * ly;
          lx = rx; ly = ry;
          const ex = (lx - FISH_C[0]) / (FISH_R[0] + ARM_R);
          const ey = (ly - FISH_C[1]) / (FISH_R[1] + ARM_R);
          const ez = (lz - FISH_C[2]) / (FISH_R[2] + ARM_R);
          const d = Math.hypot(ex, ey, ez);
          if (d < 1) {
            touched[i * NODES + j] = 1;
            const s = 1 / Math.max(d, 1e-6);
            let ox = ex * s * (FISH_R[0] + ARM_R) + FISH_C[0];
            let oy = ey * s * (FISH_R[1] + ARM_R) + FISH_C[1];
            let oz = ez * s * (FISH_R[2] + ARM_R) + FISH_C[2];
            /* rot_z(roll) then rot_y(yaw) */
            const bx = fz * ox - fzz * oy, by = fzz * ox + fz * oy;
            ox = bx; oy = by;
            const wx = fy * ox + fyy * oz, wz = -fyy * ox + fy * oz;
            x[o] += 0.5 * (wx + place[0] - x[o]);
            x[o + 1] += 0.5 * (oy + place[1] - x[o + 1]);
            x[o + 2] += 0.5 * (wz + place[2] - x[o + 2]);
          }
        }
        const rootO = i * NODES * 3;
        x[rootO] = this.rest[rootO];
        x[rootO + 1] = this.rest[rootO + 1];
        x[rootO + 2] = this.rest[rootO + 2];
        for (let j = 1; j < NODES; j++) {
          const o = (i * NODES + j) * 3;
          const dx = x[o] - x[o - 3], dy = x[o + 1] - x[o - 2],
                dz = x[o + 2] - x[o - 1];
          const d = Math.max(Math.hypot(dx, dy, dz), 1e-9);
          const link = this.link[i * (NODES - 1) + j - 1];
          x[o] = x[o - 3] + dx / d * link;
          x[o + 1] = x[o - 2] + dy / d * link;
          x[o + 2] = x[o - 1] + dz / d * link;
        }
      }
    }
    for (let n = 0; n < ARMS * NODES; n++) {
      const o = n * 3;
      let vx = (x[o] - prev[o]) / STEP * 0.985;
      let vy = (x[o + 1] - prev[o + 1]) / STEP * 0.985;
      let vz = (x[o + 2] - prev[o + 2]) / STEP * 0.985;
      const fast = Math.hypot(vx, vy, vz);
      const cap = Math.min(1.0, 1.1 / Math.max(fast, 1e-6));
      v[o] = vx * cap; v[o + 1] = vy * cap; v[o + 2] = vz * cap;
    }
    for (let i = 0; i < ARMS; i++) {
      const o = i * NODES * 3;
      v[o] = v[o + 1] = v[o + 2] = 0;
    }
    /* touch glow: light runs out to the tip and fades */
    const speed = dist3(place, earlier) / STEP;
    const rushBase = clamp((speed - 0.55) * 3.0, 0, 1);
    const decay = Math.exp(-STEP / GLOW_FADE);
    for (let i = 0; i < ARMS; i++) {
      let prevGlow = 0;
      for (let j = 0; j < NODES; j++) {
        const n = i * NODES + j, o = n * 3;
        let g = this.glow[n] * decay;
        if (j > 0) g += GLOW_RUN * STEP * (prevGlow - this.glow[n]);
        prevGlow = this.glow[n];
        const dx = x[o] - place[0], dy = x[o + 1] - place[1],
              dz = x[o + 2] - place[2];
        const rush = rushBase * Math.exp(-(dx * dx + dy * dy + dz * dz) / 0.16);
        this.glow[n] = Math.max(g, touched[n] ? 1.0 : 0, 0.8 * rush);
      }
    }
    /* plankton flash + drift as the fish rushes by */
    const flashBase = clamp((speed - 0.42) * 2.4, 0, 1);
    const litDecay = Math.exp(-STEP / MOTE_FADE);
    const offDecay = Math.exp(-STEP / 2.2);
    for (let idx = 0; idx < MOTES.length; idx++) {
      const m = MOTES[idx], oo = idx * 3;
      const dx = m[0] + this.off[oo] - place[0];
      const dy = m[1] + this.off[oo + 1] - place[1];
      const dz = m[2] + this.off[oo + 2] - place[2];
      const gap = dx * dx + dy * dy + dz * dz;
      const flash = flashBase * Math.exp(-gap / 0.22) +
        0.35 * Math.exp(-gap / 0.03);
      this.lit[idx] = Math.max(this.lit[idx] * litDecay, clamp(flash, 0, 1));
      const dragW = 0.55 * Math.exp(-gap / 0.10);
      for (let k = 0; k < 3; k++)
        this.off[oo + k] = this.off[oo + k] * offDecay +
          dragW * (place[k] - earlier[k]);
    }
    /* wake sparks behind the tail at speed */
    this.owed += WAKE_RATE * clamp((speed - 0.50) / 0.30, 0, 1) * STEP;
    const hx = place[0] - earlier[0], hy = place[1] - earlier[1],
          hz = place[2] - earlier[2];
    const hn = Math.max(Math.hypot(hx, hy, hz), 1e-9);
    while (this.owed >= 1) {
      this.owed -= 1;
      const k = this.dice.int(WAKE), o = k * 3;
      const back = this.dice.uniform(0.30, 0.85);
      this.wake[o] = place[0] - hx / hn * back + this.dice.normal() * 0.07;
      this.wake[o + 1] = place[1] - hy / hn * back + this.dice.normal() * 0.20;
      this.wake[o + 2] = place[2] - hz / hn * back + this.dice.normal() * 0.16;
      this.born[k] = t;
    }
    for (let k = 0; k < WAKE; k++) this.wake[k * 3 + 1] += 0.04 * STEP;
    this.now = t;
  }
}

/* a lazy camera: keeps the fish near the middle, a moment late,
   and leans in when the fish slows down */
class LazyCamera {
  constructor(fish) {
    this.x = fish.p[0]; this.y = fish.p[1]; this.z = fish.p[2];
    this.lead = Math.cos(fish.a);
    this.zoom = 1.34;
  }
  step(dt, fish) {
    this.x += (fish.p[0] - this.x) * dt / 0.55;
    this.y += (fish.p[1] - this.y) * dt / 0.8;
    this.z += (fish.p[2] - this.z) * dt / 0.9;
    this.lead += (Math.cos(fish.a) - this.lead) * dt / 0.9;
    const target = 1.34 - 0.52 * clamp(Math.abs(fish.v) / 0.75, 0, 1) -
      0.22 * clamp((Math.abs(fish.v) - 0.58) / 0.28, 0, 1);
    this.zoom += (target - this.zoom) * dt / 1.0;
  }
}

/* the live world: one clownfish (his own memory) + the minnow school
   (one bank) + a live anemone + a lazy camera + a morsel that comes
   and goes. Stepped in real time, 1/60 s at a time. */
class ReefSim {
  constructor(seed, minnows) {
    this.rng = mulberry(seed);
    this.time = 0.0;
    this.life = new Life(store.data.life);
    this.fish = new Clownfish(this.rng, this.life);
    this.anemone = new Anemone(LAYOUT_WEED);
    this.camera = new LazyCamera(this.fish);
    this.morsel = null;
    this.morsel_eaten = null;
    this._morsel_seq = 0;
    this.next_morsel_at = 8.0 + this.rng.uniform(0, 10.0);
    this.choices = { sightings: 0, hunt: 0, ignore: 0, rest: 0, pass: 0,
                     give_up: 0, hunt_paid: 0, wander: 0, food_spot: 0,
                     anemone: 0, leave_rest: 0 };
    this.events = [];
    this._last_dart = -99.0;
    this.school = new MinnowSchool(this.rng, minnows, store.data.bank);
    this._pose = { place: [0, 0, 0], yaw: 0, pitch: 0 };
    const { place, yaw, pitch } = this.fish.poseInto(this._pose);
    for (let i = 0; i < 240; i++)
      this.anemone.step(place, yaw, pitch, this.fish.prev_p, 0);
  }
  record(event, kw = {}) {
    this.life.record(this.life.base + this.time, event, kw);
  }
  noteDart() {
    if (this.time - this._last_dart >= 2.0) {
      this._last_dart = this.time;
      this.events.push({ t: this.time, event: "minnow_dart" });
    }
  }
  spawnMorsel() {
    const pos = [this.rng.uniform(-1.5, 1.5), this.rng.uniform(-0.6, 0.2),
                 this.rng.uniform(-1.1, 0.3)];
    this.morsel = { id: ++this._morsel_seq, pos: [...pos], from: [...pos], age: 0.0 };
    this.record("morsel_spawn",
      { pos: pos.map((x) => Math.round(x * 100) / 100) });
  }
  updateMorsel(dt) {
    if (!this.morsel) {
      this.next_morsel_at -= dt;
      if (this.next_morsel_at <= 0) this.spawnMorsel();
    } else {
      const m = this.morsel;
      m.age += dt;
      m.pos[0] = m.from[0] + PREY_DRIFT[0] * m.age +
        0.035 * Math.sin(2.3 * m.age);
      m.pos[1] = m.from[1] + PREY_DRIFT[1] * m.age;
      m.pos[2] = m.from[2] + PREY_DRIFT[2] * m.age +
        0.02 * Math.sin(1.7 * m.age + 1.0);
      const f = this.fish;
      const mouthX = f.p[0] + MOUTH * Math.cos(f.a) * Math.cos(f.th);
      const mouthY = f.p[1] + MOUTH * Math.sin(f.th);
      const mouthZ = f.p[2] + MOUTH * Math.sin(f.a) * Math.cos(f.th);
      if (Math.hypot(m.pos[0] - mouthX, m.pos[1] - mouthY,
                     m.pos[2] - mouthZ) < PREY_BITE) {
        this.morsel_eaten = { pos: [...m.pos], t: this.time };
        this.morsel = null;
        this.next_morsel_at = this.rng.uniform(PREY_MIN_GAP, PREY_MAX_GAP);
        this.record("morsel_eaten",
          { pos: m.pos.map((x) => Math.round(x * 100) / 100) });
        if (f.mode === "hunt") {
          this.choices.hunt_paid += 1;
          this.record("choice_outcome", { chose: "hunt", paid: true });
        }
      } else if (m.age > PREY_LIFE) {
        const wasHunting = f.mode === "hunt";
        this.morsel = null;
        this.next_morsel_at = this.rng.uniform(PREY_MIN_GAP, PREY_MAX_GAP);
        this.record("morsel_faded", {});
        if (wasHunting)
          this.record("choice_outcome", { chose: "hunt", paid: false });
      }
    }
    if (this.morsel_eaten && this.time - this.morsel_eaten.t > 0.7)
      this.morsel_eaten = null;
  }
  step(dt = STEP) {
    this.fish.step(dt, this);
    this.updateMorsel(dt);
    const { place, yaw, pitch } = this.fish.poseInto(this._pose);
    this.anemone.step(place, yaw, pitch, this.fish.prev_p, this.time);
    this.camera.step(dt, this.fish);
    this.school.step(dt, this);
    this.time += dt;
    if (this.events.length > 200) this.events.splice(0, this.events.length - 200);
  }
  section() {
    const f = this.fish;
    const among = Math.abs(f.p[0] - 0.05) < 1.3 && f.p[1] < 0.12 && f.p[2] > -1.35;
    if (among) return 3;
    if (f.e > 0.62) return 1;
    if (Math.abs(f.spin) > 0.7) return 0;
    return 2;
  }
  /* what the fish sees: nearest entity in a 12 degree cone, and the
     7 cogs — one bit per sector of its 100 degree eye view */
  vision() {
    const f = this.fish;
    const entities = [["anemone", LAYOUT_WEED]];
    if (this.morsel) entities.push(["morsel", this.morsel.pos]);
    for (const r of ROCKS) entities.push(["rock", [r[0], FLOOR, r[1]]]);
    for (const c of CORALS) entities.push(["coral", [c[0], c[1], c[2]]]);
    const fwd = [Math.cos(f.a), Math.sin(f.a)];
    const side = [-Math.sin(f.a), Math.cos(f.a)];
    const cogs = [0, 0, 0, 0, 0, 0, 0];
    let best = "open water", bestD = null;
    for (const [name, pos] of entities) {
      const to = pos.map((x, i) => x - f.p[i]);
      const d = Math.max(Math.hypot(...to), 1e-9);
      const b = Math.atan2(to[0] * side[0] + to[2] * side[1],
                           to[0] * fwd[0] + to[2] * fwd[1]) * 180 / Math.PI;
      if (Math.abs(b) < 50 && d < 5.0) {
        const i = clamp(Math.floor((b + 50) / 100 * 7), 0, 6);
        cogs[i] = 1;
      }
      if (Math.abs(b) < 12 && d < 5.0 && (bestD === null || d < bestD)) {
        best = name; bestD = d;
      }
    }
    return { sees: best, sees_dist: bestD, cogs: cogs.join("") };
  }
  state() {
    const [rms, mx] = this.school.spread();
    return {
      time: this.time,
      clownfish_mode: this.fish.mode,
      clownfish_memories: this.life.count,
      school: { mode: this.school.mode, n: this.school.fish.length,
        centre: [...this.school.centre()], spread_rms: rms, spread_max: mx,
        piece_pings: this.school.pings.size,
        piece_needed: this.school.fish.length,
        devoured: this.school.devoured,
        plankton_total: this.school.plankton_total,
        plankton_by_fed: this.school.plankton_by_fed,
        hungry: this.school.fish.filter((f) => this.time > f.fed_until).length,
        bank: this.school.bank.counts() },
    };
  }
}

/* [body]
   The clownfish: orange, white stripes with dark borders, thin-line
   fins. A procedural 3D model projected onto the character grid;
   the body bends sideways as a wave that runs head to tail. */
const ORANGE = rgb(255, 122, 22), DEEP = rgb(238, 66, 18),
      FACE = rgb(255, 168, 52);
const WHITE = rgb(250, 248, 240), DARK = rgb(84, 62, 112),
      RIM = rgb(205, 222, 255);
const PROFILE_S = [0.0, 0.03, 0.08, 0.16, 0.30, 0.45, 0.60, 0.75, 0.88, 0.96, 1.0];
const PROFILE_H = [0.0, 0.075, 0.125, 0.175, 0.222, 0.238, 0.218, 0.165, 0.10, 0.078, 0.075];
const TAIL_ROOT = 0.53;
const SWIM = { effort: 1.0, turn: 0.0, phase: 0.0, hz: 0.95, t: 0.0, brake: 0.0 };

function interp(xs, ys, x) {
  if (x <= xs[0]) return ys[0];
  for (let i = 1; i < xs.length; i++) {
    if (x <= xs[i]) {
      const f = (x - xs[i - 1]) / (xs[i] - xs[i - 1]);
      return ys[i - 1] + f * (ys[i] - ys[i - 1]);
    }
  }
  return ys[ys.length - 1];
}
const halfHeight = (s) => interp(PROFILE_S, PROFILE_H, s);
const halfWidth = (s) => halfHeight(s) * (0.58 - 0.22 * s);
function sway(s, t) {
  const beat = SWIM.phase - TAU * Math.min(SWIM.hz, 1.0) * (SWIM.t - t);
  const wave = (0.014 + 0.105 * s * s) * Math.sin(beat - 3.4 * s);
  return SWIM.effort * wave +
    SWIM.turn * (s - 0.25) ** 2 * Math.sign(s - 0.25);
}
function stripeKind(s, v) {
  const bulge = Math.exp(-((v / 0.55) ** 2));
  const bands = [[0.215 + 0.035 * v * v, 0.335 + 0.02 * v * v],
                 [0.515 - 0.055 * bulge, 0.655 - 0.02 * bulge],
                 [0.905, 0.985]];
  let kind = 0;
  for (const [a, b] of bands) {
    if (s > a - 0.016 && s < b + 0.016) kind = 2;
    if (s > a && s < b) kind = 1;
  }
  return kind;
}

/* body point cloud, sampled once; posed every frame */
const BODY_PTS = (() => {
  const pts = [];
  const NS = 132, NTH = 56;
  const slope = PROFILE_H.map((h, i) => {
    const i0 = Math.max(0, i - 1), i1 = Math.min(PROFILE_H.length - 1, i + 1);
    return (PROFILE_H[i1] - PROFILE_H[i0]) / (PROFILE_S[i1] - PROFILE_S[i0]);
  });
  for (let i = 0; i < NS; i++) {
    const s = i / (NS - 1);
    const h = halfHeight(s), w = halfWidth(s);
    for (let j = 0; j < NTH; j++) {
      const th = j / NTH * TAU;
      const v = Math.sin(th), c = Math.cos(th);
      let n = [-interp(PROFILE_S, slope, s) * w, w * v, h * c];
      const nn = Math.max(Math.hypot(...n), 1e-9);
      n = n.map((x) => x / nn);
      const kind = stripeKind(s, v);
      const e = ease(v * 0.9);
      let base = ORANGE.map((o, k) => o * (1 - 0.5 * e) + DEEP[k] * 0.5 * e);
      if (s < 0.2) base = base.map((o, k) => o * 0.45 + FACE[k] * 0.55);
      const col = kind === 1 ? WHITE : kind === 2 ? DARK : base;
      pts.push({ s, si: i, y: h * v, z: w * c, n, col, kind });
    }
  }
  return pts;
})();

/* fins: flat sheets with rays; colour bands to a pale rim.
   [pectorals] beat like oars; only the tail pushes. */
function finColor(b, margin, rim) {
  if (b > rim) return [RIM, 0.9];
  if (b > margin) return [DARK, 0.5];
  return [ORANGE.map((o, k) => o * 0.94 + FACE[k] * 0.06), 0.72 + 0.2 * b];
}
const FIN_PTS = (() => {
  const pts = [];
  const grid = (na, nb, fn) => {
    for (let i = 0; i < na; i++)
      for (let j = 0; j < nb; j++)
        pts.push(fn(i / (na - 1), j / (nb - 1)));
  };
  /* dorsal: spiny front lobe + soft rear lobe */
  for (const [s0, s1, tall, lean] of [[0.25, 0.57, 0.15, 0.45],
                                      [0.53, 0.88, 0.125, 0.85]]) {
    grid(60, 16, (a, b) => {
      const s = s0 + (s1 - s0) * a;
      const reach = tall * Math.sin(Math.PI * a ** 0.8) ** 0.8;
      return { kind: "dorsal", s, a, b, reach, lean,
               rootY: halfHeight(s) * 0.93, margin: 0.84, rim: 0.96,
               rear: s0 > 0.4 ? 1 : 0 };
    });
  }
  /* anal fin, under the rear half */
  grid(44, 14, (a, b) => {
    const s = 0.62 + 0.25 * a;
    return { kind: "anal", s, a, b,
             reach: 0.135 * Math.sin(Math.PI * clamp(a * 0.9 + 0.1, 0, 1)) ** 0.6,
             rootY: -halfHeight(s) * 0.93, margin: 0.72, rim: 0.93 };
  });
  /* pelvic fins, a pair under the chest */
  for (const side of [-1, 1]) {
    grid(26, 14, (a, b) => {
      const s = 0.37 + 0.09 * a;
      return { kind: "pelvic", s, a, b, side,
               reach: 0.17 * (0.55 + 0.45 * Math.sin(Math.PI * a) ** 0.7),
               rootY: -halfHeight(s) * 0.9, margin: 0.78, rim: 2.0 };
    });
  }
  /* tail: a rounded fan that carries the body wave further */
  for (let i = 0; i < 60; i++) {
    for (let j = 0; j < 24; j++) {
      const a = -1 + 2 * i / 59, b = j / 23;
      pts.push({ kind: "tail", a, b, margin: 0.76, rim: 0.94 });
    }
  }
  /* pectorals */
  for (const side of [-1, 1]) {
    for (let i = 0; i < 38; i++) {
      for (let j = 0; j < 18; j++) {
        const a = -1 + 2 * i / 37, b = j / 17;
        pts.push({ kind: "pectoral", a, b, side, margin: 0.74, rim: 0.93 });
      }
    }
  }
  for (const pt of pts) {
    const [col, lum] = finColor(pt.b, pt.margin, pt.rim);
    pt.col = col.map((c) => c * 0.92);
    pt.lum = lum;
    /* precomputed once: finPoint runs every frame for every point */
    pt.b15 = pt.b ** 1.5;
    pt.b2 = pt.b * pt.b;
    pt.absA = Math.abs(pt.a);
    if (pt.kind === "tail") {
      pt.phi = 0.95 * pt.a;
      pt.span = 0.31 * (1 - 0.13 * pt.a * pt.a);
      pt.r = pt.b * pt.span;
      pt.j = Math.round(pt.b * 45);
      pt.cosPhi = Math.cos(pt.phi);
      pt.sinPhi = Math.sin(pt.phi);
    } else if (pt.kind === "pectoral") {
      pt.phi = 0.8 * pt.a;
      pt.r = pt.b * 0.21 * (1 - 0.12 * pt.a * pt.a);
      pt.cosPhi = Math.cos(pt.phi);
      pt.sinPhi = Math.sin(pt.phi);
    }
    /* sway() folded to per-point constants (see swayAt below) */
    {
      let sPrime = null, swayDt = 0;
      if (pt.kind === "dorsal") { sPrime = pt.s + pt.lean * pt.reach * pt.b; swayDt = 0.16 * pt.b; }
      else if (pt.kind === "anal") { sPrime = pt.s + 0.7 * pt.reach * pt.b; swayDt = 0.18 * pt.b; }
      else if (pt.kind === "pelvic") { sPrime = pt.s; swayDt = 0.2 * pt.b; }
      if (sPrime !== null) {
        pt.swayAmp = 0.014 + 0.105 * sPrime * sPrime;
        pt.swayPhase = -3.4 * sPrime;
        pt.swayDt = swayDt;
        pt.swayTurn = (sPrime - 0.25) ** 2 * Math.sign(sPrime - 0.25);
      }
    }
    if (pt.kind === "dorsal" || pt.kind === "anal" ||
               pt.kind === "pelvic") {
      pt.ox = pt.kind === "dorsal" ? pt.lean * pt.reach
        : pt.kind === "anal" ? 0.7 * pt.reach : 0.55 * pt.reach;
      pt.oy = pt.kind === "dorsal" ? pt.reach : -pt.reach;
      pt.oz = pt.kind === "pelvic" ? pt.side * 0.25 * pt.reach : 0;
      const n = Math.max(Math.hypot(pt.ox, pt.oy, pt.oz), 1e-9);
      pt.qx = pt.ox / n * 0.03;
      pt.qy = pt.oy / n * 0.03;
      pt.qz = pt.oz / n * 0.03;
    }
  }
  return pts;
})();

/* sway(s', t - dt) with the frame's constants folded in:
   hzK = TAU * min(SWIM.hz, 1), phase = SWIM.phase */
function swayAt(pt, phase, hzK) {
  return SWIM.effort * pt.swayAmp *
      Math.sin(phase - hzK * pt.swayDt + pt.swayPhase) +
    SWIM.turn * pt.swayTurn;
}
const PECT_Z = halfWidth(0.375) * 0.9;

function finPoint(pt, t, tailWalk, tailSway, phase, hzK, p, q) {
  const { a, b } = pt;
  if (pt.kind === "dorsal") {
    p[0] = pt.s - 0.45 + pt.ox * b; p[1] = pt.rootY + pt.oy * b;
    p[2] = swayAt(pt, phase, hzK) +
      0.05 * pt.b15 * Math.sin(TAU * 1.1 * t - 8 * a - 3 * pt.rear);
    q[0] = p[0] + pt.qx; q[1] = p[1] + pt.qy; q[2] = p[2];
  } else if (pt.kind === "anal") {
    p[0] = pt.s - 0.45 + pt.ox * b; p[1] = pt.rootY + pt.oy * b;
    p[2] = swayAt(pt, phase, hzK) +
      0.045 * pt.b15 * Math.sin(TAU * 1.1 * t - 7 * a + 1.0);
    q[0] = p[0] + pt.qx; q[1] = p[1] + pt.qy; q[2] = p[2];
  } else if (pt.kind === "pelvic") {
    p[0] = pt.s - 0.45 + pt.ox * b + 0.05 * pt.b2 *
      Math.sin(TAU * 0.8 * t + 1.5 + pt.side);
    p[1] = pt.rootY + pt.oy * b;
    p[2] = pt.side * 0.04 + pt.oz * b + swayAt(pt, phase, hzK) +
      0.04 * pt.b2 * Math.sin(TAU * 0.8 * t + pt.side + 2 * a);
    q[0] = p[0] + pt.qx; q[1] = p[1] + pt.qy;
    q[2] = p[2] + pt.qz;
  } else if (pt.kind === "tail") {
    p[0] = TAIL_ROOT + pt.span * pt.cosPhi * tailWalk.far[pt.j];
    p[1] = 0.075 * a * (1 - b) + pt.r * pt.sinPhi;
    p[2] = tailSway + pt.span * tailWalk.side[pt.j] +
      0.03 * pt.b2 * Math.sin(TAU * 0.95 * t - 4.2 + 2.5 * pt.absA);
    q[0] = p[0] + pt.cosPhi * 0.03;
    q[1] = p[1] + pt.sinPhi * 0.03;
    q[2] = p[2];
  } else {  /* pectoral */
    const side = pt.side;
    const beat = TAU * PECT_HZ * t + (side > 0 ? 0.0 : 2.2) -
      2.1 * b - 0.5 * pt.absA;
    const stroke = Math.sin(beat) + 0.25 * Math.sin(2 * beat + 0.6);
    const tucked = Math.min(SWIM.effort - 0.55, 1.0);
    const open = 0.72 - 0.20 * tucked + 0.55 * SWIM.brake +
      (0.48 - 0.14 * tucked) * stroke;
    const cosOpen = Math.cos(open), sinOpen = Math.sin(open);
    const axisX = 0.72 * cosOpen, axisY = -0.69 * cosOpen,
          axisZ = side * sinOpen;
    const rayX = axisX * pt.cosPhi + 0.69 * pt.sinPhi;
    const rayY = axisY * pt.cosPhi + 0.72 * pt.sinPhi;
    const rayZ = axisZ * pt.cosPhi;
    p[0] = 0.375 - 0.45 + rayX * pt.r;
    p[1] = -0.07 + rayY * pt.r;
    p[2] = side * PECT_Z + rayZ * pt.r -
      side * 0.07 * pt.b2 * Math.cos(beat);
    q[0] = p[0] + rayX * 0.03; q[1] = p[1] + rayY * 0.03;
    q[2] = p[2] + rayZ * 0.03;
  }
}

/* flat twins: [x-ish..., colour, ...] per point, stride-friendly */
const BODY_FLAT = (() => {
  const n = BODY_PTS.length;
  const flat = new Float32Array(n * 10);
  const kind = new Uint8Array(n);
  BODY_PTS.forEach((pt, i) => {
    const o = i * 10;
    flat[o] = pt.s; flat[o + 1] = pt.si; flat[o + 2] = pt.y;
    flat[o + 3] = pt.z;
    flat[o + 4] = pt.n[0]; flat[o + 5] = pt.n[1]; flat[o + 6] = pt.n[2];
    flat[o + 7] = pt.col[0]; flat[o + 8] = pt.col[1];
    flat[o + 9] = pt.col[2];
    kind[i] = pt.kind;
  });
  return { flat, kind, n };
})();

const EYE_PTS = (() => {
  const pts = [];
  for (const side of [-1, 1]) {
    for (let i = 0; i < 9; i++) {
      for (let j = 0; j < 28; j++) {
        const u = i / 8, k = j / 28 * TAU;
        const r = 0.041 * u;
        const s = 0.115 + r * Math.cos(k);
        const y = 0.05 + r * Math.sin(k);
        const z = side * (halfWidth(s) *
          Math.sqrt(clamp(1 - (y / halfHeight(s)) ** 2, 0.05, 1)) + 0.03);
        let col = u < 0.6 ? rgb(58, 34, 30) : rgb(255, 190, 96);
        if (u > 0.15 && u < 0.42 && Math.abs(k - 2.2) < 0.45)
          col = rgb(235, 225, 215);
        pts.push({ s, y, z, col, lum: u < 0.6 ? 0.62 : 0.72,
          swayAmp: 0.014 + 0.105 * s * s, swayPhase: -3.4 * s, swayDt: 0,
          swayTurn: (s - 0.25) ** 2 * Math.sign(s - 0.25) });
      }
    }
  }
  return pts;
})();

/* ---- the bottom: sand, rocks, corals --------------------------------
   All of it stays put; the camera moves. */
const ROCKS = [[0.05, 0.42, 1.50, 0.44, 1.10, 0.5],
               [2.25, 0.80, 0.95, 0.80, 0.85, 1.0],
               [-3.3, 1.5, 0.8, 0.5, 0.7, 2.0],
               [1.2, 2.9, 1.4, 0.9, 0.8, 3.0],
               [-1.2, 3.3, 1.1, 0.65, 0.7, 4.0],
               [4.6, 1.9, 0.9, 0.6, 0.7, 5.0],
               [-4.9, 0.4, 0.7, 0.45, 0.6, 6.0]];
const CORALS = [[-2.25, FLOOR, 0.85, 0.34, rgb(236, 96, 132), 3],
                [-2.85, FLOOR, 0.45, 0.24, rgb(240, 150, 90), 8],
                [2.60, FLOOR + 0.72, 1.25, 0.27, rgb(80, 200, 200), 5],
                [1.0, FLOOR, 2.3, 0.30, rgb(180, 110, 220), 12],
                [-0.9, FLOOR + 0.5, 3.4, 0.30, rgb(236, 96, 132), 21],
                [4.3, FLOOR, 0.9, 0.25, rgb(240, 150, 90), 30]];
const ROCK_G = " . .:.:;:=+".split("").map(glyphId);

const ROCK_PTS = (() => {
  const pts = [];
  const dome = (centre, radii, colFn, lumFn, nth, nph) => {
    for (let i = 0; i < nth; i++) {
      const th = 0.02 + (1.57 - 0.02) * i / (nth - 1);
      for (let j = 0; j < nph; j++) {
        const ph = j / nph * TAU;
        const n = [Math.sin(th) * Math.cos(ph), Math.cos(th),
                   Math.sin(th) * Math.sin(ph)];
        const lump = colFn.lump ? colFn.lump(th, ph) : 1;
        const p = centre.map((c, k) => c + n[k] * lump * radii[k]);
        let ln = n.map((v, k) => v / radii[k]);
        const nn = Math.max(Math.hypot(...ln), 1e-9);
        ln = ln.map((v) => v / nn);
        const lit = clamp(ln[0] * LIGHT[0] + ln[1] * LIGHT[1] +
                          ln[2] * LIGHT[2], 0, 1);
        pts.push({ p, col: colFn(lit), lum: lumFn(lit) });
      }
    }
  };
  for (const [cx, cz, rx, ry, rz, seed] of ROCKS) {
    const far = clamp(1.0 - (cz + 1.0) / 6.0, 0.35, 1.0);
    const colFn = (lit) => rgb(104, 116, 150).map((c) => c * (0.20 + 0.50 * lit) * far);
    colFn.lump = (th, ph) => 1 + 0.10 * Math.sin(5 * ph + seed) *
      Math.sin(3 * th + seed) + 0.06 * Math.sin(11 * ph + 2 * seed);
    dome([cx, FLOOR, cz], [rx, ry, rz], colFn,
         (lit) => 0.05 + 0.75 * lit ** 1.5, 24, 56);
  }
  /* the fleshy foot of the anemone, on its rock */
  dome([LAYOUT_WEED[0], LAYOUT_WEED[1] - 0.06, LAYOUT_WEED[2]], MOUND,
       (lit) => STEM.map((c) => c * (0.14 + 0.30 * lit)),
       (lit) => 0.10 + 0.25 * lit, 22, 56);
  return pts;
})();

const coralShapes = new Map();
function coralShape(seed) {
  if (!coralShapes.has(seed)) {
    const rng = mulberry(seed);
    const twigs = [], buds = [];
    const grow = (x, y, ang, length, level) => {
      if (level === 0) {
        buds.push([x, y, rng() < 0.6, clamp(y, 0, Infinity) ** 1.5]);
        return;
      }
      const x1 = x + length * Math.sin(ang), y1 = y + length * Math.cos(ang);
      twigs.push([x, y, x1, y1, level,
        clamp(y, 0, Infinity) ** 1.5, clamp(y1, 0, Infinity) ** 1.5]);
      const spread = 0.35 + 0.3 * rng();
      grow(x1, y1, ang - spread, length * (0.62 + 0.2 * rng()), level - 1);
      grow(x1, y1, ang + spread * (0.7 + 0.5 * rng()),
           length * (0.62 + 0.2 * rng()), level - 1);
      if (rng() < 0.3) grow(x1, y1, ang + 0.1 * rng.normal(), length * 0.6, level - 1);
    };
    grow(0, 0, 0, 1.0, 5);
    coralShapes.set(seed, { twigs, buds });
  }
  return coralShapes.get(seed);
}

const hash01 = (a, b) => {
  const x = Math.abs(Math.sin(a * 127.1 + b * 311.7) * 43758.5453);
  return x - Math.floor(x);
};
const WATER_DOTS = (() => {
  const w = mulberry(5), dots = [], motes = [];
  for (let i = 0; i < 150; i++) dots.push([w(), w(), w()]);
  for (let i = 0; i < 46; i++) motes.push([w(), w(), w(), w()]);
  return { dots, motes };
})();
const BEAMS = [-2.6, -1.35, -0.2, 0.95, 2.1, 3.2];
const SAND_PTS = (() => {
  const pts = [];
  for (let ix = -70; ix < 71; ix++) {
    for (let iz = -12; iz < 42; iz++) {
      const h = hash01(ix, iz);
      const x = ix * 0.13 + 0.09 * hash01(iz, ix);
      const z = iz * 0.13 + 0.09 * h;
      const ripple = Math.sin(x * 4.2 + 1.6 * Math.sin(z * 2.1)) > 0.72;
      if (!(h > 0.52 || (ripple && hash01(ix + 7, iz) > 0.35))) continue;
      pts.push({ x, y: FLOOR + 0.03 * Math.sin(x * 1.7 + z), z, ripple });
    }
  }
  return pts;
})();

const ROCK_FLAT = (() => {
  const n = ROCK_PTS.length;
  const flat = new Float32Array(n * 7);
  ROCK_PTS.forEach((pt, i) => {
    const o = i * 7;
    flat[o] = pt.p[0]; flat[o + 1] = pt.p[1]; flat[o + 2] = pt.p[2];
    flat[o + 3] = pt.col[0]; flat[o + 4] = pt.col[1];
    flat[o + 5] = pt.col[2]; flat[o + 6] = pt.lum;
  });
  return { flat, n };
})();
const SAND_FLAT = (() => {
  const n = SAND_PTS.length;
  const flat = new Float32Array(n * 8);
  const glyph = new Uint8Array(n);
  SAND_PTS.forEach((pt, i) => {
    const o = i * 8;
    flat[o] = pt.x; flat[o + 1] = pt.y; flat[o + 2] = pt.z;
    flat[o + 3] = clamp(1.0 - (pt.z + 1.5) / 6.5, 0.15, 1.0);
    flat[o + 4] = pt.ripple ? 0.56 : 0.36;
    flat[o + 5] = pt.x * 5.0; flat[o + 6] = pt.z * 3.0;
    flat[o + 7] = pt.z * 4.0 + pt.x;
    glyph[i] = pt.ripple ? G_TILDE : G_DOT;
  });
  return { flat, glyph, n };
})();

/* ---- from points to letters ------------------------------------------
   The grid: chars + ink, painted on canvas by the renderer below.
   The camera keeps the subject near the middle, swings round the
   anemone on an arc (orbit) and leans towards it (tilt). */
const BG_GLYPHS = (() => {
  const table = new Uint8Array(96);
  table[0] = 1;
  for (const ch of ".*~/+:;,") table[glyphId(ch)] = 1;
  return table;
})();
const REEF_HUD = [150 / 255, 200 / 255, 170 / 255];
const FILL_G = ".::;;ioo08".split("").map(glyphId);
const HALF_VEC = (() => {
  const v = [LIGHT[0], LIGHT[1], LIGHT[2] - 1];
  const n = Math.hypot(...v);
  return v.map((x) => x / n);
})();
/* broken-rim pattern per arm/sample, was a sin() per sample */
const ANEM_BROKEN = (() => {
  const table = new Uint8Array(ARMS * 18);
  for (let i = 0; i < ARMS; i++)
    for (let sIdx = 0; sIdx < 18; sIdx++)
      table[i * 18 + sIdx] = Math.sin(sIdx * 1.17 + i * 2.1) > -0.86 ? 1 : 0;
  return table;
})();

/* Adaptive quality tiers. The reef is ~24k point stamps a frame
   into a few thousand cells, so the cheap levers, in order: fewer
   glow passes, a coarser grid (bigger letters, same framing),
   striding the point clouds (neighbours land in the same cell),
   fewer anemone samples, a capped paint rate. Tier 0 is the full
   picture; the controller below walks down only while frame time
   says the device is struggling, and back up when it recovers.
   grid: grid-size scale · stride: point-cloud stride ·
   glowGL/glowCanvas: halo passes · dpr: backing-store cap ·
   anem: arm samples · fpsCap: paint cap (0 = display rate) */
const QUALITY_TIERS = [
  { name: "full",     grid: 1.00, stride: 1, glowScale: 1.00,
    glowMinInk: 0.55, wideMaxCols: 220, wideMaxRows: 80,
    dpr: 2.00, anem: 18, fpsCap: 0,  shaft: true,
    moteStride: 1, sandStride: 1 },
  { name: "balanced", grid: 0.90, stride: 1, glowScale: 0.45,
    glowMinInk: 0.55, wideMaxCols: 160, wideMaxRows: 64,
    dpr: 1.50, anem: 14, fpsCap: 0,  shaft: true,
    moteStride: 1, sandStride: 1 },
  { name: "low",      grid: 0.80, stride: 2, glowScale: 0,
    glowMinInk: 0.55, wideMaxCols: 120, wideMaxRows: 54,
    dpr: 1.25, anem: 10, fpsCap: 30, shaft: true,
    moteStride: 2, sandStride: 2 },
  { name: "potato",   grid: 0.70, stride: 2, glowScale: 0,
    glowMinInk: 0.55, wideMaxCols: 96, wideMaxRows: 44,
    dpr: 1.00, anem: 8,  fpsCap: 24, shaft: false,
    moteStride: 2, sandStride: 2 },
];
/* exp(-x^2) for the light shafts: ~10k exp() a frame became a
   table read; 512 steps over |x| <= 2.2 is far below one ink step */
const EXP_NEG_SQ = (() => {
  const table = new Float32Array(512);
  for (let i = 0; i < 512; i++) {
    const x = i / 511 * 2.2;
    table[i] = Math.exp(-x * x);
  }
  return table;
})();

class ReefView {
  constructor() {
    this.cols = 90; this.rows = 72; this.wide = false;
    this.q = QUALITY_TIERS[0];
    this.alloc();
  }
  alloc() {
    const n = this.cols * this.rows;
    this.chars = new Uint8Array(n);
    this.ink = new Float32Array(n * 3);
    this.owner = new Uint8Array(n);
    this.zbuf = new Float32Array(n);
    this.dmap = new Float32Array(n);
  }
  setGrid(cols, rows, wide) {
    if (cols !== this.cols || rows !== this.rows || wide !== this.wide) {
      this.cols = cols; this.rows = rows; this.wide = wide;
      this.alloc();
      return true;
    }
    return false;
  }
  put(c, r, g, col, z) {
    if (c < 0 || c >= this.cols || r < 0 || r >= this.rows) return;
    const i = r * this.cols + c;
    if (z >= this.zbuf[i]) return;
    this.chars[i] = g;
    this.ink[i * 3] = col[0]; this.ink[i * 3 + 1] = col[1];
    this.ink[i * 3 + 2] = col[2];
    this.zbuf[i] = z;
    this.dmap[i] = z;
  }
  setCell(c, r, g, col, depth) {
    if (c < 0 || c >= this.cols || r < 0 || r >= this.rows) return;
    const i = r * this.cols + c;
    this.chars[i] = g;
    this.ink[i * 3] = col[0]; this.ink[i * 3 + 1] = col[1];
    this.ink[i * 3 + 2] = col[2];
    if (depth !== undefined) this.dmap[i] = depth;
  }
  /* scalar twin: no colour-array allocation in the hot loops */
  setCellRGB(c, r, g, cr, cg, cb, depth) {
    if (c < 0 || c >= this.cols || r < 0 || r >= this.rows) return;
    const i = r * this.cols + c;
    this.chars[i] = g;
    this.ink[i * 3] = cr; this.ink[i * 3 + 1] = cg;
    this.ink[i * 3 + 2] = cb;
    if (depth !== undefined) this.dmap[i] = depth;
  }
  textRow(r, line, col) {
    const n = Math.min(line.length, this.cols), base = r * this.cols;
    for (let c = 0; c < n; c++) {
      const i = base + c;
      this.chars[i] = line.charCodeAt(c) - 32;
      this.ink[i * 3] = col[0]; this.ink[i * 3 + 1] = col[1];
      this.ink[i * 3 + 2] = col[2];
      this.dmap[i] = 0;
    }
  }

  frame(sim, cameraName, userZoom, codeOn) {
    const t = sim.time, rows = this.rows, cols = this.cols, q = this.q;
    const chars = this.chars, ink = this.ink, owner = this.owner;
    const zbuf = this.zbuf, dmap = this.dmap;
    chars.fill(0); ink.fill(0); owner.fill(0);
    zbuf.fill(99); dmap.fill(99);
    const W = cols * CW;
    let scale, midY;
    if (this.wide) {
      scale = 660.0 * rows / 72.0;
      midY = rows * CH * 640.0 / 1296.0;
    } else if (rows / cols > 0.95) {
      /* tall portrait (code off): same framing, grid-size relative */
      scale = 740.0 * cols / 90.0;
      midY = 960.0 * rows / 106.0;
    } else {
      scale = 660.0 * cols / 90.0;
      midY = 640.0 * rows / 72.0;
    }

    /* camera: clownfish lazy follow, minnows school centre, or the
       whole reef pulled back; user zoom multiplies each base */
    const f = sim.fish;
    let camX, camY, camZ, lead, zoom;
    if (cameraName === "minnows") {
      const c = sim.school.centre();
      camX = c[0]; camY = c[1]; camZ = c[2]; lead = 0; zoom = 1.0 * userZoom;
    } else if (cameraName === "full") {
      camX = 0; camY = -0.5; camZ = 0; lead = 0; zoom = 0.45 * userZoom;
    } else {
      const cam = sim.camera;
      camX = cam.x; camY = 0.62 * cam.y - 0.10; camZ = cam.z;
      lead = 0.11 * cam.lead; zoom = cam.zoom * userZoom;
    }
    scale *= zoom;
    const swing = ORBIT * (camX - PIVOT[0]);
    const tilt = -TILT * (camY - 0.15);
    const cs = Math.cos(swing), sn = Math.sin(swing);
    const ct = Math.cos(tilt), st = Math.sin(tilt);
    /* view rotation V = tilt-about-x after swing-about-y, as scalars:
       the stamp loops compose it with the fish pose once a frame
       instead of re-deriving it per point through closures */
    const v00 = cs, v01 = 0, v02 = sn;
    const v10 = st * sn, v11 = ct, v12 = -st * cs;
    const v20 = -ct * sn, v21 = st, v22 = ct * cs;
    const viewXYZ = (px, py, pz, out) => {
      const x = px - PIVOT[0], y = py - PIVOT[1], z = pz - PIVOT[2];
      out[0] = v00 * x + v02 * z + PIVOT[0];
      out[1] = v10 * x + v11 * y + v12 * z + PIVOT[1];
      out[2] = v20 * x + v21 * y + v22 * z + PIVOT[2];
      return out;
    };
    if (!this._centre3) this._centre3 = [0, 0, 0];
    const centre = viewXYZ(camX + lead, camY, camZ, this._centre3);
    const nearZ = viewXYZ(camX, camY, camZ, [0, 0, 0])[2];
    scale *= ((CAM_D + nearZ) / CAM_D) ** 0.85;
    const halfW = W / 2, scaleD = scale * CAM_D;
    const projOut = [0, 0, 0, 0];
    const projectScalar = (px, py, pz) => {
      const x = px - PIVOT[0], y = py - PIVOT[1], z = pz - PIVOT[2];
      const vx = v00 * x + v02 * z + PIVOT[0];
      const vy = v10 * x + v11 * y + v12 * z + PIVOT[1];
      const vz = v20 * x + v21 * y + v22 * z + PIVOT[2];
      const shrink = scaleD / (CAM_D + vz);
      projOut[0] = halfW + shrink * (vx - centre[0]);
      projOut[1] = midY - shrink * (vy - centre[1]);
      projOut[2] = shrink;
      projOut[3] = vz;
      return projOut;
    };

    /* water: far specks and near motes sliding with the camera */
    const slideX = camX * scale / CW, slideY = camY * scale / CH;
    for (const [dx, dy, dz] of WATER_DOTS.dots) {
      const r = Math.floor(((dy * rows + 0.18 * t * (0.5 + dz) +
        slideY * 0.3) % rows + rows) % rows);
      const c = Math.floor(((dx * cols + 0.25 * Math.sin(0.4 * t + dz * 9) -
        slideX * 0.3) % cols + cols) % cols);
      const k = 0.5 + 0.5 * dz, i = r * cols + c, i3 = i * 3;
      chars[i] = G_DOT;
      ink[i3] = 64 / 255 * k; ink[i3 + 1] = 84 / 255 * k;
      ink[i3 + 2] = 112 / 255 * k;
      dmap[i] = 4.0;
    }
    for (const [mx, my, mz, mw] of WATER_DOTS.motes) {
      const r = Math.floor(((my * rows - 0.3 * t * (0.4 + mz) +
        slideY * 0.55) % rows + rows) % rows);
      const c = Math.floor(((mx * cols + 0.8 * Math.sin(0.5 * t + mw * 20) -
        slideX * 0.55) % cols + cols) % cols);
      const tw = Math.sin(t * (1.0 + 2.0 * mz) + mw * 40);
      const k = 0.5 + 0.5 * clamp(tw + 0.4, 0, 1);
      const i = r * cols + c, i3 = i * 3;
      chars[i] = tw > 0.7 ? G_STAR : G_PLUS;
      ink[i3] = 70 / 255 * k; ink[i3 + 1] = 118 / 255 * k;
      ink[i3 + 2] = 160 / 255 * k;
      dmap[i] = 1.0;
    }

    /* sand: flat points, precomputed fade/ripple/phase constants */
    {
      const sandR = 168 / 255, sandG = 140 / 255, sandB = 98 / 255;
      const flat = SAND_FLAT.flat, glyphs = SAND_FLAT.glyph;
      const w3t = W3 * t, w2t = W2 * t;
      for (let pi = 0; pi < SAND_FLAT.n; pi += q.sandStride) {
        const o = pi * 8, px = flat[o];
        if (px - camX > 4.6 || camX - px > 4.6) continue;
        const py = flat[o + 1], pz = flat[o + 2];
        const qx = px - PIVOT[0], qy = py - PIVOT[1], qz = pz - PIVOT[2];
        const vz = v20 * qx + v21 * qy + v22 * qz + PIVOT[2];
        const shrink = scaleD / (CAM_D + vz);
        const sx = halfW + shrink *
          (v00 * qx + v02 * qz + PIVOT[0] - centre[0]);
        const sy = midY - shrink *
          (v10 * qx + v11 * qy + v12 * qz + PIVOT[1] - centre[1]);
        const c = Math.floor(sx / CW), r = Math.floor(sy / CH);
        if (c < 0 || c >= cols || r < 0 || r >= rows) continue;
        const net = Math.sin(flat[o + 5] +
            1.3 * Math.sin(flat[o + 6] + w3t)) *
          Math.sin(flat[o + 7] - w2t);
        const fade = flat[o + 3] *
          (1 + 1.1 * (net > 0 ? net * net : 0));
        const k = flat[o + 4] * fade;
        const i = r * cols + c, i3 = i * 3;
        chars[i] = glyphs[pi];
        ink[i3] = sandR * k; ink[i3 + 1] = sandG * k;
        ink[i3 + 2] = sandB * k;
        dmap[i] = flat[o + 2];
      }
    }

    /* coral */
    const stroke = (x0, y0, x1, y1, cr, cg, cb, z) => {
      const n = Math.floor(Math.max(Math.abs(x1 - x0) / CW,
        Math.abs(y1 - y0) / CH) * 1.6) + 2;
      const g = lineGlyph(x1 - x0, y1 - y0);
      for (let i = 0; i < n; i++) {
        const fr = n === 1 ? 0 : i / (n - 1);
        const c = Math.floor((x0 + (x1 - x0) * fr) / CW);
        const r = Math.floor((y0 + (y1 - y0) * fr) / CH);
        if (c < 0 || c >= cols || r < 0 || r >= rows) continue;
        const idx = r * cols + c, i3 = idx * 3;
        chars[idx] = g;
        ink[i3] = cr; ink[i3 + 1] = cg; ink[i3 + 2] = cb;
        dmap[idx] = z;
        owner[idx] = BACK;
      }
    };
    for (const [x, y, z, size, tone, seed] of CORALS) {
      const pr = projectScalar(x, y, z);
      const bx = pr[0], by = pr[1], shrink = pr[2];
      if (bx <= -300 || bx >= W + 300) continue;
      const toneK = clamp(0.75 - 0.12 * z, 0.3, 0.7);
      const colR = tone[0] * toneK, colG = tone[1] * toneK;
      const colB = tone[2] * toneK;
      const { twigs, buds } = coralShape(seed);
      const leanAmp = 0.06 * Math.sin(W1 * t + 0.7 * seed);
      const sz = size * shrink;
      for (const [x0, y0, x1, y1, level, lean0, lean1] of twigs) {
        const k = 0.55 + 0.1 * (5 - level);
        stroke(bx + sz * (x0 + leanAmp * lean0), by - sz * y0,
               bx + sz * (x1 + leanAmp * lean1), by - sz * y1,
               colR * k, colG * k, colB * k, z);
      }
      const budR = Math.min(colR * 1.5, 1), budG = Math.min(colG * 1.5, 1),
            budB = Math.min(colB * 1.5, 1);
      for (const [budX, budY, round, leanK] of buds) {
        const c = Math.floor((bx + sz * (budX + leanAmp * leanK)) / CW);
        const r = Math.floor((by - sz * budY) / CH);
        if (c < 0 || c >= cols || r < 0 || r >= rows) continue;
        const idx = r * cols + c, i3 = idx * 3;
        chars[idx] = round ? G_O : G_STAR;
        ink[i3] = budR; ink[i3 + 1] = budG; ink[i3 + 2] = budB;
        dmap[idx] = z;
        owner[idx] = BACK;
      }
    }

    /* the fish, posed. Pose rotation R = yaw after pitch; the stamp
       matrix M = V·R and its translation are composed ONCE, so each
       of the ~24k points is a handful of multiplies and a cell test
       instead of posed()+view()+project() closure calls. */
    if (!this._pose) this._pose = { place: [0, 0, 0], yaw: 0, pitch: 0 };
    const { place, yaw, pitch } = f.poseInto(this._pose);
    SWIM.effort = Math.min(0.5 + 1.25 * f.e, 2.0);
    SWIM.turn = clamp(0.11 * f.spin, -0.2, 0.2);
    SWIM.phase = f.phi; SWIM.hz = f.hz; SWIM.t = t;
    SWIM.brake = clamp(1.6 * f.slowing, 0, 0.7);
    const phase = SWIM.phase, hzK = TAU * Math.min(SWIM.hz, 1.0);
    /* a bent spine is no longer than a straight one */
    if (!this._reach) {
      this._reach = new Float32Array(76);
      this._swayAlong = new Float32Array(76);
      this._reachS = new Float32Array(132);
      this._swayS = new Float32Array(132);
    }
    const reach = this._reach, swayAlong = this._swayAlong;
    for (let i = 0; i < 76; i++) swayAlong[i] = sway(i / 75 * 1.5, t);
    reach[0] = 0;
    for (let i = 1; i < 76; i++) {
      const slope = (swayAlong[i] - swayAlong[i - 1]) / 0.02;
      reach[i] = reach[i - 1] + 0.02 / Math.sqrt(1 + slope * slope);
    }
    const reachAt = (sv) => {
      const fr = clamp(sv / 0.02, 0, 74.999);
      const i = Math.floor(fr);
      return reach[i] + (reach[i + 1] - reach[i]) * (fr - i);
    };
    const bodyEnd = reachAt(0.98) - 0.45;
    const reachS = this._reachS, swayS = this._swayS;
    for (let i = 0; i < 132; i++) {
      reachS[i] = reachAt(i / 131);
      swayS[i] = sway(i / 131, t);
    }
    const cYaw = Math.cos(yaw), sYaw = Math.sin(yaw);
    const cPitch = Math.cos(pitch), sPitch = Math.sin(pitch);
    /* R rows */
    const r00 = cYaw * cPitch, r01 = -cYaw * sPitch, r02 = sYaw;
    const r10 = sPitch, r11 = cPitch, r12 = 0;
    const r20 = -sYaw * cPitch, r21 = sYaw * sPitch, r22 = cYaw;
    /* M = V·R, T = V·(place - PIVOT) + PIVOT */
    const m00 = v00 * r00 + v02 * r20, m01 = v00 * r01 + v02 * r21,
          m02 = v00 * r02 + v02 * r22;
    const m10 = v10 * r00 + v11 * r10 + v12 * r20,
          m11 = v10 * r01 + v11 * r11 + v12 * r21,
          m12 = v10 * r02 + v12 * r22;
    const m20 = v20 * r00 + v21 * r10 + v22 * r20,
          m21 = v20 * r01 + v21 * r11 + v22 * r21,
          m22 = v20 * r02 + v22 * r22;
    const dpx = place[0] - PIVOT[0], dpy = place[1] - PIVOT[1],
          dpz = place[2] - PIVOT[2];
    const tX = v00 * dpx + v02 * dpz + PIVOT[0];
    const tY = v10 * dpx + v11 * dpy + v12 * dpz + PIVOT[1];
    const tZ = v20 * dpx + v21 * dpy + v22 * dpz + PIVOT[2];
    /* light in fish-local space: lit = n · (Rᵀ·LIGHT), same for glint */
    const llx = r00 * LIGHT[0] + r10 * LIGHT[1] + r20 * LIGHT[2];
    const lly = r01 * LIGHT[0] + r11 * LIGHT[1] + r21 * LIGHT[2];
    const llz = r02 * LIGHT[0] + r22 * LIGHT[2];
    const hlx = r00 * HALF_VEC[0] + r10 * HALF_VEC[1] + r20 * HALF_VEC[2];
    const hly = r01 * HALF_VEC[0] + r11 * HALF_VEC[1] + r21 * HALF_VEC[2];
    const hlz = r02 * HALF_VEC[0] + r22 * HALF_VEC[2];
    /* glint: face turned to us, a highlight slides over the flank */
    const facing = ease((-sYaw * cPitch - 0.35) / 0.45);
    const shineK = 0.25 + 0.75 * facing;
    const stride = q.stride;

    /* body: flat points, fully inline stamp */
    {
      const flat = BODY_FLAT.flat, kinds = BODY_FLAT.kind;
      for (let pi = 0; pi < BODY_FLAT.n; pi += stride) {
        const o = pi * 10, si = flat[o + 1] | 0;
        const lx = reachS[si] - 0.45, ly = flat[o + 2];
        const lz = flat[o + 3] + swayS[si];
        const vz = m20 * lx + m21 * ly + m22 * lz + tZ;
        const shrink = scaleD / (CAM_D + vz);
        const sx = halfW + shrink *
          (m00 * lx + m01 * ly + m02 * lz + tX - centre[0]);
        const sy = midY - shrink *
          (m10 * lx + m11 * ly + m12 * lz + tY - centre[1]);
        const c = Math.floor(sx / CW), r = Math.floor(sy / CH);
        if (c < 0 || c >= cols || r < 0 || r >= rows) continue;
        const i = r * cols + c;
        if (vz >= zbuf[i]) continue;
        const nx = flat[o + 4], ny = flat[o + 5], nz = flat[o + 6];
        let lit = nx * llx + ny * lly + nz * llz;
        lit = lit < 0 ? 0 : lit > 1 ? 1 : lit;
        let spec = nx * hlx + ny * hly + nz * hlz;
        spec = spec < 0 ? 0 : spec > 1 ? 1 : spec;
        const s2 = spec * spec, s4 = s2 * s2;
        const shine = s4 * s4 * s4 * s2 * shineK;   /* spec^14 */
        const kind = kinds[pi];
        let lum, toneK, shineAdd;
        if (kind === 2) { lum = 0.42; toneK = 1.0; shineAdd = 0; }
        else if (kind === 1) {
          lum = 0.86 + 0.14 * lit; toneK = 0.82 + 0.18 * lit;
          shineAdd = 0.75 * shine;
        } else {
          lum = 0.66 + 0.3 * lit; toneK = 0.42 + 0.58 * lit;
          shineAdd = 0.75 * shine;
        }
        lum += 0.3 * shine;
        if (lum > 1) lum = 1;
        const rampIdx = Math.floor((1 - lum) ** 1.3 * (RAMP.length - 1));
        chars[i] = RAMP_G[rampIdx < 0 ? 0 :
          rampIdx > RAMP.length - 1 ? RAMP.length - 1 : rampIdx];
        const i3 = i * 3;
        let cr = flat[o + 7] * toneK + shineAdd;
        let cg = flat[o + 8] * toneK + shineAdd;
        let cb = flat[o + 9] * toneK + shineAdd;
        ink[i3] = cr > 1 ? 1 : cr;
        ink[i3 + 1] = cg > 1 ? 1 : cg;
        ink[i3 + 2] = cb > 1 ? 1 : cb;
        owner[i] = FISH;
        zbuf[i] = vz;
        dmap[i] = vz;
      }
    }

    /* scalar stamp through M for fins and eyes (ray = line glyph
       from p towards q, like the fin sheets) */
    const stampM = (px, py, pz, qx, qy, qz, cr, cg, cb, lum, kind,
                    isRay) => {
      const lx = px > TAIL_ROOT ? bodyEnd + px - TAIL_ROOT
                                : reachAt(px + 0.45) - 0.45;
      const vz = m20 * lx + m21 * py + m22 * pz + tZ;
      const shrink = scaleD / (CAM_D + vz);
      const sx = halfW + shrink *
        (m00 * lx + m01 * py + m02 * pz + tX - centre[0]);
      const sy = midY - shrink *
        (m10 * lx + m11 * py + m12 * pz + tY - centre[1]);
      const c = Math.floor(sx / CW), r = Math.floor(sy / CH);
      if (c < 0 || c >= cols || r < 0 || r >= rows) return;
      const i = r * cols + c;
      if (vz >= zbuf[i]) return;
      let g;
      if (isRay) {
        const lqx = qx > TAIL_ROOT ? bodyEnd + qx - TAIL_ROOT
                                   : reachAt(qx + 0.45) - 0.45;
        const qvz = m20 * lqx + m21 * qy + m22 * qz + tZ;
        const qshrink = scaleD / (CAM_D + qvz);
        const qsx = halfW + qshrink *
          (m00 * lqx + m01 * qy + m02 * qz + tX - centre[0]);
        const qsy = midY - qshrink *
          (m10 * lqx + m11 * qy + m12 * qz + tY - centre[1]);
        g = lineGlyph(qsx - sx, qsy - sy);
      } else {
        const rampIdx = Math.floor((1 - lum) ** 1.3 * (RAMP.length - 1));
        g = RAMP_G[rampIdx < 0 ? 0 :
          rampIdx > RAMP.length - 1 ? RAMP.length - 1 : rampIdx];
      }
      chars[i] = g;
      const i3 = i * 3;
      ink[i3] = cr; ink[i3 + 1] = cg; ink[i3 + 2] = cb;
      owner[i] = kind;
      zbuf[i] = vz;
      dmap[i] = vz;
    };

    /* tail walk: the fin blade bends with the wave, does not stretch */
    if (!this._tailFar) {
      this._tailFar = new Float32Array(46);
      this._tailSide = new Float32Array(46);
      this._tailSway = new Float32Array(46);
      this._tailWalk = { far: this._tailFar, side: this._tailSide };
    }
    const tailWalk = this._tailWalk, tailSwayArr = this._tailSway;
    for (let j = 0; j < 46; j++)
      tailSwayArr[j] = sway(0.98 + 0.31 * (j / 45), t - 0.12 * (j / 45));
    tailWalk.far[0] = 0; tailWalk.side[0] = 0;
    for (let j = 1; j < 46; j++) {
      const out = j / 45;
      const slope = (tailSwayArr[j] - tailSwayArr[j - 1]) /
        (0.31 / 45) * (1 + 0.3 * out);
      const turn = clamp(Math.atan(slope), -0.95, 0.95);
      tailWalk.far[j] = tailWalk.far[j - 1] + Math.cos(turn) / 45;
      tailWalk.side[j] = tailWalk.side[j - 1] + Math.sin(turn) / 45;
    }
    const tailSway = sway(0.98, t);
    const finP = [0, 0, 0], finQ = [0, 0, 0];
    for (let pi = 0; pi < FIN_PTS.length; pi += stride) {
      const pt = FIN_PTS[pi];
      finPoint(pt, t, tailWalk, tailSway, phase, hzK, finP, finQ);
      stampM(finP[0], finP[1], finP[2], finQ[0], finQ[1], finQ[2],
        pt.col[0], pt.col[1], pt.col[2], pt.lum, FIN, true);
    }
    const eyeStride = stride > 2 ? 2 : 1;
    for (let pi = 0; pi < EYE_PTS.length; pi += eyeStride) {
      const pt = EYE_PTS[pi];
      stampM(pt.s - 0.45, pt.y, pt.z + swayAt(pt, phase, hzK) - 0.004,
        0, 0, 0, pt.col[0], pt.col[1], pt.col[2], pt.lum, FISH, false);
    }

    /* rocks + anemone foot: static world points through V only */
    {
      const flat = ROCK_FLAT.flat;
      const tvX = PIVOT[0] - (v00 * PIVOT[0] + v02 * PIVOT[2]);
      const tvY = PIVOT[1] -
        (v10 * PIVOT[0] + v11 * PIVOT[1] + v12 * PIVOT[2]);
      const tvZ = PIVOT[2] -
        (v20 * PIVOT[0] + v21 * PIVOT[1] + v22 * PIVOT[2]);
      for (let pi = 0; pi < ROCK_FLAT.n; pi += stride) {
        const o = pi * 7;
        const px = flat[o], py = flat[o + 1], pz = flat[o + 2];
        const vz = v20 * px + v21 * py + v22 * pz + tvZ;
        const shrink = scaleD / (CAM_D + vz);
        const sx = halfW + shrink *
          (v00 * px + v02 * pz + tvX - centre[0]);
        const sy = midY - shrink *
          (v10 * px + v11 * py + v12 * pz + tvY - centre[1]);
        const c = Math.floor(sx / CW), r = Math.floor(sy / CH);
        if (c < 0 || c >= cols || r < 0 || r >= rows) continue;
        const i = r * cols + c;
        if (vz >= zbuf[i]) continue;
        const lumIdx = Math.floor(flat[o + 6] * ROCK_G.length);
        chars[i] = ROCK_G[lumIdx < 0 ? 0 :
          lumIdx > ROCK_G.length - 1 ? ROCK_G.length - 1 : lumIdx];
        const i3 = i * 3;
        ink[i3] = flat[o + 3]; ink[i3 + 1] = flat[o + 4];
        ink[i3 + 2] = flat[o + 5];
        owner[i] = BACK;
        zbuf[i] = vz;
        dmap[i] = vz;
      }
    }

    /* outline: where the flank meets water, a soft broken edge.
       One pass: applying the edge glyph cannot change the owner
       tests, so the old two-pass edge buffer is gone. The break
       roll is an integer hash of (cell, 3 Hz tick), not a fresh
       seeded RNG walked over every cell. */
    {
      const seed = Math.floor(t * 3) + 1;
      const seedMix = Math.imul(seed, 40503);
      for (let r = 0; r < rows; r++) {
        const rowBase = r * cols;
        for (let c = 0; c < cols; c++) {
          const i = rowBase + c;
          if (owner[i] !== FISH) continue;
          const up = r === 0 || owner[i - cols] !== FISH;
          const down = r === rows - 1 || owner[i + cols] !== FISH;
          const left = c === 0 || owner[i - 1] !== FISH;
          const right = c === cols - 1 || owner[i + 1] !== FISH;
          let edge = -1;
          if (up) edge = G_DASH;
          if (down) edge = G_UNDER;
          if (left) edge = G_LPAREN;
          if (left && up) edge = G_SLASH;
          if (left && down) edge = G_BACKSLASH;
          if (right && up) edge = G_BACKSLASH;
          if (right && down) edge = G_SLASH;
          if (edge < 0) continue;
          const roll = (Math.imul(i, 2654435761) ^ seedMix) >>> 0;
          if (roll <= 0.12 * 4294967296) continue;
          if ((r > 0 && owner[i - cols] === FIN) ||
              (r < rows - 1 && owner[i + cols] === FIN) ||
              (c > 0 && owner[i - 1] === FIN) ||
              (c < cols - 1 && owner[i + 1] === FIN)) continue;
          chars[i] = edge;
          const i3 = i * 3;
          ink[i3] = ink[i3] * 0.78 + 0.1;
          ink[i3 + 1] = ink[i3 + 1] * 0.78 + 0.1;
          ink[i3 + 2] = ink[i3 + 2] * 0.78 + 0.1;
        }
      }
    }

    /* anemone arms: soft tubes, bright broken rim, pale tips.
       Per-sample constants (tipness, thickness, tone bases) are
       tabled per sample count; arm order is an insertion sort on a
       reused array (nearly sorted frame to frame). */
    {
      const anem = sim.anemone;
      const SAMPLES = q.anem;
      if (!this._anemTables) this._anemTables = new Map();
      let tab = this._anemTables.get(SAMPLES);
      if (!tab) {
        tab = { u: new Float32Array(SAMPLES),
          tip: new Float32Array(SAMPLES),
          thick: new Float32Array(SAMPLES),
          baseR: new Float32Array(SAMPLES),
          baseG: new Float32Array(SAMPLES),
          baseB: new Float32Array(SAMPLES),
          tip2: new Float32Array(SAMPLES),
          shineTip: new Float32Array(SAMPLES) };
        for (let sIdx = 0; sIdx < SAMPLES; sIdx++) {
          const u = sIdx / (SAMPLES - 1);
          const tipness = ease((u - 0.30) / 0.62);
          const cap = Math.sqrt(clamp(1 - ((u - 0.90) / 0.10) ** 2, 0, 1));
          tab.u[sIdx] = u;
          tab.tip[sIdx] = tipness;
          tab.thick[sIdx] = u > 0.90 ? (ARM_R + 0.006) * cap + 0.004
            : ARM_R + 0.008 - 0.014 * u +
              0.012 * Math.exp(-(((u - 0.86) / 0.08) ** 2));
          tab.baseR[sIdx] = STEM[0] * (1 - tipness) + TIP[0] * tipness;
          tab.baseG[sIdx] = STEM[1] * (1 - tipness) + TIP[1] * tipness;
          tab.baseB[sIdx] = STEM[2] * (1 - tipness) + TIP[2] * tipness;
          tab.tip2[sIdx] = tipness * tipness;
          tab.shineTip[sIdx] = 0.25 + 0.75 * tipness;
        }
        this._anemTables.set(SAMPLES, tab);
      }
      if (!this._armOrder) {
        this._armOrder = new Int32Array(ARMS);
        this._armZ = new Float32Array(ARMS);
        for (let i = 0; i < ARMS; i++) this._armOrder[i] = i;
      }
      const order = this._armOrder, armZ = this._armZ;
      for (let i = 0; i < ARMS; i++)
        armZ[i] = anem.x[(i * NODES + 7) * 3 + 2];
      for (let i = 1; i < ARMS; i++) {
        const idx = order[i], z = armZ[idx];
        let j = i - 1;
        while (j >= 0 && armZ[order[j]] < z) {
          order[j + 1] = order[j]; j--;
        }
        order[j + 1] = idx;
      }
      const ax = anem.x, aglow = anem.glow;
      for (let oi = 0; oi < ARMS; oi++) {
        const i = order[oi];
        const depth = clamp(1.1 - 0.7 * anem.back[i], 0.30, 1.0);
        const shineDepth = 0.55 + 0.45 * depth;
        for (let sIdx = 0; sIdx < SAMPLES; sIdx++) {
          const u = tab.u[sIdx];
          const fine = u * (NODES - 1);
          const j0 = Math.min(Math.floor(fine), NODES - 2);
          const fr = fine - j0, fr1 = 1 - fr;
          const o0 = (i * NODES + j0) * 3, o1 = o0 + 3;
          const px = ax[o0] * fr1 + ax[o1] * fr;
          const py = ax[o0 + 1] * fr1 + ax[o1 + 1] * fr;
          const pz = ax[o0 + 2] * fr1 + ax[o1 + 2] * fr;
          const glow = aglow[i * NODES + j0] * fr1 +
            aglow[i * NODES + j0 + 1] * fr;
          const qx = px - PIVOT[0], qy = py - PIVOT[1],
                qz = pz - PIVOT[2];
          const vz = v20 * qx + v21 * qy + v22 * qz + PIVOT[2];
          const shrink = scaleD / (CAM_D + vz);
          const sx = halfW + shrink *
            (v00 * qx + v02 * qz + PIVOT[0] - centre[0]);
          const sy = midY - shrink *
            (v10 * qx + v11 * qy + v12 * qz + PIVOT[1] - centre[1]);
          const rad = Math.max(tab.thick[sIdx] * shrink, 1);
          const c0 = Math.max(0, Math.floor((sx - rad) / CW));
          const c1 = Math.min(cols - 1, Math.floor((sx + rad) / CW));
          const r0 = Math.max(0, Math.floor((sy - rad) / CH));
          const r1 = Math.min(rows - 1, Math.floor((sy + rad) / CH));
          const tipness = tab.tip[sIdx], tip2 = tab.tip2[sIdx];
          const toneR = tab.baseR[sIdx] * depth;
          const toneG = tab.baseG[sIdx] * depth;
          const toneB = tab.baseB[sIdx] * depth;
          const shine = glow * shineDepth * tab.shineTip[sIdx];
          const broken = ANEM_BROKEN[i * 18 + sIdx];
          const valueBase = 0.14 + 0.42 * tip2 + 0.25 * shine;
          const invRad = 1 / rad, invRad2 = invRad * invRad;
          for (let r = r0; r <= r1; r++) {
            const oy = (r + 0.5) * CH - sy;
            const rowBase = r * cols;
            for (let c = c0; c <= c1; c++) {
              const ox = (c + 0.5) * CW - sx;
              const d2 = (ox * ox + oy * oy) * invRad2;
              if (d2 >= 1.0) continue;
              const idx = rowBase + c;
              if (vz >= zbuf[idx]) continue;
              let lit = 0.5 - 0.5 * (ox * 0.8 + oy * 0.6) * invRad;
              lit = lit < 0 ? 0 : lit > 1 ? 1 : lit;
              const rim = d2 > 0.49;
              let g, k;
              if (rim) {
                g = lineGlyph(-oy, ox);
                k = (0.50 + 0.38 * lit + 0.22 * tipness) *
                  (broken ? 1.0 : 0.45);
              } else {
                const value = valueBase + 0.24 * lit;
                const fillIdx = Math.floor(value * 1.25 * FILL_G.length);
                g = FILL_G[fillIdx < 0 ? 0 :
                  fillIdx > FILL_G.length - 1 ? FILL_G.length - 1 : fillIdx];
                k = 0.16 + 0.26 * lit + 0.5 * tip2;
              }
              const shineK2 = shine * (rim ? 0.62 : 0.34);
              chars[idx] = g;
              const i3 = idx * 3;
              let cr = toneR * k + GLOW_INK[0] * shineK2;
              let cg = toneG * k + GLOW_INK[1] * shineK2;
              let cb = toneB * k + GLOW_INK[2] * shineK2;
              ink[i3] = cr > 1 ? 1 : cr;
              ink[i3 + 1] = cg > 1 ? 1 : cg;
              ink[i3 + 2] = cb > 1 ? 1 : cb;
              zbuf[idx] = vz;
              dmap[idx] = vz;
            }
          }
        }
      }
    }

    /* plankton motes + wake sparks, only in open water. Motes are
       bucket-sorted by glow (dimmest first claims the cell, as
       before) into a reused array — no map+sort allocation. */
    {
      const anem = sim.anemone;
      const eaten = sim.school.plankton_eaten;
      const drawMote = (px, py, pz, glow) => {
        const pr = projectScalar(px, py, pz);
        const c = Math.floor(pr[0] / CW), r = Math.floor(pr[1] / CH);
        if (c < 0 || c >= cols || r < 0 || r >= rows) return;
        const i = r * cols + c;
        if (zbuf[i] < 99) return;
        const boost = 0.5 * clamp(glow - 0.5, 0, 1);
        const k = 0.16 + 0.84 * glow;
        chars[i] = glow > 0.55 ? G_STAR : glow > 0.18 ? G_PLUS : G_DOT;
        const i3 = i * 3;
        let cr = MOTE_INK[0] * k + boost;
        let cg = MOTE_INK[1] * k + boost;
        let cb = MOTE_INK[2] * k + boost;
        ink[i3] = cr > 1 ? 1 : cr;
        ink[i3 + 1] = cg > 1 ? 1 : cg;
        ink[i3 + 2] = cb > 1 ? 1 : cb;
        dmap[i] = pr[3];
        if (glow > 0.6) {
          const dk = 0.5 * glow;
          for (let dc = -1; dc <= 1; dc += 2) {
            const cc = c + dc;
            if (cc < 0 || cc >= cols) continue;
            const ii = r * cols + cc;
            if (chars[ii] !== 0) continue;
            chars[ii] = G_DASH;
            const ii3 = ii * 3;
            ink[ii3] = MOTE_INK[0] * dk;
            ink[ii3 + 1] = MOTE_INK[1] * dk;
            ink[ii3 + 2] = MOTE_INK[2] * dk;
            dmap[ii] = pr[3];
          }
        }
      };
      if (!this._moteOrder) {
        this._moteOrder = new Int32Array(MOTES.length);
        this._moteCounts = new Int32Array(16);
      }
      const counts = this._moteCounts; counts.fill(0);
      const litArr = anem.lit;
      for (let idx = 0; idx < MOTES.length; idx++) {
        const b = litArr[idx] * 16 | 0;
        counts[b > 15 ? 15 : b]++;
      }
      let sum = 0;
      for (let b = 0; b < 16; b++) {
        const n = counts[b]; counts[b] = sum; sum += n;
      }
      const moteOrder = this._moteOrder;
      for (let idx = 0; idx < MOTES.length; idx++) {
        const b = litArr[idx] * 16 | 0;
        moteOrder[counts[b > 15 ? 15 : b]++] = idx;
      }
      const off = anem.off, w2t = W2 * t;
      for (let oi = 0; oi < MOTES.length; oi++) {
        const idx = moteOrder[oi];
        if (idx % q.moteStride !== 0) continue;
        if (eaten.has(idx)) continue;
        const m = MOTES[idx], oo = idx * 3;
        drawMote(
          m[0] + off[oo] + 0.03 * Math.sin(w2t + m[2] * 9.0),
          m[1] + off[oo + 1] + 0.03 * Math.sin(w2t + m[1] * 9.0),
          m[2] + off[oo + 2] + 0.03 * Math.sin(w2t + m[0] * 9.0),
          litArr[idx]);
      }
      for (let k = 0; k < WAKE; k++) {
        const age = (anem.now - anem.born[k]) / WAKE_LIFE;
        if (age < 0 || age >= 1) continue;
        const glow = (1 - age) ** 1.4 *
          (0.75 + 0.25 * Math.sin(40 * age + k));
        drawMote(anem.wake[k * 3], anem.wake[k * 3 + 1],
                 anem.wake[k * 3 + 2], glow);
      }
    }

    /* light shafts: beam geometry once per frame (was three sin()
       per beam per row), exp() from the table, one apply pass */
    if (q.shaft) {
      if (!this._lit || this._lit.length !== cols * rows)
        this._lit = new Float32Array(cols * rows);
      const lit = this._lit;
      lit.fill(0);
      const beamFoot = [0, 0, 0, 0, 0, 0], beamWide = [0, 0, 0, 0, 0, 0],
            beamAmp = [0, 0, 0, 0, 0, 0];
      for (let k = 0; k < BEAMS.length; k++) {
        beamFoot[k] = halfW + 0.85 * scale *
          (BEAMS[k] + 0.22 * Math.sin(W1 * t + 1.7 * k) -
           (camX + lead + 1.6 * swing));
        beamWide[k] = 60 + 22 * Math.sin(W2 * t + 2.3 * k);
        beamAmp[k] = 0.65 + 0.35 * Math.sin(W3 * t + 1.1 * k);
      }
      const rowsCH = rows * CH;
      for (let r = 0; r < rows; r++) {
        const cy = (r + 0.5) * CH;
        const depthK = clamp(1.15 - 0.55 * cy / rowsCH, 0.3, 1);
        const rowBase = r * cols;
        for (let k = 0; k < BEAMS.length; k++) {
          const lean = beamFoot[k] - 0.30 * (cy - midY);
          const wide = beamWide[k];
          const amp = beamAmp[k] * depthK;
          const c0 = Math.max(0, Math.floor((lean - wide * 2.2) / CW));
          const c1 = Math.min(cols - 1, Math.floor((lean + wide * 2.2) / CW));
          const idxScale = 511 / (2.2 * wide);
          for (let c = c0; c <= c1; c++) {
            const dx = (c + 0.5) * CW - lean;
            const ti = Math.abs(dx) * idxScale | 0;
            lit[rowBase + c] += amp * EXP_NEG_SQ[ti > 511 ? 511 : ti];
          }
        }
      }
      for (let i = 0; i < cols * rows; i++) {
        const li = lit[i];
        if (chars[i] === 0) {
          if (li > 0.30) {
            const r = Math.floor(i / cols), c = i - r * cols;
            if ((r * 2 + c) % 5 === 0) {
              chars[i] = G_SLASH;
              const i3 = i * 3;
              ink[i3] = 46 / 255 * li;
              ink[i3 + 1] = 84 / 255 * li;
              ink[i3 + 2] = 108 / 255 * li;
              dmap[i] = 4.0;
            }
          }
          continue;
        }
        if (li === 0) continue;
        const k = 1 + 0.42 * li, i3 = i * 3;
        let cr = ink[i3] * k, cg = ink[i3 + 1] * k, cb = ink[i3 + 2] * k;
        ink[i3] = cr > 1 ? 1 : cr;
        ink[i3 + 1] = cg > 1 ? 1 : cg;
        ink[i3 + 2] = cb > 1 ? 1 : cb;
      }
    }

    /* the morsel + crumbs */
    {
      const putPrey = (px, py, pz, glyph, tone) => {
        const pr = projectScalar(px, py, pz);
        const c = Math.floor(pr[0] / CW), r = Math.floor(pr[1] / CH);
        if (c >= 0 && c < cols && r >= 0 && r < rows &&
            zbuf[r * cols + c] > pr[3] - 0.05) {
          const i = r * cols + c, i3 = i * 3;
          chars[i] = glyph;
          let cr = PREY_INK[0] * tone, cg = PREY_INK[1] * tone,
              cb = PREY_INK[2] * tone;
          ink[i3] = cr > 1 ? 1 : cr;
          ink[i3 + 1] = cg > 1 ? 1 : cg;
          ink[i3 + 2] = cb > 1 ? 1 : cb;
          dmap[i] = pr[3];
        }
        return [c, r, pr[3]];
      };
      if (sim.morsel) {
        const m = sim.morsel;
        const tone = clamp(m.age / 0.8, 0, 1) * (0.85 + 0.15 * Math.sin(9.0 * t));
        const [c, r, vz] = putPrey(m.pos[0], m.pos[1], m.pos[2],
          glyphId("@"), 1.3 * tone);
        const flick = Math.floor(t * 5) % 2;
        const glint = f.mode === "hunt" ? 1.0 : 0.0;
        const bodyCells = [[-1, 0, "8", 1.0], [1, 0, "8", 1.0],
          [-2, 0, "~-"[flick], 0.7], [2, 0, "-~"[flick], 0.7],
          [0, -1, "o", 0.8], [0, 1, "o", 0.6]];
        const rays = [[-1, -1, "\\", 1.0], [1, -1, "/", 1.0],
          [-1, 1, "/", 1.0], [1, 1, "\\", 1.0], [0, -2, "|", 0.9],
          [0, 2, "|", 0.9], [-3, 0, "-", 0.9], [3, 0, "-", 0.9]];
        const paintCells = (cells, isBody) => {
          for (const [dc, dr, glyph, dim] of cells) {
            const shine = isBody ? dim * tone * (1 + glint)
                                 : dim * glint;
            const cc = c + dc, rr = r + dr;
            if (cc < 0 || cc >= cols || rr < 0 || rr >= rows) continue;
            const i = rr * cols + cc;
            if (zbuf[i] <= vz - 0.05) continue;
            chars[i] = glyphId(glyph);
            const i3 = i * 3, add = 0.5 * glint;
            let cr = PREY_INK[0] * shine + add;
            let cg = PREY_INK[1] * shine + add;
            let cb = PREY_INK[2] * shine + add;
            ink[i3] = cr > 1 ? 1 : cr;
            ink[i3 + 1] = cg > 1 ? 1 : cg;
            ink[i3 + 2] = cb > 1 ? 1 : cb;
            dmap[i] = vz;
          }
        };
        paintCells(bodyCells, true);
        if (glint > 0) paintCells(rays, false);
      }
      if (sim.morsel_eaten) {
        const since = t - sim.morsel_eaten.t;
        if (since >= 0 && since < 0.7) {
          const ep = sim.morsel_eaten.pos;
          const reachCrumb = 0.16 * since ** 0.6;
          for (let k = 0; k < 6; k++) {
            putPrey(ep[0] + Math.cos(2.4 * k) * reachCrumb,
              ep[1] + (Math.sin(2.4 * k) - 0.3) * reachCrumb,
              ep[2] + 0.4 * Math.sin(1.3 * k) * reachCrumb,
              G_DOT, 0.9 * (1 - since / 0.7));
          }
        }
      }
    }

    /* the minnow school, drawn into the same grid. The body line is
       interpolated in screen space between the projected tail and
       nose (was a full 3D projection per segment point). */
    {
      if (!this._mzbuf || this._mzbuf.length !== cols * rows)
        this._mzbuf = new Float32Array(cols * rows);
      const mzbuf = this._mzbuf.fill(99);
      if (!this._fishSorted) this._fishSorted = [];
      const fishSorted = this._fishSorted;
      fishSorted.length = 0;
      for (const mf of sim.school.fish) fishSorted.push(mf);
      fishSorted.sort((a2, b2) => b2.p[2] - a2.p[2]);
      for (const mf of fishSorted) {
        const dirX = Math.cos(mf.a) * 0.14, dirY = Math.sin(mf.th) * 0.14;
        const dirZ = Math.sin(mf.a) * 0.14;
        let pr = projectScalar(mf.p[0] - dirX, mf.p[1] - dirY,
                               mf.p[2] - dirZ);
        const tx = pr[0], ty = pr[1];
        pr = projectScalar(mf.p[0] + dirX, mf.p[1] + dirY,
                           mf.p[2] + dirZ);
        const nx = pr[0], ny = pr[1];
        const n = Math.max(7, Math.floor(Math.hypot(nx - tx, ny - ty) / 9));
        const facingRight = nx - tx >= 0;
        const z = projectScalar(mf.p[0], mf.p[1], mf.p[2])[3];
        /* depth tone: far minnows darker and softer (per fish, not
           per segment) */
        const soft = clamp((z - DEPTH_NEAR) / (DEPTH_FAR - DEPTH_NEAR), 0, 1);
        const toneK = 1 - DEPTH_DARK * soft;
        const wR = MINNOW_WHITE[0] * toneK, wG = MINNOW_WHITE[1] * toneK,
              wB = MINNOW_WHITE[2] * toneK;
        const bR = MINNOW_BLACK[0] * toneK, bG = MINNOW_BLACK[1] * toneK,
              bB = MINNOW_BLACK[2] * toneK;
        const soften = soft > 0.5;
        const gTail = soften ? SOFT_G[facingRight ? G_LT : G_GT]
                             : (facingRight ? G_LT : G_GT);
        const gNose = soften ? SOFT_G[facingRight ? G_GT : G_LT]
                             : (facingRight ? G_GT : G_LT);
        const gEye = soften ? SOFT_G[G_O] : G_O;
        const gEq = soften ? SOFT_G[G_EQ] : G_EQ;
        for (let i = 0; i <= n; i++) {
          const fr = i / n;
          const c = Math.floor((tx + (nx - tx) * fr) / CW);
          const r = Math.floor((ty + (ny - ty) * fr) / CH);
          let g, cr, cg, cb;
          if (fr < 0.08) { g = gTail; cr = bR; cg = bG; cb = bB; }
          else if (fr > 0.92) { g = gNose; cr = wR; cg = wG; cb = wB; }
          else if (fr > 0.75 && fr < 0.88) {
            g = gEye; cr = bR; cg = bG; cb = bB;
          } else if (i % 2 === 0) { g = gEq; cr = wR; cg = wG; cb = wB; }
          else { g = gEq; cr = bR; cg = bG; cb = bB; }
          for (let rr = r; rr <= r + 1; rr++) {
            if (c < 0 || c >= cols || rr < 0 || rr >= rows) continue;
            const idx = rr * cols + c;
            if (z >= mzbuf[idx]) continue;
            if (!BG_GLYPHS[chars[idx]]) continue;
            chars[idx] = g;
            const i3 = idx * 3;
            ink[i3] = cr; ink[i3 + 1] = cg; ink[i3 + 2] = cb;
            mzbuf[idx] = z;
            dmap[idx] = z;
          }
        }
      }
    }

    /* depth: far things lose light and their letters soften.
       charsCount rides along in the same pass. */
    let charsCount = 0, topCount = 0;
    const topCells = Math.min(4, rows) * cols;
    for (let i = 0; i < cols * rows; i++) {
      if (!chars[i]) continue;
      charsCount++;
      if (i < topCells) topCount++;
      /* reference: rock/coral background stays quiet grey behind
         the fish, never bright blobs competing with him */
      if (owner[i] === BACK) {
        const i3b = i * 3;
        ink[i3b] *= 0.55; ink[i3b + 1] *= 0.55; ink[i3b + 2] *= 0.55;
      }
      const soft = (dmap[i] - DEPTH_NEAR) / (DEPTH_FAR - DEPTH_NEAR);
      if (soft <= 0) continue;
      const k = 1.0 - DEPTH_DARK * (soft > 1 ? 1 : soft);
      const i3 = i * 3;
      ink[i3] *= k; ink[i3 + 1] *= k; ink[i3 + 2] *= k;
      if (soft > 0.5) chars[i] = SOFT_G[chars[i]];
    }

    /* HUD: memory, vision, choice, reef. The strings (and the
       vision/state walks behind them) refresh at 5 Hz; the rows
       themselves are rewritten from cache every frame. */
    if (!this._hud || t - this._hud.t > 0.2 || t < this._hud.t) {
      const fav = sim.life.favoriteRest();
      const favTxt = fav ? fav.map((x) => x.toFixed(1)).join(", ")
                         : "none yet";
      const vis = sim.vision();
      const dist = vis.sees_dist !== null
        ? `${vis.sees_dist.toFixed(1)}m` : "";
      const reefState = sim.state();
      this._hud = {
        t,
        state: reefState,
        lines: [
          `memories ${sim.life.count}  |  age ${fmtAge(sim.life.ageNow(t))}  |  favourite rest ${favTxt}`,
          `sees ${vis.sees} ${dist}  |  cogs ${vis.cogs}`,
          `chose ${f.choice}` + (f.choice_why ? ` - ${f.choice_why}` : ""),
          `reef: clownfish ${reefState.clownfish_mode} | minnows ${reefState.school.mode} ` +
            `${reefState.school.spread_rms.toFixed(2)}m | pings ` +
            `${reefState.school.piece_pings}/${reefState.school.piece_needed}`,
        ],
        cols: [rgb(120, 132, 150), rgb(110, 180, 190),
               rgb(220, 180, 90), REEF_HUD],
      };
    }
    /* reference frame: HUD rows always at the top of the scene */
    if (true)
      for (let r = 0; r < 4 && r < rows; r++)
        this.textRow(r, this._hud.lines[r], this._hud.cols[r]);
    let topAfter = 0;
    for (let i = 0; i < topCells; i++) if (chars[i]) topAfter++;
    charsCount += topAfter - topCount;
    return { charsCount, state: this._hud.state, zoomEff: zoom };
  }
}

/* ---- the glass renderer ----------------------------------------------
   Featherweight, like the native shell: ONE WebGL glyph-atlas draw
   for every lit cell (instanced quads, colour per cell), glow from
   the same instances drawn grown + additive — no canvas filter blur,
   no per-cell fillText, no full-screen resample of a glyph layer.
   Cells land on integer device pixels at 100% so letters stay crisp
   instead of crawling. Canvas2D dirty-cell paint remains as the
   fallback where WebGL2 is unavailable, also filter-free: glow is
   the quarter-size layer scaled back up (bilinear does the blur).
   The fps counter is measured from real animation frames. */
const scene = document.getElementById("scene");
const forceCanvas = new URLSearchParams(location.search)
  .get("renderer") === "canvas";
const gl = !forceCanvas && window.WebGL2RenderingContext
  ? scene.getContext("webgl2", { alpha: true, antialias: false,
      depth: false, stencil: false, powerPreference: "low-power",
      preserveDrawingBuffer: true })
  : null;
const ctx = gl ? null : scene.getContext("2d",
  { willReadFrequently: false, desynchronized: true });

/* glyph atlas: every printable glyph once, white, supersampled;
   mipmaps keep zoomed-out letters clean instead of shimmering */
const ATLAS_COLS = 16, ATLAS_ROWS = 6, ATLAS_CW = 12, ATLAS_CH = 18;
const ATLAS_PAD_X = 0, ATLAS_PAD_Y = 0; /* native atlas has no pad */
let glProg = null, glAtlas = null, glInstBuf = null, glVao = null;
const glUniforms = {};
let instData = new Float32Array(4096 * 7);
let glowData = new Float32Array(4096 * 7);
/* exact native bitmap atlas (DejaVu Sans Mono Bold 12x18, same
   bytes as native-shell glyph_atlas.h): browser letters ARE the
   native letters, no font-metric drift between platforms */
const NATIVE_ATLAS_B64 =
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAHj/gAAAAAAAAAAAAHj/gAAAAAAAAAAAAHj/gAAAAAAAAAAAAHj/gAAAAAAAAAAAAHj/gAAAAAAAAAAAAHD/eAAAAAAA" +
  "AAAAAFn/YQAAAAAAAAAAAED/SwAAAAAAAAAAAAAAAAAAAAAAAAAAAHj/gAAAAAAAAAAAAHj/gAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABQ/5AA" +
  "kP9QAAAAAABQ/5AAkP9QAAAAAABQ/5AAkP9QAAAAAABQ/5AAkP9QAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAJL+EHb/LQAAAAAA" +
  "AMzTALDvAgAAAAAAC/uZAOq1AAAAACT//////////wAAAAAAoPgEg/8cAAAAAAAAzs0AsO0AAAAAAAAE+J8A3b8AAAAAAPz/////" +
  "////KAAAAACW/A12/yYAAAAAAADQzwCw6wAAAAAAAA39lQDqsQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD0FAAAAAAAAAAAAAD0FAAAAAAA" +
  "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" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAzP///9QAAAAAAAAAzP///9QAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAALj/vAAAAAAAAAAAALj/vAAAAAAAAAAAALj/vAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAKrrCgAAAAAAAAAAJv17AAAAAAAAAAAAn/EPAAAAAAAAAAAe+oYAAAAA" +
  "AAAAAACU9hUAAAAAAAAAABf3kAAAAAAAAAAAAIr5HAAAAAAAAAAAEfKbAAAAAAAAAAAAf/wkAAAAAAAAAAAM7aYAAAAAAAAAAAB0" +
  "/i0AAAAAAAAAAAfmsQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAWNf52VsAAAAAAABA/rkPs/5DAAAAAACx/1IAS/+3AAAAAADu/ysAI//0AQAAAAz//1DuUP//" +
  "EwAAABX//03wS///HQAAAAz//xkAEv//EwAAAADu/yoAI//0AQAAAACx/1EASv+4AAAAAABA/rgOsv5FAAAAAAAAWNf52l0AAAAA" +
  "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" +
  "AAAAAAAAAAAAAAAAAAALjt/40lYAAAAAAACf/24TxP5EAAAAAAj99AQAXf+zAAAAACb/4QAARv/sAAAAABH/9AQAXf//CAAAAAC9" +
  "/24TxP//EAAAAAAare7xt/3/BQAAAAAAAAAAE//fAAAAAAAAAAAAV/+UAAAAAABoUQ864eoaAAAAAAAXpvLrpyMAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAALj/vAAAAAAAAAAAALj/vAAAAAAAAAAAALj/vAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAALj/vAAAAAAA" +
  "AAAAALj/vAAAAAAAAAAAALj/vAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAALj/" +
  "vAAAAAAAAAAAALj/vAAAAAAAAAAAALj/vAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAALj/vAAAAAAAAAAAALj/vAAA" +
  "AAAAAAAAAM3/hgAAAAAAAAAABfj0FAAAAAAAAAAAL/+KAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADyjXAAAAAAA" +
  "ABBt1P//XgAAAAA4n/b/6pI0AAAAAFf/+KxOBQAAAAAAAFj/9aRGAwAAAAAAAAA8o/f/5owuAAAAAAAAABJx1v//XQAAAAAAAAAA" +
  "AD6lXAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAFz/////////ZAAAAFz/////////ZAAA" +
  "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" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAP///////////wgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAq7tQHAAAAAAAAAAAAO/aNAAAAAAAAAAAAAE/6QQAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAATj9b47K4fAAAAAABtdysJYv/CAAAAAAAAAAAAB//9CQAAAABCwfD+////GgAA" +
  "ABf2/28ODP//HAAAAEP//gMANP//HAAAABr4/04VuP//HAAAAABN0ffhjP//HAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAADo/zwAAAAAAAAAAADo/zwAAAAAAAAAAADo/zwAAAAAAAAAAADo/5nc+MImAAAAAADo/9Qadv/M" +
  "AAAAAADo/2kABvL/LwAAAADo/0UAANL/UQAAAADo/0UAANP/UAAAAADo/2kABvL/LwAAAADo/9Qadv/NAAAAAADo/5nd+MYoAAAA" +
  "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" +
  "AAAAAHL/jAAAAAAAAAAAAFb/wAwAAAAAAAAAAAet7/64AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAFT/WAAAAAAAAAAAAFT/WAAAAAAAAAAAAFT/WAAAAAAAAAAAAFT/WAAAAAAAAAAAAFT/WAAAAAAAAAAAAFT/" +
  "WAAAAAAAAAAAAFT/WAAAAAAAAAAAAFT/WAAAAAAAAAAAAFT/WAAAAAAAAAAAAFT/WAAAAAAAAAAAAFT/WAAAAAAAAAAAAFT/WAAA" +
  "AAAAAAAAAFT/WAAAAAAAAAAAAFT/WAAAAAAAAAAAAFT/WAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AACw/eyjBgAAAAAAAAAADsb/UwAAAAAAAAAAAIn/cQAAAAAAAAAAAID/dAAAAAAAAAAAAID/dQAAAAAAAAAAAHb/igAAAAAAAAAA" +
  "AEH/3igBAAAAAAAAAACO/v+8AAAAAAAAAEr/wxsBAAAAAAAAAHr/eAAAAAAAAAAAAID/dAAAAAAAAAAAAIX/cQAAAAAAAAAAC73/" +
  "VQAAAAAAAACw/u+tBwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAABKh7OiTLRBeVAAAAFz/////////ZAAAAE1fER973O+iEwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" +
  "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";
function nativeAtlasCanvas() {
  const bin = atob(NATIVE_ATLAS_B64);
  const c = document.createElement("canvas");
  c.width = ATLAS_COLS * (ATLAS_CW + ATLAS_PAD_X * 2);
  c.height = ATLAS_ROWS * (ATLAS_CH + ATLAS_PAD_Y * 2);
  const x = c.getContext("2d");
  const img = x.createImageData(c.width, c.height);
  for (let g = 0; g < 95; g++)
    for (let py = 0; py < 18; py++)
      for (let px = 0; px < 12; px++) {
        const a = bin.charCodeAt(g * 216 + py * 12 + px);
        if (!a) continue;
        const cx = (g % ATLAS_COLS) * (ATLAS_CW + ATLAS_PAD_X * 2) +
          ATLAS_PAD_X + Math.floor(px * ATLAS_CW / 12);
        const cy = Math.floor(g / ATLAS_COLS) *
          (ATLAS_CH + ATLAS_PAD_Y * 2) + ATLAS_PAD_Y +
          Math.floor(py * ATLAS_CH / 18);
        /* 1:1 native pixels. The old 2x2 block write was for the
           24x36 upscale; at 12x18 it smeared every glyph into its
           neighbours and letters rendered as dotted halftone. */
        const o = (cy * c.width + cx) * 4;
        img.data[o] = img.data[o + 1] = img.data[o + 2] = 255;
        img.data[o + 3] = a;
      }
  x.putImageData(img, 0, 0);
  return c;
}
if (gl) {
  const vs = `#version 300 es
    layout(location=0) in vec2 aCorner;
    layout(location=1) in vec4 aCell;
    layout(location=2) in vec3 aColor;
    uniform vec2 uRes, uOrigin, uCell;
    uniform vec2 uGrow;
    out vec2 vUv; out vec3 vColor;
    void main() {
      vec2 centre = uOrigin + (aCell.xy + 0.5) * uCell;
      vec2 pos = centre + (aCorner - 0.5) * uCell * uGrow;
      vec2 clip = pos / uRes * 2.0 - 1.0;
      gl_Position = vec4(clip.x, -clip.y, 0.0, 1.0);
      vec2 cell = vec2(mod(aCell.z, ${ATLAS_COLS}.0),
                       floor(aCell.z / ${ATLAS_COLS}.0));
      vec2 cellPx = vec2(${ATLAS_CW + ATLAS_PAD_X * 2}.0,
                         ${ATLAS_CH + ATLAS_PAD_Y * 2}.0);
      vUv = (cell * cellPx + vec2(${ATLAS_PAD_X}.0, ${ATLAS_PAD_Y}.0) +
             aCorner * vec2(${ATLAS_CW}.0, ${ATLAS_CH}.0)) /
            (cellPx * vec2(${ATLAS_COLS}.0, ${ATLAS_ROWS}.0));
      vColor = aColor;
    }`;
  const fs = `#version 300 es
    precision mediump float;
    in vec2 vUv; in vec3 vColor;
    uniform sampler2D uAtlas;
    uniform float uAlpha, uLod;
    out vec4 o;
    void main() {
      /* glow passes sample a high mip: a soft halo, not a big
         sharp ghost copy of the glyph */
      float a = textureLod(uAtlas, vUv, uLod).a * uAlpha;
      o = vec4(vColor * a, a);
    }`;
  const compile = (type, src) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, src); gl.compileShader(s);
    return gl.getShaderParameter(s, gl.COMPILE_STATUS) ? s : null;
  };
  const vsh = compile(gl.VERTEX_SHADER, vs);
  const fsh = compile(gl.FRAGMENT_SHADER, fs);
  if (vsh && fsh) {
    glProg = gl.createProgram();
    gl.attachShader(glProg, vsh); gl.attachShader(glProg, fsh);
    gl.linkProgram(glProg);
    if (!gl.getProgramParameter(glProg, gl.LINK_STATUS)) glProg = null;
  }
  if (glProg) {
    const atlas = nativeAtlasCanvas();
    glAtlas = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, glAtlas);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA,
      gl.UNSIGNED_BYTE, atlas);
    /* NO mipmaps: native GL uses plain LINEAR min/mag on the 12x18
       atlas. Mip-averaging the upscaled atlas made web letters
       thick and soft where native letters stay thin. */
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER,
      gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    glVao = gl.createVertexArray();
    gl.bindVertexArray(glVao);
    const quad = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, quad);
    gl.bufferData(gl.ARRAY_BUFFER,
      new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    glInstBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, glInstBuf);
    gl.bufferData(gl.ARRAY_BUFFER, instData.byteLength, gl.DYNAMIC_DRAW);
    gl.enableVertexAttribArray(1);
    gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 28, 0);
    gl.vertexAttribDivisor(1, 1);
    gl.enableVertexAttribArray(2);
    gl.vertexAttribPointer(2, 3, gl.FLOAT, false, 28, 16);
    gl.vertexAttribDivisor(2, 1);
    gl.useProgram(glProg);
    gl.uniform1i(gl.getUniformLocation(glProg, "uAtlas"), 0);
    for (const name of ["uRes", "uOrigin", "uCell", "uGrow", "uAlpha", "uLod"])
      glUniforms[name] = gl.getUniformLocation(glProg, name);
  }
}
const rendererName = glProg ? "webgl-atlas" : "canvas2d";
const glyphLayer = document.createElement("canvas");
const gtx = glyphLayer.getContext("2d",
  { willReadFrequently: false, desynchronized: true });
/* glow is painted from a quarter-size copy, like the original paint:
   small blurred copies under the crisp glyphs */
const glowLayer = document.createElement("canvas");
const glowCtx = glowLayer.getContext("2d",
  { willReadFrequently: false, desynchronized: true });
const noteEl = document.getElementById("note");
const handleEl = document.getElementById("handle");
const panelEl = document.getElementById("code-panel");
const wrapEl = document.getElementById("scene-wrap");
const statusEl = document.getElementById("status");
const countEl = document.getElementById("minnow-count");
const zoomEl = document.getElementById("btn-zoom-reset");
const codeBtn = document.getElementById("btn-code");
const pauseBtn = document.getElementById("btn-pause");
const zoomInBtn = document.getElementById("btn-zoom-in");
const zoomOutBtn = document.getElementById("btn-zoom-out");
const cameraBtns = [...document.querySelectorAll("[data-camera]")];
const themeBtn = document.getElementById("btn-theme");
const maxDot = document.getElementById("dot-max");

const textCache = new WeakMap();
function setText(el, value) {
  if (textCache.get(el) !== value) {
    textCache.set(el, value);
    el.textContent = value;
  }
}
function setActive(el, on) { el.classList.toggle("active", Boolean(on)); }

const settings = store.data.settings;
const urlParams = new URLSearchParams(location.search);
const ui = {
  /* native default camera is clownfish (shell.c app_init) */
  camera: ["clownfish", "minnows", "full"].includes(urlParams.get("camera"))
    ? urlParams.get("camera")
    : ["clownfish", "minnows", "full"].includes(settings.camera)
      ? settings.camera : "clownfish",
  zoom: clamp(Number(settings.zoom) || 1, 0.4, 3.0),
  code: urlParams.has("code") ? urlParams.get("code") === "1"
    : settings.code === true, /* code panel DEFAULT OFF */
  paused: urlParams.has("t"),
  minnows: clamp(Math.round(settings.minnows ?? 7), 0, 30),
};
if (window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches)
  ui.paused = true;
function saveSettings() {
  Object.assign(store.data.settings, {
    camera: ui.camera, zoom: ui.zoom, code: ui.code,
    minnows: ui.minnows,
    theme: document.body.classList.contains("theme-bright")
      ? "bright" : "black",
    qualityTier: quality.tier,
  });
  store.mark();
  store.save(performance.now() / 1000, true);
}

/* native seed is fixed 7 every launch (main_mac/linux/headless);
   a random web seed made it a different reef from the local build.
   ?seed=N overrides; ?t=SECONDS pre-rolls the fixed 1/60 clock and
   pauses there, for frame-for-frame checks against native. */
const seedParam = Number(urlParams.get("seed"));
const sim = new ReefSim(Number.isFinite(seedParam) && urlParams.has("seed")
  ? seedParam >>> 0 : 7, ui.minnows);
const tParam = Number(urlParams.get("t"));
if (urlParams.has("t") && Number.isFinite(tParam) && tParam > 0)
  for (let i = 0, n = Math.round(tParam / STEP); i < n; i++) sim.step(STEP);
const view = new ReefView();
let prevChars = null, prevInk = null, prevRows = 0, prevCols = 0;
let fpsMeasured = 0, frameMsMeasured = 0;

/* Adaptive quality: start from the device profile (a phone or a
   low-core / low-memory / data-saver device starts lower instead
   of clunking its way down), then walk tiers by measured frame
   time with hysteresis — down fast when struggling, up slowly
   when there is clearly headroom. ?quality=0..3 pins a tier;
   the last auto tier is remembered as the next visit's start. */
const qualityParam = new URLSearchParams(location.search).get("quality");
const qualityPinned = qualityParam !== null &&
  /^[0-3]$/.test(qualityParam);
function initialTier() {
  if (qualityPinned) return Number(qualityParam);
  let tier = 0;
  const coarse = window.matchMedia &&
    window.matchMedia("(pointer: coarse)").matches;
  const smallScreen = Math.min(screen.width || 9999,
                               screen.height || 9999) <= 820;
  const phone = coarse && smallScreen;
  if (phone) tier = Math.max(tier, 1);
  const cores = navigator.hardwareConcurrency || 8;
  const mem = navigator.deviceMemory || 8;
  const saveData = !!(navigator.connection &&
                      navigator.connection.saveData);
  if (phone && (cores <= 4 || mem <= 4)) tier = Math.max(tier, 2);
  if (cores <= 2 || mem <= 2 || saveData) tier = Math.max(tier, 2);
  if (cores <= 2 && mem <= 2) tier = 3;
  const saved = settings.qualityTier;
  if (Number.isInteger(saved) && saved >= 0 && saved <= 3)
    tier = Math.max(tier, Math.min(saved, tier + 1));
  return tier;
}
const quality = {
  tier: initialTier(),
  pinned: qualityPinned,
  workMs: 0,          /* EMA of sim+grid+paint CPU per frame */
  lastChangeMs: performance.now(),
  strugglingSince: 0, headroomSince: 0,
  get name() { return QUALITY_TIERS[this.tier].name; },
  get params() { return QUALITY_TIERS[this.tier]; },
};
view.q = quality.params;
function setTier(tier, now) {
  tier = clamp(tier, 0, QUALITY_TIERS.length - 1);
  if (tier === quality.tier) return;
  quality.tier = tier;
  quality.lastChangeMs = now;
  quality.strugglingSince = 0; quality.headroomSince = 0;
  view.q = quality.params;
  renderDirty = true;
  if (!quality.pinned) {
    settings.qualityTier = tier;
    store.mark();
    store.save(now / 1000, false);
  }
}
function adaptQuality(now) {
  if (quality.pinned || ui.paused || document.hidden) return;
  const cap = quality.params.fpsCap;
  const capMs = cap ? 1000 / cap : 0;
  /* struggling: CPU work alone eats the frame, or frames land far
     slower than the paint cap explains (compositor/software GL) */
  const struggling = quality.workMs > 18 ||
    (frameMsMeasured > 40 && frameMsMeasured > capMs * 1.6);
  /* headroom: work is cheap and frames are landing at display
     rate (or, when capped, work is cheap enough to try uncapped) */
  const headroom = cap
    ? quality.workMs < 8.5
    : quality.workMs < 8 && frameMsMeasured > 0 &&
      frameMsMeasured < 20;
  if (struggling) {
    if (!quality.strugglingSince) quality.strugglingSince = now;
  } else quality.strugglingSince = 0;
  if (headroom) {
    if (!quality.headroomSince) quality.headroomSince = now;
  } else quality.headroomSince = 0;
  /* slow hysteresis: tier walks resize the glyph grid, and a
     grid that changes every few seconds reads as the picture
     flashing even with glow fixed. Down only on sustained
     struggle, up only on long headroom, never twice in 8 s. */
  if (quality.strugglingSince &&
      now - quality.strugglingSince > 2500 &&
      now - quality.lastChangeMs > 8000 &&
      quality.tier < QUALITY_TIERS.length - 1)
    setTier(quality.tier + 1, now);
  else if (quality.headroomSince &&
           now - quality.headroomSince > 15000 &&
           now - quality.lastChangeMs > 8000 && quality.tier > 0)
    setTier(quality.tier - 1, now);
}

function gridSize() {
  /* NATIVE GRID, ALWAYS. The local build is a 540x1006 portrait
     window: 90x72 glyphs with code, 90x106 without, quality tiers
     shrink both together. The web wide grid (133x43 at 1600x900)
     was a different picture entirely: cells ~12px instead of
     ~5.3px (the chunky B/0 blocks), a wide reef crop with dense
     bright coral down the left, fish framing nothing like local.
     Fullscreen now scales the native portrait composition up to
     fill the height, centred on clean black — same grid, same
     crop, same cell size as the Mac window at the same height. */
  const g = quality.params.grid;
  return { cols: Math.round(90 * g),
           rows: Math.round(72 * g), wide: false }; /* reference 90x72 always: code panel overlays below, framing never changes */
}

function paintGL(frame) {
  const rows = view.rows, cols = view.cols;
  const viewW = Math.max(1, wrapEl.clientWidth);
  const viewH = Math.max(1, wrapEl.clientHeight);
  const dpr = Math.min(2, window.devicePixelRatio || 1); /* fixed:
     tier-walk dpr changes resized the backing store = visible flash */
  const backW = Math.round(viewW * dpr), backH = Math.round(viewH * dpr);
  if (scene.width !== backW || scene.height !== backH) {
    scene.width = backW; scene.height = backH;
  }
  gl.viewport(0, 0, backW, backH); 
  const fit0 = Math.min(viewW / (cols * CW), viewH / (rows * CH));
  const fit = fit0; /* never snap >1: that cropped the HUD */
  const cellW = CW * fit * dpr, cellH = CH * fit * dpr;
  const originX = Math.round((backW - cols * cellW) / 2);
  const originY = 0; /* reference: scene pinned to top, panel/water below */
  /* one instance per lit cell: c, r, glyph, pad, ink rgb */
  let n = 0;
  const need = rows * cols * 7;
  if (instData.length < need) {
    instData = new Float32Array(need);
    gl.bindBuffer(gl.ARRAY_BUFFER, glInstBuf);
    gl.bufferData(gl.ARRAY_BUFFER, instData.byteLength, gl.DYNAMIC_DRAW);
  }
  let gn = 0;
  if (glowData.length < need) glowData = new Float32Array(need);
  const glowMin = quality.params.glowMinInk;
  for (let r = 0; r < rows; r++) {
    const rowBase = r * cols;
    for (let c = 0; c < cols; c++) {
      const i = rowBase + c, g = view.chars[i];
      if (!g) continue;
      const o = n * 7, i3 = i * 3;
      instData[o] = c; instData[o + 1] = r; instData[o + 2] = g;
      instData[o + 3] = 0;
      instData[o + 4] = view.ink[i3];
      instData[o + 5] = view.ink[i3 + 1];
      instData[o + 6] = view.ink[i3 + 2];
      n++;
      /* native glow earns a quad only above an ink threshold */
      if (view.ink[i3] + view.ink[i3 + 1] + view.ink[i3 + 2] >= glowMin) {
        glowData.set(instData.subarray(o, o + 7), gn * 7); gn++;
      }
    }
  }
  gl.bindVertexArray(glVao);
  gl.bindBuffer(gl.ARRAY_BUFFER, glInstBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, instData.subarray(0, n * 7));
  gl.useProgram(glProg);
  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D, glAtlas);
  gl.uniform2f(glUniforms.uRes, backW, backH);
  gl.uniform2f(glUniforms.uOrigin, originX, originY);
  gl.uniform2f(glUniforms.uCell, cellW, cellH);
  gl.clearColor(0, 0, 0, 0);
  gl.clear(gl.COLOR_BUFFER_BIT);
  gl.enable(gl.BLEND);
  const gs = Math.min(1, frame.zoomEff * Math.max(0.45, fit));
  const pass = (growX, growY, alpha, lod, additive, count) => {
    gl.uniform2f(glUniforms.uGrow, growX, growY);
    gl.uniform1f(glUniforms.uAlpha, alpha);
    gl.uniform1f(glUniforms.uLod, lod);
    gl.blendFunc(gl.ONE, additive ? gl.ONE : gl.ONE_MINUS_SRC_ALPHA);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count);
  };
  /* ONE native glow pass: pad 0.55 cell each side, alpha
     0.16*gs*glowScale, thresholded cells only. Two additive
     all-cell passes were thickening every letter. */
  /* glow alpha is FIXED native strength, not tier-scaled: adaptive
     tier walks were switching glowScale 1 -> 0.45 -> 0 and back,
     which read as the whole edge/glow flashing on and off */
  /* reference paint(): img + 0.6*near-blur + 0.5*far-blur +
     streak — that soft additive halo is the dense dotted texture.
     Two mip-blurred additive instance passes approximate it. */
  if (gn > 0) {
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, glowData.subarray(0, gn * 7));
    pass(3.4, 2.4, 0.30 * gs, 2.5, true, gn);   /* far glow */
    pass(2.1, 1 + 1.1 * CW / CH, 0.42 * gs, 1.2, true, gn); /* near */
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, instData.subarray(0, n * 7));
  }
  pass(1, 1, 1, 0, false, n);              /* crisp glyphs, once:
     the old extra alpha pass when gs<1 thickened letters and
     breathed with camera zoom — native draws crisp exactly once */
  gl.disable(gl.BLEND);
}

function paint(frame) {
  if (glProg) { paintGL(frame); return; }
  const rows = view.rows, cols = view.cols;
  const height = rows * CH;
  let fullRedraw = prevChars === null || prevRows !== rows || prevCols !== cols;
  if (glyphLayer.height !== height || glyphLayer.width !== cols * CW) {
    glyphLayer.width = cols * CW;
    glyphLayer.height = height;
    fullRedraw = true;
  }
  const viewW = Math.max(1, wrapEl.clientWidth);
  const viewH = Math.max(1, wrapEl.clientHeight);
  const dpr = Math.min(1.5, window.devicePixelRatio || 1);
  const backW = Math.round(viewW * dpr), backH = Math.round(viewH * dpr);
  if (scene.width !== backW || scene.height !== backH) {
    scene.width = backW; scene.height = backH;
    fullRedraw = true;
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const fit0 = Math.min(viewW / (cols * CW), viewH / height);
  const fit = fit0; /* never snap >1: that cropped the HUD */
  const drawW = cols * CW * fit, drawH = height * fit;
  const drawX = Math.round((viewW - drawW) / 2);
  const drawY = 0;
  if (fullRedraw) {
    prevChars = new Uint8Array(rows * cols);
    prevInk = new Uint8Array(rows * cols * 3);
    prevRows = rows; prevCols = cols;
    gtx.clearRect(0, 0, glyphLayer.width, height);
  }
  gtx.font = 'bold 20px "DejaVu Sans Mono", ui-monospace, Menlo, Consolas, monospace';
  gtx.textBaseline = "alphabetic";
  let lastInkKey = -1;
  for (let r = 0; r < rows; r++) {
    const rowBase = r * cols, y = r * CH;
    for (let c = 0; c < cols; c++) {
      const i = rowBase + c, i3 = i * 3;
      const g = view.chars[i] || 0;
      /* ink quantized to 16 steps: invisible, far fewer repaints */
      const ir = Math.round(view.ink[i3] * 15) * 17;
      const ig = Math.round(view.ink[i3 + 1] * 15) * 17;
      const ib = Math.round(view.ink[i3 + 2] * 15) * 17;
      if (!fullRedraw && prevChars[i] === g &&
          prevInk[i3] === ir && prevInk[i3 + 1] === ig &&
          prevInk[i3 + 2] === ib)
        continue;
      prevChars[i] = g;
      prevInk[i3] = ir; prevInk[i3 + 1] = ig; prevInk[i3 + 2] = ib;
      if (!fullRedraw) gtx.clearRect(c * CW, y, CW, CH);
      if (!g) continue;
      const inkKey = (ir << 16) | (ig << 8) | ib;
      if (inkKey !== lastInkKey) {
        gtx.fillStyle = `rgb(${ir},${ig},${ib})`;
        lastInkKey = inkKey;
      }
      gtx.fillText(String.fromCharCode(g + 32), c * CW, y + 15);
    }
  }
  ctx.globalCompositeOperation = "source-over";
  ctx.globalAlpha = 1;
  ctx.clearRect(0, 0, viewW, viewH);
  const eff = frame.zoomEff;
  const gs = Math.min(1, eff * Math.max(0.45, fit));
  const glowW = Math.max(1, Math.round(cols * CW / 4));
  const glowH = Math.max(1, Math.round(height / 4));
  if (glowLayer.width !== glowW || glowLayer.height !== glowH) {
    glowLayer.width = glowW; glowLayer.height = glowH;
  }
  glowCtx.globalCompositeOperation = "source-over";
  glowCtx.clearRect(0, 0, glowW, glowH);
  glowCtx.drawImage(glyphLayer, 0, 0, glowW, glowH);
  /* NO ctx.filter blur: two full-screen filtered draws were the
     clunk. Scaling the quarter-size copy back up is the blur. */
  {
    ctx.globalCompositeOperation = "lighter";
    ctx.globalAlpha = 0.50 * gs;
    ctx.drawImage(glowLayer, drawX, drawY, drawW, drawH);
    ctx.globalAlpha = 0.35 * gs;
    ctx.drawImage(glowLayer, drawX - drawW * 0.01, drawY - drawH * 0.01,
                  drawW * 1.02, drawH * 1.02);
    ctx.globalAlpha = 1;
  }
  ctx.globalCompositeOperation = "source-over";
  ctx.drawImage(glyphLayer, drawX, drawY, drawW, drawH);
}

/* code panel: this very file, opened at the part driving the
   picture right now — real source lines with real line numbers,
   like the reference frame() panel (20 lines, first line green,
   comments green-grey, code pale). */
const CODE_SECTIONS = [
 {
  "start": 127,
  "lines": [
   "/* [swimmer]",
   "   LIVE: the fish is a free entity, not a recording. It has a heading,",
   "   a speed and an effort, and it steers itself. It wanders on a heading",
   "   that drifts, it visits the anemone and rests among the arms, it",
   "   chooses whether to hunt a morsel when one appears \u2014 it can ignore",
   "   it and keep swimming \u2014 and it turns back when it reaches the room's",
   "   edge. Nothing repeats, and nothing is forced: it chooses from what",
   "   it sees and what it remembers. */",
   "const THRUST = 2.1, DRAG2 = 2.2, DRAG1 = 0.6;",
   "const PREY_BITE = 0.12, MOUTH = 0.45;",
   "const PREY_DRIFT = [-0.020, -0.055, 0.0];",
   "const PREY_PAUSE = 0.55;",
   "const PREY_MIN_GAP = 14.0, PREY_MAX_GAP = 30.0;",
   "const PREY_LIFE = 25.0;",
   "const PREY_INK = [1.0, 0.84, 0.42];",
   "",
   "class Clownfish {",
   "  static SOFT_MIN = [-2.0, -0.8, -1.3];",
   "  static SOFT_MAX = [2.0, 0.9, 0.8];",
   "  static BOX_MIN = [-2.2, -0.9, -1.4];"
  ]
 },
 {
  "start": 1310,
  "lines": [
   "/* [body]",
   "   The clownfish: orange, white stripes with dark borders, thin-line",
   "   fins. A procedural 3D model projected onto the character grid;",
   "   the body bends sideways as a wave that runs head to tail. */",
   "const ORANGE = rgb(255, 122, 22), DEEP = rgb(238, 66, 18),",
   "      FACE = rgb(255, 168, 52);",
   "const WHITE = rgb(250, 248, 240), DARK = rgb(84, 62, 112),",
   "      RIM = rgb(205, 222, 255);",
   "const PROFILE_S = [0.0, 0.03, 0.08, 0.16, 0.30, 0.45, 0.60, 0.75, 0.88, 0.",
   "const PROFILE_H = [0.0, 0.075, 0.125, 0.175, 0.222, 0.238, 0.218, 0.165, 0",
   "const TAIL_ROOT = 0.53;",
   "const SWIM = { effort: 1.0, turn: 0.0, phase: 0.0, hz: 0.95, t: 0.0, brake",
   "",
   "function interp(xs, ys, x) {",
   "  if (x <= xs[0]) return ys[0];",
   "  for (let i = 1; i < xs.length; i++) {",
   "    if (x <= xs[i]) {",
   "      const f = (x - xs[i - 1]) / (xs[i] - xs[i - 1]);",
   "      return ys[i - 1] + f * (ys[i] - ys[i - 1]);",
   "    }"
  ]
 },
 {
  "start": 1383,
  "lines": [
   "   [pectorals] beat like oars; only the tail pushes. */",
   "function finColor(b, margin, rim) {",
   "  if (b > rim) return [RIM, 0.9];",
   "  if (b > margin) return [DARK, 0.5];",
   "  return [ORANGE.map((o, k) => o * 0.94 + FACE[k] * 0.06), 0.72 + 0.2 * b]",
   "}",
   "const FIN_PTS = (() => {",
   "  const pts = [];",
   "  const grid = (na, nb, fn) => {",
   "    for (let i = 0; i < na; i++)",
   "      for (let j = 0; j < nb; j++)",
   "        pts.push(fn(i / (na - 1), j / (nb - 1)));",
   "  };",
   "  /* dorsal: spiny front lobe + soft rear lobe */",
   "  for (const [s0, s1, tall, lean] of [[0.25, 0.57, 0.15, 0.45],",
   "                                      [0.53, 0.88, 0.125, 0.85]]) {",
   "    grid(60, 16, (a, b) => {",
   "      const s = s0 + (s1 - s0) * a;",
   "      const reach = tall * Math.sin(Math.PI * a ** 0.8) ** 0.8;",
   "      return { kind: \"dorsal\", s, a, b, reach, lean,"
  ]
 },
 {
  "start": 876,
  "lines": [
   "/* [anemone]",
   "   Every arm is a chain of nodes rooted on a mound. Each step:",
   "   water drags a node towards the local current (the surge + the wake",
   "   of the fish), the arm bends itself a little, its springiness pulls",
   "   each node back towards its rest place, no node may be inside the",
   "   fish, and the links keep their length. An arm the fish has touched",
   "   lights up where it was touched; the light runs out to the tip. */",
   "const ARMS = 50, NODES = 14;",
   "const MOUND = [1.10, 0.36, 0.80];",
   "const LAYOUT_WEED = [0.05, -1.02, 0.40];",
   "const TIP = rgb(186, 228, 236), STEM = rgb(112, 94, 160);",
   "const ARM_R = 0.043;",
   "const FISH_C = [0.08, 0.0, 0.0], FISH_R = [0.60, 0.30, 0.17];",
   "",
   "function currentAt(x, y, z, t, out) {",
   "  out[0] = 0.62 * Math.sin(W1 * t - 1.3 * x) + 0.16 * Math.sin(W3 * t + 2.",
   "  out[1] = 0.10 * Math.cos(W1 * t - 1.3 * x);",
   "  out[2] = 0.08 * Math.cos(W2 * t + 3.0 * x);",
   "}",
   ""
  ]
 }
];
let panelSection = -1;
function updatePanel() {
  document.body.classList.toggle("code-off", !ui.code);
  if (!ui.code) {
    panelEl.classList.add("hidden");
    return;
  }
  panelEl.classList.remove("hidden");
  const section = sim.section();
  if (section === panelSection) return;
  panelSection = section;
  const sec = CODE_SECTIONS[section];
  panelEl.innerHTML = sec.lines.map((line, j) => {
    const cls = j === 0 ? "first"
      : line.trim().startsWith("/*") || line.trim().startsWith("*")
        ? "comment" : "code";
    const esc = line.replace(/&/g, "&amp;").replace(/</g, "&lt;");
    return `<span class="ln">${sec.start + j}</span>` +
           `<span class="${cls}">${esc}</span>`;
  }).join("\n");
}

function syncUi(frame) {
  const st = frame.state, school = st.school;
  setText(countEl, `${school.n} minnows`);
  setText(noteEl,
    `tail ${sim.fish.hz.toFixed(1)} Hz   speed ${sim.fish.speed().toFixed(2)}` +
    `   chars ${frame.charsCount}`); /* native note has no fps */
  setText(handleEl, HANDLE);
  const statusText =
    `${st.clownfish_mode} · minnows ${school.mode} · ` +
    `devoured ${school.devoured} · plankton ${school.plankton_total} · ` +
    `${Math.round(fpsMeasured)} fps · ${quality.name}` +
    (ui.paused ? " · paused" : ""); /* native status line */
  setText(statusEl, statusText);
  /* native app_status_scale: shrink just enough to fit, never clip */
  const winW = document.getElementById("window").clientWidth || 540;
  statusEl.style.fontSize =
    Math.min(11, (winW - 20) / (statusText.length * 0.6)) + "px";
  cameraBtns.forEach((b) => setActive(b, b.dataset.camera === ui.camera));
  setActive(codeBtn, ui.code);
  setActive(pauseBtn, ui.paused);
  setText(pauseBtn, ui.paused ? "resume" : "pause");
  setText(zoomEl, `${Math.round(ui.zoom * 100)}%`);
  setActive(zoomEl, ui.zoom !== 1);
  zoomInBtn.disabled = ui.zoom >= 3;
  zoomOutBtn.disabled = ui.zoom <= 0.4;
}

const timings = { simMs: 0, gridMs: 0, paintMs: 0 };
let lastSyncMs = 0;
function renderOnce(forceSync) {
  const size = gridSize();
  view.setGrid(size.cols, size.rows, size.wide);
  const t0 = performance.now();
  const frame = view.frame(sim, ui.camera, ui.zoom, ui.code);
  const t1 = performance.now();
  paint(frame);
  const t2 = performance.now();
  timings.gridMs = timings.gridMs * 0.9 + (t1 - t0) * 0.1;
  timings.paintMs = timings.paintMs * 0.9 + (t2 - t1) * 0.1;
  quality.workMs = quality.workMs * 0.9 +
    (timings.simMs + (t2 - t0)) * 0.1;
  updatePanel();
  /* DOM text/class churn every frame forces style work against a
     live canvas; 5 Hz is plenty for counters and button states */
  if (forceSync || t2 - lastSyncMs > 200) {
    lastSyncMs = t2;
    syncUi(frame);
  }
  return frame;
}

/* controls */
cameraBtns.forEach((b) => b.addEventListener("click", () => {
  ui.camera = b.dataset.camera; saveSettings(); renderOnce(true);
}));
codeBtn.addEventListener("click", () => {
  ui.code = !ui.code; panelSection = -1; saveSettings(); renderOnce(true);
});
pauseBtn.addEventListener("click", () => { ui.paused = !ui.paused; renderOnce(true); });
document.getElementById("btn-minnow-plus").addEventListener("click", () => {
  if (sim.school.fish.length < 30) sim.school.addFish(1);
  ui.minnows = sim.school.fish.length; saveSettings(); renderOnce(true);
});
document.getElementById("btn-minnow-minus").addEventListener("click", () => {
  if (sim.school.fish.length > 0) sim.school.removeFish(1);
  ui.minnows = sim.school.fish.length; saveSettings(); renderOnce(true);
});
zoomInBtn.addEventListener("click", () => {
  ui.zoom = clamp(ui.zoom * 1.25, 0.4, 3.0); saveSettings(); renderOnce(true);
});
zoomOutBtn.addEventListener("click", () => {
  ui.zoom = clamp(ui.zoom / 1.25, 0.4, 3.0); saveSettings(); renderOnce(true);
});
zoomEl.addEventListener("click", () => {
  ui.zoom = 1; saveSettings(); renderOnce(true);
});
document.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const k = e.key.toLowerCase();
  if (e.key === "+" || e.key === "=") zoomInBtn.click();
  else if (e.key === "-" || e.key === "_") zoomOutBtn.click();
  else if (e.key === "0") zoomEl.click();
  else if (e.key === "1" || e.key === "2" || e.key === "3") {
    ui.camera = ["clownfish", "minnows", "full"][Number(e.key) - 1];
    saveSettings(); renderOnce(true);
  } else if (e.key === " ") {
    e.preventDefault();
    ui.paused = !ui.paused; renderOnce(true);
  } else if (k === "c") codeBtn.click();
  else if (k === "t") toggleTheme();
  else if (k === "f") toggleFullscreen();
});

/* window dots: green is fullscreen, red/yellow have no window to
   close in a browser tab — they say so instead of faking it.
   If the browser refuses the Fullscreen API, the window still fills
   the tab (same wide grid) instead of doing nothing. */
let fillMode = true; /* fullscreen-fill layout by default */
function setFillUi(on) {
  fillMode = on;
  document.body.classList.toggle("fullscreen", on);
  maxDot.setAttribute("aria-pressed", String(on));
  maxDot.title = on ? "Exit full screen (f)" : "Full screen (f)";
  requestAnimationFrame(renderOnce);
}
async function toggleFullscreen() {
  if (document.fullscreenElement) {
    await document.exitFullscreen().catch(() => {});
    return;
  }
  try {
    await document.documentElement.requestFullscreen(
      { navigationUI: "hide" });
  } catch (e) {
    try {
      await document.documentElement.requestFullscreen();
    } catch (e2) {
      setFillUi(true);
      setText(statusEl, "full screen refused — filling the tab instead");
    }
  }
}
document.addEventListener("fullscreenchange", () => {
  /* exiting true fullscreen returns to the fullscreen-fill layout */
  setFillUi(true);
});
maxDot.addEventListener("click", toggleFullscreen);
document.getElementById("dot-close").addEventListener("click", () => {
  window.close();
  setText(statusEl, "the browser keeps this tab — close it your way");
});
document.getElementById("dot-min").addEventListener("click", () => {
  setText(statusEl, "minimise needs the Reef app window");
});

/* theme: BLACK glass default, bright glass selectable (t) */
function applyTheme(name) {
  const bright = name === "bright";
  document.body.classList.toggle("theme-bright", bright);
  themeBtn.textContent = bright ? "bright" : "black";
  themeBtn.classList.toggle("active", bright);
  themeBtn.setAttribute("aria-pressed", String(bright));
}
function toggleTheme() {
  applyTheme(document.body.classList.contains("theme-bright")
    ? "black" : "bright");
  saveSettings();
}
applyTheme(settings.theme === "bright" ? "bright" : "black");
themeBtn.addEventListener("click", toggleTheme);

let renderDirty = true;
if (window.ResizeObserver)
  new ResizeObserver(() => { renderDirty = true; }).observe(wrapEl);
window.addEventListener("resize", () => { renderDirty = true; });
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    store.data.life.age = sim.life.base + sim.time;
    store.mark();
    store.save(performance.now() / 1000, true);
  }
});

/* main loop: fixed 1/60 sim steps, latest frame painted on rAF.
   Backlog is dropped, never queued — under load the reef slows
   honestly and the fps counter says so. */
let lastNow = performance.now(), accumulator = 0, fpsWindow = [];
let lastPaintMs = 0;
const loopStartMs = lastNow;
function loop(now) {
  requestAnimationFrame(loop);
  /* software WebGL (no GPU) can be slower than canvas2d: give the
     quality tiers their chance first (smaller grid, no glow, dpr 1);
     only if it is STILL crawling at the lowest tier, reload once
     into the canvas renderer instead of clunking forever */
  if (glProg && !ui.paused && !document.hidden &&
      quality.tier >= QUALITY_TIERS.length - 1 &&
      now - loopStartMs > 8000 && fpsWindow.length >= 30 &&
      fpsMeasured > 0 && fpsMeasured < 12) {
    try {
      if (!sessionStorage.getItem("reef-canvas-fallback")) {
        sessionStorage.setItem("reef-canvas-fallback", "1");
        const url = new URL(location.href);
        url.searchParams.set("renderer", "canvas");
        location.replace(url);
        return;
      }
    } catch (e) { /* private mode: stay on WebGL */ }
  }
  const dtMs = now - lastNow;
  lastNow = now;
  if (!ui.paused) {
    accumulator += Math.min(dtMs / 1000, 0.1);
    let steps = 0;
    const simT0 = performance.now();
    /* cap 2 like the native shell: a slow frame drops backlog
       instead of spiralling into ever more sim work per paint */
    while (accumulator >= STEP && steps < 2) {
      sim.step(STEP);
      accumulator -= STEP;
      steps++;
    }
    if (steps)
      timings.simMs = timings.simMs * 0.9 +
        (performance.now() - simT0) / steps * 0.1;
    if (steps === 2) accumulator = 0;
    store.data.life.age = sim.life.base + sim.time;
    store.mark();
    store.save(now / 1000, false);
    /* low tiers cap the paint rate, not the swim: the sim keeps
       its 1/60 clock, the grid just repaints less often */
    const cap = quality.params.fpsCap;
    if (!cap || now - lastPaintMs >= 1000 / cap - 1) {
      if (lastPaintMs > 0 && now - lastPaintMs < 1000) {
        fpsWindow.push(now - lastPaintMs);
        if (fpsWindow.length > 60) fpsWindow.shift();
        let sum = 0;
        for (const v of fpsWindow) sum += v;
        frameMsMeasured = sum / fpsWindow.length;
        fpsMeasured = 1000 / frameMsMeasured;
      }
      lastPaintMs = now;
      renderOnce();
    }
    adaptQuality(now);
  } else if (renderDirty) {
    renderDirty = false;
    renderOnce();
  }
}
renderOnce();
requestAnimationFrame(loop);

/* a handle for checking the reef from the console */
window.TheReefCode = {
  sim, view, ui, timings, quality, renderer: rendererName,
  grid: () => ({ cols: view.cols, rows: view.rows, wide: view.wide,
                 chars: Array.from(view.chars),
                 ink: Array.from(view.ink) }),
  get fps() { return fpsMeasured; },
  get frameMs() { return frameMsMeasured; },
  state: () => sim.state(),
  spawnMorsel: () => { if (!sim.morsel) sim.spawnMorsel(); },
};
