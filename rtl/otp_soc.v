// otp_soc.v -- OTP token SoC, v4: fixed PicoRV32 + the mentor's UART bootloader flow
//               + our peripherals.
//
// Boot flow (same as the mentor's picorv32_bootloader):
//   reset -> CPU runs the bootloader in the boot ROM at 0x0 -> it receives
//   app.bin over the UART (4-byte length + bytes), writes it to the app RAM at
//   0x1000_0000 and jumps there. Only the bootloader is baked into the bitstream;
//   new firmware = a new upload, no Vivado run.
//
// Memory map (mentor's map for ROM/RAM/UART/LED, our blocks above it)
//   0x0000_0000  boot ROM, ROM_WORDS x 32 bit (2 KB), preloaded with bootloader.hex
//   0x1000_0000  app RAM, APP_WORDS x 32 bit (32 KB), written by the bootloader
//   0x2000_0000  UART   (+0 TX/RX data, +4 status: bit0 TX busy, bit1 RX valid; +8 RX)
//   0x3000_0000  GPIO + 7-segment (+0 = LED register, as the bootloader expects)
//   0x4000_0000  SHA-1/HMAC accelerator + key vault (custom block 1)
//   0x5000_0000  I2C master for the DS3231 (custom block 2)
//   0x6000_0000  TRNG: ring-oscillator true random number generator (custom block 3)
//   0x7000_0000  simulation "done" register
// Unused addresses still answer (read 0), so the CPU never hangs.

module otp_soc #(
    parameter integer ROM_WORDS    = 512,             // 2 KB boot ROM (mentor's size)
    parameter         BOOTROM      = "bootloader.hex",
    parameter integer APP_WORDS    = 8192,            // 32 KB app RAM (mentor's was 8 KB; our app is ~11 KB)
    parameter integer UART_DIV     = 868,             // 115200 baud at 100 MHz
    parameter integer SCAN_DIV     = 100_000,         // 7-segment: 1 kHz per digit
    parameter integer DEBOUNCE_DIV = 1_000_000        // 10 ms
) (
    input  wire        clk,
    input  wire        resetn,
    output wire        uart_tx,
    input  wire        uart_rx,
    output wire [15:0] led,
    input  wire [15:0] sw,
    input  wire [3:0]  btn,
    output wire [7:0]  an,
    output wire [6:0]  seg,
    inout  wire        i2c_scl,
    inout  wire        i2c_sda,
    output reg         sim_done,
    output wire        trap
);
    wire rst = !resetn;

    // ---------------- CPU (configuration fixed) ----------------
    wire        mem_valid, mem_instr;
    wire        mem_ready;
    wire [31:0] mem_addr, mem_wdata;
    wire [3:0]  mem_wstrb;
    wire [31:0] mem_rdata;

    picorv32 #(
        .ENABLE_COUNTERS     (1),
        .ENABLE_COUNTERS64   (1),
        .ENABLE_REGS_16_31   (1),
        .ENABLE_REGS_DUALPORT(1),
        .LATCHED_MEM_RDATA   (0),
        .TWO_STAGE_SHIFT     (1),
        .BARREL_SHIFTER      (0),
        .TWO_CYCLE_COMPARE   (0),
        .TWO_CYCLE_ALU       (0),
        .COMPRESSED_ISA      (0),
        .CATCH_MISALIGN      (1),
        .CATCH_ILLINSN       (1),
        .ENABLE_PCPI         (0),
        .ENABLE_MUL          (0),
        .ENABLE_FAST_MUL     (0),
        .ENABLE_DIV          (0),
        .ENABLE_IRQ          (0),
        .ENABLE_TRACE        (0),
        .PROGADDR_RESET      (32'h0000_0000)       // boot ROM first, like the mentor's top.v
    ) cpu (
        .clk       (clk),
        .resetn    (resetn),
        .trap      (trap),
        .mem_valid (mem_valid),
        .mem_instr (mem_instr),
        .mem_ready (mem_ready),
        .mem_addr  (mem_addr),
        .mem_wdata (mem_wdata),
        .mem_wstrb (mem_wstrb),
        .mem_rdata (mem_rdata),
        .mem_la_read(), .mem_la_write(), .mem_la_addr(), .mem_la_wdata(), .mem_la_wstrb(),
        .pcpi_valid(), .pcpi_insn(), .pcpi_rs1(), .pcpi_rs2(),
        .pcpi_wr(1'b0), .pcpi_rd(32'd0), .pcpi_wait(1'b0), .pcpi_ready(1'b0),
        .irq(32'd0), .eoi(),
        .trace_valid(), .trace_data()
    );

    // ---------------- address decoder ----------------
    wire rom_hit  = (mem_addr[31:28] == 4'h0) && (mem_addr[27:0] < ROM_WORDS * 4);
    wire app_hit  = (mem_addr[31:28] == 4'h1) && (mem_addr[27:0] < APP_WORDS * 4);
    wire uart_hit = (mem_addr[31:12] == 20'h20000);
    wire gpio_hit = (mem_addr[31:12] == 20'h30000);
    wire sha_hit  = (mem_addr[31:12] == 20'h40000);
    wire i2c_hit  = (mem_addr[31:12] == 20'h50000);
    wire trng_hit = (mem_addr[31:12] == 20'h60000);
    wire done_hit = (mem_addr[31:28] == 4'h7);
    wire none_hit = !(rom_hit | app_hit | uart_hit | gpio_hit | i2c_hit | done_hit | sha_hit | trng_hit);

    // ---------------- boot ROM (BRAM, bootloader preloaded) ----------------
    // Writable, exactly like the mentor's bootrom: the bootloader keeps its stack here.
    (* ram_style = "block" *) reg [31:0] rom [0:ROM_WORDS-1];
    initial $readmemh(BOOTROM, rom);

    // ---------------- app RAM (BRAM, filled over UART at run time) ----------------
    (* ram_style = "block" *) reg [31:0] app [0:APP_WORDS-1];
    integer ii;
    initial for (ii = 0; ii < APP_WORDS; ii = ii + 1) app[ii] = 32'd0;

    // Each memory has its own read register and write port so Vivado maps both to block
    // RAM (a shared read register made it fall back to LUT RAM: 4,400 LUTRAM in v4a).
    reg        mem_ram_ready;
    reg        sel_app_q;
    reg [31:0] rom_rdata, app_rdata;
    wire [31:0] ram_rdata = sel_app_q ? app_rdata : rom_rdata;
    wire [$clog2(ROM_WORDS)-1:0] rom_idx = mem_addr[$clog2(ROM_WORDS)+1:2];
    wire [$clog2(APP_WORDS)-1:0] app_idx = mem_addr[$clog2(APP_WORDS)+1:2];
    wire rom_en = mem_valid && !mem_ram_ready && rom_hit;
    wire app_en = mem_valid && !mem_ram_ready && app_hit;

    always @(posedge clk) begin
        mem_ram_ready <= rom_en | app_en;
        if (rom_en | app_en) sel_app_q <= app_hit;
    end
    always @(posedge clk) if (rom_en) begin
        rom_rdata <= rom[rom_idx];
        if (mem_wstrb[0]) rom[rom_idx][7:0]   <= mem_wdata[7:0];
        if (mem_wstrb[1]) rom[rom_idx][15:8]  <= mem_wdata[15:8];
        if (mem_wstrb[2]) rom[rom_idx][23:16] <= mem_wdata[23:16];
        if (mem_wstrb[3]) rom[rom_idx][31:24] <= mem_wdata[31:24];
    end
    always @(posedge clk) if (app_en) begin
        app_rdata <= app[app_idx];
        if (mem_wstrb[0]) app[app_idx][7:0]   <= mem_wdata[7:0];
        if (mem_wstrb[1]) app[app_idx][15:8]  <= mem_wdata[15:8];
        if (mem_wstrb[2]) app[app_idx][23:16] <= mem_wdata[23:16];
        if (mem_wstrb[3]) app[app_idx][31:24] <= mem_wdata[31:24];
    end
    wire ram_ready = mem_ram_ready;

    // ---------------- "done" + unmapped: always answer ----------------
    reg misc_ready;
    always @(posedge clk) begin
        misc_ready <= 1'b0;
        if (rst) sim_done <= 1'b0;
        else if (mem_valid && (done_hit || none_hit) && !misc_ready) begin
            misc_ready <= 1'b1;
            if (done_hit && |mem_wstrb) sim_done <= 1'b1;
        end
    end

    // ---------------- peripherals ----------------
    wire [31:0] uart_rdata, gpio_rdata, i2c_rdata, sha_rdata, trng_rdata;
    wire        uart_ready, gpio_ready, i2c_ready, sha_ready, trng_ready;

    uart_mmio #(.DIV(UART_DIV)) uart_u (
        .clk(clk), .rst(rst), .sel(mem_valid && uart_hit), .wstrb(mem_wstrb),
        .addr(mem_addr[7:0]), .wdata(mem_wdata), .rdata(uart_rdata), .ready(uart_ready),
        .tx(uart_tx), .rx(uart_rx)
    );

    wire [3:0] btn_state;                     // debounced buttons, for the vault wipe below
    gpio7seg #(.SCAN_DIV(SCAN_DIV), .DEBOUNCE_DIV(DEBOUNCE_DIV)) gpio_u (
        .clk(clk), .rst(rst), .sel(mem_valid && gpio_hit), .wstrb(mem_wstrb),
        .addr(mem_addr[7:0]), .wdata(mem_wdata), .rdata(gpio_rdata), .ready(gpio_ready),
        .led(led), .sw(sw), .btn(btn), .an(an), .seg(seg), .btn_state(btn_state)
    );

    wire scl_o, sda_o;
    assign i2c_scl = scl_o ? 1'bz : 1'b0;    // open drain: drive low or release
    assign i2c_sda = sda_o ? 1'bz : 1'b0;
    i2c_master i2c_u (
        .clk(clk), .rst(rst), .sel(mem_valid && i2c_hit), .wstrb(mem_wstrb),
        .addr(mem_addr[7:0]), .wdata(mem_wdata), .rdata(i2c_rdata), .ready(i2c_ready),
        .scl_o(scl_o), .sda_o(sda_o), .scl_i(i2c_scl), .sda_i(i2c_sda)
    );

    // key-vault wipe: BTN3 and BTN2 pressed together (debounced). Pure hardware, so it
    // works even if the firmware is stuck. One pulse when the pair is first pressed.
    reg        wipe_pair_q;
    wire       wipe_pair = btn_state[3] & btn_state[2];
    always @(posedge clk) wipe_pair_q <= rst ? 1'b0 : wipe_pair;
    wire       wipe_pulse = wipe_pair & ~wipe_pair_q;

    sha1_mmio sha_u (
        .clk(clk), .rst(rst), .sel(mem_valid && sha_hit), .wstrb(mem_wstrb),
        .addr(mem_addr[7:0]), .wdata(mem_wdata), .rdata(sha_rdata), .ready(sha_ready),
        .wipe_in(wipe_pulse)
    );

    // true random numbers for on-chip key generation and challenges
    trng_mmio trng_u (
        .clk(clk), .rst(rst), .sel(mem_valid && trng_hit), .wstrb(mem_wstrb),
        .addr(mem_addr[7:0]), .wdata(mem_wdata), .rdata(trng_rdata), .ready(trng_ready)
    );

    // ---------------- read data return ----------------
    assign mem_ready = ram_ready | misc_ready | uart_ready | gpio_ready | i2c_ready | sha_ready | trng_ready;
    assign mem_rdata = ram_ready  ? ram_rdata  :
                       uart_ready ? uart_rdata :
                       gpio_ready ? gpio_rdata :
                       i2c_ready  ? i2c_rdata  :
                       sha_ready  ? sha_rdata  :
                       trng_ready ? trng_rdata : 32'd0;
endmodule
