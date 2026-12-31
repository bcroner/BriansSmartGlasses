/* SPDX-License-Identifier: AGPL-3.0-or-later */
#ifndef SG_INTERNAL_H
#define SG_INTERNAL_H
#include "smartglasses.h"

/* Has `deadline` passed? Correct across the 49-day wrap of a 32-bit clock. */
static inline int sg_past(uint32_t now, uint32_t deadline) { return (int32_t)(now - deadline) >= 0; }
static inline int32_t sg_clamp(int32_t v, int32_t lo, int32_t hi) { return v < lo ? lo : v > hi ? hi : v; }

int  sg_queue(sg_t *g, uint8_t type, const uint8_t *body, uint32_t len, int keep_free);
void sg_event(sg_t *g, uint8_t what);
void sg_link_tick(sg_t *g);

void sg_scene_clear(sg_t *g);
void sg_scene_tick(sg_t *g);
int  sg_scene_message(sg_t *g, uint8_t type, const uint8_t *b, uint32_t len);   /* 0 if malformed */
uint32_t sg_local_seconds(const sg_t *g);

void sg_show(sg_t *g, uint32_t ms);     /* 0: until the scene goes */
void sg_power_tick(sg_t *g);
void sg_motion_tick(sg_t *g);
void sg_mic_set(sg_t *g, int on);
#endif
