/* reef_school.c — minnow school, ported faithfully from docs/reef.js
   lines 445-817 (MinnowBank 448-482 is reef_life.c; Minnow 483-574,
   MinnowSchool 575-817). Same math, constants and RNG order: every
   fish shares the ONE school rng exactly as in JS (this.rng is the
   same object for school and fish), so ReefMinnow.rng is unused.

   Header gaps worked around with file-static side storage (valid for
   the one school in a ReefSim; reset by reef_school_init):
   - ReefMinnow.v is a scalar, JS velocity is a vec3 -> side vel[][3],
     with fish.v kept synced to the speed for other readers.
   - No plankton_eaten regrow map -> side regrow times per mote.
   - No startle time list (only a count) -> side time list; the
     header's startles field is the cumulative total.
   - reef_bank_note drops JS's `by` (fish idx) and favoriteFoodEntry's
     info.by; sim has no events[] -> minnow_* events are not recorded,
     except noteDart which maps to sim->last_dart / sim->dart_events.
   piece_id uses -1 for JS null (morsel ids start at 1); mote_idx -1
   for JS null; pings[] holds fish idx values, ping_count of them. */
#include "reef_core.h"

/* Clownfish statics + prey gap, reef.js 130-139 */
static const double SOFT_MIN[3] = {-2.0, -0.8, -1.3};
static const double SOFT_MAX[3] = { 2.0,  0.9,  0.8};
static const double BOX_MIN[3]  = {-2.2, -0.9, -1.4};
static const double BOX_MAX[3]  = { 2.2,  1.0,  0.9};
static const double HOME[3]     = { 0.05, -0.1, 0.0};
#define PREY_MIN_GAP 14.0
#define PREY_MAX_GAP 30.0
/* MinnowSchool.HIDE_SPOT = [-2.25, FLOOR + 0.45, 0.85] */
static const double HIDE_SPOT[3] = {-2.25, REEF_FLOOR + 0.45, 0.85};

static double side_vel[REEF_MAX_MINNOWS][3];
static double plankton_regrow[REEF_MOTES];
static int plankton_eaten[REEF_MOTES];
static double startle_times[64];
static int startle_n;

static double hypot3(double x, double y, double z) {
  return sqrt(x * x + y * y + z * z);
}

const char *reef_school_mode_name(int mode) {
  switch (mode) {
    case REEF_SCHOOL_SCHOOL: return "school";
    case REEF_SCHOOL_FOOD:   return "food";
    case REEF_SCHOOL_HIDE:   return "hide";
    case REEF_SCHOOL_DART:   return "dart"; /* enum only; JS has no dart mode */
    default:                 return "school";
  }
}

void reef_school_centre(ReefSchool *s, double out[3]) {
  if (!s->n) {
    out[0] = s->centre_cache[0];
    out[1] = s->centre_cache[1];
    out[2] = s->centre_cache[2];
    return;
  }
  for (int i = 0; i < 3; i++) {
    double sum = 0;
    for (int j = 0; j < s->n; j++) sum += s->fish[j].p[i];
    s->centre_cache[i] = sum / s->n;
    out[i] = s->centre_cache[i];
  }
}

void reef_school_spread(ReefSchool *s, double *rms, double *mx) {
  if (!s->n) { *rms = 0; *mx = 0; return; }
  double c[3];
  reef_school_centre(s, c);
  double ss = 0, m = 0;
  for (int j = 0; j < s->n; j++) {
    double d = reef_dist3(s->fish[j].p, c);
    ss += d * d;
    if (d > m) m = d;
  }
  *rms = sqrt(ss / s->n);
  *mx = m;
}

/* spawn(): pos normals x/y/z, vel normals x/y/z, then the Minnow
   constructor's dart_t uniform — JS RNG order. */
static void spawn(ReefSchool *s) {
  static const double centre[3] = {0.3, 0.1, -0.2};
  if (s->n >= REEF_MAX_MINNOWS) return;
  int slot = s->n;
  ReefMinnow *f = &s->fish[slot];
  memset(f, 0, sizeof *f);
  for (int i = 0; i < 3; i++)
    f->p[i] = reef_clamp(centre[i] + reef_rng_normal(s->rng) * 0.15,
                         BOX_MIN[i] + 0.1, BOX_MAX[i] - 0.1);
  for (int i = 0; i < 3; i++)
    side_vel[slot][i] = reef_rng_normal(s->rng) * 0.2;
  f->idx = s->next_idx++;
  double sp = hypot3(side_vel[slot][0], side_vel[slot][1], side_vel[slot][2]);
  f->a = sp > 1e-6 ? atan2(side_vel[slot][2], side_vel[slot][0]) : 0.0;
  f->th = 0.0;
  f->v = sp;
  f->burst_t = 0.0;
  f->dart_t = reef_rng_uniform(s->rng, 2.5, 7.0);
  f->fed_until = -1.0; /* a ping feeds ~25 s, a mote ~12 s */
  f->mote_idx = -1;
  f->mote_t = 0.0;     /* re-pick a mote at most twice a second */
  s->n++;
}

void reef_school_init(ReefSchool *s, ReefRng *rng, int n) {
  memset(s, 0, sizeof *s);
  memset(side_vel, 0, sizeof side_vel);
  memset(plankton_regrow, 0, sizeof plankton_regrow);
  memset(plankton_eaten, 0, sizeof plankton_eaten);
  startle_n = 0;
  s->rng = rng;
  reef_bank_init(&s->bank); /* ONE bank, whole school */
  s->n = 0;
  s->next_idx = 0;
  s->centre_cache[0] = 0.3;
  s->centre_cache[1] = 0.1;
  s->centre_cache[2] = -0.2;
  s->has_food = 0;
  for (int i = 0; i < n; i++) spawn(s);
  s->mode = REEF_SCHOOL_SCHOOL; /* school | food | hide */
  s->piece_id = -1;
  s->ping_count = 0;
  s->devoured = 0;
  s->plankton_total = 0;
  s->plankton_by_fed = 0; /* must stay 0 */
  s->decide_t = 0.0;
  s->startle_cooldown = 0.0;
  s->startles = 0;
  s->hide_t = 0.0;
  memcpy(s->hide_spot, HIDE_SPOT, sizeof HIDE_SPOT);
  s->has_hide = 1; /* JS hide_spot is always set, default HIDE_SPOT */
}

void reef_school_add(ReefSchool *s, int k) {
  for (int i = 0; i < k; i++) spawn(s); /* spawn caps at REEF_MAX_MINNOWS */
}

void reef_school_remove(ReefSchool *s, int k) {
  int r = k < s->n ? k : s->n;
  if (r > 0) s->n -= r; /* JS pops from the end; pings keep stale idx */
}

static int pinged(ReefSchool *s, int idx) {
  for (int i = 0; i < s->ping_count; i++)
    if (s->pings[i] == idx) return 1;
  return 0;
}

static void mote_pos(ReefSim *sim, int idx, double out[3]) {
  const float *o = sim->anemone.off;
  out[0] = REEF_MOTES_POS[idx][0] + o[idx * 3];
  out[1] = REEF_MOTES_POS[idx][1] + o[idx * 3 + 1];
  out[2] = REEF_MOTES_POS[idx][2] + o[idx * 3 + 2];
}

static void devour(ReefSchool *s, ReefSim *sim) {
  double pos[3];
  memcpy(pos, sim->morsel_pos, sizeof pos);
  memcpy(sim->eaten_pos, pos, sizeof pos);
  sim->eaten_t = sim->time;
  sim->has_eaten = 1;
  sim->has_morsel = 0;
  sim->next_morsel_at = reef_rng_uniform(s->rng, PREY_MIN_GAP, PREY_MAX_GAP);
  s->devoured += 1;
  reef_bank_note(&s->bank, "food", pos, sim->time);
  /* JS event minnow_devour: no events[] in header */
  s->piece_id = -1;
  s->ping_count = 0;
}

static void ping(ReefSchool *s, int slot, ReefSim *sim) {
  ReefMinnow *fish = &s->fish[slot];
  if (!pinged(s, fish->idx) && s->ping_count < REEF_MAX_MINNOWS)
    s->pings[s->ping_count++] = fish->idx;
  fish->fed_until = sim->time + 25.0;
  fish->mote_idx = -1;
  reef_bank_note(&s->bank, "food", sim->morsel_pos, sim->time);
  /* JS event minnow_nibble by fish.idx: no events[] in header */
  if (s->n) {
    int all = 1;
    for (int j = 0; j < s->n; j++)
      if (!pinged(s, s->fish[j].idx)) { all = 0; break; }
    if (all) devour(s, sim);
  }
}

static int choose_mote(ReefSchool *s, ReefSim *sim, ReefMinnow *fish) {
  int best = -1;
  double best_d = INFINITY;
  const float *off = sim->anemone.off;
  for (int idx = 0; idx < REEF_MOTES; idx++) {
    if (plankton_eaten[idx]) continue;
    double px = REEF_MOTES_POS[idx][0] + off[idx * 3];
    double py = REEF_MOTES_POS[idx][1] + off[idx * 3 + 1];
    double pz = REEF_MOTES_POS[idx][2] + off[idx * 3 + 2];
    double d = hypot3(px - fish->p[0], py - fish->p[1], pz - fish->p[2]);
    for (int j = 0; j < REEF_MAX_SPOTS; j++) {
      if (!s->bank.plankton[j].used) continue;
      const double *spot = s->bank.plankton[j].pos;
      if (hypot3(px - spot[0], py - spot[1], pz - spot[2]) < 0.5) {
        d -= 0.15;
        break;
      }
    }
    if (d < best_d) { best_d = d; best = idx; }
  }
  return best_d < 1.2 ? best : -1;
}

static void eat_mote(ReefSchool *s, ReefSim *sim, ReefMinnow *fish) {
  int idx = fish->mote_idx;
  double pos[3];
  mote_pos(sim, idx, pos);
  if (sim->time <= fish->fed_until) s->plankton_by_fed += 1;
  plankton_eaten[idx] = 1;
  plankton_regrow[idx] = sim->time + reef_rng_uniform(s->rng, 30.0, 60.0);
  s->plankton_total += 1;
  fish->fed_until = sim->time + 12.0;
  fish->mote_idx = -1;
  reef_bank_note(&s->bank, "plankton", pos, sim->time);
  /* JS event minnow_plankton by fish.idx: no events[] in header */
}

static void track_piece(ReefSchool *s, ReefSim *sim) {
  if (!sim->has_morsel) {
    if (s->piece_id != -1) { s->piece_id = -1; s->ping_count = 0; }
  } else if (sim->morsel_id != s->piece_id) {
    s->piece_id = sim->morsel_id;
    s->ping_count = 0;
  }
}

static void feeding_step(ReefSchool *s, ReefSim *sim) {
  track_piece(s, sim);
  if (sim->has_morsel && s->mode != REEF_SCHOOL_HIDE && s->n) {
    double mn = INFINITY;
    for (int j = 0; j < s->n; j++) {
      double d = reef_dist3(sim->morsel_pos, s->fish[j].p);
      if (d < mn) mn = d;
    }
    if (s->ping_count || mn < 1.2) {
      s->mode = REEF_SCHOOL_FOOD;
      s->has_food = 0;
    }
  }
  for (int idx = 0; idx < REEF_MOTES; idx++)
    if (plankton_eaten[idx] && sim->time >= plankton_regrow[idx])
      plankton_eaten[idx] = 0;
  for (int j = 0; j < s->n; j++) {
    ReefMinnow *f = &s->fish[j];
    if (sim->time <= f->fed_until || s->mode != REEF_SCHOOL_SCHOOL) {
      f->mote_idx = -1;
      continue;
    }
    f->mote_t -= REEF_STEP; /* JS uses the STEP constant, not dt */
    if ((f->mote_idx == -1 && f->mote_t <= 0) ||
        (f->mote_idx >= 0 && plankton_eaten[f->mote_idx])) {
      f->mote_idx = choose_mote(s, sim, f);
      f->mote_t = 0.5;
    }
    if (f->mote_idx != -1) {
      double mp[3];
      mote_pos(sim, f->mote_idx, mp);
      if (reef_dist3(mp, f->p) < 0.07) eat_mote(s, sim, f);
    }
  }
}

/* seesMorsel: 1 with dist/bearing set, or 0 for JS null */
static int sees_morsel(ReefSchool *s, ReefSim *sim, double *dist,
                       double *bearing) {
  if (!s->n || !sim->has_morsel) return 0;
  double c[3];
  reef_school_centre(s, c);
  double to[3];
  for (int i = 0; i < 3; i++) to[i] = sim->morsel_pos[i] - c[i];
  double d = hypot3(to[0], to[1], to[2]);
  if (d > 5.0) return 0;
  double heading = 0;
  for (int j = 0; j < s->n; j++) heading += s->fish[j].a;
  heading /= s->n;
  double fwd[2] = {cos(heading), sin(heading)};
  double side[2] = {-sin(heading), cos(heading)};
  double b = atan2(to[0] * side[0] + to[2] * side[1],
                   to[0] * fwd[0] + to[2] * fwd[1]) * 180.0 / M_PI;
  if (fabs(b) > 50.0) return 0;
  *dist = d;
  *bearing = b;
  return 1;
}

static void steer(ReefSchool *s, int slot, double dt, ReefSim *sim) {
  ReefMinnow *f = &s->fish[slot];
  double *v = side_vel[slot];
  double centre[3];
  reef_school_centre(s, centre);
  double avg_v[3] = {0, 0, 0};
  int others = 0;
  for (int j = 0; j < s->n; j++) {
    if (j == slot) continue;
    for (int i = 0; i < 3; i++) avg_v[i] += side_vel[j][i];
    others++;
  }
  if (others)
    for (int i = 0; i < 3; i++) avg_v[i] /= others;

  double acc[3] = {0, 0, 0};
  double to_centre[3];
  for (int i = 0; i < 3; i++) to_centre[i] = centre[i] - f->p[i];
  double d = hypot3(to_centre[0], to_centre[1], to_centre[2]);
  if (d > 0.05)
    for (int i = 0; i < 3; i++) acc[i] += 0.5 * to_centre[i] / d;
  for (int i = 0; i < 3; i++) acc[i] += 0.7 * (avg_v[i] - v[i]);
  for (int j = 0; j < s->n; j++) {
    if (j == slot) continue;
    double diff[3];
    for (int i = 0; i < 3; i++) diff[i] = f->p[i] - s->fish[j].p[i];
    double dd = hypot3(diff[0], diff[1], diff[2]);
    if (dd > 0.01 && dd < 0.25) {
      double w = fmin(1.5 / dd, 3.0) / dd;
      for (int i = 0; i < 3; i++) acc[i] += diff[i] * w;
    }
  }
  /* lean(target, w) inlined at each JS call site, same order */
  if (s->mode == REEF_SCHOOL_FOOD) {
    const double *target = NULL;
    double w = 0;
    if (sim->has_morsel) {
      target = sim->morsel_pos;
      w = pinged(s, f->idx) ? 0.35 : 1.7;
    } else if (s->has_food) {
      target = s->food_target;
      w = 0.9;
    }
    if (target) {
      double to[3];
      for (int i = 0; i < 3; i++) to[i] = target[i] - f->p[i];
      double dd = fmax(hypot3(to[0], to[1], to[2]), 1e-6);
      for (int i = 0; i < 3; i++) acc[i] += w * to[i] / dd;
    }
  } else if (s->mode == REEF_SCHOOL_HIDE) {
    double to[3];
    for (int i = 0; i < 3; i++) to[i] = s->hide_spot[i] - f->p[i];
    double dd = fmax(hypot3(to[0], to[1], to[2]), 1e-6);
    for (int i = 0; i < 3; i++) acc[i] += 1.1 * to[i] / dd;
  } else if (s->mode == REEF_SCHOOL_SCHOOL && f->mote_idx != -1) {
    double mp[3];
    mote_pos(sim, f->mote_idx, mp);
    double to[3];
    for (int i = 0; i < 3; i++) to[i] = mp[i] - f->p[i];
    double dd = fmax(hypot3(to[0], to[1], to[2]), 1e-6);
    for (int i = 0; i < 3; i++) acc[i] += 0.9 * to[i] / dd;
  }
  acc[0] += 0.25 * reef_rng_normal(s->rng);
  acc[1] += 0.25 * 0.3 * reef_rng_normal(s->rng);
  acc[2] += 0.25 * reef_rng_normal(s->rng);
  double out[3];
  for (int i = 0; i < 3; i++)
    out[i] = fmax(SOFT_MIN[i] - f->p[i], 0) + fmax(f->p[i] - SOFT_MAX[i], 0);
  double pull = reef_clamp(hypot3(out[0], out[1], out[2]) / 0.4, 0, 1);
  if (pull > 0) {
    double to[3];
    for (int i = 0; i < 3; i++) to[i] = HOME[i] - f->p[i];
    double dd = fmax(hypot3(to[0], to[1], to[2]), 1e-6);
    double w = 2.0 * pull;
    for (int i = 0; i < 3; i++) acc[i] += w * to[i] / dd;
  }
  f->dart_t -= dt;
  if (f->dart_t <= 0) {
    v[0] += cos(f->a) * 1.0;
    v[2] += sin(f->a) * 1.0;
    f->burst_t = 0.45;
    f->dart_t = reef_rng_uniform(s->rng, 2.5, 7.0);
    /* sim.noteDart(): throttled event, mapped to header fields */
    if (sim->time - sim->last_dart >= 2.0) {
      sim->last_dart = sim->time;
      sim->dart_events += 1;
    }
  }
  double target_speed = f->burst_t > 0 ? 1.6 : 0.55;
  if (f->burst_t > 0) f->burst_t -= dt;
  for (int i = 0; i < 3; i++) v[i] += acc[i] * dt;
  double speed = hypot3(v[0], v[1], v[2]);
  if (speed > 1e-6) {
    double want = speed < target_speed ? target_speed : speed;
    want = fmin(want, 1.7);
    double scaled = speed + (want - speed) * fmin(1.0, 2.0 * dt);
    for (int i = 0; i < 3; i++) v[i] = v[i] / speed * scaled;
  }
  for (int i = 0; i < 3; i++) v[i] = reef_clamp(v[i], -1.7, 1.7);
  for (int i = 0; i < 3; i++) f->p[i] += v[i] * dt;
  int clamped_any = 0;
  for (int i = 0; i < 3; i++) {
    double c = reef_clamp(f->p[i], BOX_MIN[i], BOX_MAX[i]);
    if (c != f->p[i]) clamped_any = 1;
    f->p[i] = c;
  }
  if (clamped_any)
    for (int i = 0; i < 3; i++) v[i] *= 0.5;
  double sp = hypot3(v[0], v[1], v[2]);
  f->v = sp;
  if (sp > 0.05) {
    f->a = atan2(v[2], v[0]);
    f->th = reef_clamp(asin(reef_clamp(v[1] / fmax(sp, 1e-6), -0.6, 0.6)),
                       -0.6, 0.6);
  }
  if (sim->has_morsel) {
    track_piece(s, sim);
    if (!pinged(s, f->idx) && reef_dist3(sim->morsel_pos, f->p) < 0.17)
      ping(s, slot, sim);
  }
}

void reef_school_step(ReefSchool *s, double dt, ReefSim *sim) {
  s->decide_t -= dt;
  s->startle_cooldown -= dt;
  s->hide_t -= dt;
  if (s->hide_t <= 0 && s->mode == REEF_SCHOOL_HIDE) {
    s->mode = REEF_SCHOOL_SCHOOL;
    s->has_food = 0;
  }
  const double *clown = sim->fish.p;
  double centre[3];
  reef_school_centre(s, centre);
  if (s->startle_cooldown <= 0 && s->n &&
      reef_dist3(clown, centre) < 0.45) {
    double away[3];
    for (int i = 0; i < 3; i++) away[i] = centre[i] - clown[i];
    double nrm = fmax(hypot3(away[0], away[1], away[2]), 1e-6);
    for (int i = 0; i < 3; i++) away[i] /= nrm;
    for (int j = 0; j < s->n; j++) {
      for (int i = 0; i < 3; i++) side_vel[j][i] += away[i] * 1.2;
      s->fish[j].burst_t = 0.5;
    }
    s->startle_cooldown = 5.0;
    s->startles += 1;
    if (startle_n < (int)(sizeof startle_times / sizeof startle_times[0]))
      startle_times[startle_n++] = sim->time;
    int keep = 0;
    for (int j = 0; j < startle_n; j++)
      if (sim->time - startle_times[j] < 20.0)
        startle_times[keep++] = startle_times[j];
    startle_n = keep;
    int nearest = 0;
    for (int j = 1; j < s->n; j++)
      if (reef_dist3(s->fish[j].p, clown) <
          reef_dist3(s->fish[nearest].p, clown))
        nearest = j;
    reef_bank_note(&s->bank, "threats", clown, sim->time);
    /* JS event minnow_startle: no events[] in header */
    if (startle_n >= 2) {
      double safe[3];
      if (reef_bank_favorite_safe(&s->bank, safe))
        memcpy(s->hide_spot, safe, sizeof safe);
      else
        memcpy(s->hide_spot, HIDE_SPOT, sizeof HIDE_SPOT);
      s->has_hide = 1;
      reef_bank_note(&s->bank, "safe", s->hide_spot, sim->time);
      s->mode = REEF_SCHOOL_HIDE;
      s->hide_t = 6.0;
    }
  }
  if (s->decide_t <= 0) {
    s->decide_t = 2.0;
    double seen_dist, seen_bearing;
    int seen = sees_morsel(s, sim, &seen_dist, &seen_bearing);
    if (s->mode != REEF_SCHOOL_HIDE && sim->has_morsel && s->ping_count) {
      s->mode = REEF_SCHOOL_FOOD;
      s->has_food = 0;
    } else if (s->mode == REEF_SCHOOL_HIDE) {
      /* startled twice, hiding in the coral */
    } else if (seen) {
      s->mode = REEF_SCHOOL_FOOD;
      s->has_food = 0;
    } else {
      double spot[3];
      int has_spot = reef_bank_favorite_food(&s->bank, spot);
      /* JS short-circuit: rng drawn only when a spot exists */
      if (has_spot && reef_rng_next(s->rng) < 0.5) {
        s->mode = REEF_SCHOOL_FOOD;
        memcpy(s->food_target, spot, sizeof spot);
        s->has_food = 1;
        /* JS event minnow_bank_food learned_by info.by: unmapped */
      } else {
        if (s->mode != REEF_SCHOOL_HIDE) s->mode = REEF_SCHOOL_SCHOOL;
        s->has_food = 0;
      }
    }
  }
  feeding_step(s, sim);
  for (int j = 0; j < s->n; j++) steer(s, j, dt, sim);
}
