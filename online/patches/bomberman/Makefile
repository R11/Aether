# R11's patches/common/hook.mk for this one hook (lsnet.h is his patches/common/lsnet.h, here beside it). Runs inside
# the switchboard-build image (build.sh). HARNESS=1: the rig's mailbox hook into build-harness/.
# -mhitachi: the game (Hitachi SHC) keeps MACL across calls.
HOOK_CFLAGS = -mhitachi
SATURN_SDK_ROOT ?= /opt/saturn-sdk
CC      = $(SATURN_SDK_ROOT)/bin/sh-elf-gcc
OBJCOPY = $(SATURN_SDK_ROOT)/bin/sh-elf-objcopy
OBJDUMP = $(SATURN_SDK_ROOT)/bin/sh-elf-objdump
NM      = $(SATURN_SDK_ROOT)/bin/sh-elf-nm
CFLAGS  = -m2 $(HOOK_CFLAGS) -Os -fomit-frame-pointer -ffreestanding -ffunction-sections -fdata-sections -Wall -Wextra \
          -fno-common -fno-tree-loop-distribute-patterns -I. $(if $(HARNESS),-DHARNESS) $(if $(DIAG),-DDIAG)
B       = build$(if $(HARNESS),-harness)

all: $(B)/hook.bin

$(B)/hook.o: hook.c lsnet.h
	mkdir -p $(B)
	$(CC) $(CFLAGS) -c $< -o $@

$(B)/hook.elf: $(B)/hook.o hook.ld
	$(CC) -m2 -nostdlib -nostartfiles -T hook.ld $< -o $@ -lgcc

$(B)/hook.bin: $(B)/hook.elf
	$(OBJCOPY) -O binary -R .bss $< $@
	$(OBJDUMP) -d $< > $(B)/hook.lst
	$(NM) -n $< > $(B)/hook.sym

clean:
	rm -rf $(B)
