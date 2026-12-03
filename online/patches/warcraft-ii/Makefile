# Runs inside R11's switchboard-build image (see build.sh): SaturnSDK sh-elf GCC.
SATURN_SDK_ROOT ?= /opt/saturn-sdk
CC      = $(SATURN_SDK_ROOT)/bin/sh-elf-gcc
OBJCOPY = $(SATURN_SDK_ROOT)/bin/sh-elf-objcopy
OBJDUMP = $(SATURN_SDK_ROOT)/bin/sh-elf-objdump
NM      = $(SATURN_SDK_ROOT)/bin/sh-elf-nm
# -mhitachi: RC2's glue may keep MACH/MACL across a call; build.sh also refuses any multiply in the image.
CFLAGS  = -m2 -mhitachi -Os -fomit-frame-pointer -ffreestanding -fno-common -fno-tree-loop-distribute-patterns \
          -Wall -Wextra -Wno-unused-parameter $(EXTRA)
B = build

all: $(B)/lib.bin

$(B)/lib.o: lib.c run.h chan.h ls12.h
	mkdir -p $(B)
	$(CC) $(CFLAGS) -c $< -o $@
	$(CC) $(CFLAGS) -S $< -o $(B)/lib.s

$(B)/lib.elf: $(B)/lib.o lib.ld
	$(CC) -m2 -nostdlib -nostartfiles -T lib.ld $(B)/lib.o -o $@

$(B)/lib.bin: $(B)/lib.elf
	$(OBJCOPY) -O binary -j .hdr -j .table -j .fixed -j .text -j .data $< $@
	$(OBJDUMP) -d $< > $(B)/lib.lst
	$(NM) -n $< > $(B)/lib.sym

clean:
	rm -rf $(B)
