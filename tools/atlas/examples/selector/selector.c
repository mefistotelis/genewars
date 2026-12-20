/* Selector example: C replacement for the 634-byte production selector at
 * GW.EXE v1.1 flat 0x2B990, and a fault-injected twin with the eight named
 * faults.  REVIEW_REQUIRED, authority NONE.
 *
 * gw_production_selector is a copy of gw_production_selector in an
 * earlier private port (left unchanged).  Its source was transcribed
 * from the decoded retail bytes, so it is the code under test, not an
 * independent oracle.  gw_selector_fault is the same body with one named
 * deviation chosen by `fault` (1..8).  State comes in through parameters; the
 * harness binds them to the DGROUP image at the original offsets.
 */
#include <stdint.h>

typedef void (*gwmg_commit_fn)(unsigned char *savedata_base, unsigned char *rec22);

uint8_t gw_production_selector(
    const uint8_t *self,        /* [self+4] = player idx; gene bytes self[0x647 + inv] */
    uint8_t race,               /* dl */
    const uint8_t *thing,       /* ebx */
    uint8_t *savedata_base,     /* dg 0x17A3C + idx*0x70D; lanes at +0x61A + s*4 */
    const uint8_t *avail_tab,   /* dg 0x77E4: [s*5 + race], zero-extended */
    const uint8_t *inv_tab0,    /* dg 0x472C: [s*2], signed byte index */
    const uint8_t *inv_tab1,    /* dg 0x472D: [s*2], signed byte index */
    uint16_t *rng_cell,         /* dg 0x1747E low word */
    uint32_t *counter_cell,     /* dg 0x17476 */
    uint8_t *grid_base,         /* dg 0x632B2 */
    gwmg_commit_fn commit)      /* boundary to the original commit routine */
{
    int32_t best_score = -100000;
    uint8_t best = 0x19u;
    uint8_t rec[22];
    unsigned s;

    for (s = 0u; s < 25u; s++) {
        int sv = (int)(signed char)s;
        unsigned avail = (unsigned)avail_tab[(unsigned)sv * 5u + (unsigned)race];
        int lane, inv0, inv1, g1, g2, base, score;
        unsigned short rng;
        int rt;

        if ((int)avail <= 0)
            continue;
        lane = (int)*(const uint32_t *)(const void *)(savedata_base + 0x61A + (unsigned)sv * 4u);
        if ((lane >> 11) <= 5)
            continue;
        if (thing[0x2E] != 0)
            goto admitted;
        if ((unsigned)sv >= 5u)
            continue;
    admitted:
        inv0 = (int)(signed char)inv_tab0[(unsigned)sv * 2u];
        g1   = (int)(signed char)self[0x647 + inv0];
        inv1 = (int)(signed char)inv_tab1[(unsigned)sv * 2u];
        g2   = (int)(signed char)self[0x647 + inv1];
        rng  = *rng_cell;
        rng  = (unsigned short)(rng * 0xE62Du);
        *rng_cell = rng;
        rt   = (((int)rng >> 8) & 0x7FFF) % 20;
        *counter_cell += 1u;
        base = (int)avail + g1 + (g2 / 2) + rt;
        lane = (int)*(const uint32_t *)(const void *)(savedata_base + 0x61A + (unsigned)sv * 4u);
        score = (int)((unsigned)base * (unsigned)(lane >> 11));
        if (score > best_score) {          /* strictly greater: the first species keeps a tie */
            best_score = score;
            best = (uint8_t)s;
        }
    }

    if (best == 0x19u)
        return 0;
    if (thing == 0)
        return 0;
    if (thing[0x06] == 0)
        return 0;
    {
        uint16_t w = *(const uint16_t *)(const void *)(thing + 0x31);
        if (!(w & 0x0001u))
            return 0;
        if (w & 0x0040u)
            return 0;
        if ((w >> 8) & 0x0001u)
            return 0;
    }
    if (!(thing[0x1B] == 0 && *(const int32_t *)(const void *)(thing + 0x36) <= 0))
        return 0;
    {
        uint16_t slot = *(const uint16_t *)(const void *)(thing + 0x0F);
        unsigned p = (unsigned)self[4];
        int r = (int)(int16_t)slot % 64;
        rec[0] = best;
        rec[1] = 0;
        rec[2] = (uint8_t)(slot & 0xFFu);
        rec[3] = (uint8_t)(slot >> 8);
        rec[4] = 0x01;
        rec[5] = 0x00;
        rec[0x0A] = 0x0C;
        grid_base[(int)p * 0x10C0 + r * 0x43] = race;
        commit(savedata_base, rec);
        return 1;
    }
}

/* Faulty twin.  fault: 1 availability read as signed char; 2 inverse-map
 * index unsigned; 3 gene half floors (>>1) instead of truncating; 4 research
 * lane shifted logically; 5 slot remainder masked with 63; 6 admission test
 * >= 5 instead of > 5; 7 tie rule reversed (>= keeps the later species);
 * 8 grid player stride 0x43 instead of 0x10C0. */
uint8_t gw_selector_fault(
    int fault,
    const uint8_t *self, uint8_t race, const uint8_t *thing, uint8_t *savedata_base,
    const uint8_t *avail_tab, const uint8_t *inv_tab0, const uint8_t *inv_tab1,
    uint16_t *rng_cell, uint32_t *counter_cell, uint8_t *grid_base,
    gwmg_commit_fn commit)
{
    int32_t best_score = -100000;
    uint8_t best = 0x19u;
    uint8_t rec[22];
    unsigned s;

    for (s = 0u; s < 25u; s++) {
        int sv = (int)(signed char)s;
        unsigned avail = (unsigned)avail_tab[(unsigned)sv * 5u + (unsigned)race];
        int lane, inv0, inv1, g1, g2, base, score, availi, q;
        unsigned short rng;
        int rt;

        availi = (int)avail;
        if (fault == 1) {
            availi = (int)(signed char)avail_tab[(unsigned)sv * 5u + (unsigned)race];
            if (availi == 0)
                continue;
        } else if (availi <= 0) {
            continue;
        }
        lane = (int)*(const uint32_t *)(const void *)(savedata_base + 0x61A + (unsigned)sv * 4u);
        q = (fault == 4) ? (int)((unsigned long)lane >> 11) : (lane >> 11);
        if (fault == 6 ? (q < 5) : (q <= 5))
            continue;
        if (thing[0x2E] != 0)
            goto admitted;
        if ((unsigned)sv >= 5u)
            continue;
    admitted:
        inv0 = (fault == 2) ? (int)(unsigned char)inv_tab0[(unsigned)sv * 2u]
                            : (int)(signed char)inv_tab0[(unsigned)sv * 2u];
        g1   = (int)(signed char)self[0x647 + inv0];
        inv1 = (int)(signed char)inv_tab1[(unsigned)sv * 2u];
        g2   = (int)(signed char)self[0x647 + inv1];
        rng  = *rng_cell;
        rng  = (unsigned short)(rng * 0xE62Du);
        *rng_cell = rng;
        rt   = (((int)rng >> 8) & 0x7FFF) % 20;
        *counter_cell += 1u;
        base = availi + g1 + ((fault == 3) ? (g2 >> 1) : (g2 / 2)) + rt;
        lane = (int)*(const uint32_t *)(const void *)(savedata_base + 0x61A + (unsigned)sv * 4u);
        q = (fault == 4) ? (int)((unsigned long)lane >> 11) : (lane >> 11);
        score = (int)((unsigned)base * (unsigned)q);
        if (fault == 7 ? (score >= best_score) : (score > best_score)) {
            best_score = score;
            best = (uint8_t)s;
        }
    }

    if (best == 0x19u)
        return 0;
    if (thing == 0)
        return 0;
    if (thing[0x06] == 0)
        return 0;
    {
        uint16_t w = *(const uint16_t *)(const void *)(thing + 0x31);
        if (!(w & 1u)) return 0;
        if (w & 0x40u) return 0;
        if ((w >> 8) & 1u) return 0;
    }
    if (!(thing[0x1B] == 0 && *(const int32_t *)(const void *)(thing + 0x36) <= 0))
        return 0;
    {
        uint16_t slot = *(const uint16_t *)(const void *)(thing + 0x0F);
        unsigned p = (unsigned)self[4];
        int r = (fault == 5) ? ((int)(int16_t)slot & 63) : ((int)(int16_t)slot % 64);
        rec[0] = best; rec[1] = 0;
        rec[2] = (uint8_t)(slot & 0xFFu); rec[3] = (uint8_t)(slot >> 8);
        rec[4] = 1; rec[5] = 0;
        rec[0x0A] = 0x0C;
        grid_base[(int)(fault == 8 ? p * 0x43u : p * 0x10C0u) + r * 0x43] = race;
        commit(savedata_base, rec);
        return 1;
    }
}
