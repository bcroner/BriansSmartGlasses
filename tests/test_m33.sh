#!/bin/sh
# SPDX-License-Identifier: AGPL-3.0-or-later
# Same input, same picture, on this computer and on an emulated ARM Cortex-M33?
# Needs arm-none-eabi-gcc with newlib, and qemu-system-arm.
set -e
cd "$(dirname "$0")/.."
mkdir -p build
FLAGS="-std=c11 -Wall -Wextra -Werror -Ifirmware/include"
${CC:-cc} $FLAGS -O2 -o build/replay tests/m33/replay.c firmware/src/*.c
arm-none-eabi-gcc $FLAGS -Os -mcpu=cortex-m33+nodsp -mthumb -mfloat-abi=soft -ffunction-sections -fdata-sections \
  --specs=rdimon.specs -nostartfiles -Wl,--gc-sections -T tests/m33/an505.ld \
  -o build/replay.elf tests/m33/start.c tests/m33/replay.c firmware/src/*.c
here=$(build/replay)
there=$(timeout 60 qemu-system-arm -M mps2-an505 -cpu cortex-m33 -nographic -monitor none -serial none \
  -semihosting-config enable=on,target=native -kernel build/replay.elf)
echo "this computer: $here"; echo "Cortex-M33:    $there"
[ "$here" = "$there" ] || { echo "They differ"; exit 1; }
case $here in "display 0 "*) ;; *) echo "The display never came on"; exit 1;; esac
for f in firmware/src/*.c; do arm-none-eabi-gcc $FLAGS -Os -mcpu=cortex-m33+nodsp -mthumb -c -o "build/$(basename "$f" .c).m33.o" "$f"; done
arm-none-eabi-size -t build/*.m33.o | tail -1 | awk '{print "firmware core: " $1 " bytes of flash"}'
