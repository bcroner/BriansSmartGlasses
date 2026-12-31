/* SPDX-License-Identifier: AGPL-3.0-or-later */
#ifndef SG_FONT_H
#define SG_FONT_H
#include <stdint.h>

#define SG_FACES 3

typedef struct {
    uint16_t code;
    uint32_t at;            /* first byte in the face's data */
    uint16_t advance16;     /* sixteenths of a pixel */
    uint8_t  w, h;
    int8_t   x, y;          /* from the pen, and from the top of the line */
} sg_glyph_t;

typedef struct {
    const sg_glyph_t *glyphs;   /* sorted by code */
    const uint8_t *data;        /* 4 bits a pixel, rows padded to a byte */
    uint16_t count, height;
} sg_face_t;

extern const sg_face_t sg_faces[SG_FACES];
#endif
