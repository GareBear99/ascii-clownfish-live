/* The Reef Code — glyph paint, ported faithfully from docs/reef.js
   lines 1215-2206 (body/fin/eye point generation, rocks/corals/
   sand/water/beams, ReefView.frame) plus the constants/helpers those
   lines use from earlier in the file. Static point clouds are
   generated once (lazy); frame() allocates nothing — scratch buffers
   are file-static and grow-only, grid buffers grow-only via cap.
   Glyph ids are char-32; ink is rgb floats. */
#include "reef_core.h"
#include <stdio.h>

#define CW REEF_CW
#define CH REEF_CH
#define CAM_D REEF_CAM_D
#define FLOOR REEF_FLOOR
#define TAU REEF_TAU
#define clamp reef_clamp
#define ease reef_ease

enum { FISH = 1, FIN = 2, BACK = 4 };
static const double PIVOT[3] = {0.05, -0.55, 0.40};
#define ORBIT 0.24
#define TILT 0.22
#define REF 22.0
#define PECT_HZ 1.3
#define W1 (3 * TAU / REF)
#define W2 (4 * TAU / REF)
#define W3 (8 * TAU / REF)
#define DEPTH_NEAR 1.0
#define DEPTH_FAR 3.5
#define DEPTH_DARK 0.30
#define ARM_R 0.043
#define WAKE_LIFE 2.6
static const double MOUND[3] = {1.10, 0.36, 0.80};
static const double BEAMS[6] = {-2.6, -1.35, -0.2, 0.95, 2.1, 3.2};
static const char RAMP[] = "$QB%8&0#@oauenjzt[]{}<>rcvx+=1il!;:,";
#define RAMP_LEN ((int)sizeof(RAMP) - 1)
static const char ROCK_GS[] = " . .:.:;:=+";   /* 11 */
static const char FILL_GS[] = ".::;;ioo08";    /* 10 */
static double LIGHT[3];
static uint8_t SOFT_G[96];

static void rgb3(double out[3], double r, double g, double b) {
  out[0] = r / 255.0; out[1] = g / 255.0; out[2] = b / 255.0;
}
static int line_glyph(double dx, double dy) {
  dx /= CW; dy /= CH;
  if (fabs(dy) > 2 * fabs(dx)) return reef_glyph('|');
  if (fabs(dx) > 2 * fabs(dy)) return reef_glyph('-');
  return reef_glyph(dx * dy < 0 ? '/' : '\\');
}
static int is_bg_glyph(int g) { /* BG_GLYPHS = {0, .*~/+:;,} */
  return g == 0 || g == reef_glyph('.') || g == reef_glyph('*') ||
         g == reef_glyph('~') || g == reef_glyph('/') ||
         g == reef_glyph('+') || g == reef_glyph(':') ||
         g == reef_glyph(';') || g == reef_glyph(',');
}

/* ---- swim state (JS global SWIM, set from the fish each frame) ---- */
static struct { double effort, turn, phase, hz, t, brake; } SWIM =
  {1.0, 0.0, 0.0, 0.95, 0.0, 0.0};
#define TAIL_ROOT 0.53
static const double PROFILE_S[11] =
  {0.0, 0.03, 0.08, 0.16, 0.30, 0.45, 0.60, 0.75, 0.88, 0.96, 1.0};
static const double PROFILE_H[11] =
  {0.0, 0.075, 0.125, 0.175, 0.222, 0.238, 0.218, 0.165, 0.10, 0.078, 0.075};

static double interp(const double *xs, const double *ys, int n, double x) {
  if (x <= xs[0]) return ys[0];
  for (int i = 1; i < n; i++) {
    if (x <= xs[i]) {
      double f = (x - xs[i - 1]) / (xs[i] - xs[i - 1]);
      return ys[i - 1] + f * (ys[i] - ys[i - 1]);
    }
  }
  return ys[n - 1];
}
static double half_height(double s) { return interp(PROFILE_S, PROFILE_H, 11, s); }
static double half_width(double s) { return half_height(s) * (0.58 - 0.22 * s); }
static double sway(double s, double t) {
  double beat = SWIM.phase - TAU * fmin(SWIM.hz, 1.0) * (SWIM.t - t);
  double wave = (0.014 + 0.105 * s * s) * sin(beat - 3.4 * s);
  double d = s - 0.25;
  return SWIM.effort * wave + SWIM.turn * d * d * (d > 0 ? 1 : d < 0 ? -1 : 0);
}
static int stripe_kind(double s, double v) {
  double bulge = exp(-pow(v / 0.55, 2));
  double bands[3][2] = {{0.215 + 0.035 * v * v, 0.335 + 0.02 * v * v},
                        {0.515 - 0.055 * bulge, 0.655 - 0.02 * bulge},
                        {0.905, 0.985}};
  int kind = 0;
  for (int i = 0; i < 3; i++) {
    if (s > bands[i][0] - 0.016 && s < bands[i][1] + 0.016) kind = 2;
    if (s > bands[i][0] && s < bands[i][1]) kind = 1;
  }
  return kind;
}

/* ---- static point clouds ---- */
#define BODY_N (132 * 56)
typedef struct { double s, y, z, n[3], col[3]; int si, kind; } BodyPt;
static BodyPt BODY_PTS[BODY_N];

enum { FK_DORSAL, FK_ANAL, FK_PELVIC, FK_TAIL, FK_PECTORAL };
#define FIN_N (2*60*16 + 44*14 + 2*26*14 + 60*24 + 2*38*18)
typedef struct {
  int kind, rear; double s, a, b, reach, lean, root_y, side, col[3], lum;
} FinPt;
static FinPt FIN_PTS[FIN_N];

#define EYE_N (2 * 9 * 28)
typedef struct { double s, y, z, col[3], lum; } EyePt;
static EyePt EYE_PTS[EYE_N];

static const double ROCKS[7][6] = {
  {0.05, 0.42, 1.50, 0.44, 1.10, 0.5}, {2.25, 0.80, 0.95, 0.80, 0.85, 1.0},
  {-3.3, 1.5, 0.8, 0.5, 0.7, 2.0},     {1.2, 2.9, 1.4, 0.9, 0.8, 3.0},
  {-1.2, 3.3, 1.1, 0.65, 0.7, 4.0},    {4.6, 1.9, 0.9, 0.6, 0.7, 5.0},
  {-4.9, 0.4, 0.7, 0.45, 0.6, 6.0}};
#define ROCK_N (7 * 24 * 56 + 22 * 56)
typedef struct { double p[3], col[3], lum; } RockPt;
static RockPt ROCK_PTS[ROCK_N];

typedef struct { double x, y, z, size, tone[3]; int seed; } CoralDef;
static CoralDef CORALS[6];
typedef struct { double x0, y0, x1, y1; int level; } Twig;
typedef struct { double x, y; int round; } Bud;
typedef struct { Twig twigs[128]; int n_twigs; Bud buds[256]; int n_buds; } CoralShape;
static CoralShape CORAL_SHAPES[6];

static double WATER_DOTS[150][3], WATER_MOTES[46][4];

#define SAND_MAX (141 * 54)
typedef struct { double x, y, z; int ripple; } SandPt;
static SandPt SAND_PTS[SAND_MAX];
static int SAND_N;

static double hash01(double a, double b) {
  double x = fabs(sin(a * 127.1 + b * 311.7) * 43758.5453);
  return x - floor(x);
}
/* JS mulberry .normal: cos only, no spare (header's reef_rng_normal
   keeps a spare, so coral generation needs this exact form) */
static double rng_normal_js(ReefRng *r) {
  double u = 0, v = 0;
  while (!u) u = reef_rng_next(r);
  while (!v) v = reef_rng_next(r);
  return sqrt(-2 * log(u)) * cos(TAU * v);
}
static void coral_grow(CoralShape *sh, ReefRng *rng, double x, double y,
                       double ang, double length, int level) {
  if (level == 0) {
    sh->buds[sh->n_buds].x = x; sh->buds[sh->n_buds].y = y;
    sh->buds[sh->n_buds].round = reef_rng_next(rng) < 0.6;
    sh->n_buds++;
    return;
  }
  double x1 = x + length * sin(ang), y1 = y + length * cos(ang);
  Twig *tw = &sh->twigs[sh->n_twigs++];
  tw->x0 = x; tw->y0 = y; tw->x1 = x1; tw->y1 = y1; tw->level = level;
  double spread = 0.35 + 0.3 * reef_rng_next(rng);
  double len_l = length * (0.62 + 0.2 * reef_rng_next(rng));
  coral_grow(sh, rng, x1, y1, ang - spread, len_l, level - 1);
  double spread_r = spread * (0.7 + 0.5 * reef_rng_next(rng));
  double len_r = length * (0.62 + 0.2 * reef_rng_next(rng));
  coral_grow(sh, rng, x1, y1, ang + spread_r, len_r, level - 1);
  if (reef_rng_next(rng) < 0.3) {
    double ang3 = ang + 0.1 * rng_normal_js(rng);
    coral_grow(sh, rng, x1, y1, ang3, length * 0.6, level - 1);
  }
}

static int clouds_ready;
static void ensure_clouds(void) {
  if (clouds_ready) return;
  clouds_ready = 1;
  { double v[3] = {-0.45, 0.75, -0.48};
    double n = sqrt(v[0]*v[0] + v[1]*v[1] + v[2]*v[2]);
    for (int k = 0; k < 3; k++) LIGHT[k] = v[k] / n; }
  for (int i = 0; i < 96; i++) SOFT_G[i] = (uint8_t)i;
  { static const char pairs[][2] = {{'|',':'},{'-','.'},{'/','.'},{'\\','.'},
      {'_','.'},{'(',':'},{')',':'},{'*','.'},{'~','.'},{';','.'}};
    for (unsigned i = 0; i < sizeof(pairs) / sizeof(pairs[0]); i++)
      SOFT_G[reef_glyph(pairs[i][0])] = (uint8_t)reef_glyph(pairs[i][1]);
    for (int i = 0; i < RAMP_LEN; i++)
      SOFT_G[reef_glyph(RAMP[i])] =
        (uint8_t)reef_glyph(RAMP[i + 3 < RAMP_LEN ? i + 3 : RAMP_LEN - 1]); }

  double ORANGE[3], DEEP[3], FACE[3], WHITE[3], DARK[3], RIM[3];
  rgb3(ORANGE, 255, 122, 22); rgb3(DEEP, 238, 66, 18); rgb3(FACE, 255, 168, 52);
  rgb3(WHITE, 250, 248, 240); rgb3(DARK, 84, 62, 112); rgb3(RIM, 205, 222, 255);

  /* body */
  { double slope[11];
    for (int i = 0; i < 11; i++) {
      int i0 = i - 1 < 0 ? 0 : i - 1, i1 = i + 1 > 10 ? 10 : i + 1;
      slope[i] = (PROFILE_H[i1] - PROFILE_H[i0]) / (PROFILE_S[i1] - PROFILE_S[i0]);
    }
    int idx = 0;
    for (int i = 0; i < 132; i++) {
      double s = i / 131.0, h = half_height(s), w = half_width(s);
      for (int j = 0; j < 56; j++) {
        double th = j / 56.0 * TAU, v = sin(th), c = cos(th);
        double n[3] = {-interp(PROFILE_S, slope, 11, s) * w, w * v, h * c};
        double nn = fmax(sqrt(n[0]*n[0] + n[1]*n[1] + n[2]*n[2]), 1e-9);
        BodyPt *pt = &BODY_PTS[idx++];
        pt->s = s; pt->si = i; pt->y = h * v; pt->z = w * c;
        for (int k = 0; k < 3; k++) pt->n[k] = n[k] / nn;
        pt->kind = stripe_kind(s, v);
        double e = ease(v * 0.9), base[3];
        for (int k = 0; k < 3; k++) {
          base[k] = ORANGE[k] * (1 - 0.5 * e) + DEEP[k] * 0.5 * e;
          if (s < 0.2) base[k] = base[k] * 0.45 + FACE[k] * 0.55;
          pt->col[k] = pt->kind == 1 ? WHITE[k] : pt->kind == 2 ? DARK[k] : base[k];
        }
      }
    } }

  /* fins */
  { int idx = 0;
    /* margin/rim per point, consumed by finColor below */
    double margins[FIN_N], rims[FIN_N];
    #define FIN_PUSH(...) do { FinPt *pt = &FIN_PTS[idx]; *pt = (FinPt){__VA_ARGS__}; idx++; } while (0)
    static const double dorsal[2][4] = {{0.25, 0.57, 0.15, 0.45},
                                        {0.53, 0.88, 0.125, 0.85}};
    for (int d = 0; d < 2; d++) {
      double s0 = dorsal[d][0], s1 = dorsal[d][1], tall = dorsal[d][2],
             lean = dorsal[d][3];
      for (int i = 0; i < 60; i++) for (int j = 0; j < 16; j++) {
        double a = i / 59.0, b = j / 15.0, s = s0 + (s1 - s0) * a;
        margins[idx] = 0.84; rims[idx] = 0.96;
        FIN_PUSH(.kind = FK_DORSAL, .s = s, .a = a, .b = b,
                 .reach = tall * pow(sin(M_PI * pow(a, 0.8)), 0.8),
                 .lean = lean, .root_y = half_height(s) * 0.93,
                 .rear = s0 > 0.4 ? 1 : 0);
      }
    }
    for (int i = 0; i < 44; i++) for (int j = 0; j < 14; j++) {
      double a = i / 43.0, b = j / 13.0, s = 0.62 + 0.25 * a;
      margins[idx] = 0.72; rims[idx] = 0.93;
      FIN_PUSH(.kind = FK_ANAL, .s = s, .a = a, .b = b,
               .reach = 0.135 * pow(sin(M_PI * clamp(a * 0.9 + 0.1, 0, 1)), 0.6),
               .root_y = -half_height(s) * 0.93);
    }
    for (int sd = 0; sd < 2; sd++) {
      double side = sd ? 1 : -1;
      for (int i = 0; i < 26; i++) for (int j = 0; j < 14; j++) {
        double a = i / 25.0, b = j / 13.0, s = 0.37 + 0.09 * a;
        margins[idx] = 0.78; rims[idx] = 2.0;
        FIN_PUSH(.kind = FK_PELVIC, .s = s, .a = a, .b = b, .side = side,
                 .reach = 0.17 * (0.55 + 0.45 * pow(sin(M_PI * a), 0.7)),
                 .root_y = -half_height(s) * 0.9);
      }
    }
    for (int i = 0; i < 60; i++) for (int j = 0; j < 24; j++) {
      margins[idx] = 0.76; rims[idx] = 0.94;
      FIN_PUSH(.kind = FK_TAIL, .a = -1 + 2.0 * i / 59, .b = j / 23.0);
    }
    for (int sd = 0; sd < 2; sd++) {
      double side = sd ? 1 : -1;
      for (int i = 0; i < 38; i++) for (int j = 0; j < 18; j++) {
        margins[idx] = 0.74; rims[idx] = 0.93;
        FIN_PUSH(.kind = FK_PECTORAL, .a = -1 + 2.0 * i / 37,
                 .b = j / 17.0, .side = side);
      }
    }
    #undef FIN_PUSH
    for (int i = 0; i < FIN_N; i++) { /* finColor(b, margin, rim) */
      FinPt *pt = &FIN_PTS[i];
      double col[3], lum;
      if (pt->b > rims[i]) { memcpy(col, RIM, sizeof col); lum = 0.9; }
      else if (pt->b > margins[i]) { memcpy(col, DARK, sizeof col); lum = 0.5; }
      else {
        for (int k = 0; k < 3; k++) col[k] = ORANGE[k] * 0.94 + FACE[k] * 0.06;
        lum = 0.72 + 0.2 * pt->b;
      }
      for (int k = 0; k < 3; k++) pt->col[k] = col[k] * 0.92;
      pt->lum = lum;
    } }

  /* eyes */
  { int idx = 0;
    for (int sd = 0; sd < 2; sd++) {
      double side = sd ? 1 : -1;
      for (int i = 0; i < 9; i++) for (int j = 0; j < 28; j++) {
        double u = i / 8.0, k = j / 28.0 * TAU, r = 0.041 * u;
        EyePt *pt = &EYE_PTS[idx++];
        pt->s = 0.115 + r * cos(k);
        pt->y = 0.05 + r * sin(k);
        double hh = half_height(pt->s);
        pt->z = side * (half_width(pt->s) *
          sqrt(clamp(1 - pow(pt->y / hh, 2), 0.05, 1)) + 0.03);
        if (u < 0.6) rgb3(pt->col, 58, 34, 30); else rgb3(pt->col, 255, 190, 96);
        if (u > 0.15 && u < 0.42 && fabs(k - 2.2) < 0.45)
          rgb3(pt->col, 235, 225, 215);
        pt->lum = u < 0.6 ? 0.62 : 0.72;
      }
    } }

  /* rocks + anemone mound */
  { int idx = 0;
    for (int ri = 0; ri < 8; ri++) {
      int mound = ri == 7;
      double centre[3], radii[3], seed = 0, far = 1;
      int nth, nph = 56;
      if (!mound) {
        centre[0] = ROCKS[ri][0]; centre[1] = FLOOR; centre[2] = ROCKS[ri][1];
        radii[0] = ROCKS[ri][2]; radii[1] = ROCKS[ri][3]; radii[2] = ROCKS[ri][4];
        seed = ROCKS[ri][5];
        far = clamp(1.0 - (centre[2] + 1.0) / 6.0, 0.35, 1.0);
        nth = 24;
      } else {
        centre[0] = REEF_LAYOUT_WEED[0]; centre[1] = REEF_LAYOUT_WEED[1] - 0.06;
        centre[2] = REEF_LAYOUT_WEED[2];
        memcpy(radii, MOUND, sizeof radii);
        nth = 22;
      }
      double rock_col[3], stem[3];
      rgb3(rock_col, 104, 116, 150); rgb3(stem, 112, 94, 160);
      for (int i = 0; i < nth; i++) {
        double th = 0.02 + (1.57 - 0.02) * i / (nth - 1);
        for (int j = 0; j < nph; j++) {
          double ph = j / (double)nph * TAU;
          double n[3] = {sin(th) * cos(ph), cos(th), sin(th) * sin(ph)};
          double lump = mound ? 1
            : 1 + 0.10 * sin(5 * ph + seed) * sin(3 * th + seed) +
                  0.06 * sin(11 * ph + 2 * seed);
          RockPt *pt = &ROCK_PTS[idx++];
          double ln[3];
          for (int k = 0; k < 3; k++) {
            pt->p[k] = centre[k] + n[k] * lump * radii[k];
            ln[k] = n[k] / radii[k];
          }
          double nn = fmax(sqrt(ln[0]*ln[0] + ln[1]*ln[1] + ln[2]*ln[2]), 1e-9);
          double lit = clamp((ln[0] * LIGHT[0] + ln[1] * LIGHT[1] +
                              ln[2] * LIGHT[2]) / nn, 0, 1);
          for (int k = 0; k < 3; k++)
            pt->col[k] = mound ? stem[k] * (0.14 + 0.30 * lit)
                               : rock_col[k] * (0.20 + 0.50 * lit) * far;
          pt->lum = mound ? 0.10 + 0.25 * lit : 0.05 + 0.75 * pow(lit, 1.5);
        }
      }
    } }

  /* corals: definitions + seeded shapes, generated once */
  { static const double defs[6][5] = {
      {-2.25, 0, 0.85, 0.34, 3}, {-2.85, 0, 0.45, 0.24, 8},
      {2.60, 0.72, 1.25, 0.27, 5}, {1.0, 0, 2.3, 0.30, 12},
      {-0.9, 0.5, 3.4, 0.30, 21}, {4.3, 0, 0.9, 0.25, 30}};
    static const double tones[6][3] = {{236,96,132},{240,150,90},{80,200,200},
                                       {180,110,220},{236,96,132},{240,150,90}};
    for (int i = 0; i < 6; i++) {
      CORALS[i].x = defs[i][0]; CORALS[i].y = FLOOR + defs[i][1];
      CORALS[i].z = defs[i][2]; CORALS[i].size = defs[i][3];
      CORALS[i].seed = (int)defs[i][4];
      rgb3(CORALS[i].tone, tones[i][0], tones[i][1], tones[i][2]);
      ReefRng rng = {(uint32_t)CORALS[i].seed, 0, 0};
      coral_grow(&CORAL_SHAPES[i], &rng, 0, 0, 0, 1.0, 5);
    } }

  /* water dots/motes: mulberry(5), dots first then motes */
  { ReefRng w = {5, 0, 0};
    for (int i = 0; i < 150; i++)
      for (int k = 0; k < 3; k++) WATER_DOTS[i][k] = reef_rng_next(&w);
    for (int i = 0; i < 46; i++)
      for (int k = 0; k < 4; k++) WATER_MOTES[i][k] = reef_rng_next(&w); }

  /* sand */
  SAND_N = 0;
  for (int ix = -70; ix < 71; ix++) {
    for (int iz = -12; iz < 42; iz++) {
      double h = hash01(ix, iz);
      double x = ix * 0.13 + 0.09 * hash01(iz, ix);
      double z = iz * 0.13 + 0.09 * h;
      int ripple = sin(x * 4.2 + 1.6 * sin(z * 2.1)) > 0.72;
      if (!(h > 0.52 || (ripple && hash01(ix + 7, iz) > 0.35))) continue;
      SAND_PTS[SAND_N].x = x;
      SAND_PTS[SAND_N].y = FLOOR + 0.03 * sin(x * 1.7 + z);
      SAND_PTS[SAND_N].z = z;
      SAND_PTS[SAND_N].ripple = ripple;
      SAND_N++;
    }
  }
}

static void fin_point(const FinPt *pt, double t, const double *tail_far,
                      const double *tail_side, double p[3], double q[3]) {
  double a = pt->a, b = pt->b;
  if (pt->kind == FK_DORSAL) {
    double ox = pt->lean * pt->reach, oy = pt->reach;
    p[0] = pt->s - 0.45 + ox * b; p[1] = pt->root_y + oy * b;
    p[2] = sway(p[0] + 0.45, t - 0.16 * b) +
      0.05 * pow(b, 1.5) * sin(TAU * 1.1 * t - 8 * a - 3 * pt->rear);
    double n = fmax(sqrt(ox * ox + oy * oy), 1e-9);
    q[0] = p[0] + ox / n * 0.03; q[1] = p[1] + oy / n * 0.03; q[2] = p[2];
  } else if (pt->kind == FK_ANAL) {
    double ox = 0.7 * pt->reach, oy = -pt->reach;
    p[0] = pt->s - 0.45 + ox * b; p[1] = pt->root_y + oy * b;
    p[2] = sway(p[0] + 0.45, t - 0.18 * b) +
      0.045 * pow(b, 1.5) * sin(TAU * 1.1 * t - 7 * a + 1.0);
    double n = fmax(sqrt(ox * ox + oy * oy), 1e-9);
    q[0] = p[0] + ox / n * 0.03; q[1] = p[1] + oy / n * 0.03; q[2] = p[2];
  } else if (pt->kind == FK_PELVIC) {
    double ox = 0.55 * pt->reach, oy = -pt->reach, oz = pt->side * 0.25 * pt->reach;
    p[0] = pt->s - 0.45 + ox * b + 0.05 * b * b *
      sin(TAU * 0.8 * t + 1.5 + pt->side);
    p[1] = pt->root_y + oy * b;
    p[2] = pt->side * 0.04 + oz * b + sway(pt->s, t - 0.2 * b) +
      0.04 * b * b * sin(TAU * 0.8 * t + pt->side + 2 * a);
    double n = fmax(sqrt(ox * ox + oy * oy + oz * oz), 1e-9);
    q[0] = p[0] + ox / n * 0.03; q[1] = p[1] + oy / n * 0.03;
    q[2] = p[2] + oz / n * 0.03;
  } else if (pt->kind == FK_TAIL) {
    double phi = 0.95 * a;
    double span = 0.31 * (1 - 0.13 * a * a);
    double r = b * span;
    int j = (int)lround(b * 45);
    p[0] = TAIL_ROOT + span * cos(phi) * tail_far[j];
    p[1] = 0.075 * a * (1 - b) + r * sin(phi);
    p[2] = sway(0.98, t) + span * tail_side[j] +
      0.03 * b * b * sin(TAU * 0.95 * t - 4.2 + 2.5 * fabs(a));
    q[0] = p[0] + cos(phi) * 0.03;
    q[1] = p[1] + sin(phi) * 0.03;
    q[2] = p[2];
  } else { /* pectoral */
    double side = pt->side;
    double beat = TAU * PECT_HZ * t + (side > 0 ? 0.0 : 2.2) -
      2.1 * b - 0.5 * fabs(a);
    double stroke = sin(beat) + 0.25 * sin(2 * beat + 0.6);
    double tucked = fmin(SWIM.effort - 0.55, 1.0);
    double open = 0.72 - 0.20 * tucked + 0.55 * SWIM.brake +
      (0.48 - 0.14 * tucked) * stroke;
    double cos_open = cos(open), sin_open = sin(open);
    double axis_x = 0.72 * cos_open, axis_y = -0.69 * cos_open,
           axis_z = side * sin_open;
    double phi = 0.8 * a;
    double r = b * 0.21 * (1 - 0.12 * a * a);
    double ray_x = axis_x * cos(phi) + 0.69 * sin(phi);
    double ray_y = axis_y * cos(phi) + 0.72 * sin(phi);
    double ray_z = axis_z * cos(phi);
    p[0] = 0.375 - 0.45 + ray_x * r;
    p[1] = -0.07 + ray_y * r;
    p[2] = side * half_width(0.375) * 0.9 + ray_z * r -
      side * 0.07 * b * b * cos(beat);
    q[0] = p[0] + ray_x * 0.03; q[1] = p[1] + ray_y * 0.03;
    q[2] = p[2] + ray_z * 0.03;
  }
}

/* ---- view lifecycle ---- */
void reef_view_init(ReefView *v) {
  memset(v, 0, sizeof *v);
  ensure_clouds();
  reef_view_set_grid(v, 90, 72, 0);
}
void reef_view_set_grid(ReefView *v, int cols, int rows, int wide) {
  if (cols == v->cols && rows == v->rows && wide == v->wide && v->chars) return;
  v->cols = cols; v->rows = rows; v->wide = wide;
  int n = cols * rows;
  if (n > v->cap) { /* grow-only */
    uint8_t *chars = realloc(v->chars, n);
    uint8_t *owner = realloc(v->owner, n);
    float *ink = realloc(v->ink, (size_t)n * 3 * sizeof(float));
    float *zbuf = realloc(v->zbuf, (size_t)n * sizeof(float));
    float *dmap = realloc(v->dmap, (size_t)n * sizeof(float));
    if (!chars || !owner || !ink || !zbuf || !dmap) return; /* keep old cap */
    v->chars = chars; v->owner = owner; v->ink = ink;
    v->zbuf = zbuf; v->dmap = dmap; v->cap = n;
  }
}
void reef_view_free(ReefView *v) {
  free(v->chars); free(v->owner); free(v->ink); free(v->zbuf); free(v->dmap);
  memset(v, 0, sizeof *v);
  /* static clouds + scratch are kept for the next view (generated once) */
}

/* grow-only per-frame scratch (JS: this._lit, outline edge, minnow zbuf) */
static float *scratch_lit, *scratch_mz;
static int16_t *scratch_edge;
static int scratch_cap;
static void ensure_scratch(int n) {
  if (n <= scratch_cap) return;
  float *lit = realloc(scratch_lit, (size_t)n * sizeof(float));
  float *mz = realloc(scratch_mz, (size_t)n * sizeof(float));
  int16_t *edge = realloc(scratch_edge, (size_t)n * sizeof(int16_t));
  if (!lit || !mz || !edge) return;
  scratch_lit = lit; scratch_mz = mz; scratch_edge = edge; scratch_cap = n;
}

/* ---- frame context ---- */
typedef struct {
  ReefView *v; int cols, rows;
  double t, W, scale, mid_y, cs, sn, ct, st, centre[3];
  double cam_x, cam_y, cam_z, lead, swing;
  double place[3], c_yaw, s_yaw, c_pitch, s_pitch, reach[76], body_end;
} Ctx;

static void view_pt(const Ctx *c, const double p[3], double out[3]) {
  double x = p[0] - PIVOT[0], y = p[1] - PIVOT[1], z = p[2] - PIVOT[2];
  double rx = c->cs * x + c->sn * z, rz = -c->sn * x + c->cs * z;
  x = rx; z = rz;
  double ry = c->ct * y - c->st * z, rz2 = c->st * y + c->ct * z;
  out[0] = x + PIVOT[0]; out[1] = ry + PIVOT[1]; out[2] = rz2 + PIVOT[2];
}
static void project_pt(const Ctx *c, const double p[3],
                       double *sx, double *sy, double *shrink) {
  double sh = c->scale * CAM_D / (CAM_D + p[2]);
  *sx = c->W / 2 + sh * (p[0] - c->centre[0]);
  *sy = c->mid_y - sh * (p[1] - c->centre[1]);
  if (shrink) *shrink = sh;
}
static void project_world(const Ctx *c, const double p[3],
                          double *sx, double *sy, double *shrink) {
  double vp[3]; view_pt(c, p, vp); project_pt(c, vp, sx, sy, shrink);
}
/* projectScalar: out = sx, sy, shrink, vz */
static void project_scalar(const Ctx *c, double px, double py, double pz,
                           double out[4]) {
  double x = px - PIVOT[0], y = py - PIVOT[1], z = pz - PIVOT[2];
  double rx = c->cs * x + c->sn * z; z = -c->sn * x + c->cs * z; x = rx;
  double ry = c->ct * y - c->st * z; z = c->st * y + c->ct * z; y = ry;
  double vz = z + PIVOT[2];
  double shrink = c->scale * CAM_D / (CAM_D + vz);
  out[0] = c->W / 2 + shrink * (x + PIVOT[0] - c->centre[0]);
  out[1] = c->mid_y - shrink * (y + PIVOT[1] - c->centre[1]);
  out[2] = shrink; out[3] = vz;
}
static void set_cell(const Ctx *c, int col, int row, int g,
                     const double rgb[3], double depth) {
  if (col < 0 || col >= c->cols || row < 0 || row >= c->rows) return;
  int i = row * c->cols + col;
  c->v->chars[i] = (uint8_t)g;
  c->v->ink[i * 3] = (float)rgb[0]; c->v->ink[i * 3 + 1] = (float)rgb[1];
  c->v->ink[i * 3 + 2] = (float)rgb[2];
  c->v->dmap[i] = (float)depth;
}
static void text_row(const Ctx *c, int row, const char *line,
                     const double rgb[3]) {
  int len = (int)strlen(line);
  if (len > c->cols) len = c->cols;
  for (int col = 0; col < len; col++)
    set_cell(c, col, row, (unsigned char)line[col] - 32, rgb, 0);
}
static double reach_at(const Ctx *c, double s) {
  double f = clamp(s / 0.02, 0, 74.999);
  int i = (int)floor(f);
  return c->reach[i] + (c->reach[i + 1] - c->reach[i]) * (f - i);
}
static void posed(const Ctx *c, const double p[3], int is_vec, double out[3]) {
  double x = p[0], y = p[1], z = p[2];
  if (!is_vec)
    x = x > TAIL_ROOT ? c->body_end + x - TAIL_ROOT
                      : reach_at(c, x + 0.45) - 0.45;
  double rx = c->c_pitch * x - c->s_pitch * y;
  double ry = c->s_pitch * x + c->c_pitch * y;
  out[0] = c->c_yaw * rx + c->s_yaw * z + (is_vec ? 0 : c->place[0]);
  out[1] = ry + (is_vec ? 0 : c->place[1]);
  out[2] = -c->s_yaw * rx + c->c_yaw * z + (is_vec ? 0 : c->place[2]);
}
static void stamp_point(const Ctx *c, const double wp[3], const double wq[3],
                        double cr, double cg, double cb, double lum,
                        int kind, int is_ray) {
  double x = wp[0] - PIVOT[0], y = wp[1] - PIVOT[1], z = wp[2] - PIVOT[2];
  double rx = c->cs * x + c->sn * z; z = -c->sn * x + c->cs * z; x = rx;
  double ry = c->ct * y - c->st * z; z = c->st * y + c->ct * z; y = ry;
  double vz = z + PIVOT[2];
  double shrink = c->scale * CAM_D / (CAM_D + vz);
  double sx = c->W / 2 + shrink * (x + PIVOT[0] - c->centre[0]);
  double sy = c->mid_y - shrink * (y + PIVOT[1] - c->centre[1]);
  int col = (int)floor(sx / CW), row = (int)floor(sy / CH);
  if (col < 0 || col >= c->cols || row < 0 || row >= c->rows) return;
  int i = row * c->cols + col;
  if (vz >= c->v->zbuf[i]) return;
  int g;
  if (is_ray) {
    double qx0 = wq[0] - PIVOT[0], qy0 = wq[1] - PIVOT[1],
           qz0 = wq[2] - PIVOT[2];
    double qrx = c->cs * qx0 + c->sn * qz0;
    qz0 = -c->sn * qx0 + c->cs * qz0; qx0 = qrx;
    double qry = c->ct * qy0 - c->st * qz0;
    qz0 = c->st * qy0 + c->ct * qz0; qy0 = qry;
    double qshrink = c->scale * CAM_D / (CAM_D + qz0 + PIVOT[2]);
    double qx = c->W / 2 + qshrink * (qx0 + PIVOT[0] - c->centre[0]);
    double qy = c->mid_y - qshrink * (qy0 + PIVOT[1] - c->centre[1]);
    g = line_glyph(qx - sx, qy - sy);
  } else if (kind == BACK) {
    int gi = (int)clamp(floor(lum * 11), 0, 10);
    g = ROCK_GS[gi] - 32;
  } else {
    int gi = (int)clamp(floor(pow(1 - lum, 1.3) * (RAMP_LEN - 1)),
                        0, RAMP_LEN - 1);
    g = RAMP[gi] - 32;
  }
  c->v->chars[i] = (uint8_t)g;
  c->v->ink[i * 3] = (float)cr; c->v->ink[i * 3 + 1] = (float)cg;
  c->v->ink[i * 3 + 2] = (float)cb;
  c->v->owner[i] = (uint8_t)kind;
  c->v->zbuf[i] = (float)vz;
  c->v->dmap[i] = (float)vz;
}

static void fmt_age(double seconds, char *buf, size_t cap) {
  long s = lround(fmax(0, seconds));
  if (s < 60) snprintf(buf, cap, "%lds", s);
  else if (s < 3600) snprintf(buf, cap, "%ldm", s / 60);
  else if (s < 86400)
    snprintf(buf, cap, "%ldh%02ldm", s / 3600, (s % 3600) / 60);
  else snprintf(buf, cap, "%ldd %ldh", s / 86400, (s % 86400) / 3600);
}

void reef_view_frame(ReefView *v, ReefSim *sim, const char *camera,
                     double user_zoom, int code_on) {
  ensure_clouds();
  int cols = v->cols, rows = v->rows, n = cols * rows;
  if (!v->chars || n > v->cap || n <= 0) return;
  ensure_scratch(n);
  double t = sim->time;
  memset(v->chars, 0, n); memset(v->ink, 0, (size_t)n * 3 * sizeof(float));
  memset(v->owner, 0, n);
  for (int i = 0; i < n; i++) { v->zbuf[i] = 99; v->dmap[i] = 99; }

  Ctx c; memset(&c, 0, sizeof c);
  c.v = v; c.cols = cols; c.rows = rows; c.t = t; c.W = cols * CW;
  if (v->wide) {
    c.scale = 660.0 * rows / 72.0;
    c.mid_y = rows * CH * 640.0 / 1296.0;
  } else if (rows == 72) { c.scale = 660; c.mid_y = 640; }
  else { c.scale = 740; c.mid_y = 960; }

  ReefClownfish *f = &sim->fish;
  double zoom;
  if (camera && strcmp(camera, "minnows") == 0) {
    double ctr[3]; reef_school_centre(&sim->school, ctr);
    c.cam_x = ctr[0]; c.cam_y = ctr[1]; c.cam_z = ctr[2];
    c.lead = 0; zoom = 1.0 * user_zoom;
  } else if (camera && strcmp(camera, "full") == 0) {
    c.cam_x = 0; c.cam_y = -0.5; c.cam_z = 0; c.lead = 0;
    zoom = 0.45 * user_zoom;
  } else {
    c.cam_x = sim->camera.x; c.cam_y = 0.62 * sim->camera.y - 0.10;
    c.cam_z = sim->camera.z; c.lead = 0.11 * sim->camera.lead;
    zoom = sim->camera.zoom * user_zoom;
  }
  v->zoom_eff = zoom;
  c.scale *= zoom;
  c.swing = ORBIT * (c.cam_x - PIVOT[0]);
  double tilt = -TILT * (c.cam_y - 0.15);
  c.cs = cos(c.swing); c.sn = sin(c.swing);
  c.ct = cos(tilt); c.st = sin(tilt);
  { double ctr[3] = {c.cam_x + c.lead, c.cam_y, c.cam_z};
    double near_p[3] = {c.cam_x, c.cam_y, c.cam_z}, nv[3];
    view_pt(&c, ctr, c.centre);
    view_pt(&c, near_p, nv);
    c.scale *= pow((CAM_D + nv[2]) / CAM_D, 0.85); }

  /* water: far specks and near motes sliding with the camera */
  { double slide_x = c.cam_x * c.scale / CW, slide_y = c.cam_y * c.scale / CH;
    double base[3]; rgb3(base, 64, 84, 112);
    for (int i = 0; i < 150; i++) {
      double dx = WATER_DOTS[i][0], dy = WATER_DOTS[i][1], dz = WATER_DOTS[i][2];
      int r = (int)floor(fmod(fmod(dy * rows + 0.18 * t * (0.5 + dz) +
        slide_y * 0.3, rows) + rows, rows));
      int col = (int)floor(fmod(fmod(dx * cols + 0.25 * sin(0.4 * t + dz * 9) -
        slide_x * 0.3, cols) + cols, cols));
      double k = 0.5 + 0.5 * dz;
      double col_rgb[3] = {base[0] * k, base[1] * k, base[2] * k};
      set_cell(&c, col, r, reef_glyph('.'), col_rgb, 4.0);
    }
    rgb3(base, 70, 118, 160);
    for (int i = 0; i < 46; i++) {
      double mx = WATER_MOTES[i][0], my = WATER_MOTES[i][1],
             mz = WATER_MOTES[i][2], mw = WATER_MOTES[i][3];
      int r = (int)floor(fmod(fmod(my * rows - 0.3 * t * (0.4 + mz) +
        slide_y * 0.55, rows) + rows, rows));
      int col = (int)floor(fmod(fmod(mx * cols + 0.8 * sin(0.5 * t + mw * 20) -
        slide_x * 0.55, cols) + cols, cols));
      double tw = sin(t * (1.0 + 2.0 * mz) + mw * 40);
      double k = 0.5 + 0.5 * clamp(tw + 0.4, 0, 1);
      double col_rgb[3] = {base[0] * k, base[1] * k, base[2] * k};
      set_cell(&c, col, r, reef_glyph(tw > 0.7 ? '*' : '+'), col_rgb, 1.0);
    } }

  /* sand */
  { double sand_col[3]; rgb3(sand_col, 168, 140, 98);
    for (int i = 0; i < SAND_N; i++) {
      const SandPt *pt = &SAND_PTS[i];
      if (fabs(pt->x - c.cam_x) > 4.6) continue;
      double pr[4]; project_scalar(&c, pt->x, pt->y, pt->z, pr);
      int col = (int)floor(pr[0] / CW), r = (int)floor(pr[1] / CH);
      if (col < 0 || col >= cols || r < 0 || r >= rows) continue;
      double fade = clamp(1.0 - (pt->z + 1.5) / 6.5, 0.15, 1.0);
      double net = sin(pt->x * 5.0 + 1.3 * sin(pt->z * 3.0 + W3 * t)) *
        sin(pt->z * 4.0 - W2 * t + pt->x);
      fade *= 1 + 1.1 * pow(clamp(net, 0, 1), 2);
      double k = (pt->ripple ? 0.56 : 0.36) * fade;
      int idx = r * cols + col;
      v->chars[idx] = (uint8_t)reef_glyph(pt->ripple ? '~' : '.');
      v->ink[idx * 3] = (float)(sand_col[0] * k);
      v->ink[idx * 3 + 1] = (float)(sand_col[1] * k);
      v->ink[idx * 3 + 2] = (float)(sand_col[2] * k);
      v->dmap[idx] = (float)pt->z;
    } }

  /* coral */
  for (int ci = 0; ci < 6; ci++) {
    const CoralDef *cd = &CORALS[ci];
    double base_p[3] = {cd->x, cd->y, cd->z};
    double bx, by, shrink;
    project_world(&c, base_p, &bx, &by, &shrink);
    if (bx <= -300 || bx >= c.W + 300) continue;
    double col[3], kf = clamp(0.75 - 0.12 * cd->z, 0.3, 0.7);
    for (int k = 0; k < 3; k++) col[k] = cd->tone[k] * kf;
    const CoralShape *sh = &CORAL_SHAPES[ci];
    double sz = cd->size * shrink;
    #define LEAN(h) (0.06 * sin(W1 * t + 0.7 * cd->seed) * \
                     pow(fmax((h), 0), 1.5))
    for (int i = 0; i < sh->n_twigs; i++) {
      const Twig *tw = &sh->twigs[i];
      double k = 0.55 + 0.1 * (5 - tw->level);
      double scol[3] = {col[0] * k, col[1] * k, col[2] * k};
      double x0 = bx + sz * (tw->x0 + LEAN(tw->y0)), y0 = by - sz * tw->y0;
      double x1 = bx + sz * (tw->x1 + LEAN(tw->y1)), y1 = by - sz * tw->y1;
      int steps = (int)floor(fmax(fabs(x1 - x0) / CW,
                                  fabs(y1 - y0) / CH) * 1.6) + 2;
      int g = line_glyph(x1 - x0, y1 - y0);
      for (int s_i = 0; s_i < steps; s_i++) {
        double fr = steps == 1 ? 0 : (double)s_i / (steps - 1);
        int col_i = (int)floor((x0 + (x1 - x0) * fr) / CW);
        int r_i = (int)floor((y0 + (y1 - y0) * fr) / CH);
        if (col_i < 0 || col_i >= cols || r_i < 0 || r_i >= rows) continue;
        set_cell(&c, col_i, r_i, g, scol, cd->z);
        v->owner[r_i * cols + col_i] = BACK;
      }
    }
    for (int i = 0; i < sh->n_buds; i++) {
      const Bud *bud = &sh->buds[i];
      int col_i = (int)floor((bx + sz * (bud->x + LEAN(bud->y))) / CW);
      int r_i = (int)floor((by - sz * bud->y) / CH);
      if (col_i < 0 || col_i >= cols || r_i < 0 || r_i >= rows) continue;
      double bcol[3];
      for (int k = 0; k < 3; k++) bcol[k] = fmin(col[k] * 1.5, 1);
      set_cell(&c, col_i, r_i, reef_glyph(bud->round ? 'o' : '*'), bcol, cd->z);
      v->owner[r_i * cols + col_i] = BACK;
    }
    #undef LEAN
  }

  /* the fish, posed */
  double yaw, pitch;
  reef_clownfish_pose(f, c.place, &yaw, &pitch);
  SWIM.effort = fmin(0.5 + 1.25 * f->e, 2.0);
  SWIM.turn = clamp(0.11 * f->spin, -0.2, 0.2);
  SWIM.phase = f->phi; SWIM.hz = f->hz; SWIM.t = t;
  SWIM.brake = clamp(1.6 * f->slowing, 0, 0.7);
  { double along[76], sway_along[76];
    for (int i = 0; i < 76; i++) along[i] = i / 75.0 * 1.5;
    for (int i = 0; i < 76; i++) sway_along[i] = sway(along[i], t);
    c.reach[0] = 0;
    for (int i = 1; i < 76; i++) {
      double slope = (sway_along[i] - sway_along[i - 1]) /
                     (along[i] - along[i - 1]);
      c.reach[i] = c.reach[i - 1] +
        (along[i] - along[i - 1]) / sqrt(1 + slope * slope);
    }
    c.body_end = interp(along, c.reach, 76, 0.98) - 0.45; }
  c.c_yaw = cos(yaw); c.s_yaw = sin(yaw);
  c.c_pitch = cos(pitch); c.s_pitch = sin(pitch);
  double tmp_a[3], tmp_b[3], tmp_n[3];
  { double neg_x[3] = {-1, 0, 0}, face_dir[3];
    posed(&c, neg_x, 1, face_dir);
    double facing = ease((-face_dir[2] - 0.35) / 0.45);
    double half_vec[3] = {LIGHT[0], LIGHT[1], LIGHT[2] - 1};
    double hn = sqrt(half_vec[0]*half_vec[0] + half_vec[1]*half_vec[1] +
                     half_vec[2]*half_vec[2]);
    for (int k = 0; k < 3; k++) half_vec[k] /= hn;
    float sway_s[132];
    for (int i = 0; i < 132; i++) sway_s[i] = (float)sway(i / 131.0, t);
    for (int i = 0; i < BODY_N; i++) {
      const BodyPt *pt = &BODY_PTS[i];
      double local[3] = {pt->s - 0.45, pt->y, pt->z + sway_s[pt->si]};
      posed(&c, local, 0, tmp_a);
      posed(&c, pt->n, 1, tmp_n);
      double lit = clamp(tmp_n[0] * LIGHT[0] + tmp_n[1] * LIGHT[1] +
                         tmp_n[2] * LIGHT[2], 0, 1);
      double shine = pow(clamp(tmp_n[0] * half_vec[0] + tmp_n[1] * half_vec[1] +
                               tmp_n[2] * half_vec[2], 0, 1), 14) *
        (0.25 + 0.75 * facing);
      double shade = 0.42 + 0.58 * lit;
      double lum = pt->kind == 2 ? 0.42
        : pt->kind == 1 ? 0.86 + 0.14 * lit : 0.66 + 0.3 * lit;
      double tone_k = pt->kind == 2 ? 1.0
        : pt->kind == 1 ? 0.82 + 0.18 * lit : shade;
      double shine_add = pt->kind != 2 ? 0.75 * shine : 0;
      lum = clamp(lum + 0.3 * shine, 0, 1);
      stamp_point(&c, tmp_a, tmp_a,
        clamp(pt->col[0] * tone_k + shine_add, 0, 1),
        clamp(pt->col[1] * tone_k + shine_add, 0, 1),
        clamp(pt->col[2] * tone_k + shine_add, 0, 1),
        lum, FISH, 0);
    } }
  /* tail walk */
  double tail_far[46] = {0}, tail_side[46] = {0};
  { double out[46], here[46], sway_here[46];
    for (int j = 0; j < 46; j++) {
      out[j] = j / 45.0;
      here[j] = 0.98 + 0.31 * out[j];
      sway_here[j] = sway(here[j], t - 0.12 * out[j]);
    }
    double far_acc = 0, side_acc = 0;
    for (int j = 1; j < 46; j++) {
      double slope = (sway_here[j] - sway_here[j - 1]) /
        (here[j] - here[j - 1]) * (1 + 0.3 * out[j]);
      double turn = clamp(atan(slope), -0.95, 0.95);
      double step = out[j] - out[j - 1];
      far_acc += cos(turn) * step;
      side_acc += sin(turn) * step;
      tail_far[j] = far_acc;
      tail_side[j] = side_acc;
    } }
  for (int i = 0; i < FIN_N; i++) {
    double fin_p[3], fin_q[3];
    fin_point(&FIN_PTS[i], t, tail_far, tail_side, fin_p, fin_q);
    posed(&c, fin_p, 0, tmp_a);
    posed(&c, fin_q, 0, tmp_b);
    stamp_point(&c, tmp_a, tmp_b, FIN_PTS[i].col[0], FIN_PTS[i].col[1],
                FIN_PTS[i].col[2], FIN_PTS[i].lum, FIN, 1);
  }
  for (int i = 0; i < EYE_N; i++) {
    const EyePt *pt = &EYE_PTS[i];
    double local[3] = {pt->s - 0.45, pt->y, pt->z + sway(pt->s, t)};
    posed(&c, local, 0, tmp_a);
    tmp_a[2] -= 0.004;
    stamp_point(&c, tmp_a, tmp_a, pt->col[0], pt->col[1], pt->col[2],
                pt->lum, FISH, 0);
  }
  for (int i = 0; i < ROCK_N; i++)
    stamp_point(&c, ROCK_PTS[i].p, ROCK_PTS[i].p, ROCK_PTS[i].col[0],
                ROCK_PTS[i].col[1], ROCK_PTS[i].col[2], ROCK_PTS[i].lum,
                BACK, 0);

  /* outline: where the flank meets water, a soft broken edge */
  if (scratch_cap >= n) {
    int16_t *edge = scratch_edge;
    for (int i = 0; i < n; i++) edge[i] = -1;
    #define SOLID(col, row) ((col) >= 0 && (col) < cols && (row) >= 0 && \
      (row) < rows && v->owner[(row) * cols + (col)] == FISH)
    #define FIN_AT(col, row) ((col) >= 0 && (col) < cols && (row) >= 0 && \
      (row) < rows && v->owner[(row) * cols + (col)] == FIN)
    for (int r = 0; r < rows; r++) {
      for (int col = 0; col < cols; col++) {
        if (!SOLID(col, r)) continue;
        int up = !SOLID(col, r - 1), down = !SOLID(col, r + 1);
        int left = !SOLID(col - 1, r), right = !SOLID(col + 1, r);
        int i = r * cols + col;
        if (up && v->owner[i] != FIN) edge[i] = (int16_t)reef_glyph('-');
        if (down) edge[i] = (int16_t)reef_glyph('_');
        if (left) edge[i] = (int16_t)reef_glyph('(');
        if (left && up) edge[i] = (int16_t)reef_glyph('/');
        if (left && down) edge[i] = (int16_t)reef_glyph('\\');
        if (right && up) edge[i] = (int16_t)reef_glyph('\\');
        if (right && down) edge[i] = (int16_t)reef_glyph('/');
      }
    }
    ReefRng dice = {(uint32_t)(floor(t * 3) + 1), 0, 0};
    for (int r = 0; r < rows; r++) {
      for (int col = 0; col < cols; col++) {
        int i = r * cols + col;
        double roll = reef_rng_next(&dice); /* consumed for every cell */
        if (edge[i] < 0) continue;
        if (FIN_AT(col, r - 1) || FIN_AT(col, r + 1) ||
            FIN_AT(col - 1, r) || FIN_AT(col + 1, r)) continue;
        if (roll <= 0.12) continue;
        v->chars[i] = (uint8_t)edge[i];
        for (int k = 0; k < 3; k++)
          v->ink[i * 3 + k] = v->ink[i * 3 + k] * 0.78f + 0.1f;
      }
    }
    #undef SOLID
    #undef FIN_AT
  }

  /* anemone arms: soft tubes, bright broken rim, pale tips */
  { ReefAnemone *anem = &sim->anemone;
    double stem[3], tip[3];
    rgb3(stem, 112, 94, 160); rgb3(tip, 186, 228, 236);
    static const double GLOW_INK[3] = {0.80, 1.0, 0.97};
    int order[REEF_ARMS];
    for (int i = 0; i < REEF_ARMS; i++) order[i] = i;
    for (int i = 1; i < REEF_ARMS; i++) { /* stable sort, z desc */
      int key = order[i], j = i - 1;
      double kz = anem->x[(key * REEF_NODES + 7) * 3 + 2];
      while (j >= 0 && anem->x[(order[j] * REEF_NODES + 7) * 3 + 2] < kz) {
        order[j + 1] = order[j]; j--;
      }
      order[j + 1] = key;
    }
    const int SAMPLES = 18;
    for (int oi = 0; oi < REEF_ARMS; oi++) {
      int i = order[oi];
      double depth = clamp(1.1 - 0.7 * anem->back[i], 0.30, 1.0);
      for (int s_idx = 0; s_idx < SAMPLES; s_idx++) {
        double u = s_idx / (double)(SAMPLES - 1);
        double fine = u * (REEF_NODES - 1);
        int j0 = (int)fmin(floor(fine), REEF_NODES - 2);
        double fr = fine - j0;
        int o0 = (i * REEF_NODES + j0) * 3, o1 = o0 + 3;
        double p[3];
        for (int k = 0; k < 3; k++)
          p[k] = anem->x[o0 + k] * (1 - fr) + anem->x[o1 + k] * fr;
        double glow = anem->glow[i * REEF_NODES + j0] * (1 - fr) +
          anem->glow[i * REEF_NODES + j0 + 1] * fr;
        double cap = sqrt(clamp(1 - pow((u - 0.90) / 0.10, 2), 0, 1));
        double thick = u > 0.90 ? (ARM_R + 0.006) * cap + 0.004
          : ARM_R + 0.008 - 0.014 * u +
            0.012 * exp(-pow((u - 0.86) / 0.08, 2));
        double vp[3]; view_pt(&c, p, vp);
        double sx, sy, shrink;
        project_pt(&c, vp, &sx, &sy, &shrink);
        double rad = fmax(thick * shrink, 1);
        int c0 = (int)fmax(0, floor((sx - rad) / CW));
        int c1 = (int)fmin(cols - 1, floor((sx + rad) / CW));
        int r0 = (int)fmax(0, floor((sy - rad) / CH));
        int r1 = (int)fmin(rows - 1, floor((sy + rad) / CH));
        double tipness = ease((u - 0.30) / 0.62);
        double tone[3];
        for (int k = 0; k < 3; k++)
          tone[k] = (stem[k] * (1 - tipness) + tip[k] * tipness) * depth;
        double shine = glow * (0.55 + 0.45 * depth) * (0.25 + 0.75 * tipness);
        for (int r = r0; r <= r1; r++) {
          for (int col = c0; col <= c1; col++) {
            double ox = (col + 0.5) * CW - sx, oy = (r + 0.5) * CH - sy;
            double d2 = (ox * ox + oy * oy) / (rad * rad);
            if (d2 >= 1.0) continue;
            double d = sqrt(d2);
            int idx = r * cols + col;
            if (vp[2] >= v->zbuf[idx]) continue;
            double lit = clamp(0.5 - 0.5 * (ox * 0.8 + oy * 0.6) /
              fmax(rad, 1), 0, 1);
            int rim = d > 0.70;
            int broken = sin(s_idx * 1.17 + i * 2.1) > -0.86;
            double value = 0.14 + 0.24 * lit + 0.42 * tipness * tipness +
              0.25 * shine;
            int g = rim ? line_glyph(-oy, ox)
              : FILL_GS[(int)clamp(floor(value * 1.25 * 10), 0, 9)] - 32;
            double k = rim
              ? (0.50 + 0.38 * lit + 0.22 * tipness) * (broken ? 1.0 : 0.45)
              : 0.16 + 0.26 * lit + 0.5 * tipness * tipness;
            v->chars[idx] = (uint8_t)g;
            for (int kk = 0; kk < 3; kk++)
              v->ink[idx * 3 + kk] = (float)clamp(
                tone[kk] * k + GLOW_INK[kk] * shine * (rim ? 0.62 : 0.34), 0, 1);
            v->zbuf[idx] = (float)vp[2];
            v->dmap[idx] = (float)vp[2];
          }
        }
      }
    } }

  /* plankton motes + wake sparks, only in open water.
     NOTE: JS skips motes in sim.school.plankton_eaten — the header
     has no such field, so eaten motes cannot be skipped here. */
  { ReefAnemone *anem = &sim->anemone;
    static const double MOTE_INK[3] = {0.50, 0.92, 1.0};
    /* drawMote inlined as a block via goto-free helper macro */
    #define DRAW_MOTE(px, py, pz, glow_) do { \
      double p_[3] = {(px), (py), (pz)}; double vp_[3]; \
      view_pt(&c, p_, vp_); \
      double sx_, sy_; project_pt(&c, vp_, &sx_, &sy_, NULL); \
      int col_ = (int)floor(sx_ / CW), r_ = (int)floor(sy_ / CH); \
      if (col_ >= 0 && col_ < cols && r_ >= 0 && r_ < rows) { \
        int i_ = r_ * cols + col_; \
        if (v->zbuf[i_] >= 99) { \
          double glowv_ = (glow_); \
          int g_ = reef_glyph(glowv_ > 0.55 ? '*' : glowv_ > 0.18 ? '+' : '.'); \
          double mcol_[3]; \
          for (int k_ = 0; k_ < 3; k_++) mcol_[k_] = clamp( \
            MOTE_INK[k_] * (0.16 + 0.84 * glowv_) + \
            0.5 * clamp(glowv_ - 0.5, 0, 1), 0, 1); \
          set_cell(&c, col_, r_, g_, mcol_, vp_[2]); \
          if (glowv_ > 0.6) { \
            for (int dc_ = -1; dc_ <= 1; dc_ += 2) { \
              int cc_ = col_ + dc_; \
              if (cc_ < 0 || cc_ >= cols) continue; \
              if (v->chars[r_ * cols + cc_] != 0) continue; \
              double scol_[3]; \
              for (int k_ = 0; k_ < 3; k_++) \
                scol_[k_] = MOTE_INK[k_] * 0.5 * glowv_; \
              set_cell(&c, cc_, r_, reef_glyph('-'), scol_, vp_[2]); \
            } \
          } \
        } \
      } \
    } while (0)
    int mote_order[REEF_MOTES];
    for (int i = 0; i < REEF_MOTES; i++) mote_order[i] = i;
    for (int i = 1; i < REEF_MOTES; i++) { /* stable sort, lit asc */
      int key = mote_order[i], j = i - 1;
      while (j >= 0 && anem->lit[mote_order[j]] > anem->lit[key]) {
        mote_order[j + 1] = mote_order[j]; j--;
      }
      mote_order[j + 1] = key;
    }
    for (int oi = 0; oi < REEF_MOTES; oi++) {
      int idx = mote_order[oi];
      const double *m = REEF_MOTES_POS[idx];
      int oo = idx * 3;
      double p[3];
      for (int k = 0; k < 3; k++)
        p[k] = m[k] + anem->off[oo + k] +
          0.03 * sin(W2 * t + m[2 - k] * 9.0);
      DRAW_MOTE(p[0], p[1], p[2], anem->lit[idx]);
    }
    for (int k = 0; k < REEF_WAKE; k++) {
      double age = (anem->now - anem->born[k]) / WAKE_LIFE;
      if (age < 0 || age >= 1) continue;
      double glow = pow(1 - age, 1.4) * (0.75 + 0.25 * sin(40 * age + k));
      DRAW_MOTE(anem->wake[k * 3], anem->wake[k * 3 + 1],
                anem->wake[k * 3 + 2], glow);
    }
    #undef DRAW_MOTE
  }

  /* light shafts */
  if (scratch_cap >= n) {
    float *lit = scratch_lit;
    memset(lit, 0, (size_t)n * sizeof(float));
    for (int r = 0; r < rows; r++) {
      double cy = (r + 0.5) * CH;
      double depth_k = clamp(1.15 - 0.55 * cy / (rows * CH), 0.3, 1);
      for (int k = 0; k < 6; k++) {
        double foot = c.W / 2 + 0.85 * c.scale *
          (BEAMS[k] + 0.22 * sin(W1 * t + 1.7 * k) -
           (c.cam_x + c.lead + 1.6 * c.swing));
        double lean = foot - 0.30 * (cy - c.mid_y);
        double wide = 60 + 22 * sin(W2 * t + 2.3 * k);
        double amp = (0.65 + 0.35 * sin(W3 * t + 1.1 * k)) * depth_k;
        int c0 = (int)fmax(0, floor((lean - wide * 2.2) / CW));
        int c1 = (int)fmin(cols - 1, floor((lean + wide * 2.2) / CW));
        for (int col = c0; col <= c1; col++) {
          double cx = (col + 0.5) * CW;
          lit[r * cols + col] += (float)(amp * exp(-pow((cx - lean) / wide, 2)));
        }
      }
    }
    double beam_col[3]; rgb3(beam_col, 46, 84, 108);
    for (int i = 0; i < n; i++) {
      if (v->chars[i] == 0) {
        int r = i / cols, col = i % cols;
        if (lit[i] > 0.30 && (r * 2 + col) % 5 == 0) {
          v->chars[i] = (uint8_t)reef_glyph('/');
          for (int kk = 0; kk < 3; kk++)
            v->ink[i * 3 + kk] = (float)(beam_col[kk] * lit[i]);
          v->dmap[i] = 4.0f;
        }
        continue;
      }
      double k = 1 + 0.42 * lit[i];
      for (int kk = 0; kk < 3; kk++)
        v->ink[i * 3 + kk] = (float)clamp(v->ink[i * 3 + kk] * k, 0, 1);
    }
  }

  /* the morsel + crumbs */
  { static const double PREY_INK[3] = {1.0, 0.84, 0.42};
    /* putPrey: returns via pc/pr/pvz */
    int pc = 0, pr = 0; double pvz = 0;
    #define PUT_PREY(px, py, pz, glyph, tone) do { \
      double p_[3] = {(px), (py), (pz)}; double vp_[3]; \
      view_pt(&c, p_, vp_); \
      double sx_, sy_; project_pt(&c, vp_, &sx_, &sy_, NULL); \
      pc = (int)floor(sx_ / CW); pr = (int)floor(sy_ / CH); pvz = vp_[2]; \
      if (pc >= 0 && pc < cols && pr >= 0 && pr < rows && \
          v->zbuf[pr * cols + pc] > vp_[2] - 0.05) { \
        double pcol_[3]; \
        for (int k_ = 0; k_ < 3; k_++) \
          pcol_[k_] = clamp(PREY_INK[k_] * (tone), 0, 1); \
        set_cell(&c, pc, pr, reef_glyph(glyph), pcol_, vp_[2]); \
      } \
    } while (0)
    if (sim->has_morsel) {
      double tone = clamp(sim->morsel_age / 0.8, 0, 1) *
        (0.85 + 0.15 * sin(9.0 * t));
      PUT_PREY(sim->morsel_pos[0], sim->morsel_pos[1], sim->morsel_pos[2],
               '@', 1.3 * tone);
      int col = pc, r = pr; double vz = pvz;
      int flick = (int)floor(t * 5) % 2;
      double glint = f->mode == REEF_MODE_HUNT ? 1.0 : 0.0;
      static const int body_dc[6] = {-1, 1, -2, 2, 0, 0};
      static const int body_dr[6] = {0, 0, 0, 0, -1, 1};
      static const double body_dim[6] = {1.0, 1.0, 0.7, 0.7, 0.8, 0.6};
      char body_g[6] = {'8', '8', "~-"[flick], "-~"[flick], 'o', 'o'};
      static const int ray_dc[8] = {-1, 1, -1, 1, 0, 0, -3, 3};
      static const int ray_dr[8] = {-1, -1, 1, 1, -2, 2, 0, 0};
      static const char ray_g[8] = {'\\', '/', '/', '\\', '|', '|', '-', '-'};
      static const double ray_dim[8] = {1, 1, 1, 1, 0.9, 0.9, 0.9, 0.9};
      int total = glint > 0 ? 14 : 6;
      for (int i = 0; i < total; i++) {
        int dc, dr; char glyph; double dim; int is_body;
        if (i < 6) {
          dc = body_dc[i]; dr = body_dr[i]; glyph = body_g[i];
          dim = body_dim[i]; is_body = 1;
        } else {
          dc = ray_dc[i - 6]; dr = ray_dr[i - 6]; glyph = ray_g[i - 6];
          dim = ray_dim[i - 6]; is_body = 0;
          for (int b2 = 0; b2 < 6; b2++)
            if (body_dc[b2] == dc && body_dr[b2] == dr) is_body = 1;
        }
        double shine = is_body ? dim * tone * (1 + glint) : dim * glint;
        int cc = col + dc, rr = r + dr;
        if (cc < 0 || cc >= cols || rr < 0 || rr >= rows) continue;
        if (v->zbuf[rr * cols + cc] <= vz - 0.05) continue;
        double pcol[3];
        for (int k = 0; k < 3; k++)
          pcol[k] = clamp(PREY_INK[k] * shine + 0.5 * glint, 0, 1);
        set_cell(&c, cc, rr, reef_glyph(glyph), pcol, vz);
      }
    }
    if (sim->has_eaten) {
      double since = t - sim->eaten_t;
      if (since >= 0 && since < 0.7) {
        for (int k = 0; k < 6; k++) {
          double way[3] = {cos(2.4 * k), sin(2.4 * k) - 0.3,
                           0.4 * sin(1.3 * k)};
          double p[3];
          for (int kk = 0; kk < 3; kk++)
            p[kk] = sim->eaten_pos[kk] + way[kk] * 0.16 * pow(since, 0.6);
          PUT_PREY(p[0], p[1], p[2], '.', 0.9 * (1 - since / 0.7));
        }
      }
    }
    #undef PUT_PREY
  }

  /* the minnow school, drawn into the same grid */
  if (scratch_cap >= n) {
    float *mzbuf = scratch_mz;
    for (int i = 0; i < n; i++) mzbuf[i] = 99;
    double minnow_white[3], minnow_black[3];
    rgb3(minnow_white, 250, 248, 240); rgb3(minnow_black, 25, 25, 30);
    int order[REEF_MAX_MINNOWS];
    int nf = sim->school.n;
    if (nf > REEF_MAX_MINNOWS) nf = REEF_MAX_MINNOWS;
    if (nf < 0) nf = 0;
    for (int i = 0; i < nf; i++) order[i] = i;
    for (int i = 1; i < nf; i++) { /* stable sort, p[2] desc */
      int key = order[i], j = i - 1;
      while (j >= 0 && sim->school.fish[order[j]].p[2] <
                       sim->school.fish[key].p[2]) {
        order[j + 1] = order[j]; j--;
      }
      order[j + 1] = key;
    }
    for (int oi = 0; oi < nf; oi++) {
      const ReefMinnow *mf = &sim->school.fish[order[oi]];
      double dir[3] = {cos(mf->a) * 0.14, sin(mf->th) * 0.14,
                       sin(mf->a) * 0.14};
      double nose[3], tail[3];
      for (int k = 0; k < 3; k++) {
        nose[k] = mf->p[k] + dir[k];
        tail[k] = mf->p[k] - dir[k];
      }
      double tx, ty, nx, ny;
      project_world(&c, tail, &tx, &ty, NULL);
      project_world(&c, nose, &nx, &ny, NULL);
      int steps = (int)fmax(7, floor(sqrt((nx - tx) * (nx - tx) +
                                          (ny - ty) * (ny - ty)) / 9));
      int facing_right = nx - tx >= 0;
      double vp[3]; view_pt(&c, mf->p, vp);
      double z = vp[2];
      for (int i = 0; i <= steps; i++) {
        double fr = (double)i / steps;
        double p[3];
        for (int k = 0; k < 3; k++) p[k] = tail[k] + (nose[k] - tail[k]) * fr;
        double sx, sy;
        project_world(&c, p, &sx, &sy, NULL);
        int col = (int)floor(sx / CW), r = (int)floor(sy / CH);
        char glyph; const double *col_rgb;
        if (fr < 0.08) {
          glyph = facing_right ? '<' : '>'; col_rgb = minnow_black;
        } else if (fr > 0.92) {
          glyph = facing_right ? '>' : '<'; col_rgb = minnow_white;
        } else if (fr > 0.75 && fr < 0.88) {
          glyph = 'o'; col_rgb = minnow_black;
        } else {
          glyph = '='; col_rgb = i % 2 == 0 ? minnow_white : minnow_black;
        }
        double soft = clamp((z - DEPTH_NEAR) / (DEPTH_FAR - DEPTH_NEAR), 0, 1);
        double toned[3];
        for (int k = 0; k < 3; k++)
          toned[k] = clamp(col_rgb[k] * (1 - DEPTH_DARK * soft), 0, 1);
        int g = soft > 0.5 ? SOFT_G[reef_glyph(glyph)] : reef_glyph(glyph);
        for (int rr = r; rr <= r + 1; rr++) {
          if (col < 0 || col >= cols || rr < 0 || rr >= rows) continue;
          int idx = rr * cols + col;
          if (z >= mzbuf[idx]) continue;
          if (!is_bg_glyph(v->chars[idx])) continue;
          v->chars[idx] = (uint8_t)g;
          v->ink[idx * 3] = (float)toned[0];
          v->ink[idx * 3 + 1] = (float)toned[1];
          v->ink[idx * 3 + 2] = (float)toned[2];
          mzbuf[idx] = (float)z;
          v->dmap[idx] = (float)z;
        }
      }
    }
  }

  /* depth: far things lose light and their letters soften */
  for (int i = 0; i < n; i++) {
    if (!v->chars[i]) continue;
    double soft = clamp((v->dmap[i] - DEPTH_NEAR) /
      (DEPTH_FAR - DEPTH_NEAR), 0, 1);
    if (soft <= 0) continue;
    double k = 1.0 - DEPTH_DARK * soft;
    for (int kk = 0; kk < 3; kk++) v->ink[i * 3 + kk] *= (float)k;
    if (soft > 0.5 && v->chars[i] < 96) v->chars[i] = SOFT_G[v->chars[i]];
  }

  /* HUD: memory, vision, choice, reef (rows 0-3, when code_on) */
  if (code_on) {
    char line[512], age[32], fav_txt[64];
    double fav[3];
    if (reef_life_favorite_rest(&sim->life, fav))
      snprintf(fav_txt, sizeof fav_txt, "%.1f, %.1f, %.1f",
               fav[0], fav[1], fav[2]);
    else snprintf(fav_txt, sizeof fav_txt, "none yet");
    fmt_age(reef_life_age_now(&sim->life, t), age, sizeof age);
    /* JS life.count is the getter for data.memories */
    snprintf(line, sizeof line,
             "memories %ld  |  age %s  |  favourite rest %s",
             sim->life.memories, age, fav_txt);
    { double col[3]; rgb3(col, 120, 132, 150); text_row(&c, 0, line, col); }
    char sees[64] = "", cogs[8] = "";
    double dist = -1;
    reef_sim_vision(sim, sees, sizeof sees, &dist, cogs);
    char dist_txt[32] = "";
    if (dist >= 0) snprintf(dist_txt, sizeof dist_txt, "%.1fm", dist);
    snprintf(line, sizeof line, "sees %s %s  |  cogs %s", sees, dist_txt, cogs);
    { double col[3]; rgb3(col, 110, 180, 190); text_row(&c, 1, line, col); }
    if (f->choice_why[0])
      snprintf(line, sizeof line, "chose %s - %s", f->choice, f->choice_why);
    else
      snprintf(line, sizeof line, "chose %s", f->choice);
    { double col[3]; rgb3(col, 220, 180, 90); text_row(&c, 2, line, col); }
    double rms = 0, mx = 0;
    reef_school_spread(&sim->school, &rms, &mx);
    const char *cf_mode = reef_mode_name(f->mode);
    const char *sc_mode = reef_school_mode_name(sim->school.mode);
    snprintf(line, sizeof line,
             "reef: clownfish %s | minnows %s %.2fm | pings %d/%d",
             cf_mode ? cf_mode : "", sc_mode ? sc_mode : "", rms,
             sim->school.ping_count, sim->school.n);
    { double col[3] = {150 / 255.0, 200 / 255.0, 170 / 255.0};
      text_row(&c, 3, line, col); }
  }
  int chars_count = 0;
  for (int i = 0; i < n; i++) if (v->chars[i] > 0) chars_count++;
  v->chars_count = chars_count;
}
