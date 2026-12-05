/* reef_sim.c — MOTES + Anemone + LazyCamera + ReefSim, ported
   faithfully from docs/reef.js lines 792-1223 (MOTES 792-799,
   Anemone 824-1052, LazyCamera 1053-1072, ReefSim 1073-1223).
   Same math, same RNG order, same constants. Anemone arrays are
   float32 exactly where JS used Float32Array: every store rounds to
   float, every read promotes back to double, as in JS.
   Clownfish / school / life are other files; header API only. */
#include "reef_core.h"
#include <stdio.h>

/* constants from reef.js outside the ported range */
#define REF 22.0
#define W1 (3 * REEF_TAU / REF)
#define W2 (4 * REEF_TAU / REF)
#define W3 (8 * REEF_TAU / REF)
#define PREY_BITE 0.12
#define MOUTH 0.45
#define PREY_MIN_GAP 14.0
#define PREY_MAX_GAP 30.0
#define PREY_LIFE 25.0
static const double PREY_DRIFT[3] = {-0.020, -0.055, 0.0};

/* [motes] plankton: 300 scattered + 170 in the anemone bed,
   mulberry(23), uniform draws in x,y,z order per mote. */
#define MOTE_FADE 1.6
#define WAKE_RATE 130.0
#define GLOW_FADE 0.7
#define GLOW_RUN 13.0

/* Values are generated at runtime by reef_motes_init() exactly as
   JS builds MOTES. Plain writable array (darwin has no alias
   attribute); readers treat it as read-only after init. */
double REEF_MOTES_POS[REEF_MOTES][3];

void reef_motes_init(void) {
  ReefRng m = {23, 0, 0};
  int i = 0;
  for (int n = 0; n < 300; n++, i++) {
    REEF_MOTES_POS[i][0] = reef_rng_uniform(&m, -3.0, 3.1);
    REEF_MOTES_POS[i][1] = reef_rng_uniform(&m, -1.25, 1.0);
    REEF_MOTES_POS[i][2] = reef_rng_uniform(&m, -1.7, 1.2);
  }
  for (int n = 0; n < 170; n++, i++) {
    REEF_MOTES_POS[i][0] = reef_rng_uniform(&m, -1.9, 1.9);
    REEF_MOTES_POS[i][1] = reef_rng_uniform(&m, -0.85, -0.10);
    REEF_MOTES_POS[i][2] = reef_rng_uniform(&m, -1.55, -0.70);
  }
}

/* [anemone]
   Every arm is a chain of nodes rooted on a mound. Each step:
   water drags a node towards the local current (the surge + the wake
   of the fish), the arm bends itself a little, its springiness pulls
   each node back towards its rest place, no node may be inside the
   fish, and the links keep their length. An arm the fish has touched
   lights up where it was touched; the light runs out to the tip. */
static const double MOUND[3] = {1.10, 0.36, 0.80};
const double REEF_LAYOUT_WEED[3] = {0.05, -1.02, 0.40};
#define ARM_R 0.043
static const double FISH_C[3] = {0.08, 0.0, 0.0};
static const double FISH_R[3] = {0.60, 0.30, 0.17};

static void current_at(double x, double y, double z, double t, double out[3]) {
  (void)y;
  out[0] = 0.62 * sin(W1 * t - 1.3 * x) + 0.16 * sin(W3 * t + 2.0 * z);
  out[1] = 0.10 * cos(W1 * t - 1.3 * x);
  out[2] = 0.08 * cos(W2 * t + 3.0 * x);
}

void reef_anemone_init(ReefAnemone *a, const double centre[3]) {
  memset(a, 0, sizeof *a);
  a->centre[0] = centre[0]; a->centre[1] = centre[1]; a->centre[2] = centre[2];
  ReefRng ra = {11, 0, 0}, rb = {31, 0, 0};
  double lon[REEF_ARMS], lat[REEF_ARMS], len[REEF_ARMS], curl[REEF_ARMS][2];
  for (int i = 0; i < REEF_ARMS; i++) {
    lon[i] = reef_rng_next(&ra) * REEF_TAU;
    lat[i] = 0.06 + 1.12 * pow(reef_rng_next(&ra), 1.15);
    len[i] = 0.60 + 0.42 * reef_rng_next(&ra);
    reef_rng_next(&ra);                    /* kept so the dice roll alike */
    curl[i][0] = reef_rng_normal(&ra) * 0.42;
    curl[i][1] = reef_rng_normal(&ra) * 0.42;
    a->beat[i][0] = 4 + reef_rng_int(&rb, 5);
    a->beat[i][1] = 4 + reef_rng_int(&rb, 5);
    a->phase[i][0] = reef_rng_next(&rb) * REEF_TAU;
    a->phase[i][1] = reef_rng_next(&rb) * REEF_TAU;
  }
  for (int i = 0; i < REEF_ARMS; i++) {
    double normal[3] = {sin(lat[i]) * cos(lon[i]), cos(lat[i]),
                        sin(lat[i]) * sin(lon[i])};
    double root[3];
    for (int k = 0; k < 3; k++) root[k] = centre[k] + normal[k] * MOUND[k];
    double aim[3] = {normal[0] * 1.05,
                     fmax(normal[1] * 0.7 + 0.42, 0.30),
                     normal[2] * 1.0};
    double an = hypot(hypot(aim[0], aim[1]), aim[2]);
    for (int k = 0; k < 3; k++) aim[k] /= an;
    double side[3] = {aim[1], -aim[0], 0};  /* cross(aim,[0,0,1]) negated */
    double sn = fmax(hypot(hypot(side[0], side[1]), side[2]), 1e-9);
    for (int k = 0; k < 3; k++) side[k] /= sn;
    double fore[3] = {aim[1] * side[2] - aim[2] * side[1],
                      aim[2] * side[0] - aim[0] * side[2],
                      aim[0] * side[1] - aim[1] * side[0]};
    for (int k = 0; k < 3; k++) { a->side[i][k] = side[k]; a->fore[i][k] = fore[k]; }
    a->back[i] = (float)reef_clamp(
        (root[2] - centre[2] + MOUND[2]) / (2 * MOUND[2]), 0, 1);
    for (int j = 0; j < REEF_NODES; j++) {
      double u = (double)j / (REEF_NODES - 1);
      double bend = 2.2 * (u * u - 0.55 * pow(u, 3));
      int o = (i * REEF_NODES + j) * 3;
      for (int k = 0; k < 3; k++)
        a->rest[o + k] = (float)(root[k] + len[i] * (aim[k] * u +
            bend * (side[k] * curl[i][0] + fore[k] * curl[i][1])));
      a->rest[o + 1] = (float)(a->rest[o + 1] + 0.20 * len[i] * u * u);
    }
    for (int j = 0; j < REEF_NODES - 1; j++) {
      int o = (i * REEF_NODES + j) * 3, oo = (i * (REEF_NODES - 1) + j) * 3;
      double d = 0;
      for (int k = 0; k < 3; k++) {
        a->offset[oo + k] = (float)(a->rest[o + 3 + k] - a->rest[o + k]);
        d += pow((double)a->offset[oo + k], 2);
      }
      a->link[i * (REEF_NODES - 1) + j] = (float)sqrt(d);
    }
  }
  memcpy(a->x, a->rest, sizeof a->x);
  for (int j = 0; j < REEF_NODES; j++) {
    double u = (double)j / (REEF_NODES - 1);
    a->drag[j] = (float)(1.2 + 4.2 * pow(u, 1.2));
    if (j < REEF_NODES - 1) {
      double uu = (double)(j + 1) / (REEF_NODES - 1);
      a->stiff[j] = (float)(0.20 * pow(1 - uu, 2.2) + 0.012);
    }
  }
  /* glow/lit/off/wake start zeroed by the memset above */
  for (int k = 0; k < REEF_WAKE; k++) a->born[k] = -99.0f;
  a->owed = 0.0;
  a->dice.s = 7; a->dice.has_spare = 0; a->dice.spare = 0;
  a->now = 0.0;
}

void reef_anemone_step(ReefAnemone *a, const double place[3], double yaw,
                       double roll, const double earlier[3], double t) {
  float *x = a->x, *v = a->v;
  float prev[REEF_ARMS * REEF_NODES * 3];
  uint8_t touched[REEF_ARMS * REEF_NODES];
  memcpy(prev, x, sizeof prev);
  memset(touched, 0, sizeof touched);
  double flow[3];
  double fish_vel[3];
  for (int k = 0; k < 3; k++) fish_vel[k] = (place[k] - earlier[k]) / REEF_STEP;
  for (int i = 0; i < REEF_ARMS; i++) {
    for (int j = 0; j < REEF_NODES; j++) {
      int o = (i * REEF_NODES + j) * 3;
      current_at(x[o], x[o + 1], x[o + 2], t, flow);
      double dx = x[o] - place[0], dy = x[o + 1] - place[1],
             dz = x[o + 2] - place[2];
      double near = exp(-(dx * dx + dy * dy + dz * dz) / 0.10);
      double u = (double)j / (REEF_NODES - 1);
      double beat0 = a->beat[i][0] * REEF_TAU / REF * t - 5.0 * u + a->phase[i][0];
      double beat1 = a->beat[i][1] * REEF_TAU / REF * t - 5.0 * u + a->phase[i][1];
      double life = 0.34 * pow(u, 0.7);
      for (int k = 0; k < 3; k++) {
        flow[k] += 0.9 * near * fish_vel[k] +
            life * (sin(beat0) * a->side[i][k] +
                    0.7 * sin(beat1) * a->fore[i][k]);
        v[o + k] = (float)(v[o + k] + a->drag[j] * (flow[k] - v[o + k]) * REEF_STEP);
      }
      if (j == 0) { v[o] = v[o + 1] = v[o + 2] = 0; }
      x[o]     = (float)(x[o]     + v[o]     * REEF_STEP);
      x[o + 1] = (float)(x[o + 1] + v[o + 1] * REEF_STEP);
      x[o + 2] = (float)(x[o + 2] + v[o + 2] * REEF_STEP);
    }
  }
  double cy = cos(yaw), sy = sin(yaw);
  double cz = cos(roll), sz = sin(roll);
  double fy = cos(yaw), fyy = sin(yaw);
  double fz = cos(roll), fzz = sin(roll);
  for (int pass = 0; pass < 2; pass++) {
    for (int i = 0; i < REEF_ARMS; i++) {
      for (int j = 1; j < REEF_NODES; j++) {
        int o = (i * REEF_NODES + j) * 3, oo = (i * (REEF_NODES - 1) + j - 1) * 3;
        double stiff = a->stiff[j - 1];
        for (int k = 0; k < 3; k++)
          x[o + k] = (float)(x[o + k] +
              stiff * (x[o - 3 + k] + a->offset[oo + k] - x[o + k]));
      }
      /* no node inside the fish: pushed out to the fish's skin */
      for (int j = 0; j < REEF_NODES; j++) {
        int o = (i * REEF_NODES + j) * 3;
        double px = x[o] - place[0], py = x[o + 1] - place[1],
               pz = x[o + 2] - place[2];
        /* rot_y(-yaw) then rot_z(-roll) */
        double lx = cy * px - sy * pz, lz = sy * px + cy * pz, ly = py;
        double rx = cz * lx + sz * ly, ry = -sz * lx + cz * ly;
        lx = rx; ly = ry;
        double ex = (lx - FISH_C[0]) / (FISH_R[0] + ARM_R);
        double ey = (ly - FISH_C[1]) / (FISH_R[1] + ARM_R);
        double ez = (lz - FISH_C[2]) / (FISH_R[2] + ARM_R);
        double d = hypot(hypot(ex, ey), ez);
        if (d < 1) {
          touched[i * REEF_NODES + j] = 1;
          double s = 1 / fmax(d, 1e-6);
          double ox = ex * s * (FISH_R[0] + ARM_R) + FISH_C[0];
          double oy = ey * s * (FISH_R[1] + ARM_R) + FISH_C[1];
          double oz = ez * s * (FISH_R[2] + ARM_R) + FISH_C[2];
          /* rot_z(roll) then rot_y(yaw) */
          double bx = fz * ox - fzz * oy, by = fzz * ox + fz * oy;
          ox = bx; oy = by;
          double wx = fy * ox + fyy * oz, wz = -fyy * ox + fy * oz;
          x[o]     = (float)(x[o]     + 0.5 * (wx + place[0] - x[o]));
          x[o + 1] = (float)(x[o + 1] + 0.5 * (oy + place[1] - x[o + 1]));
          x[o + 2] = (float)(x[o + 2] + 0.5 * (wz + place[2] - x[o + 2]));
        }
      }
      int root_o = i * REEF_NODES * 3;
      x[root_o] = a->rest[root_o];
      x[root_o + 1] = a->rest[root_o + 1];
      x[root_o + 2] = a->rest[root_o + 2];
      for (int j = 1; j < REEF_NODES; j++) {
        int o = (i * REEF_NODES + j) * 3;
        double dx = x[o] - x[o - 3], dy = x[o + 1] - x[o - 2],
               dz = x[o + 2] - x[o - 1];
        double d = fmax(hypot(hypot(dx, dy), dz), 1e-9);
        double link = a->link[i * (REEF_NODES - 1) + j - 1];
        x[o]     = (float)(x[o - 3] + dx / d * link);
        x[o + 1] = (float)(x[o - 2] + dy / d * link);
        x[o + 2] = (float)(x[o - 1] + dz / d * link);
      }
    }
  }
  for (int n = 0; n < REEF_ARMS * REEF_NODES; n++) {
    int o = n * 3;
    double vx = (x[o] - prev[o]) / REEF_STEP * 0.985;
    double vy = (x[o + 1] - prev[o + 1]) / REEF_STEP * 0.985;
    double vz = (x[o + 2] - prev[o + 2]) / REEF_STEP * 0.985;
    double fast = hypot(hypot(vx, vy), vz);
    double cap = fmin(1.0, 1.1 / fmax(fast, 1e-6));
    v[o] = (float)(vx * cap); v[o + 1] = (float)(vy * cap);
    v[o + 2] = (float)(vz * cap);
  }
  for (int i = 0; i < REEF_ARMS; i++) {
    int o = i * REEF_NODES * 3;
    v[o] = v[o + 1] = v[o + 2] = 0;
  }
  /* touch glow: light runs out to the tip and fades */
  double speed = reef_dist3(place, earlier) / REEF_STEP;
  double rush_base = reef_clamp((speed - 0.55) * 3.0, 0, 1);
  double decay = exp(-REEF_STEP / GLOW_FADE);
  for (int i = 0; i < REEF_ARMS; i++) {
    double prev_glow = 0;
    for (int j = 0; j < REEF_NODES; j++) {
      int n = i * REEF_NODES + j, o = n * 3;
      double g = a->glow[n] * decay;
      if (j > 0) g += GLOW_RUN * REEF_STEP * (prev_glow - a->glow[n]);
      prev_glow = a->glow[n];
      double dx = x[o] - place[0], dy = x[o + 1] - place[1],
             dz = x[o + 2] - place[2];
      double rush = rush_base * exp(-(dx * dx + dy * dy + dz * dz) / 0.16);
      a->glow[n] = (float)fmax(g, fmax(touched[n] ? 1.0 : 0, 0.8 * rush));
    }
  }
  /* plankton flash + drift as the fish rushes by */
  double flash_base = reef_clamp((speed - 0.42) * 2.4, 0, 1);
  double lit_decay = exp(-REEF_STEP / MOTE_FADE);
  double off_decay = exp(-REEF_STEP / 2.2);
  for (int idx = 0; idx < REEF_MOTES; idx++) {
    const double *m = REEF_MOTES_POS[idx];
    int oo = idx * 3;
    double dx = m[0] + a->off[oo] - place[0];
    double dy = m[1] + a->off[oo + 1] - place[1];
    double dz = m[2] + a->off[oo + 2] - place[2];
    double gap = dx * dx + dy * dy + dz * dz;
    double flash = flash_base * exp(-gap / 0.22) + 0.35 * exp(-gap / 0.03);
    a->lit[idx] = (float)fmax(a->lit[idx] * lit_decay, reef_clamp(flash, 0, 1));
    double drag_w = 0.55 * exp(-gap / 0.10);
    for (int k = 0; k < 3; k++)
      a->off[oo + k] = (float)(a->off[oo + k] * off_decay +
                               drag_w * (place[k] - earlier[k]));
  }
  /* wake sparks behind the tail at speed */
  a->owed += WAKE_RATE * reef_clamp((speed - 0.50) / 0.30, 0, 1) * REEF_STEP;
  double heading[3];
  for (int k = 0; k < 3; k++) heading[k] = place[k] - earlier[k];
  double hn = fmax(hypot(hypot(heading[0], heading[1]), heading[2]), 1e-9);
  while (a->owed >= 1) {
    a->owed -= 1;
    int k = reef_rng_int(&a->dice, REEF_WAKE), o = k * 3;
    double back = reef_rng_uniform(&a->dice, 0.30, 0.85);
    a->wake[o]     = (float)(place[0] - heading[0] / hn * back +
                             reef_rng_normal(&a->dice) * 0.07);
    a->wake[o + 1] = (float)(place[1] - heading[1] / hn * back +
                             reef_rng_normal(&a->dice) * 0.20);
    a->wake[o + 2] = (float)(place[2] - heading[2] / hn * back +
                             reef_rng_normal(&a->dice) * 0.16);
    a->born[k] = (float)t;
  }
  for (int k = 0; k < REEF_WAKE; k++)
    a->wake[k * 3 + 1] = (float)(a->wake[k * 3 + 1] + 0.04 * REEF_STEP);
  a->now = t;
}

/* a lazy camera: keeps the fish near the middle, a moment late,
   and leans in when the fish slows down */
static void camera_init(ReefCamera *c, ReefClownfish *fish) {
  c->x = fish->p[0]; c->y = fish->p[1]; c->z = fish->p[2];
  c->lead = cos(fish->a);
  c->zoom = 1.34;
}
static void camera_step(ReefCamera *c, double dt, ReefClownfish *fish) {
  c->x += (fish->p[0] - c->x) * dt / 0.55;
  c->y += (fish->p[1] - c->y) * dt / 0.8;
  c->z += (fish->p[2] - c->z) * dt / 0.9;
  c->lead += (cos(fish->a) - c->lead) * dt / 0.9;
  double target = 1.34 - 0.52 * reef_clamp(fabs(fish->v) / 0.75, 0, 1) -
      0.22 * reef_clamp((fabs(fish->v) - 0.58) / 0.28, 0, 1);
  c->zoom += (target - c->zoom) * dt / 1.0;
}

/* the live world: one clownfish (his own memory) + the minnow school
   (one bank) + a live anemone + a lazy camera + a morsel that comes
   and goes. Stepped in real time, 1/60 s at a time. */
void reef_sim_init(ReefSim *sim, uint32_t seed, int minnows) {
  memset(sim, 0, sizeof *sim);
  sim->rng.s = seed; sim->rng.has_spare = 0; sim->rng.spare = 0;
  sim->time = 0.0;
  reef_life_init(&sim->life);
  reef_clownfish_init(&sim->fish, &sim->rng, &sim->life);
  reef_motes_init();
  reef_anemone_init(&sim->anemone, REEF_LAYOUT_WEED);
  camera_init(&sim->camera, &sim->fish);
  sim->has_morsel = 0;
  sim->has_eaten = 0;
  sim->morsel_seq = 0;
  sim->next_morsel_at = 8.0 + reef_rng_uniform(&sim->rng, 0, 10.0);
  /* choices counters zeroed by memset */
  sim->last_dart = -99.0;
  sim->dart_events = 0;
  reef_school_init(&sim->school, &sim->rng, minnows);
  double place[3], yaw, pitch;
  reef_clownfish_pose(&sim->fish, place, &yaw, &pitch);
  for (int i = 0; i < 240; i++)
    reef_anemone_step(&sim->anemone, place, yaw, pitch, sim->fish.prev_p, 0);
}

/* JS: record(event, kw) -> life.record(life.base + time, event, kw).
   Header API carries (sim, event, pos, paid); pos is NULL when the JS
   kw had no pos, paid is -1 when the JS kw had no paid. */
static void sim_record(ReefSim *sim, const char *event,
                       const double *pos, int paid) {
  reef_life_record(sim, event, pos, paid);
}
/* JS Math.round(x*100)/100: halves round toward +inf, not away. */
static void rounded2(const double in[3], double out[3]) {
  for (int k = 0; k < 3; k++) out[k] = floor(in[k] * 100 + 0.5) / 100;
}

/* noteDart equivalent. JS pushed {t, event:"minnow_dart"} onto an
   events array (capped at 200 in step); the header keeps only the
   counter + last time, so that is what is kept here. Not declared in
   reef_core.h — the school file needs this declaration added. */
void reef_sim_note_dart(ReefSim *sim) {
  if (sim->time - sim->last_dart >= 2.0) {
    sim->last_dart = sim->time;
    sim->dart_events++;
  }
}

void reef_sim_spawn_morsel(ReefSim *sim) {
  double pos[3];
  pos[0] = reef_rng_uniform(&sim->rng, -1.5, 1.5);
  pos[1] = reef_rng_uniform(&sim->rng, -0.6, 0.2);
  pos[2] = reef_rng_uniform(&sim->rng, -1.1, 0.3);
  sim->morsel_id = ++sim->morsel_seq;
  for (int k = 0; k < 3; k++) {
    sim->morsel_pos[k] = pos[k];
    sim->morsel_from[k] = pos[k];
  }
  sim->morsel_age = 0.0;
  sim->has_morsel = 1;
  double rp[3]; rounded2(pos, rp);
  sim_record(sim, "morsel_spawn", rp, -1);
}

static void update_morsel(ReefSim *sim, double dt) {
  if (!sim->has_morsel) {
    sim->next_morsel_at -= dt;
    if (sim->next_morsel_at <= 0) reef_sim_spawn_morsel(sim);
  } else {
    sim->morsel_age += dt;
    for (int k = 0; k < 3; k++)
      sim->morsel_pos[k] = sim->morsel_from[k] + PREY_DRIFT[k] * sim->morsel_age;
    sim->morsel_pos[0] += 0.035 * sin(2.3 * sim->morsel_age);
    sim->morsel_pos[2] += 0.02 * sin(1.7 * sim->morsel_age + 1.0);
    ReefClownfish *f = &sim->fish;
    double dir[3] = {cos(f->a) * cos(f->th), sin(f->th),
                     sin(f->a) * cos(f->th)};
    double mouth[3];
    for (int k = 0; k < 3; k++) mouth[k] = f->p[k] + MOUTH * dir[k];
    if (reef_dist3(sim->morsel_pos, mouth) < PREY_BITE) {
      for (int k = 0; k < 3; k++) sim->eaten_pos[k] = sim->morsel_pos[k];
      sim->eaten_t = sim->time;
      sim->has_eaten = 1;
      double rp[3]; rounded2(sim->morsel_pos, rp);
      sim->has_morsel = 0;
      sim->next_morsel_at =
          reef_rng_uniform(&sim->rng, PREY_MIN_GAP, PREY_MAX_GAP);
      sim_record(sim, "morsel_eaten", rp, -1);
      if (f->mode == REEF_MODE_HUNT) {
        sim->choices_hunt_paid += 1;
        sim_record(sim, "choice_outcome", NULL, 1);
      }
    } else if (sim->morsel_age > PREY_LIFE) {
      int was_hunting = f->mode == REEF_MODE_HUNT;
      sim->has_morsel = 0;
      sim->next_morsel_at =
          reef_rng_uniform(&sim->rng, PREY_MIN_GAP, PREY_MAX_GAP);
      sim_record(sim, "morsel_faded", NULL, -1);
      if (was_hunting)
        sim_record(sim, "choice_outcome", NULL, 0);
    }
  }
  if (sim->has_eaten && sim->time - sim->eaten_t > 0.7)
    sim->has_eaten = 0;
}

void reef_sim_step(ReefSim *sim, double dt) {
  reef_clownfish_step(&sim->fish, dt, sim);
  update_morsel(sim, dt);
  double place[3], yaw, pitch;
  reef_clownfish_pose(&sim->fish, place, &yaw, &pitch);
  reef_anemone_step(&sim->anemone, place, yaw, pitch, sim->fish.prev_p,
                    sim->time);
  camera_step(&sim->camera, dt, &sim->fish);
  reef_school_step(&sim->school, dt, sim);
  sim->time += dt;
  /* JS trimmed this.events to the last 200 here; header keeps no
     events array, only dart_events/last_dart (see note_dart). */
}

int reef_sim_section(ReefSim *sim) {
  ReefClownfish *f = &sim->fish;
  int among = fabs(f->p[0] - 0.05) < 1.3 && f->p[1] < 0.12 && f->p[2] > -1.35;
  if (among) return 3;
  if (f->e > 0.62) return 1;
  if (fabs(f->spin) > 0.7) return 0;
  return 2;
}

/* what the fish sees: nearest entity in a 12 degree cone, and the
   7 cogs — one bit per sector of its 100 degree eye view.
   Rocks/corals from reef.js lines 1434-1446 (vision uses only the
   position fields). JS sees_dist is null when nothing is in the
   cone; here *dist is -1 in that case. */
static const double ROCKS_XZ[][2] = {
  {0.05, 0.42}, {2.25, 0.80}, {-3.3, 1.5}, {1.2, 2.9},
  {-1.2, 3.3}, {4.6, 1.9}, {-4.9, 0.4},
};
static const double CORALS_XYZ[][3] = {
  {-2.25, REEF_FLOOR, 0.85},
  {-2.85, REEF_FLOOR, 0.45},
  {2.60, REEF_FLOOR + 0.72, 1.25},
  {1.0, REEF_FLOOR, 2.3},
  {-0.9, REEF_FLOOR + 0.5, 3.4},
  {4.3, REEF_FLOOR, 0.9},
};

void reef_sim_vision(ReefSim *sim, char *sees, int sees_cap,
                     double *dist, char cogs[8]) {
  ReefClownfish *f = &sim->fish;
  const char *names[1 + 1 + 7 + 6];
  double poss[1 + 1 + 7 + 6][3];
  int ne = 0;
  names[ne] = "anemone";
  for (int k = 0; k < 3; k++) poss[ne][k] = REEF_LAYOUT_WEED[k];
  ne++;
  if (sim->has_morsel) {
    names[ne] = "morsel";
    for (int k = 0; k < 3; k++) poss[ne][k] = sim->morsel_pos[k];
    ne++;
  }
  for (size_t r = 0; r < sizeof ROCKS_XZ / sizeof ROCKS_XZ[0]; r++) {
    names[ne] = "rock";
    poss[ne][0] = ROCKS_XZ[r][0]; poss[ne][1] = REEF_FLOOR;
    poss[ne][2] = ROCKS_XZ[r][1];
    ne++;
  }
  for (size_t c = 0; c < sizeof CORALS_XYZ / sizeof CORALS_XYZ[0]; c++) {
    names[ne] = "coral";
    for (int k = 0; k < 3; k++) poss[ne][k] = CORALS_XYZ[c][k];
    ne++;
  }
  double fwd[2] = {cos(f->a), sin(f->a)};
  double side[2] = {-sin(f->a), cos(f->a)};
  for (int i = 0; i < 7; i++) cogs[i] = '0';
  cogs[7] = '\0';
  const char *best = "open water";
  double best_d = -1;               /* JS null */
  for (int e = 0; e < ne; e++) {
    double to[3];
    for (int k = 0; k < 3; k++) to[k] = poss[e][k] - f->p[k];
    double d = fmax(hypot(hypot(to[0], to[1]), to[2]), 1e-9);
    double b = atan2(to[0] * side[0] + to[2] * side[1],
                     to[0] * fwd[0] + to[2] * fwd[1]) * 180 / M_PI;
    if (fabs(b) < 50 && d < 5.0) {
      int i = (int)reef_clamp(floor((b + 50) / 100 * 7), 0, 6);
      cogs[i] = '1';
    }
    if (fabs(b) < 12 && d < 5.0 && (best_d < 0 || d < best_d)) {
      best = names[e]; best_d = d;
    }
  }
  if (sees && sees_cap > 0) snprintf(sees, (size_t)sees_cap, "%s", best);
  if (dist) *dist = best_d;
}
