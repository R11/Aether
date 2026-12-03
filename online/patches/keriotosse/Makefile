# Runs inside the switchboard-build image (see build.sh): SaturnSDK sh-elf GCC 9.3.0.
SATURN_SDK_ROOT ?= /opt/saturn-sdk
CC      = $(SATURN_SDK_ROOT)/bin/sh-elf-gcc
OBJCOPY = $(SATURN_SDK_ROOT)/bin/sh-elf-objcopy
OBJDUMP = $(SATURN_SDK_ROOT)/bin/sh-elf-objdump
NM      = $(SATURN_SDK_ROOT)/bin/sh-elf-nm
# -mhitachi: the game (Hitachi SHC) keeps MACL across calls; the hook also saves MACH/MACL at every entry (ker_abi.h).
CFLAGS  = -m2 -mhitachi -Os -fomit-frame-pointer -ffreestanding -fno-common -fno-tree-loop-distribute-patterns \
          -Wall -Wextra -Wno-unused-const-variable -DKER_ATAN2_FIX -DKER_R1_FIX

B = build

all: $(B)/hook.bin

$(B)/hook.o: hook.c keriotosse.h ker_logic.h ker_patches.h ker_cdda.h ker_abi.h ker4_logic.h ls_wire.h
	mkdir -p $(B)
	$(CC) $(CFLAGS) -c $< -o $@

$(B)/ker_asm.o: ker_asm.S
	mkdir -p $(B)
	$(CC) -m2 -DKER_ATAN2_FIX -DKER_R1_FIX -c $< -o $@

$(B)/hook.elf: $(B)/hook.o $(B)/ker_asm.o hook.ld
	$(CC) -m2 -nostdlib -nostartfiles -T hook.ld $(B)/hook.o $(B)/ker_asm.o -o $@ -lgcc

$(B)/hook.bin: $(B)/hook.elf
	$(OBJCOPY) -O binary $< $@
	$(OBJDUMP) -d $< > $(B)/hook.lst
	$(NM) -n $< > $(B)/hook.sym

clean:
	rm -rf $(B)
