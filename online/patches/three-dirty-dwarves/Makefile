# Runs inside R11's switchboard-build image (see build.sh): SaturnSDK sh-elf GCC.
SATURN_SDK_ROOT ?= /opt/saturn-sdk
CC      = $(SATURN_SDK_ROOT)/bin/sh-elf-gcc
OBJCOPY = $(SATURN_SDK_ROOT)/bin/sh-elf-objcopy
OBJDUMP = $(SATURN_SDK_ROOT)/bin/sh-elf-objdump
NM      = $(SATURN_SDK_ROOT)/bin/sh-elf-nm
# -mhitachi: the game (Hitachi SHC) keeps MACL across calls; every entry the game calls also goes through a thunk
# that saves MACH/MACL/PR (val12 TDD_THUNK).
CFLAGS  = -m2 -mhitachi -Os -fomit-frame-pointer -ffreestanding -fno-common -fno-tree-loop-distribute-patterns \
          -Wall -Wextra -Wno-unused-const-variable $(EXTRA)

# make B=build/dbg EXTRA=-DTDD3_DEBUG: the rig-only build (build.sh debug); never put on a disc that ships
B = build

all: $(B)/hook.bin

$(B)/hook.o: hook.c tdd3_logic.h tdd_logic.h ls_wire.h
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
