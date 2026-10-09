// tb_crypto_path.v -- simulation of the full cryptographic path, block level:
//   TRNG (trng.v) -> SHA-1 conditioning -> key vault DERIVE -> HMAC-SHA-1 -> HOTP code
// using the same register sequence as the firmware. Self-checking where the answer is
// known in Verilog (vault isolation, wipe); the cryptographic values are written to
// build/crypto_path.txt and re-computed independently by scripts/check_crypto_path.py.
//
// Simulation note: trng.v uses its simulation stand-in for the ring oscillators here
// (a logic simulator cannot run a zero-delay ring); sampling, health tests, the von
// Neumann corrector and the bus registers are the real RTL.
//
// Run (Icarus):  iverilog -g2012 -o build/tb_crypto_path.vvp tb/tb_crypto_path.v rtl/trng.v rtl/sha1_mmio.v rtl/sha1_core.v
//                vvp -N build/tb_crypto_path.vvp
// Run (Vivado):  add the four files as simulation sources, set tb_crypto_path as top, Run Behavioral Simulation.
`timescale 1ns/1ps
module tb_crypto_path;
    reg clk = 1'b0;
    always #5 clk = ~clk;                          // 100 MHz
    reg rst = 1'b1;

    // one bus, two slaves (as in otp_soc.v: TRNG at 0x6..., SHA at 0x4...)
    reg         sel_t = 1'b0, sel_s = 1'b0;
    reg  [3:0]  wstrb = 4'd0;
    reg  [7:0]  addr  = 8'd0;
    reg  [31:0] wdata = 32'd0;
    wire [31:0] rdata_t, rdata_s;
    wire        ready_t, ready_s;
    reg         wipe_in = 1'b0;

    trng_mmio trng_u (.clk(clk), .rst(rst), .sel(sel_t), .wstrb(wstrb), .addr(addr),
                      .wdata(wdata), .rdata(rdata_t), .ready(ready_t));
    sha1_mmio sha_u  (.clk(clk), .rst(rst), .sel(sel_s), .wstrb(wstrb), .addr(addr),
                      .wdata(wdata), .rdata(rdata_s), .ready(ready_s), .wipe_in(wipe_in));

    // register offsets
    localparam T_CTRL = 8'h00, T_STATUS = 8'h04, T_DATA = 8'h08, T_ONES = 8'h0C;
    localparam S_CTRL = 8'h00, S_STATUS = 8'h04, S_CYCLES = 8'h08, S_MSG0 = 8'h10, S_DIG0 = 8'h50, S_KEY0 = 8'h80;
    localparam START = 32'h01, INIT = 32'h02, LOAD_I = 32'h10, LOAD_O = 32'h20, DERIVE = 32'h40;

    // phase marker for the waveform plots: 1 TRNG, 2 conditioning, 3 DERIVE, 4 HMAC, 5 wipe
    reg [3:0] phase = 4'd0;
    integer errors = 0;

    // ---------------- bus tasks (same handshake as PicoRV32: valid, then ready) -------------
    task bus_wr(input which, input [7:0] a, input [31:0] d);   // which: 0 TRNG, 1 SHA
        begin
            @(posedge clk); wstrb <= 4'hF; addr <= a; wdata <= d;
            if (which) sel_s <= 1'b1; else sel_t <= 1'b1;
            @(posedge clk); while (!(which ? ready_s : ready_t)) @(posedge clk);
            sel_s <= 1'b0; sel_t <= 1'b0; wstrb <= 4'h0;
        end
    endtask
    task bus_rd(input which, input [7:0] a, output [31:0] d);
        begin
            @(posedge clk); wstrb <= 4'h0; addr <= a;
            if (which) sel_s <= 1'b1; else sel_t <= 1'b1;
            @(posedge clk); while (!(which ? ready_s : ready_t)) @(posedge clk);
            d = which ? rdata_s : rdata_t;
            sel_s <= 1'b0; sel_t <= 1'b0;
        end
    endtask
    task sha_wait;
        reg [31:0] s;
        begin s = 32'h1; while (s[0]) bus_rd(1, S_STATUS, s); end
    endtask
    task sha_block(input [511:0] blk);
        integer i;
        begin
            for (i = 0; i < 16; i = i + 1) bus_wr(1, S_MSG0 + 4 * i, blk[511 - 32 * i -: 32]);
            bus_wr(1, S_CTRL, START);
            sha_wait;
        end
    endtask
    task sha_digest(output [159:0] h);
        reg [31:0] v; integer i;
        begin
            for (i = 0; i < 5; i = i + 1) begin bus_rd(1, S_DIG0 + 4 * i, v); h[159 - 32 * i -: 32] = v; end
        end
    endtask
    task flag(input [8*60-1:0] name, input ok);
        begin
            if (ok) $display("PASS  %0s", name);
            else begin $display("FAIL  %0s", name); errors = errors + 1; end
        end
    endtask

    // ---------------- the run ----------------
    reg [31:0] pool [0:23];
    reg [31:0] v, st, ones;
    reg [159:0] key, inner, hs, h0;
    reg [767:0] bits;
    reg [7:0]  hb [0:19];
    reg [31:0] p, code, off;
    integer i, fd;
    time t0, t_trng, t_cond, t_derive, t_hmac;
    localparam [31:0] T_COUNTER = 32'd59715943;   // TOTP step for unix 1791478295 (the board run)

    initial begin
`ifndef XILINX_SIMULATOR   // Vivado records its own waveform
        $dumpfile("build/tb_crypto_path.vcd");
        $dumpvars(0, tb_crypto_path);
`endif
        repeat (4) @(posedge clk);
        rst <= 1'b0;

        // 1) TRNG: enable, wait for a full health window, collect 24 words (768 bits)
        phase = 4'd1; t0 = $time;
        bus_wr(0, T_CTRL, 32'h5);                       // EN | CLEAR
        st = 0;
        while (!st[4]) bus_rd(0, T_STATUS, st);         // WIN_VALID: first 1,024-bit window done
        bus_rd(0, T_ONES, ones);
        for (i = 0; i < 24; i = i + 1) begin
            st = 0;
            while (!st[0]) begin
                bus_rd(0, T_STATUS, st);
                if (st[2:1] != 2'b00) begin $display("FAIL  TRNG health test"); errors = errors + 1; end
            end
            bus_rd(0, T_DATA, pool[i]);
        end
        bus_wr(0, T_CTRL, 32'h0);                       // rings off
        t_trng = $time - t0;
        flag("TRNG: health window passed, 24 words collected", st[2:1] == 2'b00);

        // 2) conditioning: K = SHA-1(768 random bits) on the hardware engine
        phase = 4'd2; t0 = $time;
        for (i = 0; i < 24; i = i + 1) bits[767 - 32 * i -: 32] = pool[i];
        bus_wr(1, S_CTRL, INIT);
        sha_block(bits[767:256]);                                           // words 0..15
        sha_block({bits[255:0], 32'h80000000, {6{32'h0}}, 32'h00000300});   // words 16..23, pad, 768 bits
        sha_digest(key);
        t_cond = $time - t0;

        // 3) key vault: write-only KEY registers, DERIVE inside the block
        phase = 4'd3; t0 = $time;
        for (i = 0; i < 16; i = i + 1) bus_wr(1, S_KEY0 + 4 * i, i < 5 ? key[159 - 32 * i -: 32] : 32'h0);
        bus_wr(1, S_CTRL, DERIVE);
        sha_wait;
        t_derive = $time - t0;
        bus_rd(1, S_STATUS, st);
        flag("vault: KEY_LOADED and SECRET after DERIVE", st[3:2] == 2'b11);
        v = 0; for (i = 0; i < 16; i = i + 1) begin bus_rd(1, S_KEY0 + 4 * i, st); v = v | st; end
        flag("vault: all 16 KEY registers read 0", v == 32'h0);
        sha_digest(h0);
        flag("vault: DIGEST reads 0 while it holds a midstate", h0 == 160'h0);

        // 4) HMAC-SHA-1(K, counter) from the midstates, then HOTP truncation
        phase = 4'd4; t0 = $time;
        bus_wr(1, S_CTRL, LOAD_I);
        sha_block({32'h0, T_COUNTER, 32'h80000000, {12{32'h0}}, 32'd576});
        sha_digest(inner);
        bus_wr(1, S_CTRL, LOAD_O);
        sha_block({inner, 32'h80000000, {9{32'h0}}, 32'd672});
        sha_digest(hs);
        t_hmac = $time - t0;
        for (i = 0; i < 20; i = i + 1) hb[i] = hs[159 - 8 * i -: 8];
        off  = hb[19] & 8'h0F;
        p    = {hb[off] & 8'h7F, hb[off + 1], hb[off + 2], hb[off + 3]};
        code = p % 1000000;

        // 5) hardware wipe pin: the same HMAC no longer reproduces the code
        phase = 4'd5;
        @(posedge clk) wipe_in <= 1'b1;
        @(posedge clk) wipe_in <= 1'b0;
        bus_rd(1, S_STATUS, st);
        flag("wipe: KEY_LOADED cleared in hardware", st[2] == 1'b0);
        bus_wr(1, S_CTRL, LOAD_I);
        sha_block({32'h0, T_COUNTER, 32'h80000000, {12{32'h0}}, 32'd576});
        sha_digest(inner);
        bus_wr(1, S_CTRL, LOAD_O);
        sha_block({inner, 32'h80000000, {9{32'h0}}, 32'd672});
        sha_digest(h0);
        flag("wipe: the old key no longer produces the same HMAC", h0 != hs);
        phase = 4'd0;

        // results for the independent Python check (Icarus run; Vivado prints them below)
`ifndef XILINX_SIMULATOR
        fd = $fopen("build/crypto_path.txt", "w");
        $fwrite(fd, "ones %0d\n", ones);
        for (i = 0; i < 24; i = i + 1) $fwrite(fd, "word %0d %08h\n", i, pool[i]);
        $fwrite(fd, "key %h\ncounter %0d\ninner %h\nhs %h\ncode %06d\n", key, T_COUNTER, inner, hs, code);
        $fwrite(fd, "cycles_trng %0d\ncycles_condition %0d\ncycles_derive %0d\ncycles_hmac %0d\n",
                t_trng / 10, t_cond / 10, t_derive / 10, t_hmac / 10);
        $fclose(fd);
`endif
        $write("TRNG  words:");
        for (i = 0; i < 24; i = i + 1) $write(" %08h", pool[i]);
        $write("\n");

        $display("\nTRNG  1s in first 1,024 raw bits: %0d (ideal 512)", ones);
        $display("TRNG  768 bits collected in %0d cycles", t_trng / 10);
        $display("KEY   K = SHA-1(768 bits) = %h   (%0d cycles on the SHA-1 engine)", key, t_cond / 10);
        $display("VAULT DERIVE done in %0d cycles (16 key writes + 2 internal blocks)", t_derive / 10);
        $display("HMAC  HS = %h   (%0d cycles, 2 blocks)", hs, t_hmac / 10);
        $display("HOTP  counter %0d -> offset %0d -> code %06d", T_COUNTER, off, code);
        if (errors == 0) $display("ALL TESTS PASSED");
        else             $display("%0d TEST(S) FAILED", errors);
        $finish;
    end

    initial begin
        #20_000_000;
        $display("TIMEOUT");
        $finish;
    end
endmodule
