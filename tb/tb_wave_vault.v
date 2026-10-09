// tb_wave_vault.v -- SHA-1/HMAC key vault for viewing (~7 us): the whole run IS the picture.
//   step 1  write the 20-byte key "12345678901234567890" into the write-only KEY registers
//   step 2  DERIVE: the vault hashes key^ipad and key^opad itself, saves both midstates
//   step 3  HMAC-SHA-1 of the TOTP counter T = floor(59 / 30) = 1 (RFC 6238 test time 59 s)
//   step 4  HOTP truncation -> 287082 (RFC 6238: 94287082, last six digits)
//   step 5  hardware wipe pin
// Pair it with scripts/vivado_waves/wave_vault.tcl. "Zoom Fit" shows all five steps.
`timescale 1ns/1ps
module tb_wave_vault;
    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst = 1'b1;
    reg         sel = 1'b0;
    reg  [3:0]  wstrb = 4'd0;
    reg  [7:0]  addr = 8'd0;
    reg  [31:0] wdata = 32'd0;
    wire [31:0] rdata;
    wire        ready;
    reg         wipe_in = 1'b0;
    reg  [2:0]  step = 3'd0;                     // 1 key, 2 DERIVE, 3 HMAC, 4 code, 5 wipe

    sha1_mmio dut (.clk(clk), .rst(rst), .sel(sel), .wstrb(wstrb), .addr(addr),
                   .wdata(wdata), .rdata(rdata), .ready(ready), .wipe_in(wipe_in));

    localparam CTRL = 8'h00, STATUS = 8'h04, MSG0 = 8'h10, DIG0 = 8'h50, KEY0 = 8'h80;
    localparam START = 32'h01, LOAD_I = 32'h10, LOAD_O = 32'h20, DERIVE = 32'h40;

    task wr(input [7:0] a, input [31:0] d);
        begin
            @(posedge clk); sel <= 1; addr <= a; wstrb <= 4'hF; wdata <= d;
            @(posedge clk); while (!ready) @(posedge clk);
            sel <= 0; wstrb <= 0;
        end
    endtask
    task rd(input [7:0] a, output [31:0] d);
        begin
            @(posedge clk); sel <= 1; addr <= a; wstrb <= 0;
            @(posedge clk); while (!ready) @(posedge clk);
            d = rdata; sel <= 0;
        end
    endtask
    task wait_done;
        reg [31:0] s;
        begin s = 32'h1; while (s[0]) rd(STATUS, s); end
    endtask
    task block(input [511:0] b);
        integer i;
        begin
            for (i = 0; i < 16; i = i + 1) wr(MSG0 + 4 * i, b[511 - 32 * i -: 32]);
            wr(CTRL, START);
            wait_done;
        end
    endtask
    task digest(output [159:0] h);
        reg [31:0] v; integer i;
        begin for (i = 0; i < 5; i = i + 1) begin rd(DIG0 + 4 * i, v); h[159 - 32 * i -: 32] = v; end end
    endtask

    reg [159:0] key = "12345678901234567890";
    reg [159:0] inner, hs;
    reg [31:0]  code, p, off, st;
    reg [7:0]   hb [0:19];
    integer i;
    initial begin
        repeat (4) @(posedge clk);
        rst <= 0;
        step = 3'd1;
        for (i = 0; i < 16; i = i + 1) wr(KEY0 + 4 * i, i < 5 ? key[159 - 32 * i -: 32] : 32'h0);
        step = 3'd2;
        wr(CTRL, DERIVE);
        wait_done;
        step = 3'd3;
        wr(CTRL, LOAD_I);
        block({32'h0, 32'd1, 32'h80000000, {12{32'h0}}, 32'd576});       // counter T = 59 / 30 = 1
        digest(inner);
        wr(CTRL, LOAD_O);
        block({inner, 32'h80000000, {9{32'h0}}, 32'd672});
        digest(hs);
        step = 3'd4;
        for (i = 0; i < 20; i = i + 1) hb[i] = hs[159 - 8 * i -: 8];
        off  = hb[19] & 8'h0F;
        p    = {hb[off] & 8'h7F, hb[off + 1], hb[off + 2], hb[off + 3]};
        code = p % 1000000;
        repeat (30) @(posedge clk);
        step = 3'd5;
        @(posedge clk) wipe_in <= 1;
        @(posedge clk) wipe_in <= 0;
        rd(STATUS, st);
        repeat (30) @(posedge clk);
        $display("HMAC-SHA-1(key, T=1) = %h", hs);
        $display("code = %06d (RFC 6238 test time 59: expected 287082)", code);
        if (code == 287082) $display("PASS  code matches RFC 6238"); else $display("FAIL  code");
        if (st[2] == 1'b0)  $display("PASS  wipe cleared KEY_LOADED"); else $display("FAIL  wipe");
        $finish;
    end
endmodule
