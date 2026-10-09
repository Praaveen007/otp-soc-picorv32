// tb_wave_trng.v -- short TRNG run for viewing: the whole simulation IS the picture.
// Enables the TRNG and stops as soon as the first 32-bit random word is READY (~16 us),
// so "Zoom Fit" in Vivado shows raw sampling, von Neumann pairing, nbits counting up
// and READY/DATA. Pair it with scripts/vivado_waves/wave_trng.tcl.
`timescale 1ns/1ps
module tb_wave_trng;
    reg clk = 1'b0;
    always #5 clk = ~clk;                       // 100 MHz
    reg rst = 1'b1;
    reg         sel = 1'b0;
    reg  [3:0]  wstrb = 4'd0;
    reg  [7:0]  addr = 8'd0;
    reg  [31:0] wdata = 32'd0;
    wire [31:0] rdata;
    wire        ready;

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

    reg [31:0] st, word;
    initial begin
        repeat (4) @(posedge clk);
        rst <= 0;
        wr(8'h00, 32'h5);                       // EN | CLEAR: rings on
        @(posedge dut.rdy);                     // first 32 corrected bits collected
        repeat (20) @(posedge clk);
        rd(8'h08, word);                        // CPU reads DATA: READY drops
        repeat (40) @(posedge clk);
        $display("TRNG first random word = %08h at %0.1f us", word, $realtime / 1000.0);
        if (word != 32'h0) $display("PASS  TRNG produced a random word"); else $display("FAIL  no data");
        $finish;
    end
endmodule
