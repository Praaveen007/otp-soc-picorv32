// trng.v -- true random number generator for the OTP token SoC (custom block 3).
//
// Entropy source: N_RO free-running ring oscillators of different (odd) lengths,
// built from LUTs. Their edges drift with thermal and supply noise (jitter); the
// XOR of all rings is sampled by the 100 MHz system clock through a 2-flop
// synchroniser. Nobody, including the designer, can predict the sampled bits.
//
//   ring r (r = 0..N_RO-1): 1 NAND (enable) + (2r+2) inverters = 2r+3 stages, odd -> oscillates
//
//   raw bit  : (XOR of rings) sampled every SAMPLE_DIV clocks
//   health   : repetition-count test (RCT) and adaptive-proportion test (APT) on the raw
//              bits, after NIST SP 800-90B section 4.4; failures are sticky until CLEAR
//   corrector: von Neumann (pairs 01 -> 0, 10 -> 1, 00/11 dropped) removes bias
//   output   : 32 corrected bits -> DATA, READY = 1
// The firmware conditions the output further (SHA-1 over 768 bits for a 160-bit key).
//
// Register map (byte offsets; base 0x6000_0000 in the SoC):
//   0x00 CTRL    RW  bit0 EN (rings run), bit1 RAW (bypass von Neumann, for analysis)
//                    write bit2 = 1: CLEAR (fail flags, partial word, READY)
//   0x04 STATUS  R   bit0 READY, bit1 RCT_FAIL, bit2 APT_FAIL, bit3 EN, bit4 WIN_VALID,
//                    bit5 RINGS (1 = real ring oscillators, 0 = simulation stand-in)
//   0x08 DATA    R   32 random bits; reading it clears READY and starts the next word
//   0x0C ONES    R   number of 1s in the last APT_WIN raw bits (ideal APT_WIN / 2)
//   0x10 ID      R   0x54524E47 ("TRNG" in ASCII)
// Bus: same valid/ready slave as the other blocks, one-cycle ready, unused offsets read 0.
//
// Simulation: a ring oscillator is a zero-delay combinational loop, which a logic
// simulator cannot run. When SYNTHESIS is not defined (iverilog, xsim) the rings are
// replaced by a free-running xorshift generator, so the rest of the block (sampling,
// health tests, corrector, registers) is simulated unchanged. Vivado synthesis defines
// SYNTHESIS and builds the real rings from LUT primitives (see the XDC for
// ALLOW_COMBINATORIAL_LOOPS).

module trng_mmio #(
    parameter integer N_RO       = 8,      // rings of 3, 5, 7, ... 17 stages
    parameter integer SAMPLE_DIV = 16,     // raw bit every 16 clocks = 6.25 Mbit/s at 100 MHz
    parameter integer RCT_LIMIT  = 64,     // fail after 64 identical raw bits in a row
    parameter integer APT_WIN    = 1024,   // adaptive-proportion window (raw bits)
    parameter integer APT_LO     = 256,    // fail if the number of 1s in a window is
    parameter integer APT_HI     = 768     //   outside APT_LO .. APT_HI
) (
    input  wire        clk,
    input  wire        rst,
    input  wire        sel,
    input  wire [3:0]  wstrb,
    input  wire [7:0]  addr,
    input  wire [31:0] wdata,
    output reg  [31:0] rdata,
    output reg         ready
);
    reg en, raw_mode;

    // ---------------- entropy source ----------------
    wire [N_RO-1:0] ro_out;
`ifdef SYNTHESIS
    localparam REAL_RINGS = 1'b1;
    genvar r, s;
    generate
        for (r = 0; r < N_RO; r = r + 1) begin : g_ro
            localparam integer L = 2 * r + 3;           // odd number of stages
            (* DONT_TOUCH = "TRUE", ALLOW_COMBINATORIAL_LOOPS = "TRUE" *) wire [L-1:0] ro_w;
            // stage 0: NAND with the enable, so the rings stop (no power) when EN = 0
            (* DONT_TOUCH = "TRUE" *)
            LUT2 #(.INIT(4'b0111)) nand_i (.O(ro_w[0]), .I0(ro_w[L-1]), .I1(en));
            for (s = 1; s < L; s = s + 1) begin : g_inv
                (* DONT_TOUCH = "TRUE" *)
                LUT1 #(.INIT(2'b01)) inv_i (.O(ro_w[s]), .I0(ro_w[s-1]));
            end
            assign ro_out[r] = ro_w[L-1];
        end
    endgenerate
`else
    localparam REAL_RINGS = 1'b0;
    // simulation stand-in for the rings (see the header)
    function [31:0] xorshift32(input [31:0] x);
        reg [31:0] y;
        begin
            y = x ^ (x << 13);
            y = y ^ (y >> 17);
            xorshift32 = y ^ (y << 5);
        end
    endfunction
    reg [31:0] xs = 32'h2545F491;
    always @(posedge clk) xs <= xorshift32(xs);
    assign ro_out = en ? xs[N_RO-1:0] : {N_RO{1'b0}};
`endif

    wire ro_mix = ^ro_out;
    (* ASYNC_REG = "TRUE" *) reg sync1, sync2;
    always @(posedge clk) begin
        sync1 <= ro_mix;
        sync2 <= sync1;
    end

    // ---------------- raw sampling ----------------
    reg [$clog2(SAMPLE_DIV)-1:0] div;
    reg raw_valid, raw_bit;
    always @(posedge clk) begin
        raw_valid <= 1'b0;
        if (rst || !en) begin
            div <= 0;
        end else begin
            div <= div + 1'b1;
            if (div == SAMPLE_DIV - 1) begin
                div       <= 0;
                raw_valid <= 1'b1;
                raw_bit   <= sync2;
            end
        end
    end

    // ---------------- control / status ----------------
    reg        rdy;
    reg [31:0] word, data_out;
    reg [5:0]  nbits;
    reg        rct_fail, apt_fail, win_valid;
    reg [$clog2(RCT_LIMIT+1)-1:0] rct_cnt;
    reg        rct_last;
    reg [$clog2(APT_WIN+1)-1:0]   apt_n, apt_ones, ones_last;
    reg        vn_have;
    reg        vn_first;

    wire wr      = sel && !ready && |wstrb;
    wire rd      = sel && !ready && !(|wstrb);
    wire clear   = wr && addr == 8'h00 && wdata[2];
    wire take    = rd && addr == 8'h08;               // DATA read: hand out the word

    // corrected output bit for this raw sample
    reg  out_valid, out_bit;
    always @(*) begin
        out_valid = 1'b0;
        out_bit   = raw_bit;
        if (raw_valid) begin
            if (raw_mode)                         out_valid = 1'b1;
            else if (vn_have && vn_first != raw_bit) begin
                out_valid = 1'b1;
                out_bit   = vn_first;             // 10 -> 1, 01 -> 0
            end
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            en <= 1'b0; raw_mode <= 1'b0;
            rdy <= 1'b0; word <= 32'd0; data_out <= 32'd0; nbits <= 6'd0;
            rct_fail <= 1'b0; apt_fail <= 1'b0; win_valid <= 1'b0;
            rct_cnt <= 0; rct_last <= 1'b0;
            apt_n <= 0; apt_ones <= 0; ones_last <= 0;
            vn_have <= 1'b0; vn_first <= 1'b0;
        end else begin
            if (wr && addr == 8'h00) begin
                en       <= wdata[0];
                raw_mode <= wdata[1];
            end

            // health tests on every raw bit
            if (raw_valid) begin
                if (raw_bit == rct_last) begin
                    if (rct_cnt == RCT_LIMIT - 1) rct_fail <= 1'b1;
                    else                          rct_cnt  <= rct_cnt + 1'b1;
                end else begin
                    rct_cnt  <= 0;
                    rct_last <= raw_bit;
                end
                if (apt_n == APT_WIN - 1) begin
                    ones_last <= apt_ones + raw_bit;
                    win_valid <= 1'b1;
                    if (apt_ones + raw_bit < APT_LO || apt_ones + raw_bit > APT_HI)
                        apt_fail <= 1'b1;
                    apt_n    <= 0;
                    apt_ones <= 0;
                end else begin
                    apt_n    <= apt_n + 1'b1;
                    apt_ones <= apt_ones + raw_bit;
                end
                // von Neumann pairing
                if (!raw_mode) begin
                    vn_have  <= !vn_have;
                    vn_first <= raw_bit;
                end
            end

            // collect corrected bits; hold the word while READY until it is read
            if (take) begin
                rdy   <= 1'b0;
                nbits <= 6'd0;
            end else if (out_valid && !rdy) begin
                if (nbits == 6'd31) begin
                    data_out <= {word[30:0], out_bit};
                    rdy      <= 1'b1;
                    nbits    <= 6'd0;
                end else begin
                    nbits <= nbits + 1'b1;
                end
                word <= {word[30:0], out_bit};
            end

            if (clear) begin
                rct_fail <= 1'b0; apt_fail <= 1'b0; win_valid <= 1'b0;
                rct_cnt <= 0; apt_n <= 0; apt_ones <= 0;
                rdy <= 1'b0; nbits <= 6'd0; vn_have <= 1'b0;
            end
        end
    end

    // ---------------- bus ----------------
    always @(posedge clk) begin
        ready <= sel && !ready;
        rdata <= 32'd0;
        if (rd) case (addr)
            8'h00: rdata <= {30'd0, raw_mode, en};
            8'h04: rdata <= {26'd0, REAL_RINGS, win_valid, en, apt_fail, rct_fail, rdy};
            8'h08: rdata <= rdy ? data_out : 32'd0;
            8'h0C: rdata <= {{(32 - $clog2(APT_WIN+1)){1'b0}}, ones_last};
            8'h10: rdata <= 32'h54524E47;
            default: rdata <= 32'd0;
        endcase
    end
endmodule
