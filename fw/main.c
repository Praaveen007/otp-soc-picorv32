// main.c -- OTP token firmware for PicoRV32.
//
// 1. Self-test the SHA-1/HMAC accelerator against FIPS 180, RFC 2202 and RFC 4226.
// 2. Measure software vs hardware cycles with rdcycle.
// 3. Read the DS3231 over I2C, convert to Unix time, show the TOTP code.
// 4. Key vault: the live key goes into the SHA block's write-only key registers;
//    the block derives the HMAC midstates itself and the firmware erases its copy.
// 5. PIN: the token starts LOCKED. Set the 4-digit PIN on SW15..SW0 (one digit per
//    group of 4 switches) and press BTN0. The code is shown only after a correct PIN,
//    for UNLOCK_SECONDS. Three wrong PINs wipe the key. BTN3+BTN2 together wipe the
//    key in hardware at any time.
// 6. Live loop: every TICK_CYCLES re-read the RTC, show the new code when the
//    30-second window changes (while unlocked), show the seconds left as an LED bar;
//    meanwhile serve UART commands from the laptop:
//      T<unix>  TOTP for that Unix time     H<n>  HOTP for counter n
//      K<hex>   load a new key (vault)
//      D<unix>  set the RTC (UTC)           R     dump the RTC registers
//      G        generate a new key on-chip with the TRNG, show it ONCE for enrollment
//      N        show TRNG random words and health
//      Z        after a wipe: the OWNER enters the PIN, then a NEW key from the TRNG is
//               shown once as a QR. The wiped key never comes back; the PIN never changes.
//      L        lock now
//    The PIN is only entered on the switches: never typed, never printed, fixed in the
//    firmware, kept only as a salted hash. Every wrong PIN raises an alert on the UART and
//    the SSD1306 OLED (time in IST); the owner sees the count at the next unlock.
//    Wrong PINs cost 5 s, then 10 s; the 3rd wipes the key.
//      Q        quit (ends the simulation)
#include "soc.h"
#include "otp.h"

#ifndef TICK_CYCLES
#define TICK_CYCLES 100000000u      // 1 s at 100 MHz; the simulation build uses a shorter tick
#endif

#define UNLOCK_SECONDS 90u          // how long a correct PIN keeps the code visible
#define PIN_TRIES      3

static uint8_t    g_key[64];        // software copy: self-tests and benchmarks only, erased after
static uint32_t   g_keylen;
static hmac_key_t g_key_sw;

#define PIN_BACKOFF_S  5u           // wait after a wrong PIN: 5 s, then 10 s
static uint32_t g_pin_salt;         // random salt from the TRNG
static uint32_t g_pin_hash[5];      // SHA-1(salt || PIN): the PIN itself is never stored
static int      g_need_enrol;       // after a wipe: only Z (owner PIN, then new key) is allowed
static int      g_z_mode;           // Z typed: the next correct PIN enrols a new TRNG key
static int      g_blocked;          // 3 more wrong PINs after a wipe: only a re-flash resets
static uint32_t g_fail_count;       // wrong PINs since the owner's last unlock (alert)
static uint32_t g_fail_last;        // Unix time of the last wrong PIN
static int      g_tries = PIN_TRIES;
static int      g_unlocked;         // code may be shown
static int      g_have_key;         // the vault holds a key
static uint32_t g_unlock_until;     // Unix time at which the token locks again
static uint32_t g_now;              // last RTC reading (Unix time), 0 = no RTC
static uint32_t g_status;           // LED status bits LD2..LD0
static uint32_t g_shown_T;          // 30-second window of the code on the display

static void set_key(const uint8_t *key, uint32_t len)
{
    for (uint32_t i = 0; i < len; i++)
        g_key[i] = key[i];
    g_keylen = len;
    hmac_setkey_hw(key, len);            // midstates into the accelerator
    hmac_setkey_sw(&g_key_sw, key, len); // software copy, used only for cross-checks
}

static uint32_t hotp_hw(uint32_t counter)
{
    uint32_t hs[5];
    hmac8_hw(0, counter, hs);
    return hotp_truncate6(hs);
}

static uint32_t hotp_sw(uint32_t counter)
{
    uint32_t hs[5];
    hmac8_sw(&g_key_sw, 0, counter, hs);
    return hotp_truncate6(hs);
}

// ---------------- printing helpers ----------------
static void print_digest(const uint32_t h[5])
{
    for (int i = 0; i < 5; i++) {
        uart_puthex32(h[i]);
        if (i < 4) uart_putc(' ');
    }
}

static int same5(const uint32_t a[5], const uint32_t b[5])
{
    for (int i = 0; i < 5; i++)
        if (a[i] != b[i]) return 0;
    return 1;
}

static void pass_fail(int ok, int *fails)
{
    uart_puts(ok ? "  PASS\n" : "  FAIL\n");
    if (!ok) (*fails)++;
}

static void print_ratio(uint32_t num, uint32_t den)   // num/den with one decimal
{
    uint32_t r10 = (num * 10u + den / 2u) / den;
    uart_putdec(r10 / 10u);
    uart_putc('.');
    uart_putdec(r10 % 10u);
    uart_putc('x');
}

// ---------------- calendar -> Unix time ----------------
static uint32_t bcd2bin(uint8_t v)
{
    return (uint32_t)(v >> 4) * 10u + (v & 0x0Fu);
}

// The DS3231 holds years 2000-2099. In 1901-2099 every year divisible by 4 is
// a leap year (2000 included), so the leap test is a mask and the number of
// leap days since 1970 is (y - 1969) / 4: no software division on RV32I.
static uint32_t to_unix(uint32_t y, uint32_t mo, uint32_t d, uint32_t h, uint32_t mi, uint32_t s)
{
    static const uint16_t days_before[12] = {0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334};
    uint32_t days = 365u * (y - 1970u) + ((y - 1969u) >> 2);
    days += days_before[mo - 1];
    if (mo > 2 && (y & 3u) == 0u)
        days += 1u;                      // Feb 29 of this year already passed
    days += d - 1u;
    return days * 86400u + h * 3600u + mi * 60u + s;
}

// Unix time -> calendar (UTC). Runs once per D command, so the libgcc
// division is fine here.
static void from_unix(uint32_t t, uint32_t *y, uint32_t *mo, uint32_t *d,
                      uint32_t *h, uint32_t *mi, uint32_t *s, uint32_t *dow)
{
    static const uint8_t mdays[12] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    uint32_t days = t / 86400u, rem = t % 86400u;
    *h = rem / 3600u; *mi = (rem % 3600u) / 60u; *s = rem % 60u;
    *dow = (days + 4u) % 7u;                 // 1970-01-01 was a Thursday; 0 = Sunday
    uint32_t yr = 1970u;
    for (;;) {
        uint32_t ylen = (yr & 3u) ? 365u : 366u;
        if (days < ylen) break;
        days -= ylen; yr++;
    }
    uint32_t m = 0;
    for (;;) {
        uint32_t ml = mdays[m] + ((m == 1u && (yr & 3u) == 0u) ? 1u : 0u);
        if (days < ml) break;
        days -= ml; m++;
    }
    *y = yr; *mo = m + 1u; *d = days + 1u;
}

static void print_datetime(uint32_t t)
{
    uint32_t y, mo, d, h, mi, s, dow;
    from_unix(t, &y, &mo, &d, &h, &mi, &s, &dow);
    uart_putdec(y); uart_putc('-'); uart_putdec_pad(mo, 2); uart_putc('-'); uart_putdec_pad(d, 2);
    uart_putc(' ');
    uart_putdec_pad(h, 2); uart_putc(':'); uart_putdec_pad(mi, 2); uart_putc(':'); uart_putdec_pad(s, 2);
}

static uint8_t bin2bcd(uint32_t v)
{
    return (uint8_t)(((v / 10u) << 4) | (v % 10u));
}

// set the DS3231 to Unix time t (UTC), 24-hour mode, and clear OSF; 0 = ok
static int rtc_set(uint32_t t)
{
    uint32_t y, mo, d, h, mi, s, dow;
    from_unix(t, &y, &mo, &d, &h, &mi, &s, &dow);
    if (y < 2000u || y > 2099u)
        return -1;
    uint8_t r[7];
    r[0] = bin2bcd(s);
    r[1] = bin2bcd(mi);
    r[2] = bin2bcd(h);                       // bit 6 = 0: 24-hour mode
    r[3] = (uint8_t)(dow + 1u);              // 1..7
    r[4] = bin2bcd(d);
    r[5] = bin2bcd(mo);                      // century bit 0
    r[6] = bin2bcd(y - 2000u);
    if (rtc_write(0x00, r, 7) != 0)
        return -1;
    uint8_t st;
    if (rtc_read(0x0F, &st, 1) == 0) {       // clear OSF (oscillator-stopped flag)
        st &= 0x7Fu;
        rtc_write(0x0F, &st, 1);
    }
    return 0;
}

// read the DS3231 (time must be kept in UTC); returns 0 if it does not answer
static uint32_t rtc_unix(int verbose)
{
    uint8_t tr[7], tt[2];
    if (rtc_read(0x00, tr, 7) != 0)
        return 0;
    uint32_t sec = bcd2bin(tr[0] & 0x7Fu), min = bcd2bin(tr[1]), hr = bcd2bin(tr[2] & 0x3Fu);
    uint32_t day = bcd2bin(tr[4]), mon = bcd2bin(tr[5] & 0x1Fu), yr = 2000u + bcd2bin(tr[6]);
    uint32_t unix_time = to_unix(yr, mon, day, hr, min, sec);
    if (verbose && rtc_read(0x11, tt, 2) == 0) {
        uart_puts("[RTC]  DS3231 via I2C: ");
        uart_putdec(yr); uart_putc('-'); uart_putdec_pad(mon, 2); uart_putc('-'); uart_putdec_pad(day, 2);
        uart_putc(' ');
        uart_putdec_pad(hr, 2); uart_putc(':'); uart_putdec_pad(min, 2); uart_putc(':'); uart_putdec_pad(sec, 2);
        uart_puts(" UTC  (IST ");
        {
            uint32_t ist = unix_time + 19800u;   // UTC + 5 h 30 min
            uint32_t rem = ist % 86400u;
            uart_putdec_pad(rem / 3600u, 2); uart_putc(':');
            uart_putdec_pad((rem % 3600u) / 60u, 2); uart_putc(':');
            uart_putdec_pad(rem % 60u, 2);
        }
        uart_puts(", unix ");
        uart_putdec(unix_time);
        uart_puts(")  temp ");
        uart_putdec(tt[0]);
        uart_putc('.');
        uart_putdec_pad((uint32_t)(tt[1] >> 6) * 25u, 2);
        uart_puts(" C\n");
    }
    return unix_time;
}

// ---------------- TOTP ----------------
static void show_totp(uint32_t unix_time, const char *source)
{
    uint32_t T = unix_time / 30u;           // RFC 6238: 30-second steps from T0 = 0
    uint32_t code = hotp_hw(T);
    seg_show_code(code);
    uart_puts("[TOTP] unix ");
    uart_putdec(unix_time);
    uart_puts("  T=");
    uart_putdec(T);
    uart_puts("  code ");
    uart_putdec_pad(code, 6);
    uart_puts("  -> 7-segment  (");
    uart_puts(source);
    uart_puts(")\n");
}

// LD15..LD4: bar of the seconds left in the 30 s window; LD2..LD0: status
static void show_countdown(uint32_t unix_time, uint32_t status)
{
    uint32_t left = 30u - unix_time % 30u;           // 30 .. 1
    uint32_t n = (left * 12u + 29u) / 30u;           // 12 .. 1 LEDs
    uint32_t bar = ((1u << n) - 1u) << (16u - n);    // fill from LD15 downwards
    GPIO_LED = (bar & 0xFFF0u) | status;
}

static int hexval(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static uint32_t parse_dec(const char *s)
{
    uint32_t v = 0;
    while (*s >= '0' && *s <= '9')
        v = v * 10u + (uint32_t)(*s++ - '0');
    return v;
}

// ---------------- display states ----------------
static void show_locked(void)
{
    SEG_BLANK = 0xFFu;                  // all digits off: nothing to read while locked
    GPIO_LED  = g_status;
}

static void show_wiped(void)
{
    SEG_DIGITS = 0xDEADu;               // "dEAd": the key is gone
    SEG_BLANK  = 0xF0u;
    GPIO_LED   = g_status & 0x3u;
}

// ---------------- TRNG (ring oscillators, custom block 3) ----------------
static void secure_zero(void *p, uint32_t n)       // volatile: the compiler may not skip it
{
    volatile uint8_t *q = (volatile uint8_t *)p;
    while (n--) *q++ = 0;
}

static void trng_on(void)
{
    TRNG_CTRL = TRNG_EN | TRNG_CLEAR;               // start the rings, clear old flags
}

// one 32-bit random word; 0 = ok, -1 = timeout, -2 = health test failed
static int trng_word(uint32_t *out)
{
    for (uint32_t i = 0; i < 200000u; i++) {
        uint32_t st = TRNG_STATUS;
        if (st & TRNG_ST_FAIL) return -2;
        if (st & TRNG_ST_READY) {
            *out = TRNG_DATA;
            return 0;
        }
    }
    return -1;
}

static void trng_print_health(void)
{
    uint32_t st = TRNG_STATUS;
    uart_puts("1s in last 1024 raw bits ");
    uart_putdec(TRNG_ONES);
    uart_puts(" (ideal 512), health ");
    uart_puts((st & TRNG_ST_FAIL) ? "FAIL" : "OK");
    uart_puts((st & TRNG_ST_RINGS) ? ", source: 8 ring oscillators" : ", source: simulation stand-in");
}

// wait for a full health window after trng_on(); 0 = ok
static int trng_ready_check(void)
{
    for (uint32_t i = 0; i < 200000u; i++) {
        uint32_t st = TRNG_STATUS;
        if (st & TRNG_ST_FAIL) return -2;
        if (st & TRNG_ST_WIN) return 0;
    }
    return -1;
}

static void base32(const uint8_t *in, uint32_t n, char *out)   // RFC 4648, no padding
{
    static const char a[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    uint32_t buf = 0, bits = 0, k = 0;
    for (uint32_t i = 0; i < n; i++) {
        buf = (buf << 8) | in[i];
        bits += 8;
        while (bits >= 5) {
            out[k++] = a[(buf >> (bits - 5)) & 31u];
            bits -= 5;
        }
    }
    if (bits) out[k++] = a[(buf << (5 - bits)) & 31u];
    out[k] = 0;
}

#define POOL_WORDS 24                                // 768 random bits -> SHA-1 -> 160-bit key

static void trng_generate_key(void)
{
    uint32_t pool[POOL_WORDS];
    uint8_t  bytes[POOL_WORDS * 4];
    uint32_t h[5];
    uint8_t  key[20];
    char     b32[40];

    trng_on();
    uint32_t t0 = rdcycle();
    int err = trng_ready_check();
    for (int i = 0; i < POOL_WORDS && !err; i++)
        err = trng_word(&pool[i]);
    uint32_t cyc = rdcycle() - t0;
    if (err) {
        uart_puts(err == -2 ? "[TRNG] health test FAILED: no key generated (" : "[TRNG] no data from the TRNG (");
        trng_print_health();
        uart_puts(")\n");
        TRNG_CTRL = 0;
        secure_zero(pool, sizeof pool);
        return;
    }
    uart_puts("[TRNG] ");
    uart_putdec(POOL_WORDS * 32);
    uart_puts(" random bits in ");
    uart_putdec(cyc);
    uart_puts(" cycles; ");
    trng_print_health();
    uart_putc('\n');
    TRNG_CTRL = 0;                                   // rings off again

    for (int i = 0; i < POOL_WORDS; i++) {           // condition: key = SHA-1(768 random bits)
        bytes[4 * i]     = (uint8_t)(pool[i] >> 24);
        bytes[4 * i + 1] = (uint8_t)(pool[i] >> 16);
        bytes[4 * i + 2] = (uint8_t)(pool[i] >> 8);
        bytes[4 * i + 3] = (uint8_t)pool[i];
    }
    sha1_msg(0, bytes, sizeof bytes, h);
    for (int i = 0; i < 5; i++) {
        key[4 * i]     = (uint8_t)(h[i] >> 24);
        key[4 * i + 1] = (uint8_t)(h[i] >> 16);
        key[4 * i + 2] = (uint8_t)(h[i] >> 8);
        key[4 * i + 3] = (uint8_t)h[i];
    }
    base32(key, 20, b32);
    uart_puts("[TRNG] new 160-bit key = SHA-1(768 random bits). Enroll it NOW, it is shown only once:\n");
    uart_puts("[TRNG] secret (Base32): ");
    uart_puts(b32);
    uart_puts("\n[TRNG] otpauth://totp/PicoRV32-OTP:token?secret=");
    uart_puts(b32);
    uart_puts("&issuer=PicoRV32-OTP&algorithm=SHA1&digits=6&period=30\n");

    g_have_key = hmac_setkey_vault(key, 20);         // erases key[]
    secure_zero(pool, sizeof pool);
    secure_zero(bytes, sizeof bytes);
    secure_zero(h, sizeof h);
    secure_zero(b32, sizeof b32);
    g_tries = PIN_TRIES;
    uart_puts("[TRNG] key -> hardware vault; all firmware copies erased; it can never be shown again\n");
    if (!g_unlocked) {
        show_locked();
        uart_puts("[PIN] token locked: set the PIN on SW15..SW0 and press BTN0\n");
    } else if (g_now) {
        show_totp(g_now, "new TRNG key");
        g_shown_T = g_now / 30u;
    }
}

// may the token show a code right now? prints why not
static int token_open(void)
{
    if (!g_have_key) {
        uart_puts("[PIN] no key in the vault: provision one with K<hex>\n");
        return 0;
    }
    if (!g_unlocked) {
        uart_puts("[PIN] locked: set the PIN on the switches and press BTN0\n");
        return 0;
    }
    return 1;
}

// ---------------- PIN: salted hash, retry counter, back-off ----------------
// PIN = 4 decimal digits on SW15..SW0 (one digit per group of 4 switches), read as BCD.
static void pin_hash(uint32_t salt, uint32_t pin, uint32_t out[5])
{
    uint8_t m[13] = { (uint8_t)(salt >> 24), (uint8_t)(salt >> 16), (uint8_t)(salt >> 8), (uint8_t)salt,
                      (uint8_t)(pin >> 8), (uint8_t)pin, 'O', 'T', 'P', '-', 'P', 'I', 'N' };
    sha1_msg(0, m, sizeof m, out);          // software SHA-1: the vault keeps its key
    secure_zero(m, sizeof m);
}

static int hash_equal(const uint32_t a[5], const uint32_t b[5])   // constant time
{
    uint32_t d = 0;
    for (int i = 0; i < 5; i++)
        d |= a[i] ^ b[i];
    return d == 0;
}

static uint32_t fresh_salt(void)
{
    uint32_t w = 0;
    trng_on();
    if (trng_ready_check() || trng_word(&w))
        w = 0;
    TRNG_CTRL = 0;
    return w ^ rdcycle();
}

// ---------------- OLED alerts (the owner sees what happened while away) ----------------
static char *s_cat(char *d, const char *s)
{
    while (*s) *d++ = *s++;
    *d = 0;
    return d;
}

static char *s_num(char *d, uint32_t v)
{
    char t[11];
    int n = 0;
    do { t[n++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (n) *d++ = t[--n];
    *d = 0;
    return d;
}

static char *s_ist(char *d, uint32_t t)                  // "23:41:06 IST"
{
    if (!t)
        return s_cat(d, "--:--:-- IST");
    uint32_t x = (t + 19800u) % 86400u;
    uint32_t v[3] = { x / 3600u, (x / 60u) % 60u, x % 60u };
    for (int i = 0; i < 3; i++) {
        *d++ = (char)('0' + v[i] / 10u);
        *d++ = (char)('0' + v[i] % 10u);
        if (i < 2) *d++ = ':';
    }
    return s_cat(d, " IST");
}

static void oled_state(const char *state)
{
    oled_line(0, "OTP TOKEN  PICORV32");
    oled_line(1, "---------------------");
    oled_line(2, state);
}

static void oled_alert(const char *a, const char *b, const char *c, const char *d)
{
    oled_line(4, a);
    oled_line(5, b);
    oled_line(6, c);
    oled_line(7, d);
}

// a wrong PIN costs a wait that grows with every failure (rate limiting): no button,
// no code during the wait. The 7-segment stays blank.
static void pin_backoff(uint32_t seconds)
{
    show_locked();
    uint32_t t0 = rdcycle();
    for (uint32_t s = 0; s < seconds; s++) {
        while (rdcycle() - t0 < TICK_CYCLES) { }
        t0 += TICK_CYCLES;
    }
}

static void lock_now(void)
{
    g_unlocked = 0;
    show_locked();
    oled_state("LOCKED: ENTER PIN");
}

static void key_lost(const char *why, const char *oled_why)
{
    char l[24];
    g_have_key = 0;
    g_unlocked = 0;
    g_z_mode = 0;
    g_need_enrol = 1;
    g_tries = PIN_TRIES;                    // the owner gets 3 tries to re-enrol with Z
    uart_puts(why);
    uart_puts("[PIN] the old key is gone for good; the OWNER types Z and enters the PIN to enrol a NEW key\nUART> ");
    show_wiped();
    s_ist(s_cat(l, "AT "), g_now);
    oled_state("!! KEY WIPED !!");
    oled_alert(oled_why, l,
               "OWNER: TYPE Z, THEN", "ENTER YOUR PIN");
}

// BTN0 pressed: check the PIN set on the switches (the value is never printed).
// The PIN is the owner's, fixed in the firmware: nobody can change it at the token.
static void pin_submit(uint32_t entered)
{
    char l1[24], l2[24], l3[24];
    if (g_blocked) {
        uart_puts("\n[PIN] token blocked: only a re-flash at the bank can reset it\nUART> ");
        return;
    }
    if (!g_have_key && !g_z_mode) {
        uart_puts(g_need_enrol ? "\n[PIN] no key in the vault: the owner types Z, then enters the PIN\nUART> "
                               : "\n[PIN] no key in the vault: provision one with K<hex>\nUART> ");
        return;
    }
    if (g_unlocked)
        return;
    uart_putc('\n');
    g_tries--;                              // count the try BEFORE checking it
    uint32_t h[5];
    pin_hash(g_pin_salt, entered, h);
    int ok = hash_equal(h, g_pin_hash);
    secure_zero(h, sizeof h);

    if (ok && g_z_mode) {                   // the owner proved the PIN: new key, same PIN
        g_z_mode = 0;
        g_tries = PIN_TRIES;
        uart_puts("[RE-ENROL] owner PIN correct: new key from the TRNG (the PIN stays the same)\n");
        trng_generate_key();
        if (!g_have_key) {
            uart_puts("[RE-ENROL] failed: the vault stays empty, type Z to try again\nUART> ");
            show_wiped();
            return;
        }
        g_need_enrol = 0;
        uart_puts("[RE-ENROL] done: delete the old entry in the authenticator and scan the new QR\nUART> ");
        oled_state("NEW KEY ENROLLED");
        oled_alert("SCAN THE NEW QR", "OLD KEY IS GONE", "", "");
        return;
    }
    if (ok) {
        g_unlocked = 1;
        g_tries = PIN_TRIES;
        g_unlock_until = g_now + UNLOCK_SECONDS;
        uart_puts("[PIN] correct PIN, unlocked for ");
        uart_putdec(UNLOCK_SECONDS);
        uart_puts(" s\n");
        oled_state("UNLOCKED FOR 90 S");
        if (g_fail_count) {                 // tell the owner what happened while away
            uart_puts("[ALERT] ");
            uart_putdec(g_fail_count);
            uart_puts(" wrong PIN attempt(s) since your last unlock, the last at ");
            s_ist(l1, g_fail_last);
            uart_puts(l1);
            uart_puts("\n");
            s_cat(s_num(s_cat(l2, "!! "), g_fail_count), " WRONG PIN TRIES");
            s_ist(s_cat(l3, "LAST "), g_fail_last);
            oled_alert(l2, "SINCE YOUR LAST LOGIN", l3, "WAS IT YOU?");
        } else {
            oled_alert("NO FAILED ATTEMPTS", "", "", "");
        }
        g_fail_count = 0;
        if (g_now) {
            show_totp(g_now, "PIN unlock");
            g_shown_T = g_now / 30u;
            show_countdown(g_now, g_status | 0x8u);
        }
        uart_puts("UART> ");
        return;
    }

    // wrong PIN: alert first (UART + OLED), then wait, wipe or block
    g_fail_count++;
    g_fail_last = g_now;
    uint32_t attempt = (uint32_t)(PIN_TRIES - g_tries);
    s_cat(s_num(s_cat(s_num(s_cat(l1, "ATTEMPT "), attempt), " OF "), PIN_TRIES), "");
    s_ist(s_cat(l2, "AT "), g_now);
    uart_puts("[ALERT] wrong PIN, attempt ");
    uart_putdec(attempt);
    uart_puts(" of 3 at ");
    s_ist(l3, g_now);
    uart_puts(l3);
    uart_putc('\n');
    if (g_tries > 0) {
        uint32_t wait = PIN_BACKOFF_S * attempt;
        s_cat(s_num(s_cat(l3, "NEXT TRY IN "), wait), " S");
        oled_state(g_z_mode ? "RE-ENROL: ENTER PIN" : "LOCKED: ENTER PIN");
        oled_alert("!! WRONG PIN !!", l1, l2, l3);
        uart_puts("[PIN] wrong PIN, ");
        uart_putdec((uint32_t)g_tries);
        uart_puts(" tries left; next try in ");
        uart_putdec(wait);
        uart_puts(" s\n");
        pin_backoff(wait);
        oled_line(7, "READY FOR NEXT TRY");
        uart_puts("[PIN] ready for the next try\nUART> ");
    } else if (g_z_mode) {                  // the key is already gone: stop all re-enrolment
        g_z_mode = 0;
        g_blocked = 1;
        uart_puts("[ALERT] 3 wrong PINs while re-enrolling: token BLOCKED, only a re-flash at the bank resets it\nUART> ");
        oled_state("!! TOKEN BLOCKED !!");
        oled_alert("3 WRONG PINS AT Z", l2, "CONTACT THE BANK", "");
    } else {
        vault_wipe();
        key_lost("[PIN] 3 wrong PINs: key wiped from the hardware vault\n", "3 WRONG PINS");
    }
}

// returns 1 when the user asked to quit
static int run_command(char *line, int fails)
{
    if (line[0] >= 'a' && line[0] <= 'z')
        line[0] = (char)(line[0] - 'a' + 'A');   // commands work in small letters too
    if (line[0] == 'T') {
        if (token_open())
            show_totp(parse_dec(line + 1), "UART command");
    } else if (line[0] == 'H') {
        if (!token_open())
            return 0;
        uint32_t c = parse_dec(line + 1);
        uint32_t code = hotp_hw(c);
        seg_show_code(code);
        uart_puts("[HOTP] counter ");
        uart_putdec(c);
        uart_puts("  code ");
        uart_putdec_pad(code, 6);
        uart_puts("  -> 7-segment  (UART command)\n");
    } else if ((line[0] == 'K' || line[0] == 'G') && g_need_enrol) {
        uart_puts("[PIN] after a wipe only Z works: the owner enters the PIN, then a new key is made\n");
    } else if (line[0] == 'K') {
        if (g_have_key && !g_unlocked) {          // only the owner may replace a key
            uart_puts("[PIN] locked: unlock before changing the key\n");
            return 0;
        }
        uint8_t k[64];
        uint32_t len = 0;
        for (int i = 1; line[i] && line[i + 1] && len < 64; i += 2) {
            int hi = hexval(line[i]), lo = hexval(line[i + 1]);
            if (hi < 0 || lo < 0) break;
            k[len++] = (uint8_t)(hi * 16 + lo);
        }
        for (int i = 1; line[i]; i++)
            line[i] = 'x';                      // the hex key is gone from the line buffer too
        g_have_key = hmac_setkey_vault(k, len); // erases k[]
        g_tries = PIN_TRIES;
        uart_puts("[KEY]  new secret in the hardware vault, ");
        uart_putdec(len);
        uart_puts(" bytes; firmware copy erased\n");
        if (!g_unlocked) {
            show_locked();
            uart_puts("[PIN] token locked: set the PIN on SW15..SW0 and press BTN0\n");
        }
    } else if (line[0] == 'P') {
        uart_puts("[PIN] the PIN is the owner's, fixed in the firmware: it cannot be changed at the token\n");
    } else if (line[0] == 'L') {
        if (g_unlocked) {
            lock_now();
            uart_puts("[PIN] locked\n");
        }
    } else if (line[0] == 'D') {
        // D<unix>: set the RTC to this UTC time ("sync" in otp_console.py sends the PC clock)
        uint32_t t = parse_dec(line + 1);
        if (t < 946684800u || rtc_set(t) != 0) {      // before 2000, or no RTC answer
            uart_puts("[ERR] D<unix seconds, UTC>, e.g. D1791477877 (and the RTC must answer)\n");
            return 0;
        }
        uart_puts("[RTC]  set to ");
        print_datetime(t);
        uart_puts(" UTC\n");
        uint32_t now = rtc_unix(1);
        if (now) {
            g_now = now;
            g_status |= 0x0004u;
            g_shown_T = now / 30u;
            if (g_unlocked) {
                g_unlock_until = now + UNLOCK_SECONDS;  // the clock jumped: restart the unlock window
                show_totp(now, "RTC set");
                show_countdown(now, g_status | 0x8u);
            }
        }
    } else if (line[0] == 'R') {
        // R: raw DS3231 registers 0x00-0x06 and the status register 0x0F
        uint8_t r[7], st;
        if (rtc_read(0x00, r, 7) != 0 || rtc_read(0x0F, &st, 1) != 0) {
            uart_puts("[ERR] no DS3231 answer on I2C\n");
            return 0;
        }
        uart_puts("[RTC]  raw 00-06:");
        for (int i = 0; i < 7; i++) {
            static const char hx[] = "0123456789abcdef";
            uart_putc(' ');
            uart_putc(hx[r[i] >> 4]);
            uart_putc(hx[r[i] & 0xFu]);
        }
        uart_puts("  status 0F: OSF=");
        uart_putc((st & 0x80u) ? '1' : '0');
        uart_puts((r[2] & 0x40u) ? "  12-hour mode!\n" : "  24-hour mode\n");
        rtc_unix(1);
    } else if (line[0] == 'G') {
        if (g_have_key && !g_unlocked) {          // only the owner may replace a key
            uart_puts("[PIN] locked: unlock before generating a new key\n");
            return 0;
        }
        trng_generate_key();
    } else if (line[0] == 'N') {
        uint32_t w;
        trng_on();
        int err = trng_ready_check();
        uart_puts("[TRNG] random words:");
        for (int i = 0; i < 4 && !err; i++) {
            err = trng_word(&w);
            if (!err) { uart_putc(' '); uart_puthex32(w); }
        }
        uart_puts("\n[TRNG] ");
        trng_print_health();
        uart_putc('\n');
        TRNG_CTRL = 0;
    } else if (line[0] == 'Z') {
        // Z: re-enrol after a wipe, without re-uploading. The wiped key is NOT restored and
        // the PIN does NOT change: only someone who knows the owner's PIN gets a new key.
        if (g_have_key) {
            uart_puts("[PIN] Z only works after a wipe (use G while unlocked to change a live key)\n");
            return 0;
        }
        if (g_blocked) {
            uart_puts("[PIN] token blocked: only a re-flash at the bank can reset it\n");
            return 0;
        }
        g_z_mode = 1;
        uart_puts("[RE-ENROL] the wiped key is gone forever and cannot be restored\n");
        uart_puts("[RE-ENROL] prove you are the owner: set YOUR PIN on SW15..SW0 and press BTN0\n");
        oled_state("RE-ENROL: ENTER PIN");
    } else if (line[0] == 'Q') {
        uart_puts("[DONE] ");
        uart_putdec((uint32_t)fails);
        uart_puts(fails ? " self-test failure(s)\n" : " failures, all self-tests passed\n");
        return 1;
    } else if (line[0]) {
        uart_puts("commands: T<unix> | H<counter> | K<hex key> | L (lock) | D<unix> (set RTC, or type sync) | R (RTC dump) | G (new key from TRNG) | N (random words) | Z (owner PIN -> new key after a wipe) | Q\n");
    }
    return 0;
}

int main(void)
{
    int fails = 0;
    uint32_t h[5], ref[5];

    GPIO_LED = 0x0001u;                    // LD0: running
    uart_puts("\n==============================================================\n");
    uart_puts(" OTP token SoC | PicoRV32 RV32I (fixed) + SHA-1/HMAC core\n");
    uart_puts(" full-system simulation: CPU, bus, UART, I2C, 7-segment\n");
    uart_puts("==============================================================\n");

    // ---------- 1. self-tests ----------
    static const uint32_t exp_abc[5]  = {0xa9993e36u, 0x4706816au, 0xba3e2571u, 0x7850c26cu, 0x9cd0d89du};
    static const uint32_t exp_448[5]  = {0x84983e44u, 0x1c3bd26eu, 0xbaae4aa1u, 0xf95129e5u, 0xe54670f1u};
    static const uint32_t exp_hmac[5] = {0xb6173186u, 0x55057264u, 0xe28bc0b6u, 0xfb378c8eu, 0xf146be00u};
    static const uint32_t exp_hotp[10] = {755224u, 287082u, 359152u, 969429u, 338314u,
                                          254676u, 287922u, 162583u, 399871u, 520489u};

    sha1_msg(1, (const uint8_t *)"abc", 3, h);
    uart_puts("[TEST] SHA-1(\"abc\")          hw ");
    print_digest(h);
    pass_fail(same5(h, exp_abc), &fails);

    sha1_msg(1, (const uint8_t *)"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq", 56, h);
    uart_puts("[TEST] SHA-1(448-bit, 2 blk)  hw ");
    print_digest(h);
    pass_fail(same5(h, exp_448), &fails);

    sha1_msg(0, (const uint8_t *)"abc", 3, ref);
    uart_puts("[TEST] SHA-1(\"abc\")          sw ");
    print_digest(ref);
    pass_fail(same5(ref, exp_abc), &fails);

    static const uint8_t key_0b[20] = {0x0b,0x0b,0x0b,0x0b,0x0b,0x0b,0x0b,0x0b,0x0b,0x0b,
                                       0x0b,0x0b,0x0b,0x0b,0x0b,0x0b,0x0b,0x0b,0x0b,0x0b};
    hmac_setkey_hw(key_0b, 20);
    hmac8_hw(0x48692054u, 0x68657265u, h);           // "Hi There"
    uart_puts("[TEST] HMAC RFC 2202 case 1   hw ");
    print_digest(h);
    pass_fail(same5(h, exp_hmac), &fails);

    set_key((const uint8_t *)"12345678901234567890", 20);
    uart_puts("[TEST] HOTP RFC 4226, key \"12345678901234567890\" (hw):\n");
    int cross_ok = 1;
    for (uint32_t c = 0; c < 10; c++) {
        uint32_t code = hotp_hw(c);
        uart_puts("       counter ");
        uart_putdec(c);
        uart_puts("  ");
        uart_putdec_pad(code, 6);
        pass_fail(code == exp_hotp[c], &fails);
        if (hotp_sw(c) != code) cross_ok = 0;
    }
    uart_puts("[TEST] software HOTP == hardware HOTP for counters 0-9");
    pass_fail(cross_ok, &fails);

    // ---------- 2. benchmarks ----------
    uint32_t blk[16];
    for (int i = 0; i < 16; i++) blk[i] = 0x01234567u * (uint32_t)(i + 1);
    uint32_t st[5] = {0x67452301u, 0xEFCDAB89u, 0x98BADCFEu, 0x10325476u, 0xC3D2E1F0u};

    uint32_t t0 = rdcycle();
    sha1_sw_block(st, blk);
    uint32_t sw_block = rdcycle() - t0;

    t0 = rdcycle();
    sha1_hw_block_from(SHA_INIT, blk);
    sha1_hw_read(h);
    uint32_t hw_block = rdcycle() - t0;
    uint32_t core_cycles = SHA_CYCLES;
    uint32_t bench_ok = same5(h, st);

    uint32_t hs[5];
    t0 = rdcycle();
    hmac8_sw_naive(g_key, g_keylen, 0, 12345u, hs);
    uint32_t sw_naive = rdcycle() - t0;
    t0 = rdcycle();
    hmac8_sw(&g_key_sw, 0, 12345u, hs);
    uint32_t sw_cached = rdcycle() - t0;
    t0 = rdcycle();
    hmac8_hw(0, 12345u, h);
    uint32_t hw_cached = rdcycle() - t0;
    bench_ok = bench_ok && same5(h, hs);

    uart_puts("[BENCH] cycles via rdcycle; sw and hw digests identical");
    pass_fail(bench_ok, &fails);
    uart_puts("[BENCH] SHA-1 block   sw ");
    uart_putdec(sw_block);
    uart_puts("  hw ");
    uart_putdec(hw_block);
    uart_puts(" (core ");
    uart_putdec(core_cycles);
    uart_puts(")  speedup ");
    print_ratio(sw_block, hw_block);
    uart_puts("  core-only ");
    print_ratio(sw_block, core_cycles);
    uart_putc('\n');
    uart_puts("[BENCH] HMAC per code sw-naive ");
    uart_putdec(sw_naive);
    uart_puts("  sw-cached ");
    uart_putdec(sw_cached);
    uart_puts("  hw ");
    uart_putdec(hw_cached);
    uart_puts("  speedup ");
    print_ratio(sw_cached, hw_cached);
    uart_puts(" vs sw-cached, ");
    print_ratio(sw_naive, hw_cached);
    uart_puts(" vs sw-naive\n");

    // ---------- 3. key vault ----------
    // The live key goes into the SHA block's write-only registers. Default for the demo:
    // the RFC 4226 test key (the same key you add to the phone app); in use, provision
    // your own with K<hex>.
    uint8_t vk[20];
    for (int i = 0; i < 20; i++)
        vk[i] = (uint8_t)("12345678901234567890"[i]);
    g_have_key = hmac_setkey_vault(vk, 20);
    uart_puts("[VAULT] key -> write-only registers, midstates derived inside the core");
    pass_fail(g_have_key, &fails);
    uint32_t leak = 0;
    for (int i = 0; i < 16; i++)
        leak |= SHA_KEY(i);
    for (int i = 0; i < 5; i++)
        leak |= SHA_DIGEST(i);
    int copy_gone = 1;
    for (int i = 0; i < 20; i++)
        if (vk[i]) copy_gone = 0;
    uart_puts("[VAULT] key and midstate unreadable over the bus, firmware copy erased");
    pass_fail(leak == 0 && (SHA_STATUS & SHA_ST_SECRET) && copy_gone, &fails);
    uint32_t vcode = hotp_hw(0);
    uart_puts("[VAULT] HOTP counter 0 computed from the vault = ");
    uart_putdec_pad(vcode, 6);
    pass_fail(vcode == 755224u, &fails);
    for (int i = 0; i < 64; i++)            // forget the software key used by the tests
        g_key[i] = 0;
    g_keylen = 0;
    for (int i = 0; i < 5; i++)
        g_key_sw.mid_i[i] = g_key_sw.mid_o[i] = 0;

    // ---------- 3b. TRNG self-test ----------
    trng_on();
    int trng_err = trng_ready_check();
    uint32_t r1 = 0, r2 = 0;
    if (!trng_err) trng_err = trng_word(&r1);
    if (!trng_err) trng_err = trng_word(&r2);
    uart_puts("[TRNG] ID ");
    uart_puthex32(TRNG_ID);
    uart_puts(", ");
    trng_print_health();
    uart_puts(", words ");
    uart_puthex32(r1);
    uart_putc(' ');
    uart_puthex32(r2);
    pass_fail(!trng_err && TRNG_ID == 0x54524E47u && r1 != r2, &fails);
    TRNG_CTRL = 0;

    g_status = fails ? 0x0001u : 0x0003u;   // LD1: self-tests passed
    GPIO_LED = g_status;

    // ---------- 4. RTC over I2C ----------
    I2C_PRESCALE = 61;                     // ~400 kHz at 100 MHz
    if (oled_init() == 0)
        uart_puts("[OLED] SSD1306 at I2C 0x3C: alerts on the OLED\n");
    else
        uart_puts("[OLED] no SSD1306 at I2C 0x3C: alerts on the UART only\n");
    g_now = rtc_unix(1);
    if (g_now) {
        g_status |= 0x0004u;               // LD2: RTC answers
        g_shown_T = g_now / 30u;
        uint8_t st = 0;
        rtc_read(0x0F, &st, 1);
        if ((st & 0x80u) || g_now < 1735689600u)   // OSF set, or before 2025
            uart_puts("[RTC]  clock not set: type sync (sends the PC's UTC time) or D<unix>\n");
    } else {
        uart_puts("[RTC]  no DS3231 answer on I2C; use T<unix> over UART after unlocking\n");
    }

    // ---------- 5. locked until the PIN ----------
    // factory PIN (see the README); only its salted hash is kept. Change it with P.
    g_pin_salt = fresh_salt();
    pin_hash(g_pin_salt, 0x1234u, g_pin_hash);
    uart_puts("[PIN] PIN kept only as SHA-1(salt||PIN), salt from the TRNG; PIN fixed in the firmware; wrong PINs raise an alert, wait 5 s, 10 s, 3rd wipes\n");
    show_locked();
    oled_state("LOCKED: ENTER PIN");
    oled_alert("SET PIN ON SW15..SW0", "THEN PRESS BTN0", "", "");
    uart_puts("[PIN] token locked: set the 4-digit PIN on SW15..SW0 and press BTN0\n");

    // ---------- 6. live loop: buttons, RTC refresh, UART commands ----------
    uart_puts("[LIVE] RTC re-read every ");
    uart_putdec(TICK_CYCLES);
    uart_puts(" cycles; code refreshes when the 30 s window changes\n");
    uart_puts("UART> ");
    char line[160];
    int n = 0;
    uint32_t btn_prev = GPIO_BTN;
    uint32_t last_tick = rdcycle();
    for (;;) {
        // take characters from the RX FIFO, but run at most one complete
        // command per pass so the buttons and the RTC refresh are never starved
        int c;
        while ((c = uart_getc_nonblock()) >= 0) {
            if (c == '\n') {
                line[n] = 0;
                if (line[0] == 'K' || line[0] == 'k')
                    uart_puts("K<key hidden>");
                else if ((line[0] == 'P' || line[0] == 'p') && line[1])
                    uart_puts("P<hidden>");
                else
                    uart_puts(line);
                uart_putc('\n');
                if (run_command(line, fails))
                    return 0;
                n = 0;
                uart_puts("UART> ");
                break;
            } else if (c != '\r' && n < (int)sizeof line - 1) {
                line[n++] = (char)c;
            }
        }

        // BTN0: submit the PIN set on the switches (act on the press, not the hold)
        uint32_t btn = GPIO_BTN;
        if ((btn & 1u) && !(btn_prev & 1u))
            pin_submit(GPIO_SW & 0xFFFFu);
        btn_prev = btn;

        // the hardware wipe button (BTN3+BTN2) needs no firmware; we only report it
        if (g_have_key && !vault_has_key()) {
            key_lost("\n[VAULT] key wiped by the BTN3+BTN2 button (hardware)\n", "WIPE BUTTON PRESSED");
        }

        uint32_t cyc = rdcycle();
        if ((g_status & 0x0004u) && cyc - last_tick >= TICK_CYCLES) {
            last_tick = cyc;                     // skip missed ticks, never "catch up"
            uint32_t now = rtc_unix(0);
            if (now) {
                g_now = now;
                if (g_unlocked && now >= g_unlock_until) {
                    lock_now();
                    uart_puts("\n[PIN] unlock time over, locked again\nUART> ");
                }
                if (g_unlocked) {
                    show_countdown(now, g_status | 0x8u);   // LD3: unlocked
                    if (now / 30u != g_shown_T) {           // a new 30-second window: new code
                        g_shown_T = now / 30u;
                        uart_puts("\n");
                        show_totp(now, "RTC rollover");
                        uart_puts("UART> ");
                    }
                } else {
                    g_shown_T = now / 30u;
                }
            }
        }
    }
}
