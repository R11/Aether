/* menu/src/onterms.h -- Aether Online: the help terms (spec §9). R on a highlighted item shows its line; Settings ›
 * Online › Online terms lists them all. BSD-3-Clause. */
#ifndef OM_ONTERMS_H
#define OM_ONTERMS_H
#include <stdint.h>
typedef struct { const char *term, *line; } om_term;
uint8_t om_term_count(void);
const om_term *om_term_at(uint8_t i);
const char *om_term_line(const char *term);
#endif
