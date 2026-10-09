// drivers.c -- UART, 7-segment and I2C/DS3231 drivers (bare metal, polling).
#include "soc.h"

// ---------------- UART ----------------
void uart_putc(char c)
{
    while (UART_STATUS & 1u)        // wait while the transmitter is busy
        ;
    UART_TXDATA = (uint8_t)c;
}

void uart_puts(const char *s)
{
    while (*s)
        uart_putc(*s++);
}

void uart_puthex32(uint32_t v)
{
    static const char hex[] = "0123456789abcdef";
    for (int i = 28; i >= 0; i -= 4)
        uart_putc(hex[(v >> i) & 0xFu]);
}

// decimal printing uses / and %: on RV32I these become libgcc calls
void uart_putdec_pad(uint32_t v, int width)
{
    char buf[11];
    int n = 0;
    do {
        buf[n++] = (char)('0' + v % 10u);
        v /= 10u;
    } while (v);
    while (n < width)
        buf[n++] = '0';
    while (n)
        uart_putc(buf[--n]);
}

void uart_putdec(uint32_t v)
{
    uart_putdec_pad(v, 1);
}

int uart_getc_nonblock(void)
{
    if (UART_STATUS & 2u)
        return (int)(UART_RXDATA & 0xFFu);
    return -1;
}

// read one line (without the newline); returns its length
int uart_getline(char *buf, int max)
{
    int n = 0;
    for (;;) {
        int c = uart_getc_nonblock();
        if (c < 0)
            continue;
        if (c == '\r')
            continue;
        if (c == '\n')
            break;
        if (n < max - 1)
            buf[n++] = (char)c;
    }
    buf[n] = 0;
    return n;
}

// ---------------- 7-segment ----------------
// show a 6-digit code (leading zeros kept), left two digits blank
void seg_show_code(uint32_t code)
{
    uint32_t nib = 0;
    for (int i = 0; i < 6; i++) {
        nib |= (code % 10u) << (4 * i);
        code /= 10u;
    }
    SEG_DIGITS = nib;
    SEG_BLANK  = 0xC0u;
}

// ---------------- I2C + DS3231 ----------------
static int i2c_xfer(uint32_t cmd, uint8_t tx)
{
    I2C_TXDATA = tx;
    I2C_CMD    = cmd;
    while (I2C_STATUS & 1u)
        ;
    return (I2C_STATUS >> 2) & 1u;      // 1 = slave did not ACK
}

// read n registers starting at reg: START, 0xD0, reg, Sr, 0xD1, n x READ
int rtc_read(uint8_t reg, uint8_t *buf, int n)
{
    if (i2c_xfer(I2C_START | I2C_WRITE, 0xD0)) {
        i2c_xfer(I2C_STOP, 0);
        return -1;                      // no DS3231 on the bus
    }
    i2c_xfer(I2C_WRITE, reg);
    if (i2c_xfer(I2C_START | I2C_WRITE, 0xD1)) {
        i2c_xfer(I2C_STOP, 0);
        return -1;
    }
    for (int i = 0; i < n; i++) {
        uint32_t cmd = I2C_READ;
        if (i == n - 1)
            cmd |= I2C_NACK | I2C_STOP;  // NACK the last byte, then STOP
        i2c_xfer(cmd, 0);
        buf[i] = (uint8_t)I2C_RXDATA;
    }
    return 0;
}

// write n registers starting at reg: START, 0xD0, reg, n data bytes, STOP
int rtc_write(uint8_t reg, const uint8_t *buf, int n)
{
    if (i2c_xfer(I2C_START | I2C_WRITE, 0xD0)) {
        i2c_xfer(I2C_STOP, 0);
        return -1;                      // no DS3231 on the bus
    }
    i2c_xfer(I2C_WRITE, reg);
    for (int i = 0; i < n; i++) {
        uint32_t cmd = I2C_WRITE;
        if (i == n - 1)
            cmd |= I2C_STOP;            // STOP after the last byte
        i2c_xfer(cmd, buf[i]);
    }
    return 0;
}


// ---------------- SSD1306 OLED (128x64, I2C 0x3C = write address 0x78) ----------------
// Shares SCL/SDA with the DS3231 (0x68): two slaves on one I2C bus, no new RTL.
// Text only: 8 rows x 21 characters of a 5x7 font (ASCII 0x20..0x5F, upper case).
static const uint8_t font5x7[64 * 5] = {
    0x00, 0x00, 0x00, 0x00, 0x00,   //  
    0x00, 0x00, 0x5F, 0x00, 0x00,   // !
    0x00, 0x07, 0x00, 0x07, 0x00,   // "
    0x14, 0x7F, 0x14, 0x7F, 0x14,   // #
    0x24, 0x2A, 0x7F, 0x2A, 0x12,   // $
    0x23, 0x13, 0x08, 0x64, 0x62,   // %
    0x36, 0x49, 0x55, 0x22, 0x50,   // &
    0x00, 0x05, 0x03, 0x00, 0x00,   // '
    0x00, 0x1C, 0x22, 0x41, 0x00,   // (
    0x00, 0x41, 0x22, 0x1C, 0x00,   // )
    0x08, 0x2A, 0x1C, 0x2A, 0x08,   // *
    0x08, 0x08, 0x3E, 0x08, 0x08,   // +
    0x00, 0x50, 0x30, 0x00, 0x00,   // ,
    0x08, 0x08, 0x08, 0x08, 0x08,   // -
    0x00, 0x60, 0x60, 0x00, 0x00,   // .
    0x20, 0x10, 0x08, 0x04, 0x02,   // /
    0x3E, 0x51, 0x49, 0x45, 0x3E,   // 0
    0x00, 0x42, 0x7F, 0x40, 0x00,   // 1
    0x42, 0x61, 0x51, 0x49, 0x46,   // 2
    0x21, 0x41, 0x45, 0x4B, 0x31,   // 3
    0x18, 0x14, 0x12, 0x7F, 0x10,   // 4
    0x27, 0x45, 0x45, 0x45, 0x39,   // 5
    0x3C, 0x4A, 0x49, 0x49, 0x30,   // 6
    0x01, 0x71, 0x09, 0x05, 0x03,   // 7
    0x36, 0x49, 0x49, 0x49, 0x36,   // 8
    0x06, 0x49, 0x49, 0x29, 0x1E,   // 9
    0x00, 0x36, 0x36, 0x00, 0x00,   // :
    0x00, 0x56, 0x36, 0x00, 0x00,   // ;
    0x08, 0x14, 0x22, 0x41, 0x00,   // <
    0x14, 0x14, 0x14, 0x14, 0x14,   // =
    0x41, 0x22, 0x14, 0x08, 0x00,   // >
    0x02, 0x01, 0x51, 0x09, 0x06,   // ?
    0x32, 0x49, 0x79, 0x41, 0x3E,   // @
    0x7E, 0x11, 0x11, 0x11, 0x7E,   // A
    0x7F, 0x49, 0x49, 0x49, 0x36,   // B
    0x3E, 0x41, 0x41, 0x41, 0x22,   // C
    0x7F, 0x41, 0x41, 0x22, 0x1C,   // D
    0x7F, 0x49, 0x49, 0x49, 0x41,   // E
    0x7F, 0x09, 0x09, 0x01, 0x01,   // F
    0x3E, 0x41, 0x41, 0x51, 0x32,   // G
    0x7F, 0x08, 0x08, 0x08, 0x7F,   // H
    0x00, 0x41, 0x7F, 0x41, 0x00,   // I
    0x20, 0x40, 0x41, 0x3F, 0x01,   // J
    0x7F, 0x08, 0x14, 0x22, 0x41,   // K
    0x7F, 0x40, 0x40, 0x40, 0x40,   // L
    0x7F, 0x02, 0x04, 0x02, 0x7F,   // M
    0x7F, 0x04, 0x08, 0x10, 0x7F,   // N
    0x3E, 0x41, 0x41, 0x41, 0x3E,   // O
    0x7F, 0x09, 0x09, 0x09, 0x06,   // P
    0x3E, 0x41, 0x51, 0x21, 0x5E,   // Q
    0x7F, 0x09, 0x19, 0x29, 0x46,   // R
    0x46, 0x49, 0x49, 0x49, 0x31,   // S
    0x01, 0x01, 0x7F, 0x01, 0x01,   // T
    0x3F, 0x40, 0x40, 0x40, 0x3F,   // U
    0x1F, 0x20, 0x40, 0x20, 0x1F,   // V
    0x7F, 0x20, 0x18, 0x20, 0x7F,   // W
    0x63, 0x14, 0x08, 0x14, 0x63,   // X
    0x03, 0x04, 0x78, 0x04, 0x03,   // Y
    0x61, 0x51, 0x49, 0x45, 0x43,   // Z
    0x00, 0x00, 0x7F, 0x41, 0x41,   // [
    0x02, 0x04, 0x08, 0x10, 0x20,   // backslash
    0x41, 0x41, 0x7F, 0x00, 0x00,   // ]
    0x04, 0x02, 0x01, 0x02, 0x04,   // ^
    0x40, 0x40, 0x40, 0x40, 0x40,   // _
};
static int g_oled_ok;

// one I2C write transaction: 0x78, control byte (0x00 commands, 0x40 data), n bytes
static int oled_begin(uint8_t ctrl)
{
    if (i2c_xfer(I2C_START | I2C_WRITE, 0x78)) {
        i2c_xfer(I2C_STOP, 0);
        return -1;                      // no OLED on the bus
    }
    i2c_xfer(I2C_WRITE, ctrl);
    return 0;
}

static void oled_cmds(const uint8_t *c, int n)
{
    if (oled_begin(0x00))
        return;
    for (int i = 0; i < n; i++)
        i2c_xfer(I2C_WRITE | (i == n - 1 ? I2C_STOP : 0u), c[i]);
}

int oled_init(void)
{
    static const uint8_t init[] = {
        0xAE,             // display off
        0xD5, 0x80,       // clock divide
        0xA8, 0x3F,       // multiplex 64 rows
        0xD3, 0x00,       // no offset
        0x40,             // start line 0
        0x8D, 0x14,       // charge pump on (the module has no external VCC)
        0x20, 0x00,       // horizontal addressing
        0xA1, 0xC8,       // flip so the header pins are at the top
        0xDA, 0x12,       // COM pins for 128x64
        0x81, 0xCF,       // contrast
        0xD9, 0xF1,       // pre-charge
        0xDB, 0x40,       // VCOMH
        0xA4, 0xA6,       // show RAM, normal (not inverted)
        0xAF              // display on
    };
    if (oled_begin(0x00)) {
        g_oled_ok = 0;
        return -1;
    }
    for (unsigned i = 0; i < sizeof init; i++)
        i2c_xfer(I2C_WRITE | (i == sizeof init - 1 ? I2C_STOP : 0u), init[i]);
    g_oled_ok = 1;
    oled_clear();
    return 0;
}

void oled_line(int row, const char *text)
{
    if (!g_oled_ok)
        return;
    const uint8_t win[] = { 0x21, 0, 127, 0x22, (uint8_t)row, (uint8_t)row };
    oled_cmds(win, sizeof win);
    if (oled_begin(0x40))
        return;
    int done = 0;
    for (int col = 0; col < 128; col++) {
        int ch = col / 6, x = col % 6;
        uint8_t b = 0;
        if (ch < 21 && x < 5) {
            char c = done ? ' ' : text[ch];
            if (c == 0) { done = 1; c = ' '; }
            if (c >= 'a' && c <= 'z') c = (char)(c - 32);
            if (c < 0x20 || c > 0x5F) c = '?';
            b = font5x7[(c - 0x20) * 5 + x];
        }
        i2c_xfer(I2C_WRITE | (col == 127 ? I2C_STOP : 0u), b);
    }
}

void oled_clear(void)
{
    for (int r = 0; r < 8; r++)
        oled_line(r, "");
}
