// tb_trng.v -- unit test of trng_mmio (simulation stand-in for the rings, see trng.v).
// Checks: ID, EN, words arrive, DATA read clears READY, ones in a window near 512,
// RAW mode, and that the health tests catch a stuck source (forced to 0).
`timescale 1ns/1ps
module tb_trng;
    reg clk = 0, rst = 1;
    always #5 clk = ~clk;
    reg         sel = 0;
    reg  [3:0]  wstrb = 0;
    reg  [7:0]  addr = 0;
    reg  [31:0] wdata = 0;
    wire [31:0] rdata;
    wire        ready;
    integer fails = 0;

    trng_mmio dut (.clk(clk), .rst(rst), .sel(sel), .wstrb(wstrb), .addr(addr),
                   .wdata(wdata), .rdata(rdata), .ready(ready));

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
    task check(input [8*80-1:0] name, input ok);
        begin
            $display("%s  %0s", ok ? "PASS" : "FAIL", name);
            if (!ok) fails = fails + 1;
        end
    endtask

    reg [31:0] v, st, w [0:7];
    integer i, j, ones, dup, guard;
    initial begin
`ifndef XILINX_SIMULATOR   // Vivado records its own waveform
        $dumpfile("build/tb_trng.vcd");
        $dumpvars(0, tb_trng);
`endif
        repeat (4) @(posedge clk);
        rst <= 0;
        rd(8'h10, v);  check("ID reads 0x54524E47 (TRNG)", v == 32'h54524E47);
        rd(8'h04, st); check("disabled after reset: not READY, not EN", st[0] == 0 && st[3] == 0);
        wr(8'h00, 32'h1);
        ones = 0;
        for (i = 0; i < 8; i = i + 1) begin
            guard = 0;
            st = 0;
            while (!st[0] && guard < 20000) begin rd(8'h04, st); guard = guard + 1; end
            rd(8'h08, w[i]);
            for (j = 0; j < 32; j = j + 1) ones = ones + w[i][j];
            $display("      word %0d = %08h", i, w[i]);
        end
        check("8 words arrived (READY set each time)", guard < 20000);
        rd(8'h04, st);
        check("DATA read clears READY", st[0] == 0);
        dup = 0;
        for (i = 0; i < 8; i = i + 1) for (j = i + 1; j < 8; j = j + 1) if (w[i] == w[j]) dup = dup + 1;
        check("no two words equal", dup == 0);
        $display("      ones in 256 corrected bits = %0d (ideal 128)", ones);
        check("ones in 256 corrected bits within 96..160", ones >= 96 && ones <= 160);
        // wait for a full 1024-bit health window
        guard = 0; st = 0;
        while (!st[4] && guard < 100000) begin rd(8'h04, st); guard = guard + 1; end
        rd(8'h0C, v);
        $display("      ones in last 1024 raw bits = %0d (ideal 512)", v);
        check("APT window: ones within 448..576, no health failure", v >= 448 && v <= 576 && st[2:1] == 0);
        check("STATUS.RINGS = 0 in simulation (stand-in source)", st[5] == 0);
        // RAW mode
        wr(8'h00, 32'h3 | 32'h4);
        guard = 0; st = 0;
        while (!st[0] && guard < 20000) begin rd(8'h04, st); guard = guard + 1; end
        rd(8'h08, v);
        check("RAW mode delivers words", guard < 20000);
        // stuck source: force the sampled bit to 0
        wr(8'h00, 32'h1 | 32'h4);
        force dut.sync2 = 1'b0;
        repeat (16 * 1100) @(posedge clk);
        rd(8'h04, st);
        check("stuck source -> RCT_FAIL and APT_FAIL", st[1] == 1 && st[2] == 1);
        release dut.sync2;
        wr(8'h00, 32'h1 | 32'h4);
        rd(8'h04, st);
        check("CLEAR resets the fail flags", st[2:1] == 0);
        wr(8'h00, 32'h0);
        rd(8'h04, st);
        check("EN = 0 stops the block", st[3] == 0);
        $display("\n%0s: %0d failure(s)", fails ? "TRNG UNIT TEST FAILED" : "TRNG UNIT TEST PASSED", fails);
        $finish;
    end
endmodule
