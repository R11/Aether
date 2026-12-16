/* sathome.h - (Aether) leave this disc for the Satiator's menu, which autoboots autoboot.iso (Aether): the helper's
 * LOAD_HOME after a room's game, and the panel's "Back to the Satiator menu". */
#ifndef SATHOME_H
#define SATHOME_H

/* Never returns when it worked (SMPC SYSRES). Returns -1: no Satiator answered (the CD block is as it was),
 * -2: it is not a Satiator (CD-ROM mode again), -3: five SYSRES did not reset the console. */
int sat_home(void);

#endif
