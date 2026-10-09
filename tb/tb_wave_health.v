// tb_wave_health.v -- TRNG health-test fault injection for viewing (~170 us).
// The source runs normally for 4 us, then is forced stuck at 0. The repetition-count
// test fails after 64 equal raw bits; the adaptive-proportion test fails at the end of
// its 1,024-bit window. "Zoom Fit" in Vivado shows the whole story.
// Pair it with scripts/vivado_waves/wave_health.tcl.
`timescale 1ns/1ps
module tb_wave_health;
    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst = 1'b1;
    reg         sel = 1'b0;
    reg  [3:0]  wstrb = 4'd0;
    reg  [7:0]  addr = 8'd0;
    reg  [31:0] wdata = 32'd0;
    wire [31:0] rdata;
    wire        ready;
    reg         stuck = 1'b0;                   // shows in the waveform when the fault starts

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

    reg [31:0] st;
    initial begin
        repeat (4) @(posedge clk);
        rst <= 0;
        wr(8'h00, 32'h5);                       // EN | CLEAR
        #4000;                                  // 4 us of normal operation
        stuck = 1'b1;
        force dut.sync2 = 1'b0;                 // the noise source dies (stuck at 0)
        @(posedge dut.rct_fail);
        $display("RCT_FAIL at %0.1f us: 64 identical raw bits", $realtime / 1000.0);
        @(posedge dut.apt_fail);
        $display("APT_FAIL at %0.1f us: window of 1,024 raw bits outside 256..768 ones", $realtime / 1000.0);
        repeat (200) @(posedge clk);
        rd(8'h04, st);
        if (st[2:1] == 2'b11) $display("PASS  both health tests flag the stuck source"); else $display("FAIL  health tests");
        $finish;
    end
endmodule
