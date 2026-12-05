/* The Reef Code — memory: the clownfish's own life record and the
   minnows' ONE shared bank. Ported from docs/reef.js (store spots,
   Life 383-447, MinnowBank) against reef_core.h.

   Persistence is the shell's job: this file only keeps the in-memory
   records and raises sim->dirty where a sim is reachable
   (reef_life_record). reef_bank_note has no sim, so the caller must
   mark persistence dirty itself after noting.

   reef_life_record event conventions (the JS kw object flattened):
     "morsel_spawn"            pos -> food spot
     "fish_mode"               pos non-NULL means "to rest" (JS only
                               attaches pos for rest) -> rests spot;
                               "fish_mode:rest" also accepted
     "choice:<chose>"          chose = hunt/ignore/rest/pass/give_up
                               (bare "<chose>" also accepted; wander/
                               food_spot/anemone/leave_rest have no
                               stat field in the header and only count
                               as a memory, as in JS stats they would
                               have created a slot)
     "choice_outcome"          paid==1 -> hunt_paid (paid 0/-1: no-op,
                               exactly as JS `kw.paid` truthiness)
   Every record counts one memory and marks dirty, whatever the event,
   matching Life.record + store.mark().
   Pos is rounded to 0.01 first (JS callers round before recording),
   then spotKey rounds to 0.1, preserving the JS double rounding. */
#include "reef_core.h"

/* Box-Muller with spare, per reef_core.h. u is drawn before v and the
   cosine half is returned first, so the first value of each pair is
   the value JS next.normal() would return; JS keeps no spare and
   draws two fresh uniforms per call, so streams diverge after the
   first normal. That is the header's stated design, kept here. */
double reef_rng_normal(ReefRng *r) {
  if (r->has_spare) {
    r->has_spare = 0;
    return r->spare;
  }
  double u = 0, v = 0;
  while (!u) u = reef_rng_next(r);
  while (!v) v = reef_rng_next(r);
  double mag = sqrt(-2 * log(u));
  double ang = REEF_TAU * v;
  r->spare = mag * sin(ang);
  r->has_spare = 1;
  return mag * cos(ang);
}

/* JS Math.round(x * k) / k: halves go toward +infinity, unlike C
   round() (half away from zero). */
static double js_round_k(double x, double k) {
  double r = floor(x * k + 0.5) / k;
  if (r == 0 && x < 0) r = -0.0; /* JS Math.round(-0.4) is -0 */
  return r;
}

/* spotKey: each coordinate rounded to 0.1. JS keys "-0" and "0"
   separately, so zero sign is part of the key here too. */
static int spot_key_eq(const double a[3], const double b[3]) {
  for (int i = 0; i < 3; i++) {
    if (a[i] != b[i]) return 0;
    if (a[i] == 0 && signbit(a[i]) != signbit(b[i])) return 0;
  }
  return 1;
}

void reef_spot_note(ReefSpot *spots, const double *pos, double t) {
  if (!spots || !pos) return;
  double key[3];
  for (int i = 0; i < 3; i++) key[i] = js_round_k(pos[i], 10);
  /* JS slot starts {n:0, lt:0}; lt = max(lt, t). */
  double lt = t > 0 ? t : 0;
  int free_i = -1, oldest_i = -1;
  for (int i = 0; i < REEF_MAX_SPOTS; i++) {
    if (!spots[i].used) {
      if (free_i < 0) free_i = i;
      continue;
    }
    if (spot_key_eq(spots[i].pos, key)) {
      spots[i].n += 1;
      if (t > spots[i].lt) spots[i].lt = t;
      return;
    }
    if (oldest_i < 0 || spots[i].lt < spots[oldest_i].lt) oldest_i = i;
  }
  int i = free_i;
  if (i < 0) {
    /* Full: JS inserts then pruneSpots(map, keep) deletes the oldest
       by lt. With keep == REEF_MAX_SPOTS that is: evict the oldest
       existing spot, unless the new spot is strictly older than all
       of them, in which case the new spot itself is pruned. Ties:
       JS deletes the earlier-inserted; no insertion order is kept
       here, so the lowest slot index wins the tie. */
    if (oldest_i < 0 || lt < spots[oldest_i].lt) return;
    i = oldest_i;
  }
  spots[i].pos[0] = key[0];
  spots[i].pos[1] = key[1];
  spots[i].pos[2] = key[2];
  spots[i].n = 1;
  spots[i].lt = lt;
  spots[i].used = 1;
}

/* "Best" spot: most noted (n), ties broken by most recent (lt) —
   MinnowBank.favoriteFoodEntry's score. First slot wins a full tie. */
int reef_spot_best(ReefSpot *spots, double out[3]) {
  if (!spots || !out) return 0;
  int best = -1;
  for (int i = 0; i < REEF_MAX_SPOTS; i++) {
    if (!spots[i].used) continue;
    if (best < 0 || spots[i].n > spots[best].n ||
        (spots[i].n == spots[best].n && spots[i].lt > spots[best].lt))
      best = i;
  }
  if (best < 0) return 0;
  out[0] = spots[best].pos[0];
  out[1] = spots[best].pos[1];
  out[2] = spots[best].pos[2];
  return 1;
}

/* Life.foodSpot: most recent lt, strictly greater than -1. */
static int spot_most_recent(ReefSpot *spots, double out[3]) {
  int best = -1;
  double best_lt = -1;
  for (int i = 0; i < REEF_MAX_SPOTS; i++) {
    if (spots[i].used && spots[i].lt > best_lt) {
      best_lt = spots[i].lt;
      best = i;
    }
  }
  if (best < 0) return 0;
  out[0] = spots[best].pos[0];
  out[1] = spots[best].pos[1];
  out[2] = spots[best].pos[2];
  return 1;
}

/* Life.favoriteRest / MinnowBank.favoriteSafe: highest n, n must be
   > 0, first entry wins ties (JS Object.entries order). */
static int spot_most_noted(ReefSpot *spots, double out[3]) {
  int best = -1, best_n = 0;
  for (int i = 0; i < REEF_MAX_SPOTS; i++) {
    if (spots[i].used && spots[i].n > best_n) {
      best_n = spots[i].n;
      best = i;
    }
  }
  if (best < 0) return 0;
  out[0] = spots[best].pos[0];
  out[1] = spots[best].pos[1];
  out[2] = spots[best].pos[2];
  return 1;
}

static int spot_count(ReefSpot *spots) {
  int n = 0;
  for (int i = 0; i < REEF_MAX_SPOTS; i++)
    if (spots[i].used) n++;
  return n;
}

/* ---- the clownfish's own life ------------------------------------- */

void reef_life_init(ReefLife *l) {
  if (l) memset(l, 0, sizeof *l);
}

double reef_life_age_now(ReefLife *l, double t) {
  return (l ? l->base : 0) + t;
}

void reef_life_record(ReefSim *sim, const char *event, const double *pos,
                      int paid) {
  if (!sim || !event) return;
  ReefLife *l = &sim->life;
  double lt = l->base + sim->time;
  l->memories += 1;
  l->count += 1; /* JS count getter is memories; kept in step */
  sim->dirty = 1;

  double rounded[3];
  if (pos)
    for (int i = 0; i < 3; i++) rounded[i] = js_round_k(pos[i], 100);

  if (strcmp(event, "morsel_spawn") == 0) {
    if (pos) reef_spot_note(l->food, rounded, lt);
  } else if (strcmp(event, "fish_mode") == 0 ||
             strcmp(event, "fish_mode:rest") == 0) {
    if (pos) reef_spot_note(l->rests, rounded, lt);
  } else if (strcmp(event, "choice_outcome") == 0 ||
             strcmp(event, "choice_outcome:hunt") == 0) {
    if (paid > 0) l->hunt_paid += 1;
  } else {
    const char *chose = event;
    if (strncmp(event, "choice:", 7) == 0) chose = event + 7;
    if (strcmp(chose, "hunt") == 0) l->hunt_n += 1;
    else if (strcmp(chose, "ignore") == 0) l->ignore_n += 1;
    else if (strcmp(chose, "rest") == 0) l->rest_n += 1;
    else if (strcmp(chose, "pass") == 0) l->pass_n += 1;
    else if (strcmp(chose, "give_up") == 0) l->give_up_n += 1;
    /* wander/food_spot/anemone/leave_rest and any other event
       (morsel_eaten, morsel_faded, ...): memory counted above,
       no stat field in the header. */
  }
}

int reef_life_favorite_rest(ReefLife *l, double out[3]) {
  if (!l || !out) return 0;
  return spot_most_noted(l->rests, out);
}

int reef_life_food_spot(ReefLife *l, double out[3]) {
  if (!l || !out) return 0;
  return spot_most_recent(l->food, out);
}

/* JS returns null when the fish has never hunted; -1 is the sentinel
   here (a real rate is always in [0, 1]). */
double reef_life_hunt_success(ReefLife *l) {
  if (!l || !l->hunt_n) return -1.0;
  return (double)l->hunt_paid / (double)l->hunt_n;
}

/* ---- the minnows' ONE bank ---------------------------------------- */

void reef_bank_init(ReefBank *b) {
  if (b) memset(b, 0, sizeof *b);
}

void reef_bank_note(ReefBank *b, const char *kind, const double *pos,
                    double t) {
  if (!b || !kind || !pos) return;
  ReefSpot *map = NULL;
  if (strcmp(kind, "food") == 0) map = b->food;
  else if (strcmp(kind, "plankton") == 0) map = b->plankton;
  else if (strcmp(kind, "safe") == 0) map = b->safe;
  else if (strcmp(kind, "threats") == 0) map = b->threats;
  else return; /* JS would throw on an unknown kind */
  /* JS also records `by` (which minnow); ReefSpot has no field. */
  reef_spot_note(map, pos, t);
}

/* out = {food, plankton, safe, threats} spot counts (distinct keys,
   as JS counts()), in ReefBank field order. */
void reef_bank_counts(ReefBank *b, int out[4]) {
  if (!out) return;
  out[0] = b ? spot_count(b->food) : 0;
  out[1] = b ? spot_count(b->plankton) : 0;
  out[2] = b ? spot_count(b->safe) : 0;
  out[3] = b ? spot_count(b->threats) : 0;
}

int reef_bank_favorite_food(ReefBank *b, double out[3]) {
  if (!b || !out) return 0;
  return reef_spot_best(b->food, out);
}

int reef_bank_favorite_safe(ReefBank *b, double out[3]) {
  if (!b || !out) return 0;
  return spot_most_noted(b->safe, out);
}
