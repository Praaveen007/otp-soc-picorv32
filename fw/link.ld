/* link.ld (v4) -- the app runs from the 32 KB app RAM at 0x1000_0000, where the bootloader puts otp.bin */
OUTPUT_ARCH(riscv)
ENTRY(_start)

MEMORY
{
    RAM (rwx) : ORIGIN = 0x10000000, LENGTH = 32K
}

SECTIONS
{
    .text : {
        *(.text.start)              /* _start must be the first byte of otp.bin: the bootloader jumps there */
        *(.text .text.*)
    } > RAM

    .rodata : {
        *(.rodata .rodata.* .srodata .srodata.*)
    } > RAM

    .data : {
        *(.data .data.* .sdata .sdata.*)
    } > RAM

    .bss (NOLOAD) : {
        . = ALIGN(4);
        __bss_start = .;
        *(.bss .bss.* .sbss .sbss.* COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } > RAM

    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
