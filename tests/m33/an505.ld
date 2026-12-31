/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* QEMU's mps2-an505 board: code in one 4 MB RAM, data in another. */
MEMORY { CODE (rx) : ORIGIN = 0x10000000, LENGTH = 2M  DATA (rw) : ORIGIN = 0x38000000, LENGTH = 512K }
ENTRY(reset)
SECTIONS {
  .text : { KEEP(*(.vectors)) *(.text*) *(.rodata*) *(.ARM.ex*) *(.init*) *(.fini*) } > CODE
  .data : { *(.data*) } > DATA
  .bss (NOLOAD) : { bss_start = .; *(.bss*) *(COMMON) . = ALIGN(8); bss_end = .; end = .; } > DATA
  stack_top = ORIGIN(DATA) + LENGTH(DATA);
}
