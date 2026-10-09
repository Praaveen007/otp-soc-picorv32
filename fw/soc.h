// soc.h -- register map of the OTP token SoC v4 (must match rtl/otp_soc.v): UART 0x2000_0000, GPIO 0x3000_0000, SHA 0x4000_0000, I2C 0x5000_0000, TRNG 0x6000_0000.
#ifndef SOC_H
#define SOC_H
#include <stdint.h>

#define REG32(addr) (*(volatile uint32_t *)(addr))

// UART: TX layout identical to the kit's uart_tx (data +0x00, status bit0 busy)
#define UART_TXDATA   REG32(0x20000000)
#define UART_STATUS   REG32(0x20000004)   // bit0 TX_BUSY, bit1 RX_VALID, bit2 RX_OVERRUN
#define UART_RXDATA   REG32(0x20000008)

// GPIO + 7-segment
#define GPIO_LED      REG32(0x30000000)
#define GPIO_SW       REG32(0x30000004)
#define GPIO_BTN      REG32(0x30000008)
#define SEG_DIGITS    REG32(0x30000018)   // 8 hex nibbles, digit 0 = rightmost
#define SEG_BLANK     REG32(0x3000001C)   // 1 = digit off

// I2C master
#define I2C_PRESCALE  REG32(0x50000000)
#define I2C_TXDATA    REG32(0x50000008)
#define I2C_RXDATA    REG32(0x5000000C)
#define I2C_CMD       REG32(0x50000010)
#define I2C_STATUS    REG32(0x50000014)   // bit0 BUSY, bit2 RX_NACK
#define I2C_START     0x01u
#define I2C_STOP      0x02u
#define I2C_WRITE     0x04u
#define I2C_READ      0x08u
#define I2C_NACK      0x10u

// TRNG: ring-oscillator true random number generator
#define TRNG_CTRL     REG32(0x60000000)   // bit0 EN, bit1 RAW (no von Neumann), bit2 CLEAR
#define TRNG_STATUS   REG32(0x60000004)   // bit0 READY, bit1 RCT_FAIL, bit2 APT_FAIL, bit3 EN,
                                          // bit4 WIN_VALID, bit5 RINGS (0 = simulation stand-in)
#define TRNG_DATA     REG32(0x60000008)   // 32 random bits; reading clears READY
#define TRNG_ONES     REG32(0x6000000C)   // 1s in the last 1024 raw bits (ideal 512)
#define TRNG_ID       REG32(0x60000010)   // 0x54524E47 "TRNG"
#define TRNG_EN       0x01u
#define TRNG_RAW      0x02u
#define TRNG_CLEAR    0x04u
#define TRNG_ST_READY 0x01u
#define TRNG_ST_FAIL  0x06u
#define TRNG_ST_WIN   0x10u
#define TRNG_ST_RINGS 0x20u

// simulation end marker (same address as the kit testbench)
#define SIM_DONE      REG32(0x70000000)

// SHA-1/HMAC accelerator
#define SHA_CTRL      REG32(0x40000000)
#define SHA_STATUS    REG32(0x40000004)   // bit0 BUSY, bit1 DONE, bit2 KEY_LOADED, bit3 SECRET
#define SHA_CYCLES    REG32(0x40000008)
#define SHA_MSG(i)    REG32(0x40000010 + 4u * (i))
#define SHA_DIGEST(i) REG32(0x40000050 + 4u * (i))   // reads 0 while SECRET
#define SHA_KEY(i)    REG32(0x40000080 + 4u * (i))   // key vault, WRITE-ONLY (i = 0..15)
#define SHA_START     0x01u
#define SHA_INIT      0x02u
#define SHA_SAVE_I    0x04u
#define SHA_SAVE_O    0x08u
#define SHA_LOAD_I    0x10u
#define SHA_LOAD_O    0x20u
#define SHA_DERIVE    0x40u   // key vault: midstates from SHA_KEY(0..15), inside the block
#define SHA_WIPE      0x80u   // key vault: erase key, midstates, H and message words
#define SHA_ST_KEY    0x04u   // STATUS: a vault key is loaded
#define SHA_ST_SECRET 0x08u   // STATUS: DIGEST is hidden (H holds key-derived state)

static inline uint32_t rdcycle(void)
{
    uint32_t c;
    __asm__ volatile ("rdcycle %0" : "=r"(c));
    return c;
}

// drivers.c
void     uart_putc(char c);
void     uart_puts(const char *s);
void     uart_puthex32(uint32_t v);
void     uart_putdec(uint32_t v);
void     uart_putdec_pad(uint32_t v, int width);
int      uart_getc_nonblock(void);
int      uart_getline(char *buf, int max);
void     seg_show_code(uint32_t code);
int      rtc_read(uint8_t reg, uint8_t *buf, int n);
int      rtc_write(uint8_t reg, const uint8_t *buf, int n);
int      oled_init(void);                        // SSD1306 128x64 at I2C 0x3C; 0 = present
void     oled_clear(void);
void     oled_line(int row, const char *text);  // row 0..7, 21 characters, upper case

#endif
