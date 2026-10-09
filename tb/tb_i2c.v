// tb_i2c.v -- unit test: our i2c_master talking to the DS3231 model.
// Reads the 7 time registers with a repeated START, reads the temperature,
// writes a register and reads it back, and checks a NACK on a wrong address.
`timescale 1ns/1ps
module tb_i2c;
    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst = 1'b1;

    reg         sel = 1'b0;
    reg  [3:0]  wstrb = 4'd0;
    reg  [7:0]  addr = 8'd0;
    reg  [31:0] wdata = 32'd0;
    wire [31:0] rdata;
    wire        ready;
    wire        scl_o, sda_o;
    tri1        scl, sda;                    // pull-up resistors

    assign scl = scl_o ? 1'bz : 1'b0;        // open-drain drivers
    assign sda = sda_o ? 1'bz : 1'b0;

    i2c_master dut (.clk(clk), .rst(rst), .sel(sel), .wstrb(wstrb), .addr(addr),
                    .wdata(wdata), .rdata(rdata), .ready(ready),
                    .scl_o(scl_o), .sda_o(sda_o), .scl_i(scl), .sda_i(sda));
    ds3231_model rtc (.clk(clk), .scl(scl), .sda(sda));

    localparam PRESCALE = 8'h00, TXDATA = 8'h08, RXDATA = 8'h0C, CMD = 8'h10, STATUS = 8'h14;
    localparam C_START = 32'h01, C_STOP = 32'h02, C_WRITE = 32'h04, C_READ = 32'h08, C_NACK = 32'h10;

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
    task xfer(input [31:0] cmd, input [7:0] tx, output [7:0] rx, output nack);
        reg [31:0] s;
        begin
            bus_write(TXDATA, {24'd0, tx});
            bus_write(CMD, cmd);
            s = 32'h1;
            while (s[0]) bus_read(STATUS, s);
            nack = s[2];
            bus_read(RXDATA, s);
            rx = s[7:0];
        end
    endtask

    reg [7:0] rx, b [0:6];
    reg nack;
    integer i;

    initial begin
`ifndef XILINX_SIMULATOR   // Vivado records its own waveform
        $dumpfile("build/tb_i2c.vcd");
        $dumpvars(0, tb_i2c);
`endif
        repeat (4) @(posedge clk);
        rst <= 1'b0;
        bus_write(PRESCALE, 32'd9);           // fast bus for the unit test

        // read time registers 0x00..0x06: START+0xD0, 0x00, Sr+0xD1, 7 x READ
        xfer(C_START | C_WRITE, 8'hD0, rx, nack);
        if (nack) begin $display("FAIL  no ACK for address 0x68"); errors = errors + 1; end
        xfer(C_WRITE, 8'h00, rx, nack);
        xfer(C_START | C_WRITE, 8'hD1, rx, nack);
        for (i = 0; i < 7; i = i + 1) begin
            xfer(i == 6 ? (C_READ | C_NACK | C_STOP) : C_READ, 8'h00, rx, nack);
            b[i] = rx;
        end
        $display("time regs: %h %h %h %h %h %h %h", b[0], b[1], b[2], b[3], b[4], b[5], b[6]);
        if ({b[0], b[1], b[2], b[4], b[5], b[6]} === 48'h303123130209)
            $display("PASS  read 2009-02-13 23:31:30 from the DS3231 model");
        else begin $display("FAIL  time registers"); errors = errors + 1; end

        // temperature 0x11..0x12
        xfer(C_START | C_WRITE, 8'hD0, rx, nack);
        xfer(C_WRITE, 8'h11, rx, nack);
        xfer(C_START | C_WRITE, 8'hD1, rx, nack);
        xfer(C_READ, 8'h00, rx, nack); b[0] = rx;
        xfer(C_READ | C_NACK | C_STOP, 8'h00, rx, nack); b[1] = rx;
        if (b[0] == 8'h19 && b[1] == 8'h40) $display("PASS  temperature regs %h %h (25.25 C)", b[0], b[1]);
        else begin $display("FAIL  temperature %h %h", b[0], b[1]); errors = errors + 1; end

        // write seconds = 0x45, read back
        xfer(C_START | C_WRITE, 8'hD0, rx, nack);
        xfer(C_WRITE, 8'h00, rx, nack);
        xfer(C_WRITE | C_STOP, 8'h45, rx, nack);
        xfer(C_START | C_WRITE, 8'hD0, rx, nack);
        xfer(C_WRITE, 8'h00, rx, nack);
        xfer(C_START | C_WRITE, 8'hD1, rx, nack);
        xfer(C_READ | C_NACK | C_STOP, 8'h00, rx, nack);
        if (rx == 8'h45) $display("PASS  write + read back seconds = %h", rx);
        else begin $display("FAIL  read back %h", rx); errors = errors + 1; end

        // wrong address must be NACKed
        xfer(C_START | C_WRITE | C_STOP, 8'hA0, rx, nack);
        if (nack) $display("PASS  NACK seen for absent address 0x50");
        else begin $display("FAIL  no NACK for absent device"); errors = errors + 1; end

        if (errors == 0) $display("ALL TESTS PASSED");
        else             $display("%0d TEST(S) FAILED", errors);
        $finish;
    end

    initial begin
        #5_000_000;
        $display("TIMEOUT");
        $finish;
    end
endmodule
