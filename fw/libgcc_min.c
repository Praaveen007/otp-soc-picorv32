// libgcc_min.c -- the integer helpers RV32I needs because it has no MUL/DIV.
//
// With the GNU toolchain you simply link libgcc (-lgcc). This file provides
// the same routines so the build also works with clang + lld, and makes the
// point visible: every *, / and % in the firmware becomes one of these calls.
// Compiled at -O1 with -fno-builtin so the compiler cannot turn the loops
// back into calls to themselves.
#include <stdint.h>

uint32_t __mulsi3(uint32_t a, uint32_t b)
{
    uint32_t r = 0;
    while (b) {
        if (b & 1u) r += a;
        a <<= 1;
        b >>= 1;
    }
    return r;
}

static uint32_t udivmod(uint32_t n, uint32_t d, uint32_t *rem)
{
    uint32_t q = 0, r = 0;
    if (d == 0) { *rem = n; return 0xFFFFFFFFu; }
    for (int i = 31; i >= 0; i--) {
        r = (r << 1) | ((n >> i) & 1u);
        if (r >= d) { r -= d; q |= (1u << i); }
    }
    *rem = r;
    return q;
}

uint32_t __udivsi3(uint32_t n, uint32_t d) { uint32_t r; return udivmod(n, d, &r); }
uint32_t __umodsi3(uint32_t n, uint32_t d) { uint32_t r; udivmod(n, d, &r); return r; }

int32_t __divsi3(int32_t a, int32_t b)
{
    int neg = (a < 0) ^ (b < 0);
    uint32_t r, q = udivmod(a < 0 ? (uint32_t)-a : (uint32_t)a, b < 0 ? (uint32_t)-b : (uint32_t)b, &r);
    return neg ? -(int32_t)q : (int32_t)q;
}

int32_t __modsi3(int32_t a, int32_t b)
{
    uint32_t r;
    udivmod(a < 0 ? (uint32_t)-a : (uint32_t)a, b < 0 ? (uint32_t)-b : (uint32_t)b, &r);
    return a < 0 ? -(int32_t)r : (int32_t)r;
}

// clang may emit these for struct copies / zeroing
void *memcpy(void *dst, const void *src, uint32_t n)
{
    uint8_t *d = dst;
    const uint8_t *s = src;
    while (n--) *d++ = *s++;
    return dst;
}

void *memset(void *dst, int c, uint32_t n)
{
    uint8_t *d = dst;
    while (n--) *d++ = (uint8_t)c;
    return dst;
}
