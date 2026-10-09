// otp.h -- SHA-1 (software and hardware), HMAC-SHA-1 with midstates, HOTP, TOTP.
#ifndef OTP_H
#define OTP_H
#include <stdint.h>

// HMAC key state: the two midstates H(K' xor ipad) and H(K' xor opad)
typedef struct {
    uint32_t mid_i[5];
    uint32_t mid_o[5];
} hmac_key_t;

// software reference, runs on PicoRV32
void sha1_sw_block(uint32_t h[5], const uint32_t w[16]);

// hardware accelerator
void sha1_hw_block_from(uint32_t ctrl_before, const uint32_t w[16]); // load cmd + 16 words + START + wait
void sha1_hw_read(uint32_t h[5]);

// whole-message SHA-1 (message <= 119 bytes, enough for the tests)
void sha1_msg(int use_hw, const uint8_t *m, uint32_t len, uint32_t out[5]);

// HMAC-SHA-1 with an 8-byte message (the HOTP counter), keys up to 64 bytes
void hmac_setkey_sw(hmac_key_t *k, const uint8_t *key, uint32_t len);
void hmac_setkey_hw(const uint8_t *key, uint32_t len);       // midstates stored in the core
int  hmac_setkey_vault(uint8_t *key, uint32_t len);          // key into the vault; erases *key; 1 = ok
void vault_wipe(void);                                       // erase everything secret in the core
int  vault_has_key(void);
void hmac8_sw(const hmac_key_t *k, uint32_t msg_hi, uint32_t msg_lo, uint32_t out[5]);
void hmac8_sw_naive(const uint8_t *key, uint32_t len, uint32_t msg_hi, uint32_t msg_lo, uint32_t out[5]);
void hmac8_hw(uint32_t msg_hi, uint32_t msg_lo, uint32_t out[5]);

// RFC 4226 dynamic truncation to 6 digits
uint32_t hotp_truncate6(const uint32_t hs[5]);

#endif
