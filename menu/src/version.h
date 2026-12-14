/* menu/src/version.h -- Aether's one version string. BSD-3-Clause. */
#ifndef OM_VERSION_H
#define OM_VERSION_H
#define VIBEMENU_VERSION "0.3"
#ifndef OM_BUILD_ID
#define OM_BUILD_ID "dev"
#endif
#define OM_STR_(x) #x
#define OM_STR(x) OM_STR_(x)
/* a numbered beta (tools/sbuild.py -DOM_BETA from manager/release/BETA, 1..99): after the build id, so every reader
 * of "Aether <version> <commit>" still matches */
#if defined(OM_BETA) && OM_BETA > 0
#if OM_BETA > 99
#error "OM_BETA: 1..99"
#endif
#define OM_BETA_WORD " beta" OM_STR(OM_BETA)
#define OM_BETA_NUM " " OM_STR(OM_BETA)
#else
#define OM_BETA_WORD ""
#define OM_BETA_NUM ""
#endif
#define OM_BUILD_STRING "Aether " VIBEMENU_VERSION " " OM_BUILD_ID OM_BETA_WORD
#define OM_VERSION_TAG "FARKUS " VIBEMENU_VERSION " BETA" OM_BETA_NUM
#define OM_VERSION_TAG_WIDEST "FARKUS " VIBEMENU_VERSION " BETA 99"   /* the layout's room for any beta's tag */
#define OM_VERSION_LINE2 "AETHER ONLINE"         /* the startup tag's second line (menu/ui/vertag.c) */
#endif
