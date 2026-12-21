/* Selector example harness.  REVIEW_REQUIRED, authority NONE.
 *
 * State model: the whole DGROUP image (0xA8C50 bytes, addressed by dg offset)
 * is the comparison surface.  For each class the image is reseeded, Arm A (the
 * original bytes through the register-ABI thunk) runs, the final image is kept,
 * the image is reseeded, and Arm B (selector.c) runs.  Return value and every
 * byte of the final image are compared.  The eight faulty variants and the
 * neutralised-callee control run the same way.  The class seeding code is the
 * earlier private harness carried over unchanged, apart
 * from the TIE printf; all classes are synthetic.  No save data is read.
 *
 * Build with -DARM_B_ORIGINAL to make a deliberately wrong build in which the
 * Arm B slot calls the original again.  reproduce.py must refuse that build.
 */
#include <stdio.h>
#include <string.h>
#include <stdint.h>

#define DG_TOTAL   0xA8C50u
#define BSS_START  0x12860u
#define INIT_END   0x12860u
extern unsigned char gwre_dgroup_image[DG_TOTAL];
extern const unsigned char gwre_dgroup_init[INIT_END];
#define DGP(off) (gwre_dgroup_image + (off))

extern void gwmg_call_asm(void);
extern void gwmg_call_neutralized(void);
extern void gwmg_commit_asm(unsigned char *, unsigned char *);

extern uint32_t gwmg_arg_eax, gwmg_arg_ebx, gwmg_arg_dl;
extern uint32_t gwmg_cap_eax, gwmg_cap_edx, gwmg_cap_ecx, gwmg_cap_ebx;
extern uint32_t gwmg_cap_esi, gwmg_cap_edi, gwmg_cap_ebp;
extern uint32_t gwmg_cap_ebx_before, gwmg_cap_esi_before, gwmg_cap_edi_before;
extern uint32_t gwmg_cap_ebp_before, gwmg_cap_edx_before, gwmg_cap_ecx_before;
extern uint32_t gwmg_cap_esp_before, gwmg_cap_esp_after;

typedef void (*gwmg_commit_fn)(unsigned char *, unsigned char *);
extern uint8_t gw_production_selector(const uint8_t *, uint8_t, const uint8_t *,
                                      uint8_t *, const uint8_t *, const uint8_t *,
                                      const uint8_t *, uint16_t *, uint32_t *,
                                      uint8_t *, gwmg_commit_fn);
extern uint8_t gw_selector_fault(int, const uint8_t *, uint8_t, const uint8_t *,
                                 uint8_t *, const uint8_t *, const uint8_t *,
                                 const uint8_t *, uint16_t *, uint32_t *,
                                 uint8_t *, gwmg_commit_fn);

static uint8_t g_init_pristine[INIT_END];  /* seeds restore from this copy only */
static int g_verbose_seed;

/* dg layout constants (all byte-verified against the fixup census / canon) */
#define PBASE(p)     (0x17A3Cu + (p) * 0x70Du)  /* player record base (lanes at +0x61A) */
#define JOBSLOT0     0x63276u                    /* job-slot array base, 67 B per slot */
#define LIST_DG      0x6DF4Cu                    /* production job-queue list (368b0/36560) */
#define LIST_SCR     (0x6DF4Cu + 0x11A98u + 0x55u) /* tooltip byte 368b0 reads (= 0x7FA39) */
#define SCR_PTR      0x157E8u                    /* g_screenCurPtr */
#define SCR_LOADER   0x85E9Au                    /* LOADER screen proto (dg) */
#define TIP_OBJ      0x859D6u                    /* popup object 682e0 writes through */
#define TIP_EXP      0x859BCu                    /* expected chain-pointer cell */
#define CURSLOT      0x17434u                    /* currently-viewed job-slot pointer */
#define SELIDX       0x17431u                    /* g_ctlSelectedIdx */
#define RNG_CELL     0x1747Eu
#define CNT_CELL     0x17476u
#define GRID         0x632B2u
#define STRA         0x86BBCu                    /* 28-byte name-string sources (BSS) */
#define STRB         0x86B4Cu
#define TAB14F80     0x14F80u                    /* per-species dword table (BSS) */
#define TAB15144     0x15144u
#define SELF_DG      0xA2000u                    /* synthetic Computer object */
#define THING_DG     0xA3000u                    /* synthetic creature record */
#define GENEPTR_DG   0xA4000u                    /* [TIP_OBJ+4] points here (+0x33 byte) */
#define TIPA_DG      0xA5000u                    /* 682e0 copy target A ([TIP_OBJ+0x19]) */
#define TIPB_DG      0xA5100u                    /* 682e0 copy target B ([TIP_OBJ+0x15]) */
#define AVAIL_TAB    0x77E4u                     /* real init table: 25 species x 5 races */

/* ---- class seeding ------------------------------------------------------- */

#define NC 29
enum {
    K_FRESH0 = 0, K_MULE35, K_MULE35_R2, K_SCAN46, K_RSP2, K_RSP3, K_RSP4,
    K_ALLQ5, K_ALLQ6, K_NEG_LANE, K_AVAIL_ZERO, K_P1KILL, K_P2KILL, K_P3KILL,
    K_TIE, K_SLOT_NEG, K_SCREEN_FALSE, K_PBASE2_NZ, K_THING_BIT6,
    K_THING_BIT8, K_THING_B1B, K_SPECIES5FLAG, K_SLOT_WRAP, K_LIST_FULL,
    K_TOOLTIP_TRIG, K_RNG_FFFF, K_MULTI, K_PLAYER3, K_Q5_ONLY
};
static const char *const kname[NC] = {
    "K_FRESH0", "K_MULE35", "K_MULE35_R2", "K_SCAN46", "K_RSP2", "K_RSP3",
    "K_RSP4", "K_ALLQ5", "K_ALLQ6", "K_NEG_LANE", "K_AVAIL_ZERO", "K_P1KILL",
    "K_P2KILL", "K_P3KILL", "K_TIE", "K_SLOT_NEG", "K_SCREEN_FALSE",
    "K_PBASE2_NZ", "K_THING_BIT6", "K_THING_BIT8", "K_THING_B1B",
    "K_SPECIES5FLAG", "K_SLOT_WRAP", "K_LIST_FULL", "K_TOOLTIP_TRIG",
    "K_RNG_FFFF", "K_MULTI", "K_PLAYER3", "K_Q5_ONLY"
};

static uint32_t g_cur_jobslot;
static uint32_t g_cur_p, g_cur_r;

static void wr32(uint32_t off, uint32_t v) { memcpy(DGP(off), &v, 4); }
static void wr16(uint32_t off, uint16_t v) { memcpy(DGP(off), &v, 2); }

static uint16_t rng_advance(uint16_t r) { return (uint16_t)(r * 0xE62Du); }
static int rng_term(uint16_t r) { return (((int)r >> 8) & 0x7FFF) % 20; }

/* the admission path advances the LCG BEFORE reading the term, so species k's
 * term is term(advance^(k-th advance)(seed)) -- the searches below therefore
 * compare the POST-ADVANCE states r1 = a(s), r2 = a(a(s)). */
static uint16_t find_seed_p2(void)
{
    /* K_P2KILL needs t1 <= t0 (C always picks species 1 via the +0x40 gene
     * byte; P2's zeroed gene byte leaves the tie/order to the terms) */
    uint16_t s;
    for (s = 0; s < 0xFFFFu; s++) {
        uint16_t r1 = rng_advance(s), r2 = rng_advance(r1);
        if (rng_term(r2) <= rng_term(r1))
            return s;
    }
    return 0xFFFFu;
}

static uint16_t find_seed_p3(void)
{
    /* K_P3KILL needs the exact t1 == t0 + 1 flip (C trunc: -1/2 = 0 keeps the
     * species-1 win; P3 floor: -1>>1 = -1 drops it back behind species 0) */
    uint16_t s;
    for (s = 0; s < 0xFFFFu; s++) {
        uint16_t r1 = rng_advance(s), r2 = rng_advance(r1);
        if (rng_term(r2) == rng_term(r1) + 1)
            return s;
    }
    return 0xFFFFu;
}

static void set_lanes(uint32_t pb, const uint32_t *lanes)
{
    uint32_t s;
    for (s = 0; s < 25u; s++)
        wr32(pb + 0x61A + s * 4u, lanes[s]);
}

static void seed_class(int id)
{
    uint32_t p = 0, i;
    uint8_t race = 0;
    uint32_t lanes[25];
    unsigned fill = 0xC0u + (unsigned)id;
    uint16_t rng_seed = 0x1234u, slot = 0x0017u;
    unsigned commit_on = 1u;

    /* init region: pristine table data; BSS: class fill */
    memcpy(gwre_dgroup_image, g_init_pristine, INIT_END);
    memset(DGP(BSS_START), (int)fill, DG_TOTAL - BSS_START);

    switch (id) {
    case K_MULE35_R2: race = 2; break;
    case K_PLAYER3:   p = 3; race = 3; break;
    case K_SPECIES5FLAG: race = 2; break;
    case K_TIE: race = 2; break;
    case K_SLOT_NEG:  slot = 0xFF7Fu; break;
    case K_SLOT_WRAP: slot = 0x0040u; break;
    case K_RNG_FFFF:  rng_seed = 0xFFFFu; break;
    default: break;
    }

    /* synthetic self (Computer object): [self+4] = player idx; gene window zeroed */
    *DGP(SELF_DG + 4) = (uint8_t)p;
    memset(DGP(SELF_DG + 0x5C7), 0, 0x100);

    /* synthetic thing (creature record) */
    {
        uint8_t *t = DGP(THING_DG);
        uint16_t w31 = 0x0001u;
        memset(t, 0, 0x40);
        t[0x06] = 1;
        t[0x0F] = (uint8_t)(slot & 0xFFu);
        t[0x10] = (uint8_t)(slot >> 8);
        t[0x1B] = 0;
        t[0x2E] = 0;
        if (id == K_SPECIES5FLAG) t[0x2E] = 1;
        if (id == K_THING_BIT6) w31 = 0x0041u;
        if (id == K_THING_BIT8) w31 = 0x0101u;
        memcpy(t + 0x31, &w31, 2);
        *(int32_t *)(void *)(t + 0x36) = 0;
    }

    /* player record: lanes, economy fields, index byte */
    for (i = 0; i < 25u; i++) lanes[i] = 0;
    *DGP(PBASE(p) + 2) = 0;
    *DGP(PBASE(p) + 0x4A1) = (uint8_t)p;
    wr32(PBASE(p) + 0x4A3, 0x00000500u);
    wr32(PBASE(p) + 0x4A7, 0x00000200u);
    wr32(PBASE(p) + 0x5E6, 0x0000FFFFu);

    if (id == K_MULE35 || id == K_MULE35_R2 || id == K_SCAN46 ||
        id == K_RSP2 || id == K_RSP3 || id == K_RSP4 || id == K_SLOT_NEG ||
        id == K_SLOT_WRAP || id == K_SCREEN_FALSE || id == K_PLAYER3 ||
        id == K_RNG_FFFF || id == K_TOOLTIP_TRIG)
        lanes[4] = 0x11800u;
    if (id == K_SCAN46) lanes[4] = 0x17762u;
    if (id == K_ALLQ5 || id == K_Q5_ONLY)
        for (i = 0; i < 25u; i++) lanes[i] = 0x2800u;
    if (id == K_ALLQ6 || id == K_MULTI)
        for (i = 0; i < 25u; i++) lanes[i] = 0x3000u;
    if (id == K_NEG_LANE) { lanes[0] = 0x80003000u; *DGP(AVAIL_TAB + 0u) = 0x30; }
    if (id == K_AVAIL_ZERO) { lanes[4] = 0x3000u; *DGP(AVAIL_TAB + 4u * 5u + 0u) = 0; }
    if (id == K_SPECIES5FLAG) lanes[5] = 0x3000u;
    if (id == K_MULTI) { lanes[0] = 0; lanes[1] = 0; lanes[2] = 0x3000u; }

    if (id == K_P1KILL) {
        *DGP(AVAIL_TAB + 0u) = 0xC8;                 /* species 0, race 0 */
        *DGP(AVAIL_TAB + 5u) = 0x30;                 /* species 1, race 0 */
        lanes[0] = 0x3000u; lanes[1] = 0x3000u;
    }
    if (id == K_P2KILL || id == K_P3KILL) {
        uint16_t s0 = (id == K_P2KILL) ? find_seed_p2() : find_seed_p3();
        *DGP(AVAIL_TAB + 0u) = 0x30;
        *DGP(AVAIL_TAB + 5u) = (id == K_P3KILL) ? 0x31 : 0x30;
        lanes[0] = 0x3000u; lanes[1] = 0x3000u;
        wr16(RNG_CELL, s0);
    }
    if (id == K_P2KILL) {
        *DGP(0x472C + 1u * 2u) = 0x81;               /* inverse-map byte >= 0x80 */
        *DGP(SELF_DG + 0x647 - 127) = 0x40;          /* what the SIGNED index reads */
        *DGP(SELF_DG + 0x647 + 129) = 0x00;          /* what an UNSIGNED index reads */
    }
    if (id == K_P3KILL) {
        *DGP(SELF_DG + 0x647 + 1) = 0xFF;            /* inv0[1]=inv1[1]=1 (stride 2) */
    }
    if (id == K_TIE) {
        /* first-wins tie construction (independent lanes: real availability
         * 0x37/0x14 + the canon LCG): the runtime reads each species' term
         * AFTER that species' own LCG advance, so t4 = term(a(seed)) and
         * t5 = term(a(a(seed))); (55+t4)*q4 == (20+t5)*q5 with
         * q4 = 6*(20+t5), q5 = 6*(55+t4); species 5 needs thing+0x2e */
        uint16_t r1 = rng_advance((uint16_t)rng_seed);
        uint16_t r2 = rng_advance(r1);
        uint32_t t4 = (uint32_t)rng_term(r1), t5 = (uint32_t)rng_term(r2);
        uint32_t a4 = DGP(AVAIL_TAB)[4u * 5u + race];
        uint32_t a5 = DGP(AVAIL_TAB)[5u * 5u + race];
        uint32_t q4, q5;
        q4 = 6u * (a5 + t5);
        q5 = 6u * (a4 + t4);
        lanes[4] = q4 * 2048u;
        lanes[5] = q5 * 2048u;
        *DGP(THING_DG + 0x2E) = 1;
        if (g_verbose_seed) printf("TIE seed=%u r1=%04x r2=%04x t4=%u t5=%u q4=%u q5=%u\n",
               (unsigned)rng_seed, (unsigned)r1, (unsigned)r2,
               (unsigned)t4, (unsigned)t5, (unsigned)q4, (unsigned)q5);
    }

    set_lanes(PBASE(p), lanes);

    /* job slot */
    g_cur_jobslot = JOBSLOT0 + (uint32_t)(int16_t)slot * 0x43u;
    *DGP(g_cur_jobslot + 0x2E) = 0x0B;
    if (id == K_PBASE2_NZ) *DGP(PBASE(p) + 2) = 1;

    /* production job-queue list */
    *DGP(LIST_DG + 0xF9) = (id == K_LIST_FULL) ? 9 : 0;

    /* screen-object plumbing.  Layout at dg 0x859D6 (byte-verified from the
     * 76a50/682e0 decodes): +0 = pointer P (76a50 chain-check dereferences
     * P+4); +4 = pointer q (chain offset AND 682e0's [q+0x33] species-byte
     * table pointer); +8 = byte flag 682e0 clears; +0x15/+0x19 = copy-target
     * pointers.  [dg 0x859BC] must equal (dg_va + 0x859D6) + q. */
    wr32(SCR_PTR, (uint32_t)(size_t)DGP(SCR_LOADER));
    wr32(TIP_OBJ + 0, (uint32_t)(size_t)DGP(GENEPTR_DG));      /* P */
    wr32(TIP_OBJ + 4, (uint32_t)(size_t)DGP(GENEPTR_DG));      /* q */
    wr32(TIP_OBJ + 8, 1u);
    *DGP(GENEPTR_DG + 4) = (uint8_t)((uint32_t)(size_t)DGP(GENEPTR_DG) & 0xFFu);
    wr32(GENEPTR_DG + 4, (uint32_t)(size_t)DGP(GENEPTR_DG));
    *DGP(GENEPTR_DG + 0x33) = 4;
    wr32(TIP_EXP, (uint32_t)(size_t)DGP(TIP_OBJ) + (uint32_t)(size_t)DGP(GENEPTR_DG));
    wr32(CURSLOT, (uint32_t)(size_t)DGP(g_cur_jobslot));
    wr16(SELIDX, 0x64);
    wr32(TIP_OBJ + 0x19, (uint32_t)(size_t)DGP(TIPA_DG));
    wr32(TIP_OBJ + 0x15, (uint32_t)(size_t)DGP(TIPB_DG));

    /* name-string sources + tables (BSS, runtime-built in the game) */
    for (i = 0; i < 28u; i++) {
        *DGP(STRA + i) = (uint8_t)(0x41u + i);
        *DGP(STRB + i) = (uint8_t)(0x61u + i);
    }
    for (i = 0; i < 64u; i++) wr32(TAB14F80 + i * 4u, 0x1000u + i);
    wr32(TAB15144, 0x5A5Au);

    /* tooltip gate byte (368b0: [list+0x11A98+0x55] vs init 0x5AD0+0x55) */
    {
        uint8_t thresh = *DGP(0x5AD0u + 0x55u);
        *DGP(LIST_SCR) = (id == K_TOOLTIP_TRIG)
                            ? (uint8_t)(thresh ? thresh - 1u : 0u)
                            : (uint8_t)(thresh + 1u);
    }

    /* rng + counter */
    if (id != K_P2KILL && id != K_P3KILL) wr16(RNG_CELL, rng_seed);
    wr32(CNT_CELL, 0);

    g_cur_p = p;
    g_cur_r = race;
}

/* ---- comparison ------------------------------------------------------------ */

static uint8_t g_snap[DG_TOTAL];    /* start state of the current run */
static uint8_t g_refimg[DG_TOTAL];  /* final image of Arm A for the current class */
static uint32_t g_scope_viol, g_pres_viol;

static void snap(void) { memcpy(g_snap, gwre_dgroup_image, DG_TOTAL); }

static uint32_t changed_vs_start(void)
{
    uint32_t i, n = 0;
    for (i = 0; i < DG_TOTAL; i++)
        if (gwre_dgroup_image[i] != g_snap[i]) n++;
    return n;
}

static void set_args(void)
{
    gwmg_arg_eax = (uint32_t)(size_t)DGP(SELF_DG);
    gwmg_arg_ebx = (uint32_t)(size_t)DGP(THING_DG);
    gwmg_arg_dl = (uint32_t)g_cur_r;
}

typedef struct { uint32_t ndiff, first_off; } Cmp;

static Cmp cmp_ref(void)
{
    Cmp c;
    uint32_t i;
    c.ndiff = 0;
    c.first_off = 0;
    for (i = 0; i < DG_TOTAL; i++) {
        if (gwre_dgroup_image[i] != g_refimg[i]) {
            if (c.ndiff == 0) c.first_off = i;
            c.ndiff++;
        }
    }
    return c;
}

/* every byte Arm A changed must lie in the write set of the original routine
 * and its cascade (derived from the decoded bytes in the historical proof) */
static void scope_check(void)
{
    uint32_t i;
    uint32_t pb = PBASE(g_cur_p);
    uint32_t jobslot = g_cur_jobslot;
    int32_t r = (int32_t)(int16_t) * (const uint16_t *)(const void *)(DGP(THING_DG) + 0x0F) % 64;
    uint32_t gbyte = GRID + g_cur_p * 0x10C0u + (uint32_t)(r * 0x43);
    for (i = 0; i < DG_TOTAL; i++) {
        int ok = 0;
        if (gwre_dgroup_image[i] == g_snap[i]) continue;
        if (i >= CNT_CELL && i < CNT_CELL + 4) ok = 1;
        else if (i >= RNG_CELL && i < RNG_CELL + 4) ok = 1;
        else if (i == gbyte) ok = 1;
        else if (i >= jobslot && i < jobslot + 0x43) ok = 1;
        else if (i >= pb + 0x4A3 && i < pb + 0x4AB) ok = 1;
        else if (i == TIP_OBJ + 8) ok = 1;
        else if (i >= TIPA_DG + 0x10 && i < TIPA_DG + 0x14) ok = 1;
        else if (i >= TIPA_DG + 0x36 && i < TIPA_DG + 0x56) ok = 1;
        else if (i >= TIPB_DG + 0x10 && i < TIPB_DG + 0x14) ok = 1;
        else if (i >= TIPB_DG + 0x36 && i < TIPB_DG + 0x56) ok = 1;
        else if (i >= LIST_DG && i < LIST_DG + 0x180) ok = 1;
        if (!ok) g_scope_viol++;
    }
}

static void harness_commit(unsigned char *sb, unsigned char *rec)
{
    gwmg_commit_asm(sb, rec);
}

/* Expected values come from the written predictions (checks section 3 and the
 * historical record), not from either arm.  1 = holds, 0 = fails, -1 = none. */
static int pred_ok(int c, uint32_t ret, uint32_t changed)
{
    uint32_t winner = *(const uint8_t *)(const void *)(DGP(g_cur_jobslot) + 0x33);
    switch (c) {
    case K_FRESH0:
    case K_ALLQ5:
    case K_NEG_LANE:
        return ret == 0 && changed == 0;
    case K_MULE35: {
        uint16_t rng = *(const uint16_t *)(const void *)DGP(RNG_CELL);
        uint32_t cnt = *(const uint32_t *)(const void *)DGP(CNT_CELL);
        return ret == 1 && winner == 4u && rng == 0xEB24u && cnt == 1u;
    }
    case K_TIE:
        return ret == 1 && winner == 4u;
    case K_SPECIES5FLAG:
        return ret == 1 && winner == 5u;
    default:
        return -1;
    }
}

static const char *const fname[8] = { "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8" };
/* class on which each fault is expected to be caught (historical table) */
static const int fkill[8] = { K_P1KILL, K_P2KILL, K_P3KILL, K_NEG_LANE,
                              K_SLOT_NEG, K_ALLQ5, K_TIE, K_PLAYER3 };

static void print_diff(const char *arm, int c, uint32_t retRef, uint32_t ret, Cmp cm)
{
    printf("DIFF arm=%s class=%s ret_ref=%u ret=%u ndiff=%u", arm, kname[c],
           (unsigned)retRef, (unsigned)ret, (unsigned)cm.ndiff);
    if (cm.ndiff)
        printf(" first_off=0x%05x start=%02x ref=%02x got=%02x", (unsigned)cm.first_off,
               (unsigned)g_snap[cm.first_off], (unsigned)g_refimg[cm.first_off],
               (unsigned)gwre_dgroup_image[cm.first_off]);
    printf("\n");
}

int main(void)
{
    int c, pi;
    uint32_t ab_mismatch = 0, nc1_div = 0, pred_fail = 0, pred_n = 0;
    uint32_t runs = 0, compared = 0;
    uint32_t f_mism[8] = {0}, f_killed = 0;
    int f_first[8] = {-1, -1, -1, -1, -1, -1, -1, -1};

    setvbuf(stdout, NULL, _IONBF, 0);
    memcpy(g_init_pristine, gwre_dgroup_init, INIT_END);
#ifdef ARM_B_ORIGINAL
    printf("HARNESS arm_b=original\n");
#else
    printf("HARNESS arm_b=replacement\n");
#endif

    for (c = 0; c < NC; c++) {
        uint32_t retA, retB, changedA, presA_ok = 1;
        Cmp cb;
        int pa, pb;

        /* Arm A: the original bytes */
        g_verbose_seed = 1;
        seed_class(c);
        g_verbose_seed = 0;
        if (c == K_TIE) {
            /* independent tie check from the seeded state: species 4 and 5
             * scores with zero genes are (avail + term) * lane >> 11 */
            uint16_t r1 = rng_advance(0x1234u), r2 = rng_advance(r1);
            uint32_t a4 = DGP(AVAIL_TAB)[4u * 5u + g_cur_r];
            uint32_t a5 = DGP(AVAIL_TAB)[5u * 5u + g_cur_r];
            uint32_t q4 = *(const uint32_t *)(const void *)(DGP(PBASE(0)) + 0x61A + 16) >> 11;
            uint32_t q5 = *(const uint32_t *)(const void *)(DGP(PBASE(0)) + 0x61A + 20) >> 11;
            uint32_t s4 = (a4 + (uint32_t)rng_term(r1)) * q4;
            uint32_t s5 = (a5 + (uint32_t)rng_term(r2)) * q5;
            printf("TIESCORE s4=%u s5=%u equal=%u\n", (unsigned)s4, (unsigned)s5,
                   (unsigned)(s4 == s5));
        }
        set_args();
        snap();
        gwmg_call_asm();
        retA = gwmg_cap_eax & 0xFFu;
        memcpy(g_refimg, gwre_dgroup_image, DG_TOTAL);
        changedA = changed_vs_start();
        scope_check();
        if (gwmg_cap_esi != gwmg_cap_esi_before) presA_ok = 0;
        if (gwmg_cap_edi != gwmg_cap_edi_before) presA_ok = 0;
        if (gwmg_cap_ebp != gwmg_cap_ebp_before) presA_ok = 0;
        if (gwmg_cap_ecx != gwmg_cap_ecx_before) presA_ok = 0;
        if (gwmg_cap_esp_before != gwmg_cap_esp_after) presA_ok = 0;
        if (!presA_ok) g_pres_viol++;
        pa = pred_ok(c, retA, changedA);
        runs++;

        /* Arm B: the replacement bound to the same cells */
        seed_class(c);
        set_args();
        snap();
#ifdef ARM_B_ORIGINAL
        gwmg_call_asm();
        retB = gwmg_cap_eax & 0xFFu;
#else
        retB = (uint32_t)gw_production_selector(
            DGP(SELF_DG), (uint8_t)g_cur_r, DGP(THING_DG),
            DGP(PBASE(g_cur_p)), DGP(AVAIL_TAB), DGP(0x472Cu), DGP(0x472Du),
            (uint16_t *)(void *)DGP(RNG_CELL), (uint32_t *)(void *)DGP(CNT_CELL),
            DGP(GRID), harness_commit);
#endif
        cb = cmp_ref();
        pb = pred_ok(c, retB, changed_vs_start());
        runs++;
        compared++;
        if (retB != retA || cb.ndiff) {
            ab_mismatch++;
            print_diff("B", c, retA, retB, cb);
        }
        printf("CLASS %s retA=%u retB=%u match=%u changedA=%u ndiffB=%u pres_ok=%u\n",
               kname[c], (unsigned)retA, (unsigned)retB,
               (unsigned)(retA == retB && cb.ndiff == 0), (unsigned)changedA,
               (unsigned)cb.ndiff, (unsigned)presA_ok);
        if (pa >= 0) {
            pred_n++;
            printf("PRED %s armA_ok=%d armB_ok=%d\n", kname[c], pa, pb);
            if (!pa || !pb) pred_fail++;
        }

        /* the eight faulty variants */
        for (pi = 0; pi < 8; pi++) {
            uint32_t retF;
            Cmp cf;
            int mism;
            seed_class(c);
            set_args();
            snap();
            retF = (uint32_t)gw_selector_fault(
                pi + 1, DGP(SELF_DG), (uint8_t)g_cur_r, DGP(THING_DG),
                DGP(PBASE(g_cur_p)), DGP(AVAIL_TAB), DGP(0x472Cu), DGP(0x472Du),
                (uint16_t *)(void *)DGP(RNG_CELL), (uint32_t *)(void *)DGP(CNT_CELL),
                DGP(GRID), harness_commit);
            cf = cmp_ref();
            runs++;
            compared++;
            mism = (retF != retA) || cf.ndiff != 0;
            if (mism) {
                f_mism[pi]++;
                if (f_first[pi] < 0) f_first[pi] = c;
                if (c == fkill[pi]) {
                    f_killed |= 1u << pi;
                    print_diff(fname[pi], c, retA, retF, cf);
                }
            }
        }

        /* NC1: neutralised original callee must diverge from Arm A */
        seed_class(c);
        set_args();
        snap();
        gwmg_call_neutralized();
        {
            Cmp cn = cmp_ref();
            runs++;
            compared++;
            if ((gwmg_cap_eax & 0xFFu) != retA || cn.ndiff) nc1_div++;
        }
    }

    for (pi = 0; pi < 8; pi++)
        printf("FAULT %s kill=%s mismatches=%u first=%s killed=%u\n", fname[pi],
               kname[fkill[pi]], (unsigned)f_mism[pi],
               f_first[pi] >= 0 ? kname[f_first[pi]] : "none",
               (unsigned)((f_killed >> pi) & 1u));
    printf("SUMMARY classes=%u runs=%u compared=%u omitted=0 ab_mismatch=%u "
           "pred_n=%u pred_fail=%u faults_killed=%u nc1_div=%u scope_viol=%u pres_viol=%u\n",
           (unsigned)NC, (unsigned)runs, (unsigned)compared, (unsigned)ab_mismatch,
           (unsigned)pred_n, (unsigned)pred_fail,
           (unsigned)__builtin_popcount(f_killed), (unsigned)nc1_div,
           (unsigned)g_scope_viol, (unsigned)g_pres_viol);
    return 0;
}
