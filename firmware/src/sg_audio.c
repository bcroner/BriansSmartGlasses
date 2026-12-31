/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Microphone to phone: 16 kHz, IMA ADPCM, 4 bits a sample, 64 kbit/s and 20 ms a packet.
 * Each packet carries its own starting point, so a dropped one costs 20 ms and no more. */
#include "sg_internal.h"

enum { SAMPLES = 320, HEAD = 4 };

static const int16_t steps[89] = {
    7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,107,118,130,143,
    157,173,190,209,230,253,279,307,337,371,408,449,494,544,598,658,724,796,876,963,1060,1166,1282,
    1411,1552,1707,1878,2066,2272,2499,2749,3024,3327,3660,4026,4428,4871,5358,5894,6484,7132,7845,
    8630,9493,10442,11487,12635,13899,15289,16818,18500,20350,22385,24623,27086,29794,32767 };
static const int8_t change[8] = { -1, -1, -1, -1, 2, 4, 6, 8 };

void sg_mic_set(sg_t *g, int on) {
    on = on && g->worn && !g->quiet;             /* nobody wearing them, nobody to agree to listening */
    if (g->mic == on) return;
    g->mic = (uint8_t)on;
    g->dc = g->predictor = 0;
    g->step = g->audio_seq = 0;
    g->audio_n = 0;
    g->dirty = 1;
}

void sg_audio(sg_t *g, const int16_t *s, uint32_t n) {
    if (!g->mic || !g->worn) return;
    for (uint32_t i = 0; i < n; i++) {
        g->dc += ((s[i] * 256) - g->dc) / 512;
        int32_t v = sg_clamp(s[i] - g->dc / 256, -32768, 32767);
        if (!g->audio_n) {
            g->audio[0] = (uint8_t)g->predictor;
            g->audio[1] = (uint8_t)(g->predictor >> 8);
            g->audio[2] = g->step;
            g->audio[3] = g->audio_seq++;
        }
        int32_t d = v - g->predictor, step = steps[g->step], code = 0, got = step >> 3;
        if (d < 0) { code = 8; d = -d; }
        if (d >= step) { code |= 4; d -= step; got += step; }
        if (d >= step >> 1) { code |= 2; d -= step >> 1; got += step >> 1; }
        if (d >= step >> 2) { code |= 1; got += step >> 2; }
        g->predictor = sg_clamp(g->predictor + (code & 8 ? -got : got), -32768, 32767);
        g->step = (uint8_t)sg_clamp(g->step + change[code & 7], 0, 88);
        uint8_t *b = &g->audio[HEAD + g->audio_n / 2];
        *b = g->audio_n & 1 ? (uint8_t)(*b | code) : (uint8_t)(code << 4);
        if (++g->audio_n == SAMPLES) {
            g->audio_n = 0;
            sg_queue(g, SG_AUDIO, g->audio, HEAD + SAMPLES / 2, 6);     /* events keep 6 places */
        }
    }
}
