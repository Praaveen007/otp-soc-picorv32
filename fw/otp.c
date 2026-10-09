// otp.c -- SHA-1 in software and through the accelerator, HMAC with midstates, HOTP.
#include "soc.h"
#include "otp.h"

static const uint32_t SHA1_IV[5] = {
    0x67452301u, 0xEFCDAB89u, 0x98BADCFEu, 0x10325476u, 0xC3D2E1F0u
};

// RV32I has no rotate instruction: each one is two shifts and an OR, and
// without a barrel shifter PicoRV32 needs several cycles per shift.
static inline uint32_t rol(uint32_t x, int n)
{
    return (x << n) | (x >> (32 - n));
}

// ---------------- software SHA-1 compression ----------------
void sha1_sw_block(uint32_t h[5], const uint32_t blk[16])
{
    uint32_t w[16];
    for (int i = 0; i < 16; i++)
        w[i] = blk[i];

    uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4];
    for (int t = 0; t < 80; t++) {
        uint32_t wt;
        if (t < 16) {
            wt = w[t];
        } else {
            wt = rol(w[(t - 3) & 15] ^ w[(t - 8) & 15] ^ w[(t - 14) & 15] ^ w[t & 15], 1);
            w[t & 15] = wt;
        }
        uint32_t f, k;
        if (t < 20)      { f = (b & c) | (~b & d);          k = 0x5A827999u; }
        else if (t < 40) { f = b ^ c ^ d;                   k = 0x6ED9EBA1u; }
        else if (t < 60) { f = (b & c) | (b & d) | (c & d); k = 0x8F1BBCDCu; }
        else             { f = b ^ c ^ d;                   k = 0xCA62C1D6u; }
        uint32_t tmp = rol(a, 5) + f + e + k + wt;
        e = d;
        d = c;
        c = rol(b, 30);
        b = a;
        a = tmp;
    }
    h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e;
}

// ---------------- hardware SHA-1 compression ----------------
static void sha_wait(void)
{
    while (SHA_STATUS & 1u)
        ;
}

// optional state command (INIT / LOAD_I / LOAD_O / 0), then 16 words, then START
void sha1_hw_block_from(uint32_t ctrl_before, const uint32_t w[16])
{
    if (ctrl_before)
        SHA_CTRL = ctrl_before;
    for (int i = 0; i < 16; i++)
        SHA_MSG(i) = w[i];
    SHA_CTRL = SHA_START;
    sha_wait();
}

void sha1_hw_read(uint32_t h[5])
{
    for (int i = 0; i < 5; i++)
        h[i] = SHA_DIGEST(i);
}

// ---------------- helpers ----------------
static uint32_t be32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static void bytes_to_block(const uint8_t *p, uint32_t w[16])
{
    for (int i = 0; i < 16; i++)
        w[i] = be32(p + 4 * i);
}

// whole message: pad (0x80, zeros, 64-bit length) and compress block by block
void sha1_msg(int use_hw, const uint8_t *m, uint32_t len, uint32_t out[5])
{
    uint8_t buf[128];
    uint32_t w[16];
    uint32_t h[5];
    uint32_t nblocks = (len + 8u) / 64u + 1u;          // 1 or 2 for len <= 119
    for (uint32_t i = 0; i < 128; i++)
        buf[i] = 0;
    for (uint32_t i = 0; i < len; i++)
        buf[i] = m[i];
    buf[len] = 0x80;
    uint32_t bits = len * 8u;
    uint32_t end = nblocks * 64u;
    buf[end - 4] = (uint8_t)(bits >> 24);
    buf[end - 3] = (uint8_t)(bits >> 16);
    buf[end - 2] = (uint8_t)(bits >> 8);
    buf[end - 1] = (uint8_t)bits;

    for (int i = 0; i < 5; i++)
        h[i] = SHA1_IV[i];
    for (uint32_t blk = 0; blk < nblocks; blk++) {
        bytes_to_block(buf + 64u * blk, w);
        if (use_hw)
            sha1_hw_block_from(blk == 0 ? SHA_INIT : 0, w);
        else
            sha1_sw_block(h, w);
    }
    if (use_hw)
        sha1_hw_read(h);
    for (int i = 0; i < 5; i++)
        out[i] = h[i];
}

// ---------------- HMAC-SHA-1 ----------------
static void key_block(const uint8_t *key, uint32_t len, uint8_t pad, uint32_t w[16])
{
    uint8_t kb[64];
    for (uint32_t i = 0; i < 64; i++)
        kb[i] = (uint8_t)((i < len ? key[i] : 0) ^ pad);
    bytes_to_block(kb, w);
}

void hmac_setkey_sw(hmac_key_t *k, const uint8_t *key, uint32_t len)
{
    uint32_t w[16];
    for (int i = 0; i < 5; i++) { k->mid_i[i] = SHA1_IV[i]; k->mid_o[i] = SHA1_IV[i]; }
    key_block(key, len, 0x36, w);
    sha1_sw_block(k->mid_i, w);
    key_block(key, len, 0x5C, w);
    sha1_sw_block(k->mid_o, w);
}

// hash K' xor ipad and K' xor opad once; the core keeps both midstates
void hmac_setkey_hw(const uint8_t *key, uint32_t len)
{
    uint32_t w[16];
    key_block(key, len, 0x36, w);
    sha1_hw_block_from(SHA_INIT, w);
    SHA_CTRL = SHA_SAVE_I;
    key_block(key, len, 0x5C, w);
    sha1_hw_block_from(SHA_INIT, w);
    SHA_CTRL = SHA_SAVE_O;
}

// Key vault: the firmware hands the key to the block once and forgets it. The block
// derives both midstates itself; the key, the midstates and any key-derived H can never
// be read back over the bus. Keys up to 64 bytes (TOTP keys are 20).
int hmac_setkey_vault(uint8_t *key, uint32_t len)
{
    uint32_t w[16];
    if (len > 64)
        return 0;
    key_block(key, len, 0x00, w);          // the key, zero-padded to 16 big-endian words
    for (int i = 0; i < 16; i++) {
        SHA_KEY(i) = w[i];
        w[i] = 0;                          // do not leave a copy on the stack
    }
    for (uint32_t i = 0; i < len; i++)
        key[i] = 0;                        // nor in the caller's buffer
    SHA_CTRL = SHA_DERIVE;
    sha_wait();                            // BUSY covers the whole derive sequence
    return vault_has_key();
}

void vault_wipe(void)
{
    SHA_CTRL = SHA_WIPE;
}

int vault_has_key(void)
{
    return (SHA_STATUS & SHA_ST_KEY) != 0;
}

// inner block: 8-byte message, 0x80, zeros, length = (64 + 8) * 8 = 576 bits
static void inner_block(uint32_t hi, uint32_t lo, uint32_t w[16])
{
    for (int i = 0; i < 16; i++) w[i] = 0;
    w[0] = hi; w[1] = lo; w[2] = 0x80000000u; w[15] = 576u;
}

// outer block: 20-byte inner digest, 0x80, zeros, length = (64 + 20) * 8 = 672 bits
static void outer_block(const uint32_t d[5], uint32_t w[16])
{
    for (int i = 0; i < 16; i++) w[i] = 0;
    for (int i = 0; i < 5; i++) w[i] = d[i];
    w[5] = 0x80000000u; w[15] = 672u;
}

// software, with cached midstates: 2 compressions
void hmac8_sw(const hmac_key_t *k, uint32_t hi, uint32_t lo, uint32_t out[5])
{
    uint32_t w[16], s[5];
    for (int i = 0; i < 5; i++) s[i] = k->mid_i[i];
    inner_block(hi, lo, w);
    sha1_sw_block(s, w);
    uint32_t inner[5];
    for (int i = 0; i < 5; i++) inner[i] = s[i];
    for (int i = 0; i < 5; i++) s[i] = k->mid_o[i];
    outer_block(inner, w);
    sha1_sw_block(s, w);
    for (int i = 0; i < 5; i++) out[i] = s[i];
}

// software, textbook HMAC: 4 compressions every time
void hmac8_sw_naive(const uint8_t *key, uint32_t len, uint32_t hi, uint32_t lo, uint32_t out[5])
{
    hmac_key_t k;
    hmac_setkey_sw(&k, key, len);
    hmac8_sw(&k, hi, lo, out);
}

// hardware, midstates already in the core: 2 compressions
void hmac8_hw(uint32_t hi, uint32_t lo, uint32_t out[5])
{
    uint32_t w[16], inner[5];
    inner_block(hi, lo, w);
    sha1_hw_block_from(SHA_LOAD_I, w);
    sha1_hw_read(inner);
    outer_block(inner, w);
    sha1_hw_block_from(SHA_LOAD_O, w);
    sha1_hw_read(out);
}

// ---------------- HOTP dynamic truncation (RFC 4226) ----------------
uint32_t hotp_truncate6(const uint32_t hs[5])
{
    uint8_t b[20];
    for (int i = 0; i < 5; i++) {
        b[4 * i + 0] = (uint8_t)(hs[i] >> 24);
        b[4 * i + 1] = (uint8_t)(hs[i] >> 16);
        b[4 * i + 2] = (uint8_t)(hs[i] >> 8);
        b[4 * i + 3] = (uint8_t)hs[i];
    }
    uint32_t off = b[19] & 0x0Fu;
    uint32_t p = ((uint32_t)(b[off] & 0x7Fu) << 24) | ((uint32_t)b[off + 1] << 16) |
                 ((uint32_t)b[off + 2] << 8) | (uint32_t)b[off + 3];
    return p % 1000000u;
}
