/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Drawing. Black is clear glass: the display can only add light. */
#include "sg_internal.h"
#include "sg_font.h"

typedef struct { int x0, y0, x1, y1; } box_t;
enum { SMALL, BODY, CLOCK };

static void plot(uint8_t *fb, int x, int y, int level) {
    uint8_t *p = fb + (y * SG_WIDTH + x) / 2;
    int shift = x & 1 ? 0 : 4;
    if (level > (*p >> shift & 15)) *p = (uint8_t)((*p & 0xF0 >> shift) | level << shift);
}

static void fill(uint8_t *fb, box_t b, int level) {
    for (int y = b.y0; y < b.y1; y++)
        for (int x = b.x0; x < b.x1; x++) {
            uint8_t *p = fb + (y * SG_WIDTH + x) / 2;
            int shift = x & 1 ? 0 : 4;
            *p = (uint8_t)((*p & 0xF0 >> shift) | level << shift);
        }
}

static void outline(uint8_t *fb, box_t b, int level) {
    const int t = 2;
    if (b.x1 - b.x0 < 2 * t || b.y1 - b.y0 < 2 * t) { fill(fb, b, level); return; }
    fill(fb, (box_t){b.x0, b.y0, b.x1, b.y0 + t}, level);
    fill(fb, (box_t){b.x0, b.y1 - t, b.x1, b.y1}, level);
    fill(fb, (box_t){b.x0, b.y0 + t, b.x0 + t, b.y1 - t}, level);
    fill(fb, (box_t){b.x1 - t, b.y0 + t, b.x1, b.y1 - t}, level);
}

/* Next character. Broken UTF-8 gives '?' and moves on one byte. */
static uint32_t next(const char *s, int len, int *i) {
    const uint8_t *u = (const uint8_t *)s;
    uint32_t c = u[(*i)++];
    int more = c < 0x80 ? 0 : c >= 0xC2 && c < 0xE0 ? 1 : c >= 0xE0 && c < 0xF0 ? 2 : c >= 0xF0 && c < 0xF5 ? 3 : -1;
    if (!more) return c;
    if (more < 0 || *i + more > len) return '?';
    c &= 0x3Fu >> more;
    for (int k = 0; k < more; k++) {
        if ((u[*i + k] & 0xC0) != 0x80) return '?';
        c = c << 6 | (u[*i + k] & 0x3F);
    }
    *i += more;
    return c;
}

static const sg_glyph_t *glyph(const sg_face_t *f, uint32_t c) {
    for (;;) {
        int lo = 0, hi = f->count - 1;
        while (lo <= hi) {
            int m = (lo + hi) / 2;
            if (f->glyphs[m].code == c) return &f->glyphs[m];
            if (f->glyphs[m].code < c) lo = m + 1; else hi = m - 1;
        }
        if (c == '?' || c == ' ') return &f->glyphs[0];
        c = '?';
    }
}

static int width(const sg_face_t *f, const char *s, int len) {
    int w = 0;
    for (int i = 0; i < len;) w += glyph(f, next(s, len, &i))->advance16;
    return (w + 15) / 16;
}

/* Bytes of s that go on a line w wide; *skip is how many to pass over, spaces included. */
static int line_break(const sg_face_t *f, const char *s, int len, int w, int *skip) {
    int used = 0, space = -1, i = 0;
    while (i < len) {
        int at = i;
        uint32_t c = next(s, len, &i);
        if (c == '\n') { *skip = i; return at; }
        if (c == ' ') space = at;
        used += glyph(f, c)->advance16;
        if (used > w * 16 && c != ' ') {
            if (space > 0) { *skip = space + 1; return space; }
            *skip = at ? at : i;                /* a word wider than the line is cut */
            return *skip;
        }
    }
    *skip = len;
    return len;
}

static void text_line(uint8_t *fb, const sg_face_t *f, box_t clip, int x, int y, int level, const char *s, int len) {
    int pen = x * 16;
    for (int i = 0; i < len;) {
        const sg_glyph_t *g = glyph(f, next(s, len, &i));
        const uint8_t *px = f->data + g->at;
        int gx = (pen + 8) / 16 + g->x, gy = y + g->y;
        for (int r = 0; r < g->h; r++, px += (g->w + 1) / 2) {
            if (gy + r < clip.y0 || gy + r >= clip.y1) continue;
            for (int c = 0; c < g->w; c++) {
                int v = px[c / 2] >> (c & 1 ? 0 : 4) & 15;
                if (v && gx + c >= clip.x0 && gx + c < clip.x1) plot(fb, gx + c, gy + r, (v * level + 7) / 15);
            }
        }
        pen += g->advance16;
    }
}

static void text(uint8_t *fb, box_t b, int style, int level, const char *s, int len) {
    const sg_face_t *f = &sg_faces[style & 3];
    int w = b.x1 - b.x0, lines = 0, room = (b.y1 - b.y0) / f->height, skip;
    if (w <= 0) return;
    if (!room) room = 1;                        /* too low for a line: show what fits */
    for (int i = 0; i < len; i += skip) { line_break(f, s + i, len - i, w, &skip); lines++; }
    int valign = style >> 4 & 3, drop = valign == 2 && lines > room ? lines - room : 0;
    int tall = (lines < room ? lines : room) * f->height;
    int y = valign == 0 ? b.y0 : valign == 1 ? b.y0 + (b.y1 - b.y0 - tall) / 2 : b.y1 - tall;
    for (int i = 0, n = 0; i < len && n < drop + room; i += skip, n++) {
        int l = line_break(f, s + i, len - i, w, &skip);
        if (n < drop) continue;                 /* bottom aligned: keep the newest lines */
        int slack = w - width(f, s + i, l), h = style >> 2 & 3;
        text_line(fb, f, b, b.x0 + (slack < 0 || h == 0 ? 0 : h == 1 ? slack / 2 : slack), y, level, s + i, l);
        y += f->height;
    }
}

static int number(char *o, uint32_t v) {
    char t[10]; int n = 0, i = 0;
    do t[n++] = (char)('0' + v % 10); while (v /= 10);
    while (n) o[i++] = t[--n];
    return i;
}

static int clock_text(const sg_t *g, char *o) {
    if (!g->clock_set) return 0;
    uint32_t m = sg_local_seconds(g) / 60 % 1440, h = m / 60;
    if (!g->clock_24h) h = (h + 11) % 12 + 1;
    int n = number(o, h);
    o[n++] = ':';
    o[n++] = (char)('0' + m % 60 / 10);
    o[n++] = (char)('0' + m % 10);
    return n;
}

static void words(uint8_t *fb, box_t b, int style, int level, const char *s) {
    int n = 0;
    while (s[n]) n++;
    text(fb, b, style, level, s, n);
}

static void picture(uint8_t *fb, const sg_image_t *im, box_t b, int level) {
    if (!im->rows || im->rows != im->h) return;
    for (int y = 0; y < im->h && b.y0 + y < b.y1; y++)
        for (int x = 0; x < im->w && b.x0 + x < b.x1; x++) {
            int v = im->px[(y * im->w + x) / 2] >> (x & 1 ? 0 : 4) & 15;
            if (v) plot(fb, b.x0 + x, b.y0 + y, (v * level + 7) / 15);
        }
}

enum { CENTER = 1 << 2, RIGHT = 2 << 2, MIDDLE = 1 << 4 };

static void home(sg_t *g, uint8_t *fb) {
    char t[16];
    int n = clock_text(g, t);
    text(fb, (box_t){0, 150, SG_WIDTH, 270}, CLOCK | CENTER | MIDDLE, 15, t, n);
    if (g->percent_known) {
        n = number(t, g->percent);
        t[n++] = '%';
        text(fb, (box_t){0, 285, SG_WIDTH, 320}, SMALL | CENTER, 11, t, n);
    }
    words(fb, (box_t){0, 325, SG_WIDTH, 360}, SMALL | CENTER, 11,
          g->notice ? "Lost the phone" : g->ready ? "" : "No phone");
}

void sg_draw(sg_t *g, uint8_t *fb) {
    char t[16];
    for (uint32_t i = 0; i < SG_FB_BYTES; i++) fb[i] = 0;
    if (!g->has_scene) home(g, fb);
    else for (int i = 0; i < SG_ELEMENTS; i++) {
        const sg_element_t *e = &g->shown[i];
        box_t b = { e->x, e->y, e->x + e->w, e->y + e->h };
        switch (e->kind) {
        case SG_TEXT: text(fb, b, e->style, e->level, e->text, e->len); break;
        case SG_BOX: fill(fb, b, e->level); break;
        case SG_OUTLINE: outline(fb, b, e->level); break;
        case SG_BAR:
            outline(fb, b, e->level);
            fill(fb, (box_t){b.x0, b.y0, b.x0 + (int)((uint32_t)e->w * e->value / 1000), b.y1}, e->level);
            break;
        case SG_PICTURE: picture(fb, &g->images[e->value], b, e->level); break;
        case SG_CLOCK: text(fb, b, e->style, e->level, t, clock_text(g, t)); break;
        default: break;
        }
    }
    /* Drawn last, by the glasses themselves: the phone can't hide that the microphone is on. */
    if (g->mic) {
        fill(fb, (box_t){SG_WIDTH - 96, 0, SG_WIDTH, 34}, 0);
        fill(fb, (box_t){SG_WIDTH - 88, 11, SG_WIDTH - 76, 23}, 15);
        words(fb, (box_t){SG_WIDTH - 68, 2, SG_WIDTH, 32}, SMALL, 15, "MIC");
    }
    uint32_t sum = 0;
    for (uint32_t i = 0; i < SG_FB_BYTES; i++) sum += (fb[i] >> 4) + (fb[i] & 15);
    g->apl_ppm = (uint32_t)((uint64_t)sum * 1000000u / (15u * SG_WIDTH * SG_HEIGHT));
    g->minute_drawn = g->clock_set ? (uint16_t)(sg_local_seconds(g) / 60 % 1440) : 0;
    g->dirty = 0;
}
