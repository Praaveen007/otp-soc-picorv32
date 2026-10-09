// tb_sha1_mmio.v -- self-checking unit test for sha1_mmio + sha1_core.
// Vectors: FIPS 180 "abc" (1 block), FIPS 180 448-bit message (2 blocks),
// RFC 2202 HMAC-SHA-1 test case 1 (uses the midstate commands), then the key vault:
// DERIVE inside the block, key and midstates unreadable, WIPE by command and by pin.
`timescale 1ns/1ps
module tb_sha1_mmio;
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
    sha1_mmio dut (.clk(clk), .rst(rst), .sel(sel), .wstrb(wstrb),
                   .addr(addr), .wdata(wdata), .rdata(rdata), .ready(ready), .wipe_in(wipe_in));

    localparam CTRL = 8'h00, STATUS = 8'h04, CYCLES = 8'h08, MSG0 = 8'h10, DIG0 = 8'h50;
    localparam START = 32'h01, INIT = 32'h02, SAVE_I = 32'h04, SAVE_O = 32'h08,
               LOAD_I = 32'h10, LOAD_O = 32'h20, DERIVE = 32'h40, WIPE = 32'h80;
    localparam KEY0 = 8'h80;

    integer errors = 0;

    task bus_write(input [7:0] a, input [31:0] d);
        begin
            @(posedge clk); sel <= 1'b1; wstrb <= 4'hF; addr <= a; wdata <= d;
            @(posedge clk); while (!ready) @(posedge clk);
            sel <= 1'b0; wstrb <= 4'h0;
        end
    endtask

    task bus_read(input [7:0] a, output [31:0] d);
        begin
            @(posedge clk); sel <= 1'b1; wstrb <= 4'h0; addr <= a;
            @(posedge clk); while (!ready) @(posedge clk);
            d = rdata; sel <= 1'b0;
        end
    endtask

    task wait_done;
        reg [31:0] s;
        begin
            s = 32'h1;
            while (s[0]) bus_read(STATUS, s);
        end
    endtask

    task write_block(input [511:0] blk);
        integer i;
        begin
            for (i = 0; i < 16; i = i + 1)
                bus_write(MSG0 + 4 * i, blk[511 - 32 * i -: 32]);
        end
    endtask

    task read_digest(output [159:0] h);
        reg [31:0] v;
        integer i;
        begin
            for (i = 0; i < 5; i = i + 1) begin
                bus_read(DIG0 + 4 * i, v);
                h[159 - 32 * i -: 32] = v;
            end
        end
    endtask

    integer vi;
    reg [31:0] st, v32;
    task flag(input [8*56-1:0] name, input ok);
        begin
            if (ok) $display("PASS  %0s", name);
            else begin $display("FAIL  %0s", name); errors = errors + 1; end
        end
    endtask

    task check(input [8*24-1:0] name, input [159:0] got, input [159:0] exp);
        begin
            if (got === exp) $display("PASS  %0s  %h", name, got);
            else begin
                $display("FAIL  %0s  got %h  expected %h", name, got, exp);
                errors = errors + 1;
            end
        end
    endtask

    reg [159:0] h, inner;
    reg [31:0]  cyc;

    initial begin
`ifndef XILINX_SIMULATOR   // Vivado records its own waveform
        $dumpfile("build/tb_sha1_mmio.vcd");
        $dumpvars(0, tb_sha1_mmio);
`endif
        repeat (4) @(posedge clk);
        rst <= 1'b0;

        // 1) SHA-1("abc"), single block
        bus_write(CTRL, INIT);
        write_block({32'h61626380, {14{32'h0}}, 32'h00000018});
        bus_write(CTRL, START);
        wait_done();
        read_digest(h);
        check("SHA-1(\"abc\")", h, 160'ha9993e364706816aba3e25717850c26c9cd0d89d);
        bus_read(CYCLES, cyc);
        if (cyc == 32'd82) $display("PASS  cycles per block = %0d", cyc);
        else begin $display("FAIL  cycles per block = %0d (expected 82)", cyc); errors = errors + 1; end

        // 2) FIPS 180 two-block message (448 bits)
        bus_write(CTRL, INIT);
        write_block({"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq", 64'h8000000000000000});
        bus_write(CTRL, START);
        wait_done();
        write_block({{15{32'h0}}, 32'h000001C0});
        bus_write(CTRL, START);
        wait_done();
        read_digest(h);
        check("SHA-1(448-bit msg)", h, 160'h84983e441c3bd26ebaae4aa1f95129e5e54670f1);

        // 3) RFC 2202 HMAC-SHA-1 case 1: key = 0x0b x 20, data = "Hi There"
        bus_write(CTRL, INIT);                                   // inner midstate
        write_block({{5{32'h3d3d3d3d}}, {11{32'h36363636}}});    // K' xor ipad
        bus_write(CTRL, START);  wait_done();
        bus_write(CTRL, SAVE_I);
        bus_write(CTRL, INIT);                                   // outer midstate
        write_block({{5{32'h57575757}}, {11{32'h5c5c5c5c}}});    // K' xor opad
        bus_write(CTRL, START);  wait_done();
        bus_write(CTRL, SAVE_O);

        bus_write(CTRL, LOAD_I);                                 // inner hash
        write_block({"Hi There", 32'h80000000, {12{32'h0}}, 32'h00000240});
        bus_write(CTRL, START);  wait_done();
        read_digest(inner);
        bus_write(CTRL, LOAD_O);                                 // outer hash
        write_block({inner, 32'h80000000, {9{32'h0}}, 32'h000002A0});
        bus_write(CTRL, START);  wait_done();
        read_digest(h);
        check("HMAC RFC2202 #1", h, 160'hb617318655057264e28bc0b6fb378c8ef146be00);

        // 4) key vault: the block derives the midstates from write-only KEY registers
        for (vi = 0; vi < 16; vi = vi + 1)
            bus_write(KEY0 + 4 * vi, vi < 5 ? 32'h0b0b0b0b : 32'h0);
        bus_write(CTRL, DERIVE);
        wait_done();
        bus_read(STATUS, st);
        flag("vault: KEY_LOADED and SECRET set after DERIVE", st[3:2] == 2'b11);
        read_digest(h);
        flag("vault: DIGEST reads 0 (holds the outer midstate)", h == 160'd0);
        bus_read(KEY0, v32);
        flag("vault: KEY registers read 0 (write-only)", v32 == 32'd0);
        bus_write(CTRL, LOAD_I);
        read_digest(h);
        flag("vault: DIGEST reads 0 after LOAD_I", h == 160'd0);

        // 5) the same RFC 2202 HMAC, now with midstates the firmware never saw
        write_block({"Hi There", 32'h80000000, {12{32'h0}}, 32'h00000240});
        bus_write(CTRL, START);  wait_done();
        read_digest(inner);
        bus_write(CTRL, LOAD_O);
        write_block({inner, 32'h80000000, {9{32'h0}}, 32'h000002A0});
        bus_write(CTRL, START);  wait_done();
        read_digest(h);
        check("HMAC RFC2202 #1 (vault)", h, 160'hb617318655057264e28bc0b6fb378c8ef146be00);

        // 6) WIPE command: key gone, the same HMAC now gives a different answer
        bus_write(CTRL, WIPE);
        bus_read(STATUS, st);
        flag("wipe cmd: KEY_LOADED cleared", st[2] == 1'b0);
        bus_write(CTRL, LOAD_I);
        write_block({"Hi There", 32'h80000000, {12{32'h0}}, 32'h00000240});
        bus_write(CTRL, START);  wait_done();
        read_digest(inner);
        bus_write(CTRL, LOAD_O);
        write_block({inner, 32'h80000000, {9{32'h0}}, 32'h000002A0});
        bus_write(CTRL, START);  wait_done();
        read_digest(h);
        flag("wipe cmd: old key no longer produces the HMAC", h != 160'hb617318655057264e28bc0b6fb378c8ef146be00);

        // 7) wipe pin (board button) during normal use
        for (vi = 0; vi < 16; vi = vi + 1)
            bus_write(KEY0 + 4 * vi, vi < 5 ? 32'h0b0b0b0b : 32'h0);
        bus_write(CTRL, DERIVE);
        wait_done();
        @(posedge clk) wipe_in <= 1'b1;
        @(posedge clk) wipe_in <= 1'b0;
        bus_read(STATUS, st);
        flag("wipe pin: KEY_LOADED cleared", st[2] == 1'b0);

        // 8) the old software path (SAVE_I) also clears KEY_LOADED
        bus_write(CTRL, DERIVE);   wait_done();
        bus_write(CTRL, SAVE_I);
        bus_read(STATUS, st);
        flag("SAVE_I replaces the midstates: KEY_LOADED cleared", st[2] == 1'b0);

        if (errors == 0) $display("ALL TESTS PASSED");
        else             $display("%0d TEST(S) FAILED", errors);
        $finish;
    end

    initial begin
        #2_000_000;
        $display("TIMEOUT");
        $finish;
    end
endmodule
