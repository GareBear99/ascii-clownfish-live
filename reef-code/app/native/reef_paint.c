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
