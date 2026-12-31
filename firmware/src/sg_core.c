/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* Start-up, the wearer, and the limits on light, heat and battery. */
#include "sg_internal.h"

enum { TAP_SHOW_MS = 8000, SENSOR_LIMIT_MS = 10000, STATUS_MS = 10000 };

uint32_t sg_sizeof(void) { return sizeof(sg_t); }
const sg_out_t *sg_output(const sg_t *g) { return &g->out; }

void sg_init(sg_t *g, uint32_t boot_id, uint32_t now) {
    uint8_t *p = (uint8_t *)g;
    for (uint32_t i = 0; i < sizeof *g; i++) p[i] = 0;
    g->boot_id = boot_id;
    g->now = now;
    g->folded = 1;
    g->head_armed = 1;
    g->tilt_dd = 200;
    g->lux = 300;
    g->nits = 40;
    g->dirty = 1;
    g->was_display = 255;
    g->out.display = SG_OFF_SENSOR;
}

void sg_show(sg_t *g, uint32_t ms) {
    /* Never cut short something already due to stay longer. */
    if (g->showing && ms > 700 && (!g->show_expires || !sg_past(g->now + ms, g->show_until))) return;
    g->showing = 1;
    g->show_expires = ms != 0;
    g->show_until = g->now + ms;
}

void sg_touch(sg_t *g, int what) {
    if (what < SG_TAP || what > SG_SWIPE_BACK || !g->worn || g->folded) return;
    if (what == SG_LONG_PRESS) {            /* always works, whatever the phone wants */
        g->showing = 0;
        g->quiet = 1;
        sg_mic_set(g, 0);                   /* no listening behind a dark display */
        sg_event(g, SG_DISMISSED);
        return;
    }
    if (g->quiet || !g->showing) {          /* the first touch only brings the display back */
        if (g->quiet) { g->quiet = 0; sg_event(g, SG_RESUMED); }
        sg_show(g, g->has_scene && !g->scene_expires ? 0 : TAP_SHOW_MS);
        return;
    }
    if (g->show_expires && !sg_past(g->show_until, g->now + TAP_SHOW_MS)) g->show_until = g->now + TAP_SHOW_MS;
    sg_event(g, (uint8_t)what);
}

void sg_light(sg_t *g, uint32_t lux) { g->lux = lux > 200000 ? 200000 : lux; }

void sg_wear(sg_t *g, int worn, int folded) {
    int was = g->worn;
    g->folded = !!folded;
    g->worn = worn && !folded;
    if (was == g->worn) return;
    if (!g->worn) { g->showing = g->quiet = g->head_up = 0; sg_mic_set(g, 0); }
    g->head_armed = 1;
    g->head_since = g->now;
    sg_event(g, g->worn ? SG_PUT_ON : SG_TAKEN_OFF);
}

/* Charge left in a lithium polymer cell at rest or under a light load, in 5% steps. */
static uint8_t percent_of(uint32_t mv) {
    static const uint16_t curve[21] = { 3270, 3610, 3690, 3710, 3730, 3750, 3770, 3790, 3800, 3820, 3840,
                                        3850, 3870, 3910, 3950, 3980, 4020, 4080, 4110, 4150, 4200 };
    if (mv <= curve[0]) return 0;
    for (int i = 1; i < 21; i++)
        if (mv < curve[i]) return (uint8_t)(5 * (uint32_t)(i - 1) + 5 * (mv - curve[i - 1]) / (uint32_t)(curve[i] - curve[i - 1]));
    return 100;
}

void sg_power(sg_t *g, uint32_t mv, int charging, int32_t cell_dc, int32_t skin_dc) {
    uint8_t p = percent_of(mv);
    /* A loaded cell sags and recovers: don't let the figure climb unless it is charging. */
    if (!g->percent_known || (charging ? p > g->percent : p < g->percent)) { g->percent = p; if (!g->has_scene) g->dirty = 1; }
    g->charging = !!charging;
    g->cell_dc = cell_dc;
    g->skin_dc = skin_dc;
    g->percent_known = 1;
    g->power_known = 1;
    g->power_at = g->now;
}

/* The scene that held the display on has gone. Say so if the phone was lost. */
static void linger(sg_t *g) {
    g->show_expires = 1;
    g->show_until = g->now + (g->notice ? 4000 : 700);
}

void sg_power_tick(sg_t *g) {
    if (g->showing && !g->show_expires && !g->has_scene) linger(g);
    if (g->showing && g->show_expires && sg_past(g->now, g->show_until)) g->showing = 0;
    if (g->power_known && sg_past(g->now, g->power_at + SENSOR_LIMIT_MS)) g->power_known = 0;
    /* A reading outside -40 to 85 C is a broken sensor, not weather. */
    int sensor_ok = g->power_known && g->skin_dc > -400 && g->skin_dc < 850 && g->cell_dc > -400 && g->cell_dc < 850;
    if (g->skin_dc >= SG_SKIN_OFF_DC) g->hot = 1;
    else if (g->skin_dc <= SG_SKIN_RESUME_DC) g->hot = 0;

    sg_out_t *o = &g->out;
    int empty = g->power_known && !g->charging && g->percent <= SG_EMPTY_PERCENT;
    o->display = empty ? SG_OFF_EMPTY : !sensor_ok ? SG_OFF_SENSOR : g->hot ? SG_OFF_HOT
               : g->folded ? SG_OFF_FOLDED : !g->worn ? SG_OFF_NOT_WORN : !g->showing ? SG_OFF_IDLE : SG_SHOWING;
    o->shut_down = (uint8_t)empty;
    o->charge_ok = sensor_ok && !g->worn && g->cell_dc >= SG_CHARGE_MIN_DC && g->cell_dc <= SG_CHARGE_MAX_DC;
    if (g->mic && (empty || !sensor_ok || g->hot)) sg_mic_set(g, 0);
    o->mic_on = g->mic;

    /* Brightness: follow the scene behind the picture, then obey the caps. */
    static const uint16_t bias[9] = { 250, 354, 500, 707, 1000, 1414, 2000, 2828, 4000 };
    uint32_t behind = (uint32_t)((uint64_t)g->lux * SG_BEHIND_NITS_PER_KLUX / 1000);
    uint32_t want = SG_NITS_MIN + (uint32_t)((uint64_t)behind * SG_CONTRAST_PERCENT * bias[g->bias + 4] / 100000);
    uint32_t cap = g->percent <= SG_SAVER_PERCENT ? SG_NITS_SAVER : SG_NITS_MAX;
    if (want > cap) want = cap;
    if (want < SG_NITS_MIN) want = SG_NITS_MIN;
    int32_t gap = (int32_t)want - (int32_t)g->nits;
    g->nits = (uint32_t)((int32_t)g->nits + (gap / 8 ? gap / 8 : gap > 0 ? 1 : gap < 0 ? -1 : 0));
    if (g->nits > cap) g->nits = cap;       /* eyes adapt up slowly; caps apply at once */

    uint32_t drive = (uint32_t)((uint64_t)g->nits * 1000000u / SG_NITS_FULL_DRIVE);
    /* Power grows with lit pixels times drive. Hold each projector under its limit. */
    uint32_t limit_mw = g->skin_dc >= SG_SKIN_WARM_DC ? SG_PROJECTOR_WARM_MW : SG_PROJECTOR_MAX_MW;
    uint64_t full_uw = (uint64_t)SG_PROJECTOR_FULL_MW * g->apl_ppm / 1000;
    uint64_t room_uw = (uint64_t)(limit_mw - SG_PROJECTOR_IDLE_MW) * 1000;
    if (full_uw && full_uw * drive / 1000000u > room_uw) drive = (uint32_t)(room_uw * 1000000u / full_uw);
    if (o->display != SG_SHOWING) { o->drive_ppm = o->nits = o->projector_mw = 0; return; }
    o->drive_ppm = drive;
    o->nits = (uint32_t)((uint64_t)drive * SG_NITS_FULL_DRIVE / 1000000u);
    o->projector_mw = SG_PROJECTOR_IDLE_MW + (uint32_t)(full_uw * drive / 1000000000u);
}

static void status(sg_t *g) {
    if (!g->ready) return;
    if (g->was_display == g->out.display && !sg_past(g->now, g->status_at + STATUS_MS)) return;
    g->was_display = g->out.display;
    g->status_at = g->now;
    uint8_t b[8] = { g->percent, g->charging, (uint8_t)g->skin_dc, (uint8_t)(g->skin_dc >> 8), g->out.display,
                     (uint8_t)g->scene_no, (uint8_t)(g->scene_no >> 8), g->mic };
    sg_queue(g, SG_STATUS, b, sizeof b, 0);
}

const sg_out_t *sg_tick(sg_t *g, uint32_t now) {
    g->now = now;
    sg_link_tick(g);
    sg_scene_tick(g);
    sg_power_tick(g);
    g->out.redraw = g->dirty && g->out.display == SG_SHOWING;
    status(g);
    return &g->out;
}
