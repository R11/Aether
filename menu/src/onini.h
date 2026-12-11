/* menu/src/onini.h -- /aether/ONLINE.INI, one key a line. BSD-3-Clause. */
#ifndef OM_ONINI_H
#define OM_ONINI_H
#include <stdint.h>

#define OM_ONINI_PATH "/aether/ONLINE.INI"
#define OM_ONINI_MAX  64u
/* dte: the UART divisor of the last call Aether dialled or re-attached (4, 8; 0 no key). Switchboard's discs read it
 * (sbdte.h), so it stays a "dte=" line within the file's first 96 bytes. modem: Online settings' speed, 0 Auto, 8, 4. */
typedef struct { uint8_t at_start, pop_all, ret, dte, modem; } om_onini;

void om_onini_defaults(om_onini *i);
void om_onini_parse(om_onini *i, const char *t, uint32_t n);   /* the keys present; a bad value keeps the default */
/* at_start, pop_all and ret stay at bytes 9, 19 and 25, where older Aether builds read them */
uint32_t om_onini_compose(const om_onini *i, char *out);
int om_onini_load(om_onini *i);                 /* defaults, then the card's: 0 read, -1 none */
int om_onini_save(const om_onini *i);           /* 0 written */
#endif
