/* The Reef Code — the clownfish. Ported from docs/reef.js lines
   134-382 (class Clownfish) against reef_core.h: same constants,
   same math, same RNG call order, same choice/why strings.
   Modes: cruise / to_anemone / rest / hunt.
   Choices land in sim->choices_* and every choice / mode change is
   recorded through reef_life_record (see reef_life.c for the event
   conventions). The JS choice record's rounded probability `p` has
   no field in the header and is dropped; it affected nothing but
   the event log. */
#include "reef_core.h"
#include <stdio.h>

#define THRUST 2.1
#define DRAG2 2.2
#define DRAG1 0.6
#define PREY_PAUSE 0.55

static const double SOFT_MIN[3] = {-2.0, -0.8, -1.3};
static const double SOFT_MAX[3] = {2.0, 0.9, 0.8};
static const double BOX_MIN[3] = {-2.2, -0.9, -1.4};
static const double BOX_MAX[3] = {2.2, 1.0, 0.9};
static const double HOME[3] = {0.05, -0.1, 0.0};
static const double ANEMONE_REST[3] = {0.16, 0.05, 0.27};

/* JS dist3 / Math.hypot(a, b, c) */
static double hypot3(double x, double y, double z) {
  return hypot(hypot(x, y), z);
}
static double dist3(const double a[3], const double b[3]) {
  return hypot3(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
}

const char *reef_mode_name(int mode) {
  switch (mode) {
    case REEF_MODE_CRUISE: return "cruise";
    case REEF_MODE_TO_ANEMONE: return "to_anemone";
    case REEF_MODE_REST: return "rest";
    case REEF_MODE_HUNT: return "hunt";
    default: return "unknown";
  }
}

void reef_clownfish_init(ReefClownfish *f, ReefRng *rng, ReefLife *life) {
  if (!f) return;
  memset(f, 0, sizeof *f);
  f->rng = rng;
  f->life = life;
  f->p[0] = 1.05; f->p[1] = 0.30; f->p[2] = 0.20;
  f->prev_p[0] = f->p[0]; f->prev_p[1] = f->p[1]; f->prev_p[2] = f->p[2];
  f->a = M_PI + 0.5;
  f->th = 0.0;
  f->v = 0.0; f->e = 0.0; f->phi = 0.0; f->hz = 0.70;
  f->spin = 0.0; f->slowing = 0.0;
  f->mode = REEF_MODE_CRUISE;
  f->mode_t = reef_rng_uniform(rng, 4.0, 9.0);
  f->want = reef_rng_uniform(rng, 0.5, 0.8);
  f->cruise_a = f->a; f->cruise_th = 0.0;
  f->stare_t = 0.0; f->rest_t = 0.0;
  snprintf(f->choice, sizeof f->choice, "%s", "nothing yet");
  f->choice_why[0] = '\0';
  f->ignore_until = 0.0;
  f->last_rest_end = -999.0; f->last_rest_start = 0.0;
}

void reef_clownfish_pose(ReefClownfish *f, double place[3], double *yaw,
                         double *pitch) {
  if (!f) return;
  double wag = 0.05 * (0.4 + f->e) * sin(f->phi + 0.8);
  if (place) {
    place[0] = f->p[0]; place[1] = f->p[1]; place[2] = f->p[2];
  }
  if (yaw) *yaw = M_PI - f->a + wag;
  if (pitch) *pitch = -f->th;
}

double reef_clownfish_speed(ReefClownfish *f) {
  return f ? fabs(f->v) : 0.0;
}

static void rest_target(ReefClownfish *f, double out[3]) {
  if (f->life && reef_life_favorite_rest(f->life, out)) return;
  out[0] = ANEMONE_REST[0];
  out[1] = ANEMONE_REST[1];
  out[2] = ANEMONE_REST[2];
}

static void set_mode(ReefClownfish *f, ReefSim *sim, int mode) {
  if (f->mode == mode) return;
  f->mode = mode;
  if (mode == REEF_MODE_CRUISE) {
    f->mode_t = reef_rng_uniform(f->rng, 4.0, 9.0);
    f->want = reef_rng_uniform(f->rng, 0.5, 0.8);
    f->cruise_a = f->a + reef_rng_uniform(f->rng, -0.6, 0.6);
    f->cruise_th = reef_rng_uniform(f->rng, -0.2, 0.2);
  } else if (mode == REEF_MODE_TO_ANEMONE) {
    f->mode_t = 25.0; f->want = 0.6;
  } else if (mode == REEF_MODE_REST) {
    f->mode_t = 30.0; f->want = 0.0;
  } else if (mode == REEF_MODE_HUNT) {
    f->mode_t = 20.0; f->stare_t = PREY_PAUSE; f->want = 2.1;
  }
  if (mode == REEF_MODE_REST) {
    /* JS records pos rounded to 0.01 (Math.round halves toward +inf) */
    double pos[3];
    for (int i = 0; i < 3; i++) pos[i] = floor(f->p[i] * 100 + 0.5) / 100;
    reef_life_record(sim, "fish_mode", pos, -1);
  } else {
    reef_life_record(sim, "fish_mode", NULL, -1);
  }
}

/* 100-degree eye view; returns 1 and fills dist/center when seen. */
static int sees_morsel(ReefClownfish *f, ReefSim *sim, double *dist,
                       int *center) {
  if (!sim->has_morsel) return 0;
  double to[3] = {sim->morsel_pos[0] - f->p[0],
                  sim->morsel_pos[1] - f->p[1],
                  sim->morsel_pos[2] - f->p[2]};
  double d = hypot3(to[0], to[1], to[2]);
  if (d > 5.0) return 0;
  double fwd[2] = {cos(f->a), sin(f->a)};
  double side[2] = {-sin(f->a), cos(f->a)};
  double b = atan2(to[0] * side[0] + to[2] * side[1],
                   to[0] * fwd[0] + to[2] * fwd[1]) * 180 / M_PI;
  if (fabs(b) > 50.0) return 0;
  if (dist) *dist = d;
  if (center) *center = fabs(b) < 6.0 ? 1 : 0;
  return 1;
}

static void record_choice(ReefClownfish *f, ReefSim *sim, const char *chose,
                          const char *why) {
  snprintf(f->choice, sizeof f->choice, "%s", chose);
  snprintf(f->choice_why, sizeof f->choice_why, "%s", why);
  if (strcmp(chose, "hunt") == 0) sim->choices_hunt++;
  else if (strcmp(chose, "ignore") == 0) sim->choices_ignore++;
  else if (strcmp(chose, "rest") == 0) sim->choices_rest++;
  else if (strcmp(chose, "pass") == 0) sim->choices_pass++;
  else if (strcmp(chose, "give_up") == 0) sim->choices_give_up++;
  else if (strcmp(chose, "wander") == 0) sim->choices_wander++;
  else if (strcmp(chose, "food_spot") == 0) sim->choices_food_spot++;
  else if (strcmp(chose, "anemone") == 0) sim->choices_anemone++;
  else if (strcmp(chose, "leave_rest") == 0) sim->choices_leave_rest++;
  char event[64];
  snprintf(event, sizeof event, "choice:%s", chose);
  reef_life_record(sim, event, NULL, -1);
}

/* JS `${Math.round(d * 100) / 100}`: two decimals, trailing zeros
   dropped ("1.23", "1.2", "1", "0.5"). */
static void fmt_dist(double d, char *buf, size_t cap) {
  double d_txt = floor(d * 100 + 0.5) / 100;
  snprintf(buf, cap, "%.2f", d_txt);
  char *dot = strchr(buf, '.');
  if (dot) {
    char *end = buf + strlen(buf) - 1;
    while (end > dot && *end == '0') *end-- = '\0';
    if (end == dot) *end = '\0';
  }
}

static int decide_morsel(ReefClownfish *f, ReefSim *sim, double rest_factor) {
  double seen_dist;
  int seen_center;
  if (!sees_morsel(f, sim, &seen_dist, &seen_center)) return 0;
  sim->choices_sightings++;
  double p = 0.50;
  int food_here = 0;
  double spot[3];
  if (f->life && reef_life_food_spot(f->life, spot) && sim->has_morsel &&
      dist3(sim->morsel_pos, spot) < 0.5) {
    food_here = 1;
    p += 0.20;
  }
  if (seen_center) p += 0.10;
  double sr = reef_life_hunt_success(f->life);
  if (sr >= 0) p += 0.20 * (sr - 0.5); /* JS: sr !== null */
  p = reef_clamp(p * rest_factor, 0.15, 0.90);
  char d_txt[32], why[128];
  fmt_dist(seen_dist, d_txt, sizeof d_txt);
  if (reef_rng_next(f->rng) < p) {
    snprintf(why, sizeof why, "saw morsel %sm%s", d_txt,
             food_here ? ", food was here before" : "");
    record_choice(f, sim, "hunt", why);
    set_mode(f, sim, REEF_MODE_HUNT);
    return 1;
  }
  snprintf(why, sizeof why, "ignored morsel %sm, kept swimming", d_txt);
  record_choice(f, sim, "ignore", why);
  f->ignore_until = sim->time + reef_rng_uniform(f->rng, 3.0, 8.0);
  return 0;
}

static void decide_cruise(ReefClownfish *f, ReefSim *sim) {
  double spot[3];
  int has_spot = f->life && reef_life_food_spot(f->life, spot);
  /* options in JS order: wander 0.45, [food_spot 0.30], anemone 0.25 */
  const char *names[3];
  double weights[3];
  int n_opt = 0;
  names[n_opt] = "wander"; weights[n_opt++] = 0.45;
  if (has_spot) { names[n_opt] = "food_spot"; weights[n_opt++] = 0.30; }
  names[n_opt] = "anemone"; weights[n_opt++] = 0.25;
  double total = 0;
  for (int i = 0; i < n_opt; i++) total += weights[i];
  double r = reef_rng_next(f->rng) * total;
  const char *pick = names[n_opt - 1];
  for (int i = 0; i < n_opt; i++) {
    r -= weights[i];
    if (r <= 0) { pick = names[i]; break; }
  }
  if (strcmp(pick, "wander") == 0 || strcmp(pick, "food_spot") == 0) {
    record_choice(f, sim, pick,
                  strcmp(pick, "wander") == 0
                      ? "no place in mind, just swimming"
                      : "checking where food showed up before");
    set_mode(f, sim, REEF_MODE_CRUISE);
    f->mode_t = reef_rng_uniform(f->rng, 4.0, 9.0);
    f->want = reef_rng_uniform(f->rng, 0.5, 0.8);
    if (strcmp(pick, "wander") == 0) {
      f->cruise_a = f->a + reef_rng_uniform(f->rng, -0.6, 0.6);
      f->cruise_th = reef_rng_uniform(f->rng, -0.2, 0.2);
    } else {
      double to[3] = {spot[0] - f->p[0], spot[1] - f->p[1],
                      spot[2] - f->p[2]};
      double d = fmax(hypot3(to[0], to[1], to[2]), 1e-6);
      f->cruise_a = atan2(to[2], to[0]);
      f->cruise_th = asin(reef_clamp(to[1] / d, -0.6, 0.6));
    }
  } else {
    record_choice(f, sim, "anemone", "going to visit the anemone");
    set_mode(f, sim, REEF_MODE_TO_ANEMONE);
  }
}

static int decide_rest(ReefClownfish *f, ReefSim *sim) {
  double fav[3], target[3];
  int has_fav = f->life && reef_life_favorite_rest(f->life, fav);
  rest_target(f, target);
  double p = 0.50;
  int is_fav = 0;
  if (has_fav && dist3(target, fav) < 0.3) { is_fav = 1; p += 0.20; }
  if (sim->time - f->last_rest_end > 60.0) p += 0.10;
  p = reef_clamp(p, 0.20, 0.85);
  if (reef_rng_next(f->rng) < p) {
    char why[128];
    snprintf(why, sizeof why, "resting here%s",
             is_fav ? ", its favourite spot" : "");
    record_choice(f, sim, "rest", why);
    f->last_rest_start = sim->time;
    set_mode(f, sim, REEF_MODE_REST);
    f->rest_t = reef_rng_uniform(f->rng, 2.0, 5.0);
    return 1;
  }
  record_choice(f, sim, "pass", "passed the anemone by, kept swimming");
  decide_cruise(f, sim);
  return 0;
}

static void give_up(ReefClownfish *f, ReefSim *sim, const char *why) {
  record_choice(f, sim, "give_up", why);
  if (f->mode == REEF_MODE_HUNT)
    reef_life_record(sim, "choice_outcome", NULL, 0);
  decide_cruise(f, sim);
}

void reef_clownfish_step(ReefClownfish *f, double dt, ReefSim *sim) {
  if (!f || !sim || !f->rng) return;
  ReefRng *rng = f->rng;
  f->cruise_a += 0.45 * sqrt(dt) * reef_rng_normal(rng);
  f->cruise_th = reef_clamp(
      f->cruise_th - 0.30 * f->cruise_th * dt +
          0.25 * sqrt(dt) * reef_rng_normal(rng),
      -0.45, 0.45);
  f->mode_t -= dt;
  int morsel_ready = sim->has_morsel && sim->morsel_age > PREY_PAUSE &&
                     sim->time >= f->ignore_until;
  if (f->mode == REEF_MODE_CRUISE) {
    if (morsel_ready) decide_morsel(f, sim, 1.0);
    else if (f->mode_t <= 0) decide_cruise(f, sim);
  } else if (f->mode == REEF_MODE_TO_ANEMONE) {
    double target[3];
    rest_target(f, target);
    if (morsel_ready) decide_morsel(f, sim, 0.8);
    else if (dist3(f->p, target) < 0.25) decide_rest(f, sim);
    else if (f->mode_t <= 0) {
      record_choice(f, sim, "give_up", "gave up going to the anemone");
      decide_cruise(f, sim);
    }
  } else if (f->mode == REEF_MODE_REST) {
    f->rest_t -= dt;
    if (morsel_ready) {
      if (decide_morsel(f, sim, 0.6)) f->last_rest_end = sim->time;
    } else if (f->rest_t <= 0 || f->mode_t <= 0) {
      record_choice(f, sim, "leave_rest", "rested enough, moving on");
      f->last_rest_end = sim->time;
      decide_cruise(f, sim);
    }
  } else if (f->mode == REEF_MODE_HUNT) {
    if (!sim->has_morsel) decide_cruise(f, sim);
    else if (f->mode_t <= 0) give_up(f, sim, "had enough of this hunt");
    else if (!sees_morsel(f, sim, NULL, NULL) &&
             reef_rng_next(rng) < 0.08 * dt)
      give_up(f, sim, "lost sight of the morsel");
  }

  double want_a, want_th, want;
  if (f->mode == REEF_MODE_CRUISE) {
    want_a = f->cruise_a; want_th = f->cruise_th; want = f->want;
  } else if (f->mode == REEF_MODE_TO_ANEMONE) {
    double t[3];
    rest_target(f, t);
    double to[3] = {t[0] - f->p[0], t[1] - f->p[1], t[2] - f->p[2]};
    double d = fmax(hypot3(to[0], to[1], to[2]), 1e-6);
    want_a = atan2(to[2], to[0]);
    want_th = asin(reef_clamp(to[1] / d, -0.6, 0.6));
    want = f->want;
  } else if (f->mode == REEF_MODE_REST) {
    want_a = f->a; want_th = f->th; want = 0.0;
  } else {
    /* hunt: JS dereferences sim.morsel here; reachable only with a
       morsel present (decide paths above leave hunt otherwise). */
    double to[3] = {sim->morsel_pos[0] - f->p[0],
                    sim->morsel_pos[1] - f->p[1],
                    sim->morsel_pos[2] - f->p[2]};
    double d = fmax(hypot3(to[0], to[1], to[2]), 1e-6);
    want_a = atan2(to[2], to[0]);
    want_th = asin(reef_clamp(to[1] / d, -0.6, 0.6));
    if (f->stare_t > 0) { f->stare_t -= dt; want = 0.05; }
    else want = d > 0.5 ? 2.1 : 0.9;
  }

  /* near a wall: turn home (the further out, the harder the pull) */
  double out[3];
  for (int i = 0; i < 3; i++)
    out[i] = fmax(SOFT_MIN[i] - f->p[i], 0) + fmax(f->p[i] - SOFT_MAX[i], 0);
  double pull = reef_clamp(hypot3(out[0], out[1], out[2]) / 0.4, 0, 1);
  if (pull > 0) {
    double to_home[3] = {HOME[0] - f->p[0], HOME[1] - f->p[1],
                         HOME[2] - f->p[2]};
    double d = fmax(hypot3(to_home[0], to_home[1], to_home[2]), 1e-6);
    double home_a = atan2(to_home[2], to_home[0]);
    double home_th = asin(reef_clamp(to_home[1] / d, -0.6, 0.6));
    want_a += reef_angwrap(home_a - want_a) * pull;
    want_th = want_th * (1 - pull) + home_th * pull;
  }

  double swing = reef_angwrap(want_a - f->a);
  double eager = f->mode == REEF_MODE_REST ? 0.35 : 0.5 + 2.4 * f->e;
  double cos_swing = fmax(cos(swing), 0);
  want *= 0.40 + 0.60 * cos_swing * cos_swing;
  double prev_a = f->a;
  f->a += reef_clamp(swing * eager, -1.9, 1.9) * dt;
  f->th = reef_clamp(f->th + (want_th - f->th) * 0.7 * eager * dt, -0.6, 0.6);
  f->e = reef_clamp(f->e + (want - f->e) *
      (want < f->e ? 2.2 : 1.1 + 2.2 * fmax(want - 1.2, 0)) * dt, 0, 2.1);
  f->hz = 0.70 + 1.05 * f->e;
  f->phi += REEF_TAU * f->hz * dt;
  double sin_phi = sin(f->phi - 0.9);
  double push = THRUST * f->e * (0.30 + 0.70 * sin_phi * sin_phi);
  double v_old = f->v;
  f->v += (push - DRAG2 * f->v * fabs(f->v) - DRAG1 * f->v) * dt;
  f->slowing = fmax(-(f->v - v_old) / dt, 0);
  f->spin = (f->a - prev_a) / dt;
  f->prev_p[0] = f->p[0]; f->prev_p[1] = f->p[1]; f->prev_p[2] = f->p[2];
  double dir[3] = {cos(f->a) * cos(f->th), sin(f->th),
                   sin(f->a) * cos(f->th)};
  int clamped = 0;
  for (int i = 0; i < 3; i++) {
    f->p[i] = f->p[i] + f->v * dt * dir[i];
    double c = reef_clamp(f->p[i], BOX_MIN[i], BOX_MAX[i]);
    if (c != f->p[i]) clamped = 1;
    /* JS only assigns the clamped vector if some coordinate changed;
       assigning per-coordinate is identical since unchanged
       coordinates clamp to themselves. */
    f->p[i] = c;
  }
  if (clamped) f->v *= 0.5;
}
