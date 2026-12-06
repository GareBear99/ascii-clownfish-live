/* reef_paint.c -- compiled glyph-paint hot path for the reef glass window.
 *
 * Exact-equivalent native versions of the three paint primitives in
 * live_clownfish.py (draw_arms' per-cell disc scan, stroke, line_glyph).
 * The Python side (reef_fastpaint.py) keeps every step whose floating
 * point must match NumPy bit-for-bit (arm resampling, projection,
 * argsort order, the sin() broken-rim table, tipness) and hands this
 * code plain contiguous buffers.  Everything here is double precision,
 * in the same operation order as the original, and the build uses
 * -ffp-contract=off so no FMA contraction can move a boundary case.
 *
 * draw_arms note: the original scans, for every cell in an arm's
 * bounding box, all 90 resampled points and takes argmin of
 * d = sqrt(ox*ox+oy*oy)/rad.  Here each point stamps only the cells
 * that could possibly be a hit for it (|ox| < rad and |oy| < rad,
 * widened by one cell), in ascending point order, replacing the best
 * only on a strict improvement -- so the winning point (first minimum,
 * exactly like argmin) and the hit test (d < 1) are identical, while
 * the work drops from bbox*90 to ~disc-area*90 per arm.
 */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <stdatomic.h>
#include <unistd.h>

int reef_paint_version(void) { return 1; }

/* NumPy/CPython float floor-divide, replicated so a point landing
 * exactly on a cell boundary picks the same cell as (x // CW). */
static long floordiv_long(double x, double y) {
    double mod = fmod(x, y);
    double div = (x - mod) / y;
    if (mod != 0.0) {
        if ((y < 0.0) != (mod < 0.0)) {
            mod += y;
            div -= 1.0;
        }
    }
    double q = floor(div);
    if (div - q > 0.5) q += 1.0;
    return (long)q;
}

static double clipd(double v, double lo, double hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

/* line_glyph(dx, dy): which of | - / \ lies closest, judged in cells.
 * ids are glyph_id('|'), glyph_id('-'), glyph_id('/'), glyph_id('\\'). */
static long line_glyph_scalar(double dx, double dy, double cw, double ch,
                              long g_pipe, long g_dash, long g_slash,
                              long g_back) {
    dx = dx / cw;
    dy = dy / ch;
    if (fabs(dy) > 2.0 * fabs(dx)) return g_pipe;
    if (fabs(dx) > 2.0 * fabs(dy)) return g_dash;
    if (dx * dy < 0.0) return g_slash;
    return g_back;
}

int reef_line_glyph(const double *dx, const double *dy, int64_t *out,
                    long n, double cw, double ch,
                    long g_pipe, long g_dash, long g_slash, long g_back) {
    for (long i = 0; i < n; i++)
        out[i] = line_glyph_scalar(dx[i], dy[i], cw, ch,
                                   g_pipe, g_dash, g_slash, g_back);
    return 0;
}

/* stroke(): a polyline in pixels.  f = linspace(0, 1, n) is replicated
 * as i * (1.0/(n-1)) with the last point exactly 1, which is how NumPy
 * builds it (verified bit-equal).  Writes happen in segment order, so
 * later pieces overwrite earlier ones exactly as the original. */
int reef_stroke(int64_t *chars, double *ink, int64_t *own, double *dmap,
                long rows, long cols, double cw, double ch,
                const double *pts, long npts, const double *col,
                long fixed_glyph, long back, double z,
                long g_pipe, long g_dash, long g_slash, long g_back) {
    for (long s = 0; s + 1 < npts; s++) {
        double x0 = pts[2 * s], y0 = pts[2 * s + 1];
        double x1 = pts[2 * s + 2], y1 = pts[2 * s + 3];
        double dx = x1 - x0, dy = y1 - y0;
        double span = fmax(fabs(dx) / cw, fabs(dy) / ch);
        long n = (long)(span * 1.6) + 2;
        long gid = fixed_glyph >= 0
                       ? fixed_glyph
                       : line_glyph_scalar(dx, dy, cw, ch,
                                           g_pipe, g_dash, g_slash, g_back);
        double step = 1.0 / (double)(n - 1);
        for (long i = 0; i < n; i++) {
            double f = (i == n - 1) ? 1.0 : (double)i * step;
            long c = floordiv_long(x0 + dx * f, cw);
            long r = floordiv_long(y0 + dy * f, ch);
            if (c >= 0 && c < cols && r >= 0 && r < rows) {
                long cell = r * cols + c;
                chars[cell] = gid;
                ink[3 * cell] = col[0];
                ink[3 * cell + 1] = col[1];
                ink[3 * cell + 2] = col[2];
                own[cell] = back;
                if (dmap) dmap[cell] = z;
            }
        }
    }
    return 0;
}

/* Grow-only per-thread scratch for draw_arms: no allocation per frame
 * once warm, whatever the cadence.  best_j is -1 everywhere between
 * arms (touched cells are reset), which is the invariant that lets a
 * cell tell whether this arm has stamped it yet. */
static _Thread_local double *g_best_d = NULL;
static _Thread_local int *g_best_j = NULL;
static _Thread_local long *g_touched = NULL;
static _Thread_local double *g_rad = NULL;
static _Thread_local long g_cap_cells = 0;
static _Thread_local long g_cap_k = 0;

static int ensure_scratch(long cells, long k) {
    if (cells > g_cap_cells) {
        double *bd = realloc(g_best_d, (size_t)cells * sizeof(double));
        int *bj = realloc(g_best_j, (size_t)cells * sizeof(int));
        long *tc = realloc(g_touched, (size_t)cells * sizeof(long));
        if (!bd || !bj || !tc) return -2;
        memset(bj + g_cap_cells, 0xFF,
               (size_t)(cells - g_cap_cells) * sizeof(int)); /* -1 */
        g_best_d = bd;
        g_best_j = bj;
        g_touched = tc;
        g_cap_cells = cells;
    }
    if (k > g_cap_k) {
        double *rd = realloc(g_rad, (size_t)k * sizeof(double));
        if (!rd) return -2;
        g_rad = rd;
        g_cap_k = k;
    }
    return 0;
}

/* draw_arms() per-cell paint.  line/glow/sx/sy/shrink are the resampled
 * (arms x K) arrays; thick/tip/tip2 are per-K; depth per-arm; order is
 * the original argsort (far arm first); broken is the (arms x K) rim
 * table.  All buffers contiguous, validated by the Python side
 * (finite, thick > 0, shrink > 0). */
int reef_draw_arms(int64_t *chars, double *ink, double *zbuf, double *dmap,
                   long rows, long cols, double cw, double ch,
                   const double *line, const double *glow,
                   const double *sx, const double *sy,
                   const double *shrink, const double *thick,
                   const double *depth, const double *tip,
                   const double *tip2, const int64_t *order,
                   const unsigned char *broken,
                   const int64_t *fill_g, long nfill,
                   const double *stem, const double *tip_col,
                   const double *glow_ink,
                   long narms, long kpts,
                   long g_pipe, long g_dash, long g_slash, long g_back) {
    if (ensure_scratch(rows * cols, kpts) != 0) return -2;
    double *best_d = g_best_d;
    int *best_j = g_best_j;
    long *touched = g_touched;
    double *rad = g_rad;

    for (long oi = 0; oi < narms; oi++) {
        long i = order[oi];
        const double *sx_i = sx + i * kpts;
        const double *sy_i = sy + i * kpts;
        const double *sh_i = shrink + i * kpts;
        double minx = 0, maxx = 0, miny = 0, maxy = 0;
        for (long k = 0; k < kpts; k++) {
            rad[k] = thick[k] * sh_i[k];
            double lo_x = sx_i[k] - rad[k], hi_x = sx_i[k] + rad[k];
            double lo_y = sy_i[k] - rad[k], hi_y = sy_i[k] + rad[k];
            if (k == 0) {
                minx = lo_x; maxx = hi_x; miny = lo_y; maxy = hi_y;
            } else {
                if (lo_x < minx) minx = lo_x;
                if (hi_x > maxx) maxx = hi_x;
                if (lo_y < miny) miny = lo_y;
                if (hi_y > maxy) maxy = hi_y;
            }
        }
        long c0 = floordiv_long(minx, cw);
        long c1 = floordiv_long(maxx, cw) + 1;
        long r0 = floordiv_long(miny, ch);
        long r1 = floordiv_long(maxy, ch) + 1;
        if (c0 < 0) c0 = 0;
        if (c1 > cols) c1 = cols;
        if (r0 < 0) r0 = 0;
        if (r1 > rows) r1 = rows;
        if (c0 >= c1 || r0 >= r1) continue;

        long ntouched = 0;
        for (long k = 0; k < kpts; k++) {
            double radk = rad[k];
            long kc0 = floordiv_long(sx_i[k] - radk, cw) - 1;
            long kc1 = floordiv_long(sx_i[k] + radk, cw) + 1;
            long kr0 = floordiv_long(sy_i[k] - radk, ch) - 1;
            long kr1 = floordiv_long(sy_i[k] + radk, ch) + 1;
            if (kc0 < c0) kc0 = c0;
            if (kc1 > c1 - 1) kc1 = c1 - 1;
            if (kr0 < r0) kr0 = r0;
            if (kr1 > r1 - 1) kr1 = r1 - 1;
            for (long r = kr0; r <= kr1; r++) {
                double oy = (r + 0.5) * ch - sy_i[k];
                long base = r * cols;
                for (long c = kc0; c <= kc1; c++) {
                    double ox = (c + 0.5) * cw - sx_i[k];
                    double d = sqrt(ox * ox + oy * oy) / radk;
                    long cell = base + c;
                    if (best_j[cell] < 0) {
                        best_j[cell] = (int)k;
                        best_d[cell] = d;
                        touched[ntouched++] = cell;
                    } else if (d < best_d[cell]) {
                        best_j[cell] = (int)k;
                        best_d[cell] = d;
                    }
                }
            }
        }

        double depth_i = depth[i];
        for (long t = 0; t < ntouched; t++) {
            long cell = touched[t];
            long j = best_j[cell];
            double d = best_d[cell];
            best_j[cell] = -1; /* restore the between-arms invariant */
            if (!(d < 1.0)) continue;
            double z = line[(i * kpts + j) * 3 + 2];
            if (!(z < zbuf[cell])) continue;
            long r = cell / cols, c = cell % cols;
            double ox = (c + 0.5) * cw - sx_i[j];
            double oy = (r + 0.5) * ch - sy_i[j];
            double tipness = tip[j];
            double lit = clipd(
                0.5 - 0.5 * (ox * 0.8 + oy * 0.6) / fmax(rad[j], 1.0),
                0.0, 1.0);
            int rim = d > 0.70;
            double shine = glow[i * kpts + j] *
                           (0.55 + 0.45 * depth_i) *
                           (0.25 + 0.75 * tipness);
            double value = 0.14 + 0.24 * lit + 0.42 * tip2[j] +
                           0.25 * shine;
            long bucket = (long)(value * 1.25 * (double)nfill);
            if (bucket < 0) bucket = 0;
            if (bucket > nfill - 1) bucket = nfill - 1;
            chars[cell] = rim ? line_glyph_scalar(-oy, ox, cw, ch,
                                                  g_pipe, g_dash,
                                                  g_slash, g_back)
                              : fill_g[bucket];
            double rim_factor = 0.50 + 0.38 * lit + 0.22 * tipness;
            double fill_factor = 0.16 + 0.26 * lit + 0.5 * tip2[j];
            double broken_f = broken[i * kpts + j] ? 1.0 : 0.45;
            double glow_f = rim ? 0.62 : 0.34;
            for (int chn = 0; chn < 3; chn++) {
                double tone = (stem[chn] * (1.0 - tipness) +
                               tip_col[chn] * tipness) * depth_i;
                double col = rim ? tone * rim_factor * broken_f
                                 : tone * fill_factor;
                ink[3 * cell + chn] =
                    clipd(col + glow_ink[chn] * shine * glow_f, 0.0, 1.0);
            }
            zbuf[cell] = z;
            if (dmap) dmap[cell] = z;
        }
    }
    return 0;
}

/* =====================================================================
 * v2: whole-grid native paint for 60 fps (Gary, 2026-12-04).
 *
 * The v1 primitives (draw_arms/stroke/line_glyph) took grid paint
 * 155.6 -> 94.6 ms; the remaining wall was fish body/fins geometry,
 * coral stroke call overhead, view/project/scatter and the small
 * passes, all in Python/NumPy over ~95k points a frame.  v2 ports
 * those stages to C with the same formulas and operation order
 * (double precision, -ffp-contract=off): water, sand, coral, the
 * fish+rocks point generation and far-first scatter, outline,
 * arms (view/resample/project in C), motes, shafts, depth, and the
 * minnow school draw.  Static geometry (rock points, coral shapes,
 * profile/stripes tables) is passed in as cached templates from
 * Python; only what moves is recomputed.  Scratch is grow-only
 * thread-local, so a warm frame allocates nothing here.
 *
 * Camera bundle (double cam[18]):
 *   0 swing, 1 tilt, 2..4 centre, 5 scale, 6 mid_y, 7 W, 8 CAM_D,
 *   9..11 PIVOT, 12 CW, 13 CH, 14 cos(swing), 15 sin(swing),
 *   16 cos(tilt), 17 sin(tilt)
 * ===================================================================== */

int reef_paint_version2(void) { return 2; }

static void view_point(const double *in, double *out, const double *cam) {
    double swing = cam[0], tilt = cam[1];
    if (swing == 0.0 && tilt == 0.0) {
        out[0] = in[0]; out[1] = in[1]; out[2] = in[2];
        return;
    }
    double x = in[0] - cam[9], y = in[1] - cam[10], z = in[2] - cam[11];
    /* rot_y(swing) */
    double x1 = cam[14] * x + cam[15] * z;
    double z1 = -cam[15] * x + cam[14] * z;
    /* rot_x(tilt) */
    double y2 = cam[16] * y - cam[17] * z1;
    double z2 = cam[17] * y + cam[16] * z1;
    out[0] = x1 + cam[9];
    out[1] = y2 + cam[10];
    out[2] = z2 + cam[11];
}

static void project_point(const double *v, const double *cam,
                          double *sx, double *sy, double *shrink) {
    double sh = cam[5] * cam[8] / (cam[8] + v[2]);
    *shrink = sh;
    *sx = cam[7] / 2 + sh * (v[0] - cam[2]);
    *sy = cam[6] - sh * (v[1] - cam[3]);
}

static double pymod(double a, double b) {
    double m = fmod(a, b);
    if (m != 0.0 && ((b < 0.0) != (m < 0.0))) m += b;
    return m;
}

/* water(): far specks + near motes. dot (150,3), mote (46,4). */
int reef_water(int64_t *chars, double *ink, double *dmap,
               long rows, long cols, double t, double slide0,
               double slide1, const double *dot, long ndot,
               const double *mote, long nmote,
               const double *dot_ink, const double *mote_ink,
               long g_dot, long g_star, long g_plus) {
    for (long i = 0; i < ndot; i++) {
        double d0 = dot[3 * i], d1 = dot[3 * i + 1], d2 = dot[3 * i + 2];
        long r = (long)pymod(d1 * rows + 0.18 * t * (0.5 + d2)
                             + slide1 * 0.3, (double)rows);
        long c = (long)pymod(d0 * cols + 0.25 * sin(0.4 * t + d2 * 9)
                             - slide0 * 0.3, (double)cols);
        long cell = r * cols + c;
        chars[cell] = g_dot;
        double f = 0.5 + 0.5 * d2;
        ink[3 * cell] = dot_ink[0] * f;
        ink[3 * cell + 1] = dot_ink[1] * f;
        ink[3 * cell + 2] = dot_ink[2] * f;
        if (dmap) dmap[cell] = 4.0;
    }
    for (long i = 0; i < nmote; i++) {
        double m0 = mote[4 * i], m1 = mote[4 * i + 1];
        double m2 = mote[4 * i + 2], m3 = mote[4 * i + 3];
        long r = (long)pymod(m1 * rows - 0.3 * t * (0.4 + m2)
                             + slide1 * 0.55, (double)rows);
        long c = (long)pymod(m0 * cols + 0.8 * sin(0.5 * t + m3 * 20)
                             - slide0 * 0.55, (double)cols);
        double tw = sin(t * (1.0 + 2.0 * m2) + m3 * 40);
        long cell = r * cols + c;
        chars[cell] = tw > 0.7 ? g_star : g_plus;
        double f = 0.5 + 0.5 * clipd(tw + 0.4, 0.0, 1.0);
        ink[3 * cell] = mote_ink[0] * f;
        ink[3 * cell + 1] = mote_ink[1] * f;
        ink[3 * cell + 2] = mote_ink[2] * f;
        if (dmap) dmap[cell] = 1.0;
    }
    return 0;
}

static double hash01(double a, double b) {
    double v = fabs(sin(a * 127.1 + b * 311.7) * 43758.5453);
    double ip;
    return modf(v, &ip);
}

/* sand(): hash-speckled floor with ripple light.  The speckle
 * field is static in (ix, iz); columns are cached (ring keyed by ix)
 * so a frame only projects kept points and evaluates the shaft net.
 * Cached values are computed with the exact original expressions. */
typedef struct {
    long ix;
    double floor_y;
    int valid;
    double x[54], z[54], pty[54], fade[54];
    unsigned char keep[54], ripple[54];
} SandCol;
static _Thread_local SandCol g_sand_cols[256];

static SandCol *sand_column(long ix, double floor_y) {
    long slot = ((ix % 256) + 256) % 256;
    SandCol *col = &g_sand_cols[slot];
    if (col->valid && col->ix == ix && col->floor_y == floor_y)
        return col;
    col->ix = ix; col->floor_y = floor_y; col->valid = 1;
    for (long izi = -12; izi < 42; izi++) {
        long k = izi + 12;
        double ix_d = (double)ix, iz = (double)izi;
        double h = hash01(ix_d, iz);
        double x = ix_d * 0.13 + 0.09 * hash01(iz, ix_d);
        double z = iz * 0.13 + 0.09 * h;
        int ripple = sin(x * 4.2 + 1.6 * sin(z * 2.1)) > 0.72;
        col->x[k] = x; col->z[k] = z;
        col->ripple[k] = (unsigned char)ripple;
        col->keep[k] = (unsigned char)(h > 0.52
                        || (ripple && hash01(ix_d + 7, iz) > 0.35));
        col->pty[k] = floor_y + 0.03 * sin(x * 1.7 + z);
        col->fade[k] = clipd(1.0 - (z + 1.5) / 6.5, 0.15, 1.0);
    }
    return col;
}

int reef_sand(int64_t *chars, double *ink, double *dmap,
              long rows, long cols, const double *cam, double cam_x,
              double t, long shafts_on, double w2, double w3,
              double floor_y, const double *sand_rgb,
              long g_tilde, long g_dot) {
    long base_ix = (long)(cam_x / 0.13); /* int() truncates toward 0 */
    for (long ixi = -34; ixi <= 34; ixi++) {
        SandCol *col = sand_column(ixi + base_ix, floor_y);
        for (long k = 0; k < 54; k++) {
            if (!col->keep[k]) continue;
            double x = col->x[k], z = col->z[k];
            double pt[3] = {x, col->pty[k], z};
            double v[3], sx, sy, sh;
            view_point(pt, v, cam);
            project_point(v, cam, &sx, &sy, &sh);
            long c = (long)floor(sx / cam[12]);
            long r = (long)floor(sy / cam[13]);
            if (c < 0 || c >= cols || r < 0 || r >= rows) continue;
            double fade = col->fade[k];
            if (shafts_on) {
                double net = sin(x * 5.0 + 1.3 * sin(z * 3.0 + w3 * t))
                           * sin(z * 4.0 - w2 * t + x);
                double cn = clipd(net, 0.0, 1.0);
                fade = fade * (1 + 1.1 * cn * cn);
            }
            long cell = r * cols + c;
            chars[cell] = col->ripple[k] ? g_tilde : g_dot;
            double f = (col->ripple[k] ? 0.56 : 0.36) * fade;
            ink[3 * cell] = sand_rgb[0] * f;
            ink[3 * cell + 1] = sand_rgb[1] * f;
            ink[3 * cell + 2] = sand_rgb[2] * f;
            if (dmap) dmap[cell] = z;
        }
    }
    return 0;
}

/* one stroke segment, shared by reef_stroke's logic and coral */
static void stroke_segment(int64_t *chars, double *ink, int64_t *own,
                           double *dmap, long rows, long cols,
                           double cw, double ch,
                           double x0, double y0, double x1, double y1,
                           const double *col, long fixed_glyph,
                           long back, double z,
                           long g_pipe, long g_dash, long g_slash,
                           long g_back) {
    double dx = x1 - x0, dy = y1 - y0;
    double span = fmax(fabs(dx) / cw, fabs(dy) / ch);
    long n = (long)(span * 1.6) + 2;
    long gid = fixed_glyph >= 0
                   ? fixed_glyph
                   : line_glyph_scalar(dx, dy, cw, ch,
                                       g_pipe, g_dash, g_slash, g_back);
    double step = 1.0 / (double)(n - 1);
    for (long i = 0; i < n; i++) {
        double f = (i == n - 1) ? 1.0 : (double)i * step;
        long c = floordiv_long(x0 + dx * f, cw);
        long r = floordiv_long(y0 + dy * f, ch);
        if (c >= 0 && c < cols && r >= 0 && r < rows) {
            long cell = r * cols + c;
            chars[cell] = gid;
            ink[3 * cell] = col[0];
            ink[3 * cell + 1] = col[1];
            ink[3 * cell + 2] = col[2];
            own[cell] = back;
            if (dmap) dmap[cell] = z;
        }
    }
}

/* coral(): twigs (n,5) x0 y0 x1 y1 level; buds (n,3) x y round. */
int reef_coral(int64_t *chars, double *ink, int64_t *own, double *dmap,
               long rows, long cols, double cw, double ch,
               const double *twigs, long ntwigs,
               const double *buds, long nbuds,
               double x, double y, double size, const double *col,
               double seed, double t, double bend, double z, double w1,
               long back, long g_o, long g_star,
               long g_pipe, long g_dash, long g_slash, long g_back) {
    double lean_amp = bend * 0.06 * sin(w1 * t + 0.7 * seed);
    for (long i = 0; i < ntwigs; i++) {
        double x0 = twigs[5 * i], y0 = twigs[5 * i + 1];
        double x1 = twigs[5 * i + 2], y1 = twigs[5 * i + 3];
        double level = twigs[5 * i + 4];
        double lean0 = lean_amp * pow(fmax(y0, 0.0), 1.5);
        double lean1 = lean_amp * pow(fmax(y1, 0.0), 1.5);
        double f = 0.55 + 0.1 * (5 - level);
        double c3[3] = {col[0] * f, col[1] * f, col[2] * f};
        stroke_segment(chars, ink, own, dmap, rows, cols, cw, ch,
                       x + size * (x0 + lean0), y - size * y0,
                       x + size * (x1 + lean1), y - size * y1,
                       c3, -1, back, z, g_pipe, g_dash, g_slash, g_back);
    }
    for (long i = 0; i < nbuds; i++) {
        double bx = buds[3 * i], by = buds[3 * i + 1];
        int round_ = buds[3 * i + 2] != 0.0;
        double lean = lean_amp * pow(fmax(by, 0.0), 1.5);
        long c = floordiv_long(x + size * (bx + lean), cw);
        long r = floordiv_long(y - size * by, ch);
        if (c >= 0 && c < cols && r >= 0 && r < rows) {
            long cell = r * cols + c;
            chars[cell] = round_ ? g_o : g_star;
            ink[3 * cell] = fmin(col[0] * 1.5, 1.0);
            ink[3 * cell + 1] = fmin(col[1] * 1.5, 1.0);
            ink[3 * cell + 2] = fmin(col[2] * 1.5, 1.0);
            own[cell] = back;
            if (dmap) dmap[cell] = z;
        }
    }
    return 0;
}

/* coral with precomputed lean factors pow(max(y,0),1.5) per twig
 * endpoint / bud (static shape data; Python template supplies them) */
int reef_coral2(int64_t *chars, double *ink, int64_t *own, double *dmap,
                long rows, long cols, double cw, double ch,
                const double *twigs, long ntwigs,
                const double *twig_lean, const double *buds, long nbuds,
                const double *bud_lean,
                double x, double y, double size, const double *col,
                double seed, double t, double bend, double z, double w1,
                long back, long g_o, long g_star,
                long g_pipe, long g_dash, long g_slash, long g_back) {
    double lean_amp = bend * 0.06 * sin(w1 * t + 0.7 * seed);
    for (long i = 0; i < ntwigs; i++) {
        double x0 = twigs[5 * i], y0 = twigs[5 * i + 1];
        double x1 = twigs[5 * i + 2], y1 = twigs[5 * i + 3];
        double level = twigs[5 * i + 4];
        double lean0 = lean_amp * twig_lean[2 * i];
        double lean1 = lean_amp * twig_lean[2 * i + 1];
        double f = 0.55 + 0.1 * (5 - level);
        double c3[3] = {col[0] * f, col[1] * f, col[2] * f};
        stroke_segment(chars, ink, own, dmap, rows, cols, cw, ch,
                       x + size * (x0 + lean0), y - size * y0,
                       x + size * (x1 + lean1), y - size * y1,
                       c3, -1, back, z, g_pipe, g_dash, g_slash, g_back);
    }
    for (long i = 0; i < nbuds; i++) {
        double bx = buds[3 * i], by = buds[3 * i + 1];
        int round_ = buds[3 * i + 2] != 0.0;
        double lean = lean_amp * bud_lean[i];
        long c = floordiv_long(x + size * (bx + lean), cw);
        long r = floordiv_long(y - size * by, ch);
        if (c >= 0 && c < cols && r >= 0 && r < rows) {
            long cell = r * cols + c;
            chars[cell] = round_ ? g_o : g_star;
            ink[3 * cell] = fmin(col[0] * 1.5, 1.0);
            ink[3 * cell + 1] = fmin(col[1] * 1.5, 1.0);
            ink[3 * cell + 2] = fmin(col[2] * 1.5, 1.0);
            own[cell] = back;
            if (dmap) dmap[cell] = z;
        }
    }
    return 0;
}

/* ---- fish point generation + scatter -------------------------------
 * Replicates live_clownfish body()/fins()/eyes()/fish() and grid()'s
 * view/project/glyph/far-first scatter for fish + ROCK_POINTS.
 * swim[8]: effort, turn, phase, hz, swim_t, brake, t, glint_on
 * pose[6]: place xyz, yaw, pitch, (unused)
 * consts[3]: TAIL_ROOT, SWIM_HZ, PECT_HZ
 * colors[21]: ORANGE DEEP FACE WHITE DARK RIM LIGHT (7 x rgb)
 * profile: PROFILE_S, PROFILE_H, gradient slope (11 each)
 */
static _Thread_local double *g_pts = NULL;    /* p xyz, q xyz, col rgb, lum */
static _Thread_local int64_t *g_kind = NULL;
static _Thread_local unsigned char *g_ray = NULL;
static _Thread_local long *g_order = NULL;
static _Thread_local double *g_vz = NULL;
static _Thread_local long g_cap_pts = 0;

static int ensure_pts(long n) {
    if (n <= g_cap_pts) return 0;
    double *pts = realloc(g_pts, (size_t)n * 10 * sizeof(double));
    int64_t *kind = realloc(g_kind, (size_t)n * sizeof(int64_t));
    unsigned char *ray = realloc(g_ray, (size_t)n);
    long *order = realloc(g_order, (size_t)n * sizeof(long));
    double *vz = realloc(g_vz, (size_t)n * sizeof(double));
    if (!pts || !kind || !ray || !order || !vz) return -2;
    g_pts = pts; g_kind = kind; g_ray = ray; g_order = order; g_vz = vz;
    g_cap_pts = n;
    return 0;
}

static double interp1(double x, const double *xs, const double *ys, long n) {
    if (x <= xs[0]) return ys[0];
    if (x >= xs[n - 1]) return ys[n - 1];
    long lo = 0, hi = n - 1;
    while (lo < hi) {
        long mid = (lo + hi) / 2;
        if (xs[mid] < x) lo = mid + 1; else hi = mid;
    }
    long i = lo - 1;
    if (i < 0) i = 0;
    if (i > n - 2) i = n - 2;
    /* np.interp: y0 + (x-x0)*(y1-y0)/(x1-x0) via slope form */
    double slope = (ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]);
    return ys[i] + slope * (x - xs[i]);
}

typedef struct {
    const double *swim, *pose, *consts, *colors;
    const double *prof_s, *prof_h, *prof_slope;
    double along[76], reach[76];
    double cos_pitch, sin_pitch, cos_yaw, sin_yaw;
    double rot[9];      /* posed rotation Ry(yaw)*Rz(pitch) */
    double view_m[9];   /* camera view rotation Rx(tilt)*Ry(swing) */
    double view_t[3];   /* view translation PIVOT - V*PIVOT */
    double m[9];        /* view_m * rot: local fish -> view */
    double mt[3];       /* view_m * pose + view_t */
    double light_local[3]; /* rot^T * LIGHT */
    double shine_local[3]; /* rot^T * shine_dir */
    double body_end;
    double facing;
    const double *cam;
    long rows, cols;
    const int64_t *ramp_g; long nramp;
    const int64_t *rock_g; long nrockg;
    long back_kind;
    long g_pipe, g_dash, g_slash, g_back;
    /* per-cell winner template (60 fps): far-first scatter's last
     * write per cell is the minimum view-z point, ties to the later
     * point in generation order.  Keeping only the current winner
     * per cell (vz <= best replaces) is exactly that result without
     * storing/sorting ~55k fish + culled rock records; tone/glyph
     * work happens only for points that actually win their cell. */
    double *win_vz;
    double *win_col;    /* cells x 3 */
    int64_t *win_glyph;
    int64_t *win_kind;
} FishGen;

static double fg_sway(FishGen *g, double s, double t_arg) {
    const double TAU = 6.283185307179586;
    double hz = g->swim[3] < 1.0 ? g->swim[3] : 1.0;
    double beat = g->swim[2] - TAU * hz * (g->swim[4] - t_arg);
    double wave = (0.014 + 0.105 * s * s) * sin(beat - 3.4 * s);
    double d = s - 0.25;
    double sign = d > 0 ? 1.0 : (d < 0 ? -1.0 : 0.0);
    return g->swim[0] * wave + g->swim[1] * d * d * sign;
}

static double fg_half_h(FishGen *g, double s) {
    return interp1(s, g->prof_s, g->prof_h, 11);
}
static double fg_half_w(FishGen *g, double s) {
    return fg_half_h(g, s) * (0.58 - 0.22 * s);
}

static double fg_remap_x(FishGen *g, double x) {
    if (x > g->consts[0])
        return g->body_end + x - g->consts[0];
    return interp1(x + 0.45, g->along, g->reach, 76) - 0.45;
}

/* local fish point -> view point (posed rotation + place + camera
 * view folded into one matrix; rounding differs from the two-step
 * original by ~1e-16, ink-identical after uint8) */
static void fg_view(FishGen *g, const double *p, double *v) {
    double x = fg_remap_x(g, p[0]);
    v[0] = g->m[0] * x + g->m[1] * p[1] + g->m[2] * p[2] + g->mt[0];
    v[1] = g->m[3] * x + g->m[4] * p[1] + g->m[5] * p[2] + g->mt[1];
    v[2] = g->m[6] * x + g->m[7] * p[1] + g->m[8] * p[2] + g->mt[2];
}

static void fg_view_world(FishGen *g, const double *p, double *v) {
    for (int r = 0; r < 3; r++)
        v[r] = g->view_m[3 * r] * p[0] + g->view_m[3 * r + 1] * p[1]
             + g->view_m[3 * r + 2] * p[2] + g->view_t[r];
}

/* 1 if the view point is on-grid and wins its cell so far */
static int fg_cell(FishGen *g, const double *vp, long *cell,
                   double *sx, double *sy) {
    const double *cam = g->cam;
    double sh;
    project_point(vp, cam, sx, sy, &sh);
    long c = (long)floor(*sx / cam[12]);
    long r = (long)floor(*sy / cam[13]);
    if (c < 0 || c >= g->cols || r < 0 || r >= g->rows) return 0;
    *cell = r * g->cols + c;
    return vp[2] <= g->win_vz[*cell];
}

static void fg_store(FishGen *g, long cell, double vz,
                     const double *col, long glyph, int64_t kind) {
    g->win_vz[cell] = vz;
    g->win_col[3 * cell] = col[0];
    g->win_col[3 * cell + 1] = col[1];
    g->win_col[3 * cell + 2] = col[2];
    g->win_glyph[cell] = glyph;
    g->win_kind[cell] = kind;
}

static long fg_ramp_glyph(FishGen *g, double lum, int64_t kind) {
    /* bucket = floor((1-lum)^1.3 * (nramp-1)) via lum thresholds:
     * bucket >= k  <=>  lum <= 1 - (k/(nramp-1))^(1/1.3).
     * pow() per point was a top cost; thresholds are exact
     * except on a measure-zero boundary. */
    static _Thread_local double thresh[128];
    static _Thread_local long thresh_n = 0;
    if (thresh_n != g->nramp) {
        for (long k = 0; k < g->nramp; k++)
            thresh[k] = 1.0 - pow((double)k / (g->nramp - 1),
                                  1.0 / 1.3);
        thresh_n = g->nramp;
    }
    long lo = 0, hi = g->nramp - 1;
    while (lo < hi) {
        long mid = (lo + hi + 1) / 2;
        if (lum <= thresh[mid]) lo = mid; else hi = mid - 1;
    }
    long glyph = g->ramp_g[lo];
    if (kind == g->back_kind) {
        long idx = (long)(lum * g->nrockg);
        if (idx < 0) idx = 0;
        if (idx > g->nrockg - 1) idx = g->nrockg - 1;
        glyph = g->rock_g[idx];
    }
    return glyph;
}

static double ease1(double x) {
    x = clipd(x, 0.0, 1.0);
    return (3 - 2 * x) * x * x;
}

static int fg_stripes(double s, double v) {
    double bulge = exp(-pow(v / 0.55, 2));
    double bands[3][2] = {
        {0.215 + 0.035 * v * v, 0.335 + 0.02 * v * v},
        {0.515 - 0.055 * bulge, 0.655 - 0.02 * bulge},
        {0.905, 0.985}};
    int kind = 0;
    for (int i = 0; i < 3; i++) {
        if (s > bands[i][0] - 0.016 && s < bands[i][1] + 0.016) kind = 2;
        if (s > bands[i][0] && s < bands[i][1]) kind = 1;
    }
    return kind;
}

static void unit3(double *v) {
    double nn = sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    double den = nn > 1e-9 ? nn : 1e-9;
    v[0] /= den; v[1] /= den; v[2] /= den;
}

/* Static body template: everything in body() except sway(s,t) is
 * time-invariant, so cache p (sans sway), normal, base colour and
 * stripe kind once; per frame only sway per s-row, posed rotation
 * and lit/shine/tone are recomputed.  Keyed by profile+colours. */
static _Thread_local double *g_body_tpl = NULL; /* 33600 x 9: p3 n3 col3 */
static _Thread_local unsigned char *g_body_kind = NULL;
static _Thread_local double g_body_key[54];
static _Thread_local int g_body_ready = 0;

static int fg_body_template(FishGen *g) {
    double key[54];
    memcpy(key, g->prof_s, 11 * sizeof(double));
    memcpy(key + 11, g->prof_h, 11 * sizeof(double));
    memcpy(key + 22, g->prof_slope, 11 * sizeof(double));
    memcpy(key + 33, g->colors, 21 * sizeof(double));
    if (g_body_ready && memcmp(key, g_body_key, sizeof(key)) == 0)
        return 0;
    if (!g_body_tpl) {
        g_body_tpl = malloc(280L * 120 * 9 * sizeof(double));
        g_body_kind = malloc(280L * 120);
        if (!g_body_tpl || !g_body_kind) return -2;
    }
    memcpy(g_body_key, key, sizeof(key));
    const double TAU = 6.283185307179586;
    const double *ORANGE = g->colors, *DEEP = g->colors + 3;
    const double *FACE = g->colors + 6, *WHITE = g->colors + 9;
    const double *DARK = g->colors + 12;
    long idx = 0;
    for (long i = 0; i < 280; i++) {
        double sv = i == 279 ? 1.0 : i * (1.0 / 279.0);
        double h = fg_half_h(g, sv), w = fg_half_w(g, sv);
        double slope_s = interp1(sv, g->prof_s, g->prof_slope, 11);
        for (long j = 0; j < 120; j++) {
            double th = j * (TAU / 120.0);
            double v = sin(th), cth = cos(th);
            double *d = g_body_tpl + idx * 9;
            d[0] = sv - 0.45; d[1] = h * v; d[2] = w * cth;
            double nrm[3] = {-slope_s * w, w * v, h * cth};
            unit3(nrm);
            d[3] = nrm[0]; d[4] = nrm[1]; d[5] = nrm[2];
            int kind = fg_stripes(sv, v);
            double e = ease1(v * 0.9);
            double base[3];
            for (int c = 0; c < 3; c++) {
                base[c] = ORANGE[c] * (1 - 0.5 * e) + DEEP[c] * 0.5 * e;
                if (sv < 0.2) base[c] = base[c] * 0.45 + FACE[c] * 0.55;
            }
            const double *bcol = kind == 1 ? WHITE
                                 : (kind == 2 ? DARK : base);
            d[6] = bcol[0]; d[7] = bcol[1]; d[8] = bcol[2];
            g_body_kind[idx] = (unsigned char)kind;
            idx++;
        }
    }
    g_body_ready = 1;
    return 0;
}

static void fg_body(FishGen *g, int64_t fish_kind, long i0, long i1) {
    double t = g->swim[6];
    if (fg_body_template(g) != 0) return;
    long idx = i0 * 120;
    for (long i = i0; i < i1; i++) {
        double sv = i == 279 ? 1.0 : i * (1.0 / 279.0);
        double sway_s = fg_sway(g, sv, t);
        double xloc = fg_remap_x(g, sv - 0.45);
        /* vp = base + m_col1*y + m_col2*z_tpl (z includes sway) */
        double base[3];
        for (int r = 0; r < 3; r++)
            base[r] = g->m[3 * r] * xloc + g->m[3 * r + 2] * sway_s
                    + g->mt[r];
        for (long j = 0; j < 120; j++, idx++) {
            const double *tpl = g_body_tpl + idx * 9;
            double vp[3];
            for (int r = 0; r < 3; r++)
                vp[r] = base[r] + g->m[3 * r + 1] * tpl[1]
                      + g->m[3 * r + 2] * tpl[2];
            long cell; double sx, sy;
            if (!fg_cell(g, vp, &cell, &sx, &sy)) continue;
            if (vp[2] > g->win_vz[cell]) continue;
            int kind = g_body_kind[idx];
            double lit = clipd(tpl[3] * g->light_local[0]
                               + tpl[4] * g->light_local[1]
                               + tpl[5] * g->light_local[2], 0.0, 1.0);
            double shine = 0.0;
            if (g->swim[7]) {
                double sd = clipd(tpl[3] * g->shine_local[0]
                                  + tpl[4] * g->shine_local[1]
                                  + tpl[5] * g->shine_local[2], 0.0, 1.0);
                double sd2 = sd * sd, sd4 = sd2 * sd2, sd8 = sd4 * sd4;
                shine = sd8 * sd4 * sd2 * (0.25 + 0.75 * g->facing);
            }
            double shade = 0.42 + 0.58 * lit;
            double lum = kind == 2 ? 0.42
                         : (kind == 1 ? 0.86 + 0.14 * lit
                                      : 0.66 + 0.3 * lit);
            double tone_f = kind == 2 ? 1.0
                            : (kind == 1 ? 0.82 + 0.18 * lit : shade);
            double tone[3];
            for (int c = 0; c < 3; c++)
                tone[c] = clipd(tpl[6 + c] * tone_f
                                + 0.75 * shine * (kind != 2 ? 1.0 : 0.0),
                                0.0, 1.0);
            lum = clipd(lum + 0.3 * shine, 0.0, 1.0);
            fg_store(g, cell, vp[2], tone,
                     fg_ramp_glyph(g, lum, fish_kind), fish_kind);
        }
    }
}

static void fg_fin_add(FishGen *g, double *p, double *q, double b,
                       double margin, double rim, int64_t fin_kind) {
    double vp[3];
    fg_view(g, p, vp);
    long cell; double sx, sy;
    if (!fg_cell(g, vp, &cell, &sx, &sy)) return;
    if (vp[2] > g->win_vz[cell]) return;
    const double *ORANGE = g->colors, *FACE = g->colors + 6;
    const double *DARK = g->colors + 12, *RIM = g->colors + 15;
    double col[3], lum;
    if (b > rim) {
        col[0] = RIM[0]; col[1] = RIM[1]; col[2] = RIM[2]; lum = 0.9;
    } else if (b > margin) {
        col[0] = DARK[0]; col[1] = DARK[1]; col[2] = DARK[2]; lum = 0.5;
    } else {
        for (int c = 0; c < 3; c++)
            col[c] = ORANGE[c] * 0.94 + FACE[c] * 0.06;
        lum = 0.72 + 0.2 * b;
    }
    for (int c = 0; c < 3; c++) col[c] *= 0.92; /* fish(): fcol * 0.92 */
    double vq[3], qx, qy, qsh;
    fg_view(g, q, vq);
    project_point(vq, g->cam, &qx, &qy, &qsh);
    long glyph = line_glyph_scalar(qx - sx, qy - sy, g->cam[12],
                                   g->cam[13], g->g_pipe, g->g_dash,
                                   g->g_slash, g->g_back);
    if (fin_kind == g->back_kind)
        glyph = fg_ramp_glyph(g, lum, fin_kind);
    fg_store(g, cell, vp[2], col, glyph, fin_kind);
}

static void fg_fins(FishGen *g, int64_t fin_kind, int sections) {
    /* sections bits: 1 dorsal, 2 anal, 4 pelvic, 8 tail, 16 pectoral
     * (split for work-stealing scatter chunks; order preserved) */
    const double TAU = 6.283185307179586;
    const double PI = 3.141592653589793;
    double t = g->swim[6];
    if (sections & 1) {
    /* dorsal lobes */
    const double dorsal[2][4] = {{0.25, 0.57, 0.15, 0.45},
                                 {0.53, 0.88, 0.125, 0.85}};
    for (int lobe = 0; lobe < 2; lobe++) {
        double s0 = dorsal[lobe][0], s1 = dorsal[lobe][1];
        double tall = dorsal[lobe][2], lean = dorsal[lobe][3];
        for (long ia = 0; ia < 110; ia++) {
            double a = ia == 109 ? 1.0 : ia * (1.0 / 109.0);
            double s = s0 + (s1 - s0) * a;
            double reach = tall * pow(sin(PI * pow(a, 0.8)), 0.8);
            double root[3] = {s - 0.45, fg_half_h(g, s) * 0.93, 0.0};
            double out[3] = {lean * reach, reach, 0.0};
            double uout[3] = {out[0], out[1], out[2]};
            unit3(uout);
            double wave = sin(TAU * 1.1 * t - 8 * a
                              - 3 * (s0 > 0.4 ? 1 : 0));
            for (long ib = 0; ib < 30; ib++) {
                double b = ib == 29 ? 1.0 : ib * (1.0 / 29.0);
                double p[3] = {root[0] + out[0] * b,
                               root[1] + out[1] * b, 0.0};
                p[2] = fg_sway(g, p[0] + 0.45, t - 0.16 * b)
                     + 0.05 * b * sqrt(b) * wave;
                double q[3] = {p[0] + uout[0] * 0.03,
                               p[1] + uout[1] * 0.03,
                               p[2] + uout[2] * 0.03};
                fg_fin_add(g, p, q, b, 0.84, 0.96, fin_kind);
            }
        }
    }
    }
    if (sections & 2) {
    /* anal fin */
    for (long ia = 0; ia < 80; ia++) {
        double a = ia == 79 ? 1.0 : ia * (1.0 / 79.0);
        double s = 0.62 + 0.25 * a;
        double reach = 0.135 * pow(sin(PI * clipd(a * 0.9 + 0.1, 0, 1)), 0.6);
        double out[3] = {0.7 * reach, -reach, 0.0};
        double root[3] = {s - 0.45, -fg_half_h(g, s) * 0.93, 0.0};
        double uout[3] = {out[0], out[1], out[2]};
        unit3(uout);
        double wave = sin(TAU * 1.1 * t - 7 * a + 1.0);
        for (long ib = 0; ib < 26; ib++) {
            double b = ib == 25 ? 1.0 : ib * (1.0 / 25.0);
            double p[3] = {root[0] + out[0] * b, root[1] + out[1] * b, 0.0};
            p[2] = fg_sway(g, p[0] + 0.45, t - 0.18 * b)
                 + 0.045 * b * sqrt(b) * wave;
            double q[3] = {p[0] + uout[0] * 0.03, p[1] + uout[1] * 0.03,
                           p[2] + uout[2] * 0.03};
            fg_fin_add(g, p, q, b, 0.72, 0.93, fin_kind);
        }
    }
    }
    if (sections & 4) {
    /* pelvic pair */
    for (int side_i = 0; side_i < 2; side_i++) {
        double side = side_i == 0 ? -1.0 : 1.0;
        for (long ia = 0; ia < 46; ia++) {
            double a = ia == 45 ? 1.0 : ia * (1.0 / 45.0);
            double s = 0.37 + 0.09 * a;
            double reach = 0.17 * (0.55 + 0.45 * pow(sin(PI * a), 0.7));
            double out[3] = {0.55 * reach, -reach, side * 0.25 * reach};
            double root[3] = {s - 0.45, -fg_half_h(g, s) * 0.9,
                              side * 0.04};
            double uout[3] = {out[0], out[1], out[2]};
            unit3(uout);
            double wave = sin(TAU * 0.8 * t + side + 2 * a);
            double wave_x = sin(TAU * 0.8 * t + 1.5 + side);
            for (long ib = 0; ib < 26; ib++) {
                double b = ib == 25 ? 1.0 : ib * (1.0 / 25.0);
                double p[3] = {root[0] + out[0] * b,
                               root[1] + out[1] * b,
                               root[2] + out[2] * b};
                p[2] += fg_sway(g, s, t - 0.2 * b)
                      + 0.04 * b * b * wave;
                p[0] += 0.05 * b * b * wave_x;
                double q[3] = {p[0] + uout[0] * 0.03,
                               p[1] + uout[1] * 0.03,
                               p[2] + uout[2] * 0.03};
                fg_fin_add(g, p, q, b, 0.78, 2.0, fin_kind);
            }
        }
    }
    }
    if (sections & 8) {
    /* tail fan */
    {
        double out46[46], here[46], sway_h[46], turn[46], far_[46], side_[46];
        for (int i = 0; i < 46; i++) {
            out46[i] = i == 45 ? 1.0 : i * (1.0 / 45.0);
            here[i] = 0.98 + 0.31 * out46[i];
            sway_h[i] = fg_sway(g, here[i], t - 0.12 * out46[i]);
        }
        for (int i = 0; i < 46; i++) {
            double grad;
            if (i == 0) grad = (sway_h[1] - sway_h[0]) / (here[1] - here[0]);
            else if (i == 45)
                grad = (sway_h[45] - sway_h[44]) / (here[45] - here[44]);
            else
                grad = (sway_h[i + 1] - sway_h[i - 1])
                     / (here[i + 1] - here[i - 1]);
            turn[i] = clipd(atan(grad * (1 + 0.3 * out46[i])), -0.95, 0.95);
        }
        double step = out46[1] - out46[0];
        far_[0] = 0.0; side_[0] = 0.0;
        for (int i = 1; i < 46; i++) {
            far_[i] = far_[i - 1] + cos(turn[i]) * step;
            side_[i] = side_[i - 1] + sin(turn[i]) * step;
        }
        double sway98 = fg_sway(g, 0.98, t);
        for (long ia = 0; ia < 110; ia++) {
            double a = ia == 109 ? 1.0 : -1.0 + ia * (2.0 / 109.0);
            double phi = 0.95 * a;
            double span = 0.31 * (1 - 0.13 * a * a);
            double ray[3] = {cos(phi), sin(phi), 0.0};
            double ripple = sin(TAU * g->consts[1] * t - 4.2
                                + 2.5 * fabs(a));
            for (long ib = 0; ib < 46; ib++) {
                double b = out46[ib];
                double r = b * 0.31 * (1 - 0.13 * a * a);
                double x = g->consts[0] + span * cos(phi) * far_[ib];
                double y = 0.075 * a * (1 - b) + r * sin(phi);
                double p[3] = {x, y,
                               sway98 + span * side_[ib]
                               + 0.03 * b * b * ripple};
                double q[3] = {p[0] + ray[0] * 0.03,
                               p[1] + ray[1] * 0.03, p[2]};
                fg_fin_add(g, p, q, b, 0.76, 0.94, fin_kind);
            }
        }
    }
    }
    if (sections & 16) {
    /* pectorals */
    for (int side_i = 0; side_i < 2; side_i++) {
        double side = side_i == 0 ? -1.0 : 1.0;
        double hinge[3] = {0.375 - 0.45, -0.07,
                           side * fg_half_w(g, 0.375) * 0.9};
        double beat_b_sin[36], beat_b_cos[36];
        for (long ib = 0; ib < 36; ib++) {
            double bb = ib == 35 ? 1.0 : ib * (1.0 / 35.0);
            beat_b_sin[ib] = sin(-2.1 * bb);
            beat_b_cos[ib] = cos(-2.1 * bb);
        }
        for (long ia = 0; ia < 70; ia++) {
            double a = ia == 69 ? 1.0 : -1.0 + ia * (2.0 / 69.0);
            double phi = 0.8 * a;
            double cos_phi = cos(phi), sin_phi = sin(phi);
            double beat_a = TAU * g->consts[2] * t
                          + (side > 0 ? 0.0 : 2.2) - 0.5 * fabs(a);
            double sin_a = sin(beat_a), cos_a = cos(beat_a);
            for (long ib = 0; ib < 36; ib++) {
                double b = ib == 35 ? 1.0 : ib * (1.0 / 35.0);
                double sin_beat = sin_a * beat_b_cos[ib]
                                + cos_a * beat_b_sin[ib];
                double cos_beat = cos_a * beat_b_cos[ib]
                                - sin_a * beat_b_sin[ib];
                double sin2 = 2 * sin_beat * cos_beat;
                double cos2 = cos_beat * cos_beat
                            - sin_beat * sin_beat;
                double stroke = sin_beat
                    + 0.25 * (sin2 * 0.8253356149096782
                              + cos2 * 0.5646424733950354);
                double tucked = fmin(g->swim[0] - 0.55, 1.0);
                double open_ = 0.72 - 0.20 * tucked + 0.55 * g->swim[5]
                             + (0.48 - 0.14 * tucked) * stroke;
                double back[3] = {0.72, -0.69, 0.0};
                double outw[3] = {0.0, 0.0, side};
                double up[3] = {0.69, 0.72, 0.0};
                double axis[3], ray[3];
                double cos_open = cos(open_), sin_open = sin(open_);
                for (int c = 0; c < 3; c++) {
                    axis[c] = back[c] * cos_open + outw[c] * sin_open;
                    ray[c] = axis[c] * cos_phi + up[c] * sin_phi;
                }
                double r = b * 0.21 * (1 - 0.12 * a * a);
                double cup = 0.07 * b * b * cos_beat;
                double p[3];
                for (int c = 0; c < 3; c++)
                    p[c] = hinge[c] + ray[c] * r - outw[c] * cup;
                double q[3] = {p[0] + ray[0] * 0.03,
                               p[1] + ray[1] * 0.03,
                               p[2] + ray[2] * 0.03};
                fg_fin_add(g, p, q, b, 0.74, 0.93, fin_kind);
            }
        }
    }
    }
}

static void fg_eyes(FishGen *g, int64_t fish_kind) {
    const double TAU = 6.283185307179586;
    double t = g->swim[6];
    double cos_k[28], sin_k[28], k_val[28];
    for (long ik = 0; ik < 28; ik++) {
        k_val[ik] = ik == 27 ? TAU : ik * (TAU / 27.0);
        cos_k[ik] = cos(k_val[ik]);
        sin_k[ik] = sin(k_val[ik]);
    }
    for (int side_i = 0; side_i < 2; side_i++) {
        double side = side_i == 0 ? -1.0 : 1.0;
        for (long iu = 0; iu < 9; iu++) {
            double u = iu == 8 ? 1.0 : iu * (1.0 / 8.0);
            double r = 0.041 * u;
            for (long ik = 0; ik < 28; ik++) {
                double k = k_val[ik];
                double s = 0.115 + r * cos_k[ik];
                double y = 0.05 + r * sin_k[ik];
                double hh = fg_half_h(g, s);
                double yh = y / hh;
                double inside = clipd(1 - yh * yh, 0.05, 1.0);
                double z = side * (fg_half_w(g, s) * sqrt(inside) + 0.03);
                double p[3] = {s - 0.45, y, z + fg_sway(g, s, t)};
                double col[3];
                if (u < 0.6) {
                    col[0] = 58 / 255.0; col[1] = 34 / 255.0;
                    col[2] = 30 / 255.0;
                } else {
                    col[0] = 1.0; col[1] = 190 / 255.0;
                    col[2] = 96 / 255.0;
                }
                if (u > 0.15 && u < 0.42 && fabs(k - 2.2) < 0.45) {
                    col[0] = 235 / 255.0; col[1] = 225 / 255.0;
                    col[2] = 215 / 255.0;
                }
                double lum = u < 0.6 ? 0.62 : 0.72;
                double vp[3];
                fg_view(g, p, vp);
                /* original: posed world z -= 0.004 before view */
                for (int r = 0; r < 3; r++)
                    vp[r] -= g->view_m[3 * r + 2] * 0.004;
                long cell; double sx, sy;
                if (fg_cell(g, vp, &cell, &sx, &sy))
                    fg_store(g, cell, vp[2], col,
                             fg_ramp_glyph(g, lum, fish_kind), fish_kind);
            }
        }
    }
}

static int cmp_order_desc(const void *a, const void *b) {
    long ia = *(const long *)a, ib = *(const long *)b;
    double za = g_vz[ia], zb = g_vz[ib];
    if (za > zb) return -1;
    if (za < zb) return 1;
    return ia < ib ? -1 : (ia > ib ? 1 : 0);
}

/* Stable LSD radix sort of indices by g_vz descending.  qsort's
 * comparator cost dominated at 95k points; this is 4 counting passes.
 * Key: flip sign bit / invert for descending double order.  Stable
 * passes keep original order on ties, exactly like stable argsort. */
static _Thread_local long *g_order2 = NULL;
static _Thread_local long g_cap_order2 = 0;
static void radix_sort_desc(long *order, long n) {
    if (n > g_cap_order2) {
        long *o2 = realloc(g_order2, (size_t)n * sizeof(long));
        if (!o2) { qsort(order, (size_t)n, sizeof(long), cmp_order_desc); return; }
        g_order2 = o2;
        g_cap_order2 = n;
    }
    long *src = order, *dst = g_order2;
    for (int pass = 0; pass < 6; pass++) {
        static long count[2048];
        memset(count, 0, sizeof(count));
        int shift = pass * 11;
        for (long i = 0; i < n; i++) {
            uint64_t bits;
            double z = g_vz[src[i]];
            memcpy(&bits, &z, 8);
            uint64_t asc = (bits & (1ULL << 63)) ? ~bits
                                                 : (bits ^ (1ULL << 63));
            uint64_t key = ~asc; /* descending */
            count[(key >> shift) & 0x7FF]++;
        }
        long sum = 0;
        for (int i = 0; i < 2048; i++) {
            long c = count[i];
            count[i] = sum;
            sum += c;
        }
        for (long i = 0; i < n; i++) {
            uint64_t bits;
            double z = g_vz[src[i]];
            memcpy(&bits, &z, 8);
            uint64_t asc = (bits & (1ULL << 63)) ? ~bits
                                                 : (bits ^ (1ULL << 63));
            uint64_t key = ~asc;
            dst[count[(key >> shift) & 0x7FF]++] = src[i];
        }
        long *tmp = src; src = dst; dst = tmp;
    }
    if (src != order) memcpy(order, src, (size_t)n * sizeof(long));
}


/* ---- parallel scatter generation pool ------------------------------
 * Persistent workers; main thread runs chunk 0.  Deterministic:
 * chunks write disjoint buffers, merged in order. */
typedef struct {
    FishGen g;
    int kind;          /* 0 body rows, 1 fin sections, 2 rocks */
    long i0, i1;       /* body row range / rock range */
    int sections;      /* fin section bits; eyes with pectorals */
    long fish_kind, fin_kind;
    const double *rock_p, *rock_q, *rock_col, *rock_lum;
    const int64_t *rock_kind;
    const unsigned char *rock_ray;
    long nrock;
} ScatterChunk;

static void scatter_chunk_run(ScatterChunk *ch) {
    FishGen *g = &ch->g;
    if (ch->kind == 0) {
        fg_body(g, ch->fish_kind, ch->i0, ch->i1);
    } else if (ch->kind == 1) {
        fg_fins(g, ch->fin_kind, ch->sections);
        if (ch->sections & 16)
            fg_eyes(g, ch->fish_kind);
    } else {
        for (long i = ch->i0; i < ch->i1; i++) {
            double p[3] = {ch->rock_p[3 * i], ch->rock_p[3 * i + 1],
                           ch->rock_p[3 * i + 2]};
            double vp[3];
            fg_view_world(g, p, vp);
            long cell; double sx, sy;
            if (!fg_cell(g, vp, &cell, &sx, &sy)) continue;
            if (vp[2] > g->win_vz[cell]) continue;
            double col[3] = {ch->rock_col[3 * i],
                             ch->rock_col[3 * i + 1],
                             ch->rock_col[3 * i + 2]};
            long glyph;
            if (ch->rock_ray[i]) {
                double q[3] = {ch->rock_q[3 * i], ch->rock_q[3 * i + 1],
                               ch->rock_q[3 * i + 2]};
                double vq[3], qx, qy, qsh;
                fg_view_world(g, q, vq);
                project_point(vq, g->cam, &qx, &qy, &qsh);
                glyph = line_glyph_scalar(qx - sx, qy - sy, g->cam[12],
                                          g->cam[13], g->g_pipe,
                                          g->g_dash, g->g_slash,
                                          g->g_back);
                if (ch->rock_kind[i] == g->back_kind) {
                    long idx = (long)(ch->rock_lum[i] * g->nrockg);
                    if (idx < 0) idx = 0;
                    if (idx > g->nrockg - 1) idx = g->nrockg - 1;
                    glyph = g->rock_g[idx];
                }
            } else {
                glyph = fg_ramp_glyph(g, ch->rock_lum[i],
                                      ch->rock_kind[i]);
            }
            fg_store(g, cell, vp[2], col, glyph, ch->rock_kind[i]);
        }
    }
}

static pthread_mutex_t g_pool_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_pool_work = PTHREAD_COND_INITIALIZER;
static pthread_cond_t g_pool_done = PTHREAD_COND_INITIALIZER;
static ScatterChunk *g_pool_chunks = NULL;
static long g_pool_gen = 0;
static int g_pool_done_count = 0;
static int g_pool_started = 0;
static int g_pool_workers = 0;
static atomic_int g_pool_next;
static int g_pool_nchunks = 0;

static void scatter_pull_chunks(void) {
    for (;;) {
        int idx = atomic_fetch_add(&g_pool_next, 1);
        if (idx >= g_pool_nchunks) break;
        scatter_chunk_run(&g_pool_chunks[idx]);
    }
}

static void *scatter_worker(void *arg) {
    (void)arg;
    long seen = 0;
    for (;;) {
        pthread_mutex_lock(&g_pool_mu);
        while (g_pool_gen == seen)
            pthread_cond_wait(&g_pool_work, &g_pool_mu);
        seen = g_pool_gen;
        pthread_mutex_unlock(&g_pool_mu);
        scatter_pull_chunks();
        pthread_mutex_lock(&g_pool_mu);
        if (++g_pool_done_count == g_pool_workers)
            pthread_cond_signal(&g_pool_done);
        pthread_mutex_unlock(&g_pool_mu);
    }
    return NULL;
}

/* Work-stealing dispatch: 11 subchunks in generation order, main +
 * workers pull from an atomic counter.  On a loaded machine (the
 * mini under Gary's normal apps) a descheduled worker only delays
 * its current subchunk while the others drain the queue -- the old
 * fixed 4-chunk split made the whole frame wait on the slowest
 * worker.  Merge order is chunk order, so output is identical. */
static void scatter_dispatch(ScatterChunk *chunks, int nchunks) {
    const char *env = getenv("REEF_PAINT_THREADS");
    int want = env ? atoi(env) : 4;
    long cpus = sysconf(_SC_NPROCESSORS_ONLN);
    if (cpus > 0 && want > cpus) want = (int)cpus;
    if (want <= 1) {
        for (int i = 0; i < nchunks; i++) scatter_chunk_run(&chunks[i]);
        return;
    }
    pthread_mutex_lock(&g_pool_mu);
    if (!g_pool_started) {
        g_pool_started = 1;
        for (long i = 1; i < 4; i++) {
            pthread_t th;
            if (pthread_create(&th, NULL, scatter_worker, NULL) == 0) {
                pthread_detach(th);
                g_pool_workers++;
            }
        }
    }
    int workers = g_pool_workers;
    if (workers == 0) {
        pthread_mutex_unlock(&g_pool_mu);
        for (int i = 0; i < nchunks; i++) scatter_chunk_run(&chunks[i]);
        return;
    }
    g_pool_chunks = chunks;
    g_pool_nchunks = nchunks;
    atomic_store(&g_pool_next, 0);
    g_pool_done_count = 0;
    g_pool_gen++;
    pthread_cond_broadcast(&g_pool_work);
    pthread_mutex_unlock(&g_pool_mu);
    scatter_pull_chunks();
    pthread_mutex_lock(&g_pool_mu);
    while (g_pool_done_count < workers)
        pthread_cond_wait(&g_pool_done, &g_pool_mu);
    pthread_mutex_unlock(&g_pool_mu);
}

/* scatter fish + rocks into chars/ink/owner/zbuf/dmap, far first */
int reef_scatter_fish(int64_t *chars, double *ink, int64_t *owner,
                      double *zbuf, double *dmap, long rows, long cols,
                      const double *cam, const double *swim,
                      const double *pose, const double *consts,
                      const double *colors, const double *prof_s,
                      const double *prof_h, const double *prof_slope,
                      const int64_t *ramp_g, long nramp,
                      const int64_t *rock_g, long nrockg,
                      long fish_kind, long fin_kind, long back_kind,
                      const double *rock_p, const double *rock_q,
                      const double *rock_col, const double *rock_lum,
                      const int64_t *rock_kind,
                      const unsigned char *rock_ray, long nrock,
                      long g_pipe, long g_dash, long g_slash, long g_back) {
    FishGen g;
    memset(&g, 0, sizeof(g));
    g.swim = swim; g.pose = pose; g.consts = consts; g.colors = colors;
    g.prof_s = prof_s; g.prof_h = prof_h; g.prof_slope = prof_slope;
    g.cos_pitch = cos(pose[4]); g.sin_pitch = sin(pose[4]);
    g.cos_yaw = cos(pose[3]); g.sin_yaw = sin(pose[3]);
    {
        double cp = g.cos_pitch, sp = g.sin_pitch;
        double cy = g.cos_yaw, sy_ = g.sin_yaw;
        /* Ry(yaw) * Rz(pitch) */
        g.rot[0] = cy * cp;  g.rot[1] = -cy * sp; g.rot[2] = sy_;
        g.rot[3] = sp;       g.rot[4] = cp;       g.rot[5] = 0.0;
        g.rot[6] = -sy_ * cp; g.rot[7] = sy_ * sp; g.rot[8] = cy;
        double cs = cam[14], ss = cam[15], ct = cam[16], st_ = cam[17];
        if (cam[0] == 0.0 && cam[1] == 0.0) {
            g.view_m[0] = 1; g.view_m[1] = 0; g.view_m[2] = 0;
            g.view_m[3] = 0; g.view_m[4] = 1; g.view_m[5] = 0;
            g.view_m[6] = 0; g.view_m[7] = 0; g.view_m[8] = 1;
            g.view_t[0] = g.view_t[1] = g.view_t[2] = 0.0;
        } else {
            /* Rx(tilt) * Ry(swing) */
            g.view_m[0] = cs;        g.view_m[1] = 0;   g.view_m[2] = ss;
            g.view_m[3] = st_ * ss;  g.view_m[4] = ct;  g.view_m[5] = -st_ * cs;
            g.view_m[6] = -ct * ss;  g.view_m[7] = st_; g.view_m[8] = ct * cs;
            for (int r = 0; r < 3; r++)
                g.view_t[r] = cam[9 + r]
                    - (g.view_m[3 * r] * cam[9]
                       + g.view_m[3 * r + 1] * cam[10]
                       + g.view_m[3 * r + 2] * cam[11]);
        }
    }
    /* folded transforms + body-space lights */
    for (int r = 0; r < 3; r++) {
        for (int c = 0; c < 3; c++)
            g.m[3 * r + c] = g.view_m[3 * r] * g.rot[c]
                           + g.view_m[3 * r + 1] * g.rot[3 + c]
                           + g.view_m[3 * r + 2] * g.rot[6 + c];
        g.mt[r] = g.view_m[3 * r] * pose[0]
                + g.view_m[3 * r + 1] * pose[1]
                + g.view_m[3 * r + 2] * pose[2] + g.view_t[r];
    }
    {
        const double *LIGHT = colors + 18;
        double shine_dir[3] = {LIGHT[0], LIGHT[1], LIGHT[2] - 1.0};
        unit3(shine_dir);
        for (int c = 0; c < 3; c++) {
            g.light_local[c] = g.rot[c] * LIGHT[0]
                             + g.rot[3 + c] * LIGHT[1]
                             + g.rot[6 + c] * LIGHT[2];
            g.shine_local[c] = g.rot[c] * shine_dir[0]
                             + g.rot[3 + c] * shine_dir[1]
                             + g.rot[6 + c] * shine_dir[2];
        }
        g.facing = swim[7] ? ease1((g.rot[6] - 0.35) / 0.45) : 0.0;
    }
    g.cam = cam; g.rows = rows; g.cols = cols;
    g.ramp_g = ramp_g; g.nramp = nramp;
    g.rock_g = rock_g; g.nrockg = nrockg;
    g.back_kind = back_kind;
    g.g_pipe = g_pipe; g.g_dash = g_dash;
    g.g_slash = g_slash; g.g_back = g_back;
    /* along/reach: spine arc-length walk, as in fish() */
    {
        double sway_a[76], slope[76];
        for (int i = 0; i < 76; i++) {
            g.along[i] = i == 75 ? 1.5 : i * (1.5 / 75.0);
            sway_a[i] = fg_sway(&g, g.along[i], swim[6]);
        }
        for (int i = 0; i < 76; i++) {
            if (i == 0)
                slope[i] = (sway_a[1] - sway_a[0])
                         / (g.along[1] - g.along[0]);
            else if (i == 75)
                slope[i] = (sway_a[75] - sway_a[74])
                         / (g.along[75] - g.along[74]);
            else
                slope[i] = (sway_a[i + 1] - sway_a[i - 1])
                         / (g.along[i + 1] - g.along[i - 1]);
        }
        g.reach[0] = 0.0;
        for (int i = 1; i < 76; i++)
            g.reach[i] = g.reach[i - 1]
                       + (g.along[i] - g.along[i - 1])
                             / sqrt(1 + slope[i] * slope[i]);
    }
    g.body_end = interp1(0.98, g.along, g.reach, 76) - 0.45;
    /* Parallel generation: 4 deterministic chunks (body halves, fins
     * + eyes, rocks), each into its own per-cell winner template,
     * merged in chunk order (min view-z, ties to the later chunk --
     * exactly far-first scatter's last write per cell).
     * REEF_PAINT_THREADS=1 forces sequential (debugging/identity). */
    fg_body_template(&g);
    {
        /* pre-init glyph thresholds on the main thread */
        (void)fg_ramp_glyph(&g, 0.5, fish_kind);
    }
    long cells = rows * cols;
    enum { NCH = 11 };
    static _Thread_local double *win_vz[NCH];
    static _Thread_local double *win_col[NCH];
    static _Thread_local int64_t *win_glyph[NCH];
    static _Thread_local int64_t *win_kind[NCH];
    static _Thread_local long win_cap = 0;
    if (cells > win_cap) {
        for (int ci = 0; ci < NCH; ci++) {
            free(win_vz[ci]); free(win_col[ci]);
            free(win_glyph[ci]); free(win_kind[ci]);
            win_vz[ci] = malloc((size_t)cells * sizeof(double));
            win_col[ci] = malloc((size_t)cells * 3 * sizeof(double));
            win_glyph[ci] = malloc((size_t)cells * sizeof(int64_t));
            win_kind[ci] = malloc((size_t)cells * sizeof(int64_t));
            if (!win_vz[ci] || !win_col[ci] || !win_glyph[ci]
                || !win_kind[ci])
                return -2;
        }
        win_cap = cells;
    }
    ScatterChunk chunks[NCH];
    for (int ci = 0; ci < NCH; ci++) {
        for (long cell = 0; cell < cells; cell++)
            win_vz[ci][cell] = 1e300;
        chunks[ci].g = g;
        chunks[ci].g.win_vz = win_vz[ci];
        chunks[ci].g.win_col = win_col[ci];
        chunks[ci].g.win_glyph = win_glyph[ci];
        chunks[ci].g.win_kind = win_kind[ci];
        chunks[ci].fish_kind = fish_kind;
        chunks[ci].fin_kind = fin_kind;
        chunks[ci].rock_p = rock_p; chunks[ci].rock_q = rock_q;
        chunks[ci].rock_col = rock_col; chunks[ci].rock_lum = rock_lum;
        chunks[ci].rock_kind = rock_kind; chunks[ci].rock_ray = rock_ray;
        chunks[ci].nrock = nrock;
        chunks[ci].sections = 0;
        if (ci < 4) {                    /* body row quarters */
            chunks[ci].kind = 0;
            chunks[ci].i0 = ci * 70;
            chunks[ci].i1 = ci * 70 + 70;
        } else if (ci < 7) {             /* fin sections + eyes */
            chunks[ci].kind = 1;
            chunks[ci].sections = ci == 4 ? (1 | 2)
                                : ci == 5 ? (4 | 8) : 16;
            chunks[ci].i0 = chunks[ci].i1 = 0;
        } else {                         /* rock quarters */
            chunks[ci].kind = 2;
            chunks[ci].i0 = nrock * (ci - 7) / 4;
            chunks[ci].i1 = nrock * (ci - 6) / 4;
        }
    }
    scatter_dispatch(chunks, NCH);
    for (long cell = 0; cell < cells; cell++) {
        int best = -1;
        double best_vz = 1e300;
        for (int ci = 0; ci < NCH; ci++) {
            if (win_vz[ci][cell] <= best_vz) {
                best_vz = win_vz[ci][cell];
                best = ci;
            }
        }
        if (best < 0 || best_vz >= 1e299) continue;
        chars[cell] = win_glyph[best][cell];
        ink[3 * cell] = win_col[best][3 * cell];
        ink[3 * cell + 1] = win_col[best][3 * cell + 1];
        ink[3 * cell + 2] = win_col[best][3 * cell + 2];
        owner[cell] = win_kind[best][cell];
        zbuf[cell] = best_vz;
        if (dmap) dmap[cell] = best_vz;
    }
    return 0;
}

/* outline pass: fish flank edge, broken by the passed random mask */
int reef_outline(int64_t *chars, double *ink, const int64_t *owner,
                 long rows, long cols, const unsigned char *rand_ok,
                 long fish_kind, long fin_kind,
                 long g_dash, long g_under, long g_paren,
                 long g_slash, long g_back) {
    for (long r = 0; r < rows; r++) {
        for (long c = 0; c < cols; c++) {
            long cell = r * cols + c;
            if (owner[cell] != fish_kind) continue;
            int up = !(r > 0 && owner[cell - cols] == fish_kind);
            int down = !(r + 1 < rows && owner[cell + cols] == fish_kind);
            int left = !(c > 0 && owner[cell - 1] == fish_kind);
            int right = !(c + 1 < cols && owner[cell + 1] == fish_kind);
            long edge = -1;
            if (up && owner[cell] != fin_kind) edge = g_dash;
            if (down) edge = g_under;
            if (left) edge = g_paren;
            if (left && up) edge = g_slash;
            if (left && down) edge = g_back;
            if (right && up) edge = g_back;
            if (right && down) edge = g_slash;
            if (edge < 0) continue;
            int touching =
                (r > 0 && owner[cell - cols] == fin_kind)
                || (r + 1 < rows && owner[cell + cols] == fin_kind)
                || (c > 0 && owner[cell - 1] == fin_kind)
                || (c + 1 < cols && owner[cell + 1] == fin_kind);
            if (touching || !rand_ok[cell]) continue;
            chars[cell] = edge;
            ink[3 * cell] = ink[3 * cell] * 0.78 + 0.1;
            ink[3 * cell + 1] = ink[3 * cell + 1] * 0.78 + 0.1;
            ink[3 * cell + 2] = ink[3 * cell + 2] * 0.78 + 0.1;
        }
    }
    return 0;
}

/* arms with view/resample/project in C (v1 wrapper did them in NumPy).
 * line (narms,nodes,3) world, thick (nthick), depth (narms),
 * glow (narms,nodes), tip/tip2 (90), broken (narms,90) uint8. */
int reef_draw_arms2(int64_t *chars, double *ink, double *zbuf,
                    double *dmap, long rows, long cols,
                    const double *cam, const double *line, long narms,
                    long nodes, const double *thick, long nthick,
                    const double *depth, const double *glow,
                    const double *tip, const double *tip2,
                    const unsigned char *broken,
                    const int64_t *fill_g, long nfill,
                    const double *stem, const double *tip_col,
                    const double *glow_ink,
                    long g_pipe, long g_dash, long g_slash, long g_back) {
    const long K = 90;
    if (ensure_scratch(rows * cols, K) != 0) return -2;
    /* resampled/projected per arm, allocated once per call on stack
     * via grow-only scratch reuse of g_pts when big enough */
    if (ensure_pts(narms * K) != 0) return -2;
    double *sx = g_pts;                 /* reuse: sx, sy, shrink, line2z, glow2 */
    double *sy = g_pts + narms * K;
    double *shrink = g_pts + 2 * narms * K;
    double *lz = g_pts + 3 * narms * K;
    double *gl2 = g_pts + 4 * narms * K;
    double thick2[90];
    for (long k = 0; k < K; k++) {
        double fine = k == K - 1 ? (double)(nodes - 1)
                                 : k * ((nodes - 1) / (double)(K - 1));
        /* np.interp(fine, arange(nthick), thick) */
        if (fine <= 0) thick2[k] = thick[0];
        else if (fine >= nthick - 1) thick2[k] = thick[nthick - 1];
        else {
            long i = (long)fine;
            double slope = thick[i + 1] - thick[i];
            thick2[k] = thick[i] + slope * (fine - i);
        }
    }
    long order[256];
    double meanz[256];
    if (narms > 256) return -3;
    for (long i = 0; i < narms; i++) {
        double sum = 0.0;
        for (long k = 0; k < K; k++) {
            double fine = k == K - 1 ? (double)(nodes - 1)
                                     : k * ((nodes - 1) / (double)(K - 1));
            long lo = (long)fine;
            if (lo > nodes - 2) lo = nodes - 2;
            if (lo < 0) lo = 0;
            double w = fine - lo;
            const double *p0 = line + (i * nodes + lo) * 3;
            const double *p1 = line + (i * nodes + lo + 1) * 3;
            /* original: view() first, then resample the viewed line.
             * view is affine (rotation+translation), so resampling
             * then viewing is the same point up to rounding; to stay
             * exact we view both endpoints and blend, matching the
             * original order expression for expression. */
            double v0[3], v1[3], v[3];
            view_point(p0, v0, cam);
            view_point(p1, v1, cam);
            for (int c = 0; c < 3; c++)
                v[c] = v0[c] * (1 - w) + v1[c] * w;
            long idx = i * K + k;
            double sh;
            project_point(v, cam, &sx[idx], &sy[idx], &sh);
            shrink[idx] = sh;
            lz[idx] = v[2];
            sum += v[2];
            gl2[idx] = glow[i * nodes + lo] * (1 - w)
                     + glow[i * nodes + lo + 1] * w;
        }
        meanz[i] = sum / K;
        order[i] = i;
    }
    /* argsort(-mean z): descending, tie by index */
    for (long i = 1; i < narms; i++) {
        long key = order[i], j = i - 1;
        while (j >= 0 && (meanz[order[j]] < meanz[key]
                          || (meanz[order[j]] == meanz[key]
                              && order[j] > key))) {
            order[j + 1] = order[j];
            j--;
        }
        order[j + 1] = key;
    }
    double *best_d = g_best_d;
    int *best_j = g_best_j;
    long *touched = g_touched;
    double *rad = g_rad;
    double cw = cam[12], ch = cam[13];
    for (long oi = 0; oi < narms; oi++) {
        long i = order[oi];
        const double *sx_i = sx + i * K;
        const double *sy_i = sy + i * K;
        const double *sh_i = shrink + i * K;
        double minx = 0, maxx = 0, miny = 0, maxy = 0;
        for (long k = 0; k < K; k++) {
            rad[k] = thick2[k] * sh_i[k];
            double lo_x = sx_i[k] - rad[k], hi_x = sx_i[k] + rad[k];
            double lo_y = sy_i[k] - rad[k], hi_y = sy_i[k] + rad[k];
            if (k == 0) {
                minx = lo_x; maxx = hi_x; miny = lo_y; maxy = hi_y;
            } else {
                if (lo_x < minx) minx = lo_x;
                if (hi_x > maxx) maxx = hi_x;
                if (lo_y < miny) miny = lo_y;
                if (hi_y > maxy) maxy = hi_y;
            }
        }
        long c0 = floordiv_long(minx, cw);
        long c1 = floordiv_long(maxx, cw) + 1;
        long r0 = floordiv_long(miny, ch);
        long r1 = floordiv_long(maxy, ch) + 1;
        if (c0 < 0) c0 = 0;
        if (c1 > cols) c1 = cols;
        if (r0 < 0) r0 = 0;
        if (r1 > rows) r1 = rows;
        if (c0 >= c1 || r0 >= r1) continue;
        long ntouched = 0;
        for (long k = 0; k < K; k++) {
            double radk = rad[k];
            /* cells whose centre could be within radk (inclusive
             * bounds keep every possible hit; the d<1 test decides) */
            long kc0 = (long)floor((sx_i[k] - radk) / cw - 0.5);
            long kc1 = (long)ceil((sx_i[k] + radk) / cw - 0.5);
            long kr0 = (long)floor((sy_i[k] - radk) / ch - 0.5);
            long kr1 = (long)ceil((sy_i[k] + radk) / ch - 0.5);
            if (kc0 < c0) kc0 = c0;
            if (kc1 > c1 - 1) kc1 = c1 - 1;
            if (kr0 < r0) kr0 = r0;
            if (kr1 > r1 - 1) kr1 = r1 - 1;
            double inv_rad2 = 1.0 / (radk * radk);
            for (long r = kr0; r <= kr1; r++) {
                double oy = (r + 0.5) * ch - sy_i[k];
                double oy2 = oy * oy;
                long base = r * cols;
                for (long c = kc0; c <= kc1; c++) {
                    double ox = (c + 0.5) * cw - sx_i[k];
                    /* d^2: argmin and d<1 are the same decisions as
                     * d = sqrt(...)/rad (monotonic), no sqrt here;
                     * best_d holds d^2 until the paint loop */
                    double d = (ox * ox + oy2) * inv_rad2;
                    long cell = base + c;
                    if (best_j[cell] < 0) {
                        best_j[cell] = (int)k;
                        best_d[cell] = d;
                        touched[ntouched++] = cell;
                    } else if (d < best_d[cell]) {
                        best_j[cell] = (int)k;
                        best_d[cell] = d;
                    }
                }
            }
        }
        double depth_i = depth[i];
        for (long tt = 0; tt < ntouched; tt++) {
            long cell = touched[tt];
            long j = best_j[cell];
            double d = sqrt(best_d[cell]); /* best_d held d^2 */
            best_j[cell] = -1;
            if (!(d < 1.0)) continue;
            double z = lz[i * K + j];
            if (!(z < zbuf[cell])) continue;
            long r = cell / cols, c = cell % cols;
            double ox = (c + 0.5) * cw - sx_i[j];
            double oy = (r + 0.5) * ch - sy_i[j];
            double tipness = tip[j];
            double lit = clipd(
                0.5 - 0.5 * (ox * 0.8 + oy * 0.6) / fmax(rad[j], 1.0),
                0.0, 1.0);
            int rim = d > 0.70;
            double shine = gl2[i * K + j] * (0.55 + 0.45 * depth_i)
                         * (0.25 + 0.75 * tipness);
            double value = 0.14 + 0.24 * lit + 0.42 * tip2[j]
                         + 0.25 * shine;
            long bucket = (long)(value * 1.25 * (double)nfill);
            if (bucket < 0) bucket = 0;
            if (bucket > nfill - 1) bucket = nfill - 1;
            chars[cell] = rim ? line_glyph_scalar(-oy, ox, cw, ch,
                                                  g_pipe, g_dash,
                                                  g_slash, g_back)
                              : fill_g[bucket];
            double rim_factor = 0.50 + 0.38 * lit + 0.22 * tipness;
            double fill_factor = 0.16 + 0.26 * lit + 0.5 * tip2[j];
            double broken_f = broken[i * K + j] ? 1.0 : 0.45;
            double glow_f = rim ? 0.62 : 0.34;
            for (int chn = 0; chn < 3; chn++) {
                double tone = (stem[chn] * (1.0 - tipness)
                               + tip_col[chn] * tipness) * depth_i;
                double col = rim ? tone * rim_factor * broken_f
                                 : tone * fill_factor;
                ink[3 * cell + chn] =
                    clipd(col + glow_ink[chn] * shine * glow_f, 0.0, 1.0);
            }
            zbuf[cell] = z;
            if (dmap) dmap[cell] = z;
        }
    }
    return 0;
}

/* motes: plankton + wake sparks, open water only, dimmest first */
int reef_motes(int64_t *chars, double *ink, const double *zbuf,
               double *dmap, long rows, long cols, const double *cam,
               double t, double w2, const double *motes, long nmotes,
               const double *off, const double *lit,
               const double *wake, const double *born, long nwake,
               double now, double wake_life, const double *mote_ink,
               long g_star, long g_plus, long g_dot, long g_dash) {
    long cap = nmotes + nwake;
    if (ensure_pts(cap > 0 ? cap : 1) != 0) return -2;
    /* alive prefix counts: index of each wake spark among the alive
     * subset (the original indexes its sin term by that position) */
    static _Thread_local long *alive_pre = NULL;
    static _Thread_local long alive_cap = 0;
    if (nwake > alive_cap) {
        free(alive_pre);
        alive_pre = malloc((size_t)nwake * sizeof(long));
        if (!alive_pre) return -2;
        alive_cap = nwake;
    }
    {
        long run = 0;
        for (long wi = 0; wi < nwake; wi++) {
            alive_pre[wi] = run;
            double a2 = (now - born[wi]) / wake_life;
            if (a2 >= 0 && a2 < 1) run++;
        }
    }
    /* g_pts slots per point: c, r, lit, z (4 of 10 doubles) */
    long nok = 0;
    for (long i = 0; i < cap; i++) {
        double pt[3], glow;
        if (i < nmotes) {
            const double *m = motes + 3 * i;
            double rev[3] = {m[2], m[1], m[0]};
            for (int c = 0; c < 3; c++)
                pt[c] = m[c] + off[3 * i + c]
                      + 0.03 * sin(w2 * t + rev[c] * 9.0);
            glow = lit[i];
        } else {
            long wi = i - nmotes;
            double age = (now - born[wi]) / wake_life;
            if (!(age >= 0 && age < 1)) continue;
            pt[0] = wake[3 * wi]; pt[1] = wake[3 * wi + 1];
            pt[2] = wake[3 * wi + 2];
            long alive_idx = alive_pre[wi];
            glow = pow(1 - age, 1.4)
                 * (0.75 + 0.25 * sin(40 * age + (double)alive_idx));
        }
        double v[3], sx, sy, sh;
        view_point(pt, v, cam);
        project_point(v, cam, &sx, &sy, &sh);
        long c = (long)floor(sx / cam[12]);
        long r = (long)floor(sy / cam[13]);
        if (c < 0 || c >= cols || r < 0 || r >= rows) continue;
        if (!(zbuf[r * cols + c] >= 99)) continue;
        double *d = g_pts + nok * 10;
        d[0] = (double)c; d[1] = (double)r; d[2] = glow; d[3] = pt[2];
        g_vz[nok] = -glow; /* sort desc by -glow == asc by glow */
        g_order[nok] = nok;
        nok++;
    }
    radix_sort_desc(g_order, nok);
    for (long oi = 0; oi < nok; oi++) {
        double *d = g_pts + g_order[oi] * 10;
        long c = (long)d[0], r = (long)d[1];
        double lit_v = d[2];
        long cell = r * cols + c;
        chars[cell] = lit_v > 0.55 ? g_star
                      : (lit_v > 0.18 ? g_plus : g_dot);
        for (int chn = 0; chn < 3; chn++)
            ink[3 * cell + chn] = clipd(
                mote_ink[chn] * (0.16 + 0.84 * lit_v)
                + 0.5 * clipd(lit_v - 0.5, 0.0, 1.0), 0.0, 1.0);
        if (dmap) dmap[cell] = d[3];
    }
    /* hot rays, dc = -1 then +1, over the sorted list as original */
    for (int dci = 0; dci < 2; dci++) {
        long dc = dci == 0 ? -1 : 1;
        for (long oi = 0; oi < nok; oi++) {
            double *d = g_pts + g_order[oi] * 10;
            long c = (long)d[0], r = (long)d[1];
            if (!(d[2] > 0.6)) continue;
            if (c + dc < 0 || c + dc >= cols) continue;
            long cell = r * cols + c + dc;
            if (chars[cell] != 0) continue;
            chars[cell] = g_dash;
            for (int chn = 0; chn < 3; chn++)
                ink[3 * cell + chn] = mote_ink[chn] * 0.5 * d[2];
            if (dmap) dmap[cell] = d[3];
        }
    }
    return 0;
}

/* shafts: slanted sunlight beams + dust.  Per row, each beam only
 * stamps columns within 4 widths of its centre (exp(-16) ~ 1e-7,
 * below uint8 ink); beam order per cell is preserved. */
int reef_shafts(int64_t *chars, double *ink, double *dmap,
                long rows, long cols, double cw, double ch, double w,
                double t, double scale, double cam_x, double mid_y,
                double w1, double w2, double w3,
                const double *beams, long nbeams,
                const double *dust_rgb, long g_slash) {
    double foot_[64], wide_[64], amp_[64];
    if (nbeams > 64) nbeams = 64;
    for (long k = 0; k < nbeams; k++) {
        foot_[k] = w / 2 + 0.85 * scale
            * (beams[k] + 0.22 * sin(w1 * t + 1.7 * k) - cam_x);
        wide_[k] = 60 + 22 * sin(w2 * t + 2.3 * k);
        amp_[k] = 0.65 + 0.35 * sin(w3 * t + 1.1 * k);
    }
    static _Thread_local double *lit_row = NULL;
    static _Thread_local long lit_cap = 0;
    if (cols > lit_cap) {
        free(lit_row);
        lit_row = malloc((size_t)cols * sizeof(double));
        if (!lit_row) return -2;
        lit_cap = cols;
    }
    for (long r = 0; r < rows; r++) {
        double cy = (r + 0.5) * ch;
        double depth_f = clipd(1.15 - 0.55 * cy / (rows * ch), 0.3, 1.0);
        memset(lit_row, 0, (size_t)cols * sizeof(double));
        for (long k = 0; k < nbeams; k++) {
            double lean = foot_[k] - 0.30 * (cy - mid_y);
            double span = 4.0 * wide_[k];
            long c0 = (long)floor((lean - span) / cw - 0.5);
            long c1 = (long)ceil((lean + span) / cw - 0.5);
            if (c0 < 0) c0 = 0;
            if (c1 > cols - 1) c1 = cols - 1;
            for (long c = c0; c <= c1; c++) {
                double cx = (c + 0.5) * cw;
                double q = (cx - lean) / wide_[k];
                lit_row[c] += amp_[k] * (double)expf((float)(-q * q));
            }
        }
        for (long c = 0; c < cols; c++) {
            double lit = lit_row[c] * depth_f;
            if (lit == 0.0) continue;
            long cell = r * cols + c;
            double f = 1 + 0.42 * lit;
            for (int chn = 0; chn < 3; chn++)
                ink[3 * cell + chn] = clipd(ink[3 * cell + chn] * f,
                                            0.0, 1.0);
            if (chars[cell] == 0 && lit > 0.30 && (r * 2 + c) % 5 == 0) {
                chars[cell] = g_slash;
                for (int chn = 0; chn < 3; chn++)
                    ink[3 * cell + chn] = dust_rgb[chn] * lit;
                if (dmap) dmap[cell] = 4.0;
            }
        }
    }
    return 0;
}

/* depth pass: far cells darker + softer glyphs */
int reef_depth(int64_t *chars, double *ink, const double *dmap,
               long rows, long cols, double near_z, double far_z,
               double dark, double blur, const int64_t *soft_g) {
    double thresh = 1.0 - 0.5 * blur;
    for (long cell = 0; cell < rows * cols; cell++) {
        if (chars[cell] <= 0) continue;
        double soft = clipd((dmap[cell] - near_z) / (far_z - near_z),
                            0.0, 1.0);
        double f = 1.0 - dark * soft;
        ink[3 * cell] *= f;
        ink[3 * cell + 1] *= f;
        ink[3 * cell + 2] *= f;
        if (soft > thresh) chars[cell] = soft_g[chars[cell]];
    }
    return 0;
}

/* minnow school draw: far fish first, striped 2-row line, _put rules.
 * fish: n x [px,py,pz,a,th] pre-sorted far first by Python. */
int reef_minnows(int64_t *chars, double *ink, double *zbuf,
                 long rows, long cols, const double *cam,
                 const double *fish, long nfish,
                 const double *white, const double *black,
                 const unsigned char *bg_table, const int64_t *soft_g,
                 double near_z, double far_z, double dark, double blur,
                 long g_lt, long g_gt, long g_eq, long g_o) {
    for (long fi = 0; fi < nfish; fi++) {
        const double *f = fish + 5 * fi;
        double dir[3] = {cos(f[3]) * 0.14, sin(f[4]) * 0.14,
                         sin(f[3]) * 0.14};
        double tail[3] = {f[0] - dir[0], f[1] - dir[1], f[2] - dir[2]};
        double nose[3] = {f[0] + dir[0], f[1] + dir[1], f[2] + dir[2]};
        double vt[3], vn[3], tx, ty, tsh, nx, ny, nsh;
        view_point(tail, vt, cam);
        view_point(nose, vn, cam);
        project_point(vt, cam, &tx, &ty, &tsh);
        project_point(vn, cam, &nx, &ny, &nsh);
        long n = (long)(hypot(nx - tx, ny - ty) / 9);
        if (n < 7) n = 7;
        int facing_right = (nx - tx) >= 0;
        double z = f[2];
        for (long i = 0; i <= n; i++) {
            double pt[3];
            if (i == n) {
                pt[0] = nose[0]; pt[1] = nose[1]; pt[2] = nose[2];
            } else {
                for (int c = 0; c < 3; c++)
                    pt[c] = tail[c] + (nose[c] - tail[c]) / n * i;
            }
            double v[3], sx, sy, sh;
            view_point(pt, v, cam);
            project_point(v, cam, &sx, &sy, &sh);
            long c = (long)floor(sx / cam[12]);
            long r = (long)floor(sy / cam[13]);
            double frac = (double)i / (double)n;
            long glyph;
            const double *col;
            if (frac < 0.08) {
                glyph = facing_right ? g_lt : g_gt; col = black;
            } else if (frac > 0.92) {
                glyph = facing_right ? g_gt : g_lt; col = white;
            } else if (frac > 0.75 && frac < 0.88) {
                glyph = g_o; col = black;
            } else {
                glyph = g_eq; col = (i % 2 == 0) ? white : black;
            }
            for (long dr = 0; dr <= 1; dr++) {
                long rr = r + dr;
                if (c < 0 || c >= cols || rr < 0 || rr >= rows) continue;
                long cell = rr * cols + c;
                if (z >= zbuf[cell]) continue;
                long cur = chars[cell];
                if (cur < 0 || cur >= 96 || !bg_table[cur]) continue;
                double soft = clipd((z - near_z) / (far_z - near_z),
                                    0.0, 1.0);
                long gg = glyph;
                if (soft > 1.0 - 0.5 * blur) gg = soft_g[gg];
                chars[cell] = gg;
                double f2 = 1.0 - dark * soft;
                for (int chn = 0; chn < 3; chn++)
                    ink[3 * cell + chn] = clipd(col[chn] * f2, 0.0, 1.0);
                zbuf[cell] = z;
            }
        }
    }
    return 0;
}

/* ---- anemone step (sim hot path) ----------------------------------
 * Exact-equivalent of Anemone.step in live_clownfish.py except the
 * wake dice, which stay in Python (same rng order): this returns
 * the spawn count + heading through out[], Python rolls the dice,
 * then wake[:,1] += 0.04*STEP is applied here on the next call via
 * wake_lift flag... simpler: Python applies the lift after dice.
 * Shapes: ARMS=50, NODES=14, MOTES=900, WAKE=460 (checked Python). */
int reef_anemone_step(double *x, double *v, double *glow, double *lit,
                      double *off, const double *side,
                      const double *fore, const double *u,
                      const double *offset, const double *link,
                      const double *stiff, const double *drag,
                      const double *rest, const double *beat_tbl,
                      const double *phase_tbl, const double *motes,
                      long narms, long nnodes, long nmotes,
                      const double *place, double yaw, double roll,
                      const double *earlier, double t,
                      const double *k, double *out) {
    /* k: STEP REF W1 W2 W3 ARM_LIFE GLOW_FADE GLOW_RUN MOTE_FADE
     *    WAKE_RATE FISH_C0..2 R0..2 (FISH_R+ARM_R) */
    const double STEP = k[0], REF = k[1];
    const double TAU = 6.283185307179586;
    long npts = narms * nnodes;
    static _Thread_local double *flow = NULL, *xold = NULL;
    static _Thread_local unsigned char *touched = NULL;
    static _Thread_local long cap = 0;
    if (npts > cap) {
        free(flow); free(xold); free(touched);
        flow = malloc((size_t)npts * 3 * sizeof(double));
        xold = malloc((size_t)npts * 3 * sizeof(double));
        touched = malloc((size_t)npts);
        if (!flow || !xold || !touched) return -2;
        cap = npts;
    }
    memcpy(xold, x, (size_t)npts * 3 * sizeof(double));
    memset(touched, 0, (size_t)npts);
    double dragv[3];
    for (int c = 0; c < 3; c++)
        dragv[c] = 0.9 * (place[c] - earlier[c]) / STEP;
    for (long a = 0; a < narms; a++) {
        for (long i = 0; i < nnodes; i++) {
            long idx = a * nnodes + i;
            double *p = x + idx * 3;
            double push = 0.62 * sin(k[2] * t - 1.3 * p[0])
                        + 0.16 * sin(k[4] * t + 2.0 * p[2]);
            double fl[3] = {push,
                            0.10 * cos(k[2] * t - 1.3 * p[0]),
                            0.08 * cos(k[3] * t + 3.0 * p[0])};
            double d2 = 0;
            for (int c = 0; c < 3; c++) {
                double dd = p[c] - place[c];
                d2 += dd * dd;
            }
            double near = exp(-d2 / 0.10);
            double beat0 = beat_tbl[a * 2] * TAU / REF * t
                         - 5.0 * u[i] + phase_tbl[a * 2];
            double beat1 = beat_tbl[a * 2 + 1] * TAU / REF * t
                         - 5.0 * u[i] + phase_tbl[a * 2 + 1];
            double own_s = sin(beat0), own_f = 0.7 * sin(beat1);
            double life = k[5] * pow(u[i], 0.7);
            for (int c = 0; c < 3; c++) {
                double own = own_s * side[a * 3 + c]
                           + own_f * fore[a * 3 + c];
                fl[c] += near * dragv[c] + life * own;
                flow[idx * 3 + c] = fl[c];
            }
        }
    }
    for (long idx = 0; idx < npts; idx++) {
        long i = idx % nnodes;
        for (int c = 0; c < 3; c++)
            v[idx * 3 + c] += drag[i] * (flow[idx * 3 + c]
                                         - v[idx * 3 + c]) * STEP;
        if (i == 0)
            v[idx * 3] = v[idx * 3 + 1] = v[idx * 3 + 2] = 0;
        for (int c = 0; c < 3; c++)
            x[idx * 3 + c] += v[idx * 3 + c] * STEP;
    }
    double cy = cos(yaw), sy = sin(yaw), cr = cos(roll), sr = sin(roll);
    for (int pass = 0; pass < 2; pass++) {
        for (long a = 0; a < narms; a++) {
            for (long i = 1; i < nnodes; i++) {
                long idx = a * nnodes + i;
                for (int c = 0; c < 3; c++) {
                    double want = x[(idx - 1) * 3 + c]
                                + offset[(a * (nnodes - 1) + i - 1) * 3 + c];
                    x[idx * 3 + c] += stiff[i - 1]
                        * (want - x[idx * 3 + c]);
                }
            }
        }
        for (long idx = 0; idx < npts; idx++) {
            double d[3];
            for (int c = 0; c < 3; c++) d[c] = x[idx * 3 + c] - place[c];
            /* rot_y(-yaw) then rot_z(-roll) */
            double lx = cy * d[0] - sy * d[2];
            double ly0 = d[1];
            double lz = sy * d[0] + cy * d[2];
            double lx2 = cr * lx + sr * ly0;
            double ly2 = -sr * lx + cr * ly0;
            double e[3] = {(lx2 - k[10]) / k[13],
                           (ly2 - k[11]) / k[14],
                           (lz - k[12]) / k[15]};
            double dn = sqrt(e[0] * e[0] + e[1] * e[1] + e[2] * e[2]);
            if (dn < 1) {
                touched[idx] = 1;
                double den = dn > 1e-6 ? dn : 1e-6;
                double o[3];
                for (int c = 0; c < 3; c++)
                    o[c] = e[c] / den * k[13 + c] + k[10 + c];
                /* rot_z(roll) then rot_y(yaw) */
                double rx = cr * o[0] - sr * o[1];
                double ry = sr * o[0] + cr * o[1];
                double rz = o[2];
                double wx = cy * rx + sy * rz;
                double wz = -sy * rx + cy * rz;
                x[idx * 3] += 0.5 * (wx + place[0] - x[idx * 3]);
                x[idx * 3 + 1] += 0.5 * (ry + place[1] - x[idx * 3 + 1]);
                x[idx * 3 + 2] += 0.5 * (wz + place[2] - x[idx * 3 + 2]);
            }
        }
        for (long a = 0; a < narms; a++) {
            long idx0 = a * nnodes;
            for (int c = 0; c < 3; c++)
                x[idx0 * 3 + c] = rest[idx0 * 3 + c];
            for (long i = 1; i < nnodes; i++) {
                long idx = a * nnodes + i;
                double d[3];
                for (int c = 0; c < 3; c++)
                    d[c] = x[idx * 3 + c] - x[(idx - 1) * 3 + c];
                double nn = sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
                double den = nn > 1e-9 ? nn : 1e-9;
                double lnk = link[a * (nnodes - 1) + i - 1];
                for (int c = 0; c < 3; c++)
                    x[idx * 3 + c] = x[(idx - 1) * 3 + c]
                                   + d[c] / den * lnk;
            }
        }
    }
    for (long idx = 0; idx < npts; idx++) {
        for (int c = 0; c < 3; c++)
            v[idx * 3 + c] = (x[idx * 3 + c] - xold[idx * 3 + c])
                           / STEP * 0.985;
        double fast = sqrt(v[idx * 3] * v[idx * 3]
                         + v[idx * 3 + 1] * v[idx * 3 + 1]
                         + v[idx * 3 + 2] * v[idx * 3 + 2]);
        double den = fast > 1e-6 ? fast : 1e-6;
        double f = 1.1 / den;
        if (f > 1.0) f = 1.0;
        for (int c = 0; c < 3; c++) v[idx * 3 + c] *= f;
        if (idx % nnodes == 0)
            v[idx * 3] = v[idx * 3 + 1] = v[idx * 3 + 2] = 0;
    }
    double dp[3];
    for (int c = 0; c < 3; c++) dp[c] = place[c] - earlier[c];
    double speed = sqrt(dp[0] * dp[0] + dp[1] * dp[1] + dp[2] * dp[2])
                 / STEP;
    double rush_f = clipd((speed - 0.55) * 3.0, 0, 1);
    double glow_decay = exp(-STEP / k[6]);
    for (long a = 0; a < narms; a++) {
        double prev = 0;
        for (long i = 0; i < nnodes; i++) {
            long idx = a * nnodes + i;
            double g = glow[idx] * glow_decay;
            if (i > 0)
                g += k[7] * STEP * (prev - glow[idx] * glow_decay);
            prev = glow[idx] * glow_decay;
            double d2 = 0;
            for (int c = 0; c < 3; c++) {
                double dd = x[idx * 3 + c] - place[c];
                d2 += dd * dd;
            }
            double rush = rush_f * exp(-d2 / 0.16);
            double cand = 0.8 * rush;
            if (touched[idx] && 1.0 > cand) cand = 1.0;
            glow[idx] = g > cand ? g : cand;
        }
    }
    double lit_decay = exp(-STEP / k[8]);
    double off_decay = exp(-STEP / 2.2);
    double flash_f = clipd((speed - 0.42) * 2.4, 0, 1);
    for (long m = 0; m < nmotes; m++) {
        double gap = 0;
        for (int c = 0; c < 3; c++) {
            double dd = motes[m * 3 + c] + off[m * 3 + c] - place[c];
            gap += dd * dd;
        }
        double flash = flash_f * exp(-gap / 0.22)
                     + 0.35 * exp(-gap / 0.03);
        double nl = lit[m] * lit_decay;
        double cf = clipd(flash, 0, 1);
        lit[m] = nl > cf ? nl : cf;
        double of = 0.55 * exp(-gap / 0.10);
        for (int c = 0; c < 3; c++)
            off[m * 3 + c] = off[m * 3 + c] * off_decay + of * dp[c];
    }
    out[0] = k[9] * clipd((speed - 0.50) / 0.30, 0, 1) * STEP;
    double hn = sqrt(dp[0] * dp[0] + dp[1] * dp[1] + dp[2] * dp[2]);
    double hden = hn > 1e-9 ? hn : 1e-9;
    out[1] = dp[0] / hden;
    out[2] = dp[1] / hden;
    out[3] = dp[2] / hden;
    return 0;
}

/* ---- minnow steer (sim hot path, 60 fps) ---------------------------
 * Exact-formula port of Minnow.steer in reef.py.  The RNG stays in
 * Python in the original order (3 wander normals, then the dart
 * uniform only when a dart fires): reef_steer_acc computes the
 * acceleration + dart countdown, Python rolls the dart dice and
 * applies the burst, reef_steer_integrate finishes the step.
 * params[32]: mode(0 school/1 food/2 hide), has_morsel, morsel xyz,
 *   has_food_target, food_target xyz, hide xyz, has_mote, mote xyz,
 *   self_in_pings, wander xyz, soft_min xyz, soft_max xyz, home xyz,
 *   dt, dart_t
 * out[4]: acc xyz, dart_t after decrement.  Returns 1 if darting. */
static double norm3(const double *v) {
    /* np.linalg.norm on a 3-vector is sqrt(dot(v, v)) and the BLAS
     * dot contracts to FMA -- this form is bit-identical to NumPy
     * (verified 20k random vectors), the plain sum is not.  With
     * that, native steer is bit-exact vs the Python original. */
    return sqrt(fma(v[2], v[2], fma(v[1], v[1], v[0] * v[0])));
}

int reef_steer_acc(const double *P, const double *V, long n, long self_i,
                   const double *params, double *out) {
    const double *p = P + 3 * self_i;
    const double *v = V + 3 * self_i;
    double centre[3] = {0, 0, 0}, avg_v[3] = {0, 0, 0};
    for (long i = 0; i < n; i++)
        for (int c = 0; c < 3; c++) centre[c] += P[3 * i + c];
    if (n > 0)
        for (int c = 0; c < 3; c++) centre[c] /= (double)n;
    long others = 0;
    for (long i = 0; i < n; i++) {
        if (i == self_i) continue;
        others++;
        for (int c = 0; c < 3; c++) avg_v[c] += V[3 * i + c];
    }
    if (others > 0)
        for (int c = 0; c < 3; c++) avg_v[c] /= (double)others;
    double acc[3] = {0, 0, 0};
    double to_centre[3];
    for (int c = 0; c < 3; c++) to_centre[c] = centre[c] - p[c];
    double d = norm3(to_centre);
    if (d > 0.05)
        for (int c = 0; c < 3; c++) acc[c] += 0.5 * to_centre[c] / d;
    for (int c = 0; c < 3; c++) acc[c] += 0.7 * (avg_v[c] - v[c]);
    for (long i = 0; i < n; i++) {
        if (i == self_i) continue;
        double diff[3];
        for (int c = 0; c < 3; c++) diff[c] = p[c] - P[3 * i + c];
        double dd = norm3(diff);
        if (0.01 < dd && dd < 0.25) {
            double cap = 1.5 / dd;
            if (cap > 3.0) cap = 3.0;
            for (int c = 0; c < 3; c++) acc[c] += diff[c] / dd * cap;
        }
    }
    long mode = (long)params[0];
    const double *target = NULL;
    double coeff = 0.0;
    if (mode == 1) {                    /* food */
        if (params[1]) {
            target = params + 2;
            coeff = params[17] ? 0.35 : 1.7;
        } else if (params[5]) {
            target = params + 6;
            coeff = 0.9;
        }
    } else if (mode == 2) {             /* hide */
        target = params + 9;
        coeff = 1.1;
    } else if (params[12]) {            /* school + plankton mote */
        target = params + 13;
        coeff = 0.9;
    }
    if (target) {
        double to[3];
        for (int c = 0; c < 3; c++) to[c] = target[c] - p[c];
        double dd = norm3(to);
        if (dd < 1e-6) dd = 1e-6;
        for (int c = 0; c < 3; c++) acc[c] += coeff * to[c] / dd;
    }
    acc[0] += 0.25 * params[18];
    acc[1] += 0.25 * (0.3 * params[19]);
    acc[2] += 0.25 * params[20];
    double outv[3];
    for (int c = 0; c < 3; c++) {
        double lo = params[21 + c] - p[c];
        double hi = p[c] - params[24 + c];
        outv[c] = (lo > 0 ? lo : 0) + (hi > 0 ? hi : 0);
    }
    double pull = clipd(norm3(outv) / 0.4, 0, 1);
    if (pull > 0) {
        double to_home[3];
        for (int c = 0; c < 3; c++) to_home[c] = params[27 + c] - p[c];
        double den = norm3(to_home);
        if (den < 1e-6) den = 1e-6;
        for (int c = 0; c < 3; c++)
            acc[c] += 2.0 * pull * to_home[c] / den;
    }
    out[0] = acc[0]; out[1] = acc[1]; out[2] = acc[2];
    out[3] = params[31] - params[30];
    return out[3] <= 0 ? 1 : 0;
}

/* params[6]: dt, cruise, burst, max_speed, has_morsel, (unused)
 * state[3] in/out: a, th, burst_t.  morsel xyz or NULL.
 * Returns distance to morsel, or -1. */
double reef_steer_integrate(double *p, double *v, double *state,
                            const double *acc, const double *params,
                            const double *box_min, const double *box_max,
                            const double *morsel) {
    double dt = params[0];
    double target_speed;
    if (state[2] > 0) {
        state[2] -= dt;
        target_speed = params[2];
    } else {
        target_speed = params[1];
    }
    for (int c = 0; c < 3; c++) v[c] = v[c] + acc[c] * dt;
    double speed = norm3(v);
    if (speed > 1e-6) {
        double want = speed < target_speed ? target_speed : speed;
        if (want > params[3]) want = params[3];
        double k = 2.0 * dt;
        if (k > 1.0) k = 1.0;
        double scale = speed + (want - speed) * k;
        for (int c = 0; c < 3; c++) v[c] = v[c] / speed * scale;
    }
    for (int c = 0; c < 3; c++) v[c] = clipd(v[c], -params[3], params[3]);
    for (int c = 0; c < 3; c++) p[c] = p[c] + v[c] * dt;
    int clamped_any = 0;
    double clamped[3];
    for (int c = 0; c < 3; c++) {
        clamped[c] = clipd(p[c], box_min[c], box_max[c]);
        if (clamped[c] != p[c]) clamped_any = 1;
    }
    if (clamped_any) {
        for (int c = 0; c < 3; c++) {
            p[c] = clamped[c];
            v[c] *= 0.5;
        }
    }
    double sp = norm3(v);
    if (sp > 0.05) {
        state[0] = atan2(v[2], v[0]);
        double den = sp > 1e-6 ? sp : 1e-6;
        state[1] = clipd(asin(clipd(v[1] / den, -0.6, 0.6)), -0.6, 0.6);
    }
    if (!morsel) return -1.0;
    double to[3];
    for (int c = 0; c < 3; c++) to[c] = morsel[c] - p[c];
    return norm3(to);
}

/* ---- clownfish vision bearings (fish_vision._bearing) -------------
 * fish[4]: px, py, pz, a.  ents: n x xyz.  out: n x (bearing_deg, d)
 * Same expressions as the Python original (degrees = rad*180/pi). */
int reef_vision_bearings(const double *fish, const double *ents, long n,
                         double *out) {
    const double PI = 3.141592653589793;
    double ca = cos(fish[3]), sa = sin(fish[3]);
    for (long i = 0; i < n; i++) {
        double to[3] = {ents[3 * i] - fish[0], ents[3 * i + 1] - fish[1],
                        ents[3 * i + 2] - fish[2]};
        double d = norm3(to);
        if (d < 1e-9) d = 1e-9;
        double horiz_side = to[0] * (-sa) + to[2] * ca;
        double horiz_fwd = to[0] * ca + to[2] * sa;
        out[2 * i] = atan2(horiz_side, horiz_fwd) * (180.0 / PI);
        out[2 * i + 1] = d;
    }
    return 0;
}

/* ---- anemone arm geometry (Anemone.arms spline) -------------------
 * x (narms,nodes,3), glow (narms,nodes), back (narms).
 * coef: 5 x 34 (c0..c3 spline coefficients, f), i0: 34 node indices.
 * line out (narms,34,3), glow_out (narms,34), depth out (narms).
 * thick is static and cached on the Python side. */
int reef_arms_geom(const double *x, const double *glow,
                   const double *back, long narms, long nodes,
                   double touch, const double *coef, const int64_t *i0,
                   double *line, double *glow_out, double *depth) {
    for (long a = 0; a < narms; a++) {
        depth[a] = clipd(1.1 - 0.7 * back[a], 0.30, 1.0);
        for (long k = 0; k < 34; k++) {
            long i = i0[k];
            long ip1 = i + 1 < nodes ? i + 1 : nodes - 1;
            long im1 = i - 1 > 0 ? i - 1 : 0;
            long ip2 = i + 2 < nodes ? i + 2 : nodes - 1;
            double c0 = coef[k], c1 = coef[34 + k];
            double c2 = coef[68 + k], c3 = coef[102 + k];
            double f = coef[136 + k];
            const double *xa = x + a * nodes * 3;
            for (int c = 0; c < 3; c++) {
                double p0 = xa[i * 3 + c];
                double p1 = xa[ip1 * 3 + c];
                double m0 = (xa[ip1 * 3 + c] - xa[im1 * 3 + c]) / 2;
                double m1 = (xa[ip2 * 3 + c] - xa[i * 3 + c]) / 2;
                line[(a * 34 + k) * 3 + c] =
                    c0 * p0 + c1 * m0 + c2 * p1 + c3 * m1;
            }
            glow_out[a * 34 + k] =
                (glow[a * nodes + i] * (1 - f)
                 + glow[a * nodes + ip1] * f) * touch;
        }
    }
    return 0;
}
