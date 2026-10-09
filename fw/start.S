# start.S -- entry of the OTP application (v4).
# The mentor's bootloader copies otp.bin to 0x1000_0000 and jumps here.
# Sets the stack, clears .bss, calls main, then writes the "done" register.
    .section .text.start
    .global _start
_start:
    li   sp, 0x10008000      # top of the 32 KB app RAM; stack grows down
    la   t0, __bss_start
    la   t1, __bss_end
1:  bgeu t0, t1, 2f          # zero .bss: C expects uninitialised globals = 0
    sw   zero, 0(t0)         # (the bootloader only copies the bytes of otp.bin)
    addi t0, t0, 4
    j    1b
2:  call main
    li   t0, 0x70000000      # tell the testbench we are done
    li   t1, 1
    sw   t1, 0(t0)
3:  j    3b
