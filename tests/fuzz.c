/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Throws random and damaged packets, sensor readings and clock jumps at the firmware.
 * Build with -fsanitize=address,undefined: any bad memory access or overflow stops it. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "smartglasses.h"

static uint32_t s = 1;
static uint32_t rnd(void) { s ^= s << 13; s ^= s >> 17; return s ^= s << 5; }

int main(int argc, char **argv) {
    uint32_t rounds = argc > 1 ? (uint32_t)atoi(argv[1]) : 200000;
    sg_t *g = malloc(sizeof *g);
    uint8_t *fb = malloc(SG_FB_BYTES), seq = 0;
    static const uint8_t types[] = { SG_HELLO, SG_PING, SG_PUT, SG_PUT, SG_PUT, SG_REMOVE, SG_COMMIT, SG_COMMIT, SG_IMAGE, SG_IMAGE, SG_MIC, SG_SETTINGS };
    static const uint8_t lens[] = { 8, 0, 60, 14, 214, 1, 5, 5, 52, 200, 1, 2 };
    uint32_t now = 0xFFFF0000u, shown = 0, ready = 0;
    sg_init(g, 7, now);
    for (uint32_t i = 0; i < rounds; i++) {
        uint8_t p[SG_PACKET_MAX + 8];
        uint32_t k = rnd() % sizeof types, n = 3u + lens[k];
        for (uint32_t j = 0; j < sizeof p; j++) p[j] = (uint8_t)rnd();
        if (rnd() % 64 == 0) k = 0, n = 11;
        p[0] = 0x13; p[1] = seq++; p[2] = types[k];
        if (types[k] == SG_HELLO) { p[3] = 1; p[8] = 0; p[9] = 0; }
        if (types[k] == SG_PUT && rnd() % 8) {
            p[3] &= 15; p[4] = (uint8_t)(1 + rnd() % 6); p[5] &= 0x2A; p[6] &= 15;
            uint32_t x = rnd() % 640, y = rnd() % 480, w = rnd() % (641 - x), h = rnd() % (481 - y);
            p[7] = (uint8_t)x; p[8] = (uint8_t)(x >> 8); p[9] = (uint8_t)y; p[10] = (uint8_t)(y >> 8);
            p[11] = (uint8_t)w; p[12] = (uint8_t)(w >> 8); p[13] = (uint8_t)h; p[14] = (uint8_t)(h >> 8);
            p[15] = (uint8_t)(rnd() % 6); p[16] = 0;
            if (p[4] != SG_TEXT) n = 17;
        }
        if (types[k] == SG_COMMIT) { p[6] = 0; p[7] = (uint8_t)(rnd() % 9); }
        if (types[k] == SG_IMAGE && rnd() % 4) { p[3] = (uint8_t)(rnd() % 6); p[4] = 96; p[5] = (uint8_t)(1 + rnd() % 96); p[6] = 0; }
        if (types[k] == SG_MIC) p[3] &= 1;
        if (types[k] == SG_SETTINGS) { p[3] = (uint8_t)((int)(rnd() % 9) - 4); p[4] = 20; }
        if (rnd() % 200 == 0) { n = rnd() % sizeof p; p[rnd() % 8] = (uint8_t)rnd(); }
        if (rnd() % 3000 == 0) sg_link(g, 0);
        sg_link(g, 1);
        uint8_t *exact = malloc(n ? n : 1);         /* so reading past the end is caught */
        memcpy(exact, p, n);
        sg_receive(g, exact, n);
        free(exact);
        ready += g->ready;
        if (rnd() % 4 == 0) sg_motion(g, (int32_t)rnd(), (int32_t)rnd(), (int32_t)rnd());
        else sg_motion(g, (int32_t)(rnd() % 800), 0, 900);
        sg_wear(g, rnd() % 50 != 0, rnd() % 80 == 0);
        if (rnd() % 5 == 0) sg_touch(g, (int)(rnd() % 8));
        if (rnd() % 9 == 0) sg_light(g, rnd());
        sg_power(g, rnd() % 40 ? 3900 : rnd(), rnd() % 9 == 0, 250, rnd() % 40 ? 300 : (int32_t)rnd());
        int16_t a[100];
        for (int j = 0; j < 100; j++) a[j] = (int16_t)rnd();
        sg_audio(g, a, 100);
        now += rnd() % 500 ? rnd() % 60 : rnd();
        const sg_out_t *o = sg_tick(g, now);
        if (o->redraw && rnd() % 8 == 0) { sg_draw(g, fb); o = sg_tick(g, now); shown++; }
        if (o->nits > SG_NITS_MAX || o->projector_mw > SG_PROJECTOR_MAX_MW) { puts("a limit was broken"); return 1; }
        if (o->mic_on && (!g->worn || g->quiet)) { puts("microphone on while not worn or dismissed"); return 1; }
        uint8_t out[SG_PACKET_MAX];
        while (sg_send(g, out)) {}
    }
    printf("%u rounds, %u pictures drawn, accepted by the link %u%% of the time\n", rounds, shown, 100 * (ready / (rounds / 100)) / 100);
    if (!shown || ready < rounds / 10) { puts("the test did not reach the drawing code"); return 1; }
    free(fb); free(g);
    return 0;
}
