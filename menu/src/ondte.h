/* menu/src/ondte.h -- the UART divisor Aether dials at, and the lines that report it to the helper. BSD-3-Clause. */
#ifndef OM_ONDTE_H
#define OM_ONDTE_H
#include <stdint.h>

#define OM_DTE_SLOW 8u                      /* 14400: switchboard's SB_DTE_DEFAULT */
#define OM_DTE_FAST 4u                      /* 28800: SB_DTE_FAST */
#define OM_ATI_MAX  40u
#define OM_DTE_LINE_MAX 56u

uint8_t om_dte_other(uint8_t div);
int om_dte_is_netlink(const char *ati);     /* an exact entry of the known-NetLink list, spaces trimmed */
/* modem: Online settings' speed (0 Auto, 4, 8); ati: the modem's ATI0 text ("" none). *src: 'M' the setting, 'A' an
 * ATI0 NetLink, 'D' the default. An unknown modem is never dialled faster than OM_DTE_SLOW. */
uint8_t om_dte_decide(uint8_t modem, const char *ati, char *src);
/* the modem's ATI0 line kept: 0x20-0x7E, '+' and '}' as '?', ends trimmed, OM_ATI_MAX at most */
void om_dte_ati_keep(char *dst, const char *line);
/* "SBDTE <div> <src> <tries> <pre> <sum>\r\n" and "SBATI <text> <sum>\r\n" (switchboard sbdte.h): sum is the bytes
 * before its space mod 256 as two hex digits. Each returns its length. */
int om_dte_line(char *out, uint8_t div, char src, uint8_t tries, uint16_t pre);
int om_dte_ati_line(char *out, const char *ati);
#endif
