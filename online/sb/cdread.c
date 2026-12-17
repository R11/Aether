/* cdread.c - see cdread.h. */
#include "cdread.h"

#define HIRQ  (*(volatile uint16_t *)0x25890008u)
#define CR(n) (*(volatile uint16_t *)(0x25890018u + 4u * (n)))
#define DATA  (*(volatile uint32_t *)0x25818000u)
#define CMOK 0x0001
#define DRDY 0x0002
#define ESEL 0x0040
#define EHST 0x0080
#define EFLS 0x0200
#define SPINS 0x00400000u
#define SECTOR 2048u

static uint32_t buf[SECTOR / 4];

static int wait_bits(uint16_t bits)
{
    for (uint32_t n = SPINS; n; n--)
        if (HIRQ & bits) return 0;
    return -1;
}

/* Issues a command with `clear` cleared in HIRQ first; 0 once the CD block took it. */
static int cmd(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t clear)
{
    if (wait_bits(CMOK)) return -1;
    HIRQ = (uint16_t)~(CMOK | clear);
    CR(0) = a; CR(1) = b; CR(2) = c; CR(3) = d;
    return wait_bits(CMOK) || (CR(0) >> 8) == 0xFF ? -1 : 0;
}

static int cmd_wait(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t done)
{
    return cmd(a, b, c, d, done) || wait_bits(done) ? -1 : 0;
}

int cd_start(void)
{
    (void)cmd(0x7500, 0, 0, 0, EFLS);                                   /* abort any file read */
    (void)cmd(0x0600, 0, 0, 0, 0);
    HIRQ = (uint16_t)~DRDY;
    if (cmd_wait(0x48FC, 0, 0, 0, ESEL) || cmd_wait(0x6000, 0, 0, 0, ESEL)) return -1;  /* all selectors; 2048 B */
    return cmd_wait(0x3000, 0, 0, 0, ESEL) || cmd_wait(0x4601, 0, 0, 0, ESEL) ? -1 : 0;
}

int cd_read(uint32_t lba, uint32_t n, uint32_t *dst, uint32_t bytes)
{
    uint32_t fad = lba + 150u, words = (bytes + 3u) / 4u;
    if (cmd_wait(0x4800, 0, 0, 0, ESEL)) return -1;                          /* empty partition 0 */
    if (cmd((uint16_t)(0x1080 | fad >> 16), (uint16_t)fad, (uint16_t)(0x0080 | n >> 16), (uint16_t)n, 0)) return -1;
    while (n--) {
        uint32_t t = 0;
        while (cmd(0x5100, 0, 0, 0, 0) || CR(3) == 0)                   /* sectors in partition 0 */
            if (++t > 0x40000u) return -1;
        if (cmd(0x6300, 0, 0, 1, DRDY | EHST) || wait_bits(DRDY)) return -1;   /* get then delete one sector */
        for (uint32_t k = 0; k < SECTOR / 4u; k++) {
            uint32_t w = DATA;
            if (words) { *dst++ = w; words--; }
        }
        (void)cmd(0x0600, 0, 0, 0, 0);
        HIRQ = (uint16_t)~DRDY;
        if (wait_bits(EHST)) return -1;
    }
    return 0;
}

static uint32_t le32(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

int cd_root(uint32_t *lba, uint32_t *size)
{
    const uint8_t *s = (const uint8_t *)buf;
    if (cd_read(16, 1, buf, SECTOR)) return -1;
    *lba = le32(s + 156 + 2);
    *size = le32(s + 156 + 10);
    return 0;
}

int cd_record(uint32_t *lba, uint32_t *size, const char *name, uint32_t index)
{
    const uint8_t *s = (const uint8_t *)buf;
    uint32_t at = 0;
    for (uint32_t k = 0; k < (*size + SECTOR - 1u) / SECTOR; k++) {
        if (cd_read(*lba + k, 1, buf, SECTOR)) return -1;
        for (uint32_t i = 0; i < SECTOR - 33u && s[i]; i += s[i], at++) {
            const uint8_t *r = s + i;
            uint32_t j = 0;
            if (name) {
                while (name[j] && j < r[32] && r[33 + j] == (uint8_t)name[j]) j++;
                if (name[j] || (j != r[32] && r[33 + j] != ';')) continue;
            } else if (at != index) {
                continue;
            }
            *lba = le32(r + 2);
            *size = le32(r + 10);
            return 0;
        }
    }
    return -1;
}
