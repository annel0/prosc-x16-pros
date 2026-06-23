#include "pros.h"

/* 8.8 fixed-point-ish integer cube demo for VGA mode 0x13.
   Each frame transforms the original cube vertices, projects them with a
   small perspective divide, and draws depth-shaded wireframe edges. */

int sx[8];
int sy[8];
int sz[8];
int tx[8];
int ty[8];
int tz[8];
int fps_value;
int cam_dist;
int auto_spin;

int abs_i(int v) {
    if (v < 0) return -v;
    return v;
}

int wave_sin(int phase) {
    phase = phase & 31;
    if (phase == 0) return 0;
    if (phase == 1) return 50;
    if (phase == 2) return 98;
    if (phase == 3) return 142;
    if (phase == 4) return 181;
    if (phase == 5) return 213;
    if (phase == 6) return 237;
    if (phase == 7) return 251;
    if (phase == 8) return 256;
    if (phase == 9) return 251;
    if (phase == 10) return 237;
    if (phase == 11) return 213;
    if (phase == 12) return 181;
    if (phase == 13) return 142;
    if (phase == 14) return 98;
    if (phase == 15) return 50;
    if (phase == 16) return 0;
    if (phase == 17) return -50;
    if (phase == 18) return -98;
    if (phase == 19) return -142;
    if (phase == 20) return -181;
    if (phase == 21) return -213;
    if (phase == 22) return -237;
    if (phase == 23) return -251;
    if (phase == 24) return -256;
    if (phase == 25) return -251;
    if (phase == 26) return -237;
    if (phase == 27) return -213;
    if (phase == 28) return -181;
    if (phase == 29) return -142;
    if (phase == 30) return -98;
    return -50;
}

int wave_cos(int phase) {
    return wave_sin(phase + 8);
}

int cube_x(int i) {
    if (i == 1) return 62;
    if (i == 2) return 62;
    if (i == 5) return 62;
    if (i == 6) return 62;
    return -62;
}

int cube_y(int i) {
    if (i == 2) return 62;
    if (i == 3) return 62;
    if (i == 6) return 62;
    if (i == 7) return 62;
    return -62;
}

int cube_z(int i) {
    if (i >= 4) return 62;
    return -62;
}

void setup_light_palette(void) {
    int i, v;

    for (i = 0; i < 16; i++) {
        v = i << 2;
        if (v > 63) v = 63;
        pros_outb(0x3C8, 32 + i);
        pros_outb(0x3C9, v);
        pros_outb(0x3C9, v);
        pros_outb(0x3C9, v);
    }

    /* A small blue background ramp for a subtle 3D stage. */
    for (i = 0; i < 16; i++) {
        v = i + 4;
        pros_outb(0x3C8, 48 + i);
        pros_outb(0x3C9, 0);
        pros_outb(0x3C9, v >> 1);
        pros_outb(0x3C9, v + 8);
    }
}

void project_cube(int phase_y, int phase_x) {
    int i, x, y, z, x1, y1, z1, scale, syv, cyv, sxv, cxv;

    syv = wave_sin(phase_y);
    cyv = wave_cos(phase_y);
    sxv = wave_sin(phase_x);
    cxv = wave_cos(phase_x);

    for (i = 0; i < 8; i++) {
        x = cube_x(i);
        y = cube_y(i);
        z = cube_z(i);

        x1 = ((x * cyv) + (z * syv)) >> 8;
        z1 = ((z * cyv) - (x * syv)) >> 8;
        y1 = ((y * cxv) - (z1 * sxv)) >> 8;
        z1 = ((z1 * cxv) + (y * sxv)) >> 8;

        tx[i] = x1;
        ty[i] = y1;
        tz[i] = z1;

        z = z1 + cam_dist;
        if (z < 48) z = 48;
        scale = 25000 / z;
        sx[i] = 160 + ((x1 * scale) >> 8);
        sy[i] = 100 + ((y1 * scale) >> 8);
        sz[i] = z;
    }
}

int clamp_i(int v, int lo, int hi) {
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

int min3(int a, int b, int c) {
    int m;
    m = a;
    if (b < m) m = b;
    if (c < m) m = c;
    return m;
}

int max3(int a, int b, int c) {
    int m;
    m = a;
    if (b > m) m = b;
    if (c > m) m = c;
    return m;
}

void plot_safe(int x, int y, int color) {
    if (x < 0) return;
    if (x >= 320) return;
    if (y < 0) return;
    if (y >= 200) return;
    pros_plot(x, y, color);
}

void draw_glyph_row(int x, int y, int bits, int color) {
    if (bits & 4) plot_safe(x, y, color);
    if (bits & 2) plot_safe(x + 1, y, color);
    if (bits & 1) plot_safe(x + 2, y, color);
}

void draw_digit(int x, int y, int n, int color) {
    int r0, r1, r2, r3, r4;

    r0 = 7; r1 = 5; r2 = 5; r3 = 5; r4 = 7;
    if (n == 1) { r0 = 2; r1 = 6; r2 = 2; r3 = 2; r4 = 7; }
    if (n == 2) { r0 = 7; r1 = 1; r2 = 7; r3 = 4; r4 = 7; }
    if (n == 3) { r0 = 7; r1 = 1; r2 = 7; r3 = 1; r4 = 7; }
    if (n == 4) { r0 = 5; r1 = 5; r2 = 7; r3 = 1; r4 = 1; }
    if (n == 5) { r0 = 7; r1 = 4; r2 = 7; r3 = 1; r4 = 7; }
    if (n == 6) { r0 = 7; r1 = 4; r2 = 7; r3 = 5; r4 = 7; }
    if (n == 7) { r0 = 7; r1 = 1; r2 = 1; r3 = 2; r4 = 2; }
    if (n == 8) { r0 = 7; r1 = 5; r2 = 7; r3 = 5; r4 = 7; }
    if (n == 9) { r0 = 7; r1 = 5; r2 = 7; r3 = 1; r4 = 7; }

    draw_glyph_row(x, y, r0, color);
    draw_glyph_row(x, y + 1, r1, color);
    draw_glyph_row(x, y + 2, r2, color);
    draw_glyph_row(x, y + 3, r3, color);
    draw_glyph_row(x, y + 4, r4, color);
}

void draw_fps_label(int x, int y, int color) {
    draw_glyph_row(x, y, 7, color);
    draw_glyph_row(x, y + 1, 4, color);
    draw_glyph_row(x, y + 2, 6, color);
    draw_glyph_row(x, y + 3, 4, color);
    draw_glyph_row(x, y + 4, 4, color);

    x = x + 4;
    draw_glyph_row(x, y, 6, color);
    draw_glyph_row(x, y + 1, 5, color);
    draw_glyph_row(x, y + 2, 6, color);
    draw_glyph_row(x, y + 3, 4, color);
    draw_glyph_row(x, y + 4, 4, color);

    x = x + 4;
    draw_glyph_row(x, y, 7, color);
    draw_glyph_row(x, y + 1, 4, color);
    draw_glyph_row(x, y + 2, 7, color);
    draw_glyph_row(x, y + 3, 1, color);
    draw_glyph_row(x, y + 4, 7, color);
}

void draw_fps(int fps) {
    int x, hundreds, tens, ones;

    draw_fps_label(286, 4, 12);
    x = 300;
    if (fps > 999) fps = 999;
    if (fps < 0) fps = 0;

    hundreds = fps / 100;
    tens = (fps / 10) % 10;
    ones = fps % 10;

    if (hundreds > 0) {
        draw_digit(x, 4, hundreds, 14);
        x = x + 4;
    }
    if (hundreds > 0 || tens > 0) {
        draw_digit(x, 4, tens, 14);
        x = x + 4;
    }
    draw_digit(x, 4, ones, 14);
}

void draw_line(int x0, int y0, int x1, int y1, int color) {
    int dx, dy, sxn, syn, err, e2;

    dx = abs_i(x1 - x0);
    dy = -abs_i(y1 - y0);
    sxn = 1;
    syn = 1;
    if (x0 >= x1) sxn = -1;
    if (y0 >= y1) syn = -1;
    err = dx + dy;

    while (1) {
        plot_safe(x0, y0, color);
        if (x0 == x1 && y0 == y1) break;
        e2 = err << 1;
        if (e2 >= dy) {
            err = err + dy;
            x0 = x0 + sxn;
        }
        if (e2 <= dx) {
            err = err + dx;
            y0 = y0 + syn;
        }
    }
}

void fill_tri(int a, int b, int c, int shade) {
    int minx, maxx, miny, maxy, x, y;
    int ax, ay, bx, by, cx, cy;
    int e0, e1, e2, area, grad, color;

    ax = sx[a]; ay = sy[a];
    bx = sx[b]; by = sy[b];
    cx = sx[c]; cy = sy[c];

    minx = min3(ax, bx, cx);
    maxx = max3(ax, bx, cx);
    miny = min3(ay, by, cy);
    maxy = max3(ay, by, cy);

    if (minx < 0) minx = 0;
    if (miny < 0) miny = 0;
    if (maxx > 319) maxx = 319;
    if (maxy > 199) maxy = 199;

    area = ((bx - ax) * (cy - ay)) - ((by - ay) * (cx - ax));
    if (area == 0) return;

    for (y = miny; y <= maxy; y++) {
        for (x = minx; x <= maxx; x++) {
            e0 = ((bx - ax) * (y - ay)) - ((by - ay) * (x - ax));
            e1 = ((cx - bx) * (y - by)) - ((cy - by) * (x - bx));
            e2 = ((ax - cx) * (y - cy)) - ((ay - cy) * (x - cx));
            if (area > 0) {
                if (e0 >= 0 && e1 >= 0 && e2 >= 0) {
                    grad = (x - y) >> 5;
                    color = 32 + clamp_i(shade + grad, 1, 15);
                    pros_plot(x, y, color);
                }
            } else {
                if (e0 <= 0 && e1 <= 0 && e2 <= 0) {
                    grad = (x - y) >> 5;
                    color = 32 + clamp_i(shade + grad, 1, 15);
                    pros_plot(x, y, color);
                }
            }
        }
    }
}

void fill_quad(int a, int b, int c, int d, int shade) {
    fill_tri(a, b, c, shade);
    fill_tri(a, c, d, shade);
}

int face_light(int a, int b, int c) {
    int ux, uy, uz, vxv, vyv, vzv, nx, ny, nz, shade;

    ux = tx[b] - tx[a];
    uy = ty[b] - ty[a];
    uz = tz[b] - tz[a];
    vxv = tx[c] - tx[a];
    vyv = ty[c] - ty[a];
    vzv = tz[c] - tz[a];

    nx = (uy * vzv) - (uz * vyv);
    ny = (uz * vxv) - (ux * vzv);
    nz = (ux * vyv) - (uy * vxv);

    /* Light comes from upper-left-front. Keep math small and high contrast. */
    shade = ((-nx) + (-ny) + (nz * 2)) >> 11;
    if (shade < 2) shade = 2;
    if (shade > 15) shade = 15;
    return shade;
}

void draw_face(int a, int b, int c, int d, int base) {
    int cross, shade;

    cross = ((sx[b] - sx[a]) * (sy[c] - sy[a])) -
            ((sy[b] - sy[a]) * (sx[c] - sx[a]));
    if (cross <= 0) return;

    shade = face_light(a, b, c);
    fill_quad(a, b, c, d, shade);
    edge(a, b);
    edge(b, c);
    edge(c, d);
    edge(d, a);
}

void draw_solid_cube(void) {
    draw_face(0, 1, 2, 3, 1);
    draw_face(5, 4, 7, 6, 2);
    draw_face(4, 0, 3, 7, 3);
    draw_face(1, 5, 6, 2, 4);
    draw_face(3, 2, 6, 7, 5);
    draw_face(4, 5, 1, 0, 6);
}

void edge(int a, int b) {
    int z, color;

    z = (sz[a] + sz[b]) >> 1;
    color = 47 - ((z - 160) >> 5);
    if (color < 39) color = 39;
    if (color > 47) color = 47;
    draw_line(sx[a], sy[a], sx[b], sy[b], color);
}

void draw_cube(void) {
    draw_solid_cube();
}

void draw_background(void) {
    int i, x, y;

    pros_cls_gfx(0);

    for (i = 0; i < 40; i++) {
        x = (i * 73) & 319;
        y = ((i * 37) & 95) + 12;
        plot_safe(x, y, 63);
    }

    for (y = 132; y < 198; y = y + 12) {
        draw_line(38, y, 282, y, 51);
    }
    for (x = 52; x < 280; x = x + 28) {
        draw_line(x, 132, 160, 198, 50);
    }
}

int handle_keys(int *phase_y, int *phase_x) {
    int key, ch;

    while (pros_keypressed()) {
        key = pros_getkey();
        ch = key & 255;
        if (ch == 27) return 0;
        if (ch == 'q') return 0;
        if (ch == 'Q') return 0;
        if (ch == ' ') auto_spin = !auto_spin;
        if (ch == 'a' || ch == 'A') *phase_y = (*phase_y - 1) & 31;
        if (ch == 'd' || ch == 'D') *phase_y = (*phase_y + 1) & 31;
        if (ch == 'w' || ch == 'W') *phase_x = (*phase_x - 1) & 31;
        if (ch == 's' || ch == 'S') *phase_x = (*phase_x + 1) & 31;
        if (ch == 'z' || ch == 'Z') cam_dist = cam_dist - 12;
        if (ch == 'x' || ch == 'X') cam_dist = cam_dist + 12;
        cam_dist = clamp_i(cam_dist, 180, 520);
    }
    return 1;
}

void delay(void) {
    pros_wait(45);
}

void drain_keys(void) {
    while (pros_keypressed()) {
        pros_getkey();
    }
}

int main(void) {
    int phase_y, phase_x, h, m, s, last_s, elapsed, frames, running;

    pros_set_vmode(0x13);
    setup_light_palette();
    drain_keys();
    cam_dist = 410;
    auto_spin = 1;
    phase_y = 3;
    phase_x = 5;
    frames = 0;
    fps_value = 0;
    running = 1;
    pros_get_time(&h, &m, &s);
    last_s = s;

    while (running) {
        running = handle_keys(&phase_y, &phase_x);
        draw_background();
        project_cube(phase_y, phase_x);
        draw_cube();
        draw_fps(fps_value);
        delay();
        if (auto_spin) {
            phase_y = (phase_y + 1) & 31;
            phase_x = (phase_x + 1) & 31;
        }
        frames = frames + 1;
        pros_get_time(&h, &m, &s);
        elapsed = s - last_s;
        if (elapsed < 0) elapsed = elapsed + 60;
        if (elapsed >= 1) {
            fps_value = frames / elapsed;
            frames = 0;
            last_s = s;
        }
    }

    pros_set_vmode(0x12);
    return 0;
}
