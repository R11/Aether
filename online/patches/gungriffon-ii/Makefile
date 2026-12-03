# Runs inside R11's switchboard-build image (see build.sh): SaturnSDK sh-elf GCC.
SATURN_SDK_ROOT ?= /opt/saturn-sdk
CC      = $(SATURN_SDK_ROOT)/bin/sh-elf-gcc
OBJCOPY = $(SATURN_SDK_ROOT)/bin/sh-elf-objcopy
OBJDUMP = $(SATURN_SDK_ROOT)/bin/sh-elf-objdump
NM      = $(SATURN_SDK_ROOT)/bin/sh-elf-nm
# -mhitachi: eaudunord's glue and the game (Hitachi SHC) keep MACH/MACL across calls (D25).
CFLAGS  = -m2 -mhitachi -Os -fomit-frame-pointer -ffreestanding -fno-common -fno-tree-loop-distribute-patterns \
          -Wall -Wextra $(EXTRA)

# make B=build/dbg EXTRA=-DG5_DEBUG: the rig-only build (a fatal holds instead of resetting); never on a disc that ships
B = build

all: $(B)/hook.bin

$(B)/hook.o: hook.c g5_logic.h ls_wire.h
	mkdir -p $(B)
	$(CC) $(CFLAGS) -c $< -o $@

$(B)/hook.elf: $(B)/hook.o hook.ld
	$(CC) -m2 -nostdlib -nostartfiles -T hook.ld $(B)/hook.o -o $@ -lgcc

$(B)/hook.bin: $(B)/hook.elf
	$(OBJCOPY) -O binary $< $@
	$(OBJDUMP) -d $< > $(B)/hook.lst
	$(NM) -n $< > $(B)/hook.sym

clean:
	rm -rf $(B)
