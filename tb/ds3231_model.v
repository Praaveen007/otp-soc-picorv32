// ds3231_model.v -- behavioural model of a DS3231 real-time clock (I2C slave 0x68).
// Simulation only. Oversamples SCL/SDA with the system clock like a real
// FPGA-side slave would, so it also exercises our master's timing.
//
// Registers 0x00..0x12 (BCD time, control, status, temperature).
// Writes: first data byte = register pointer, following bytes = data (auto-increment).
// Reads : bytes from the pointer onward (auto-increment, wraps after 0x12).
//
// Default time 2009-02-13 23:31:30 UTC = Unix 1234567890, one of the
// RFC 6238 TOTP test times. Temperature 25.25 C.
// SEC_CYCLES > 0 makes the clock run: one second every SEC_CYCLES system
// clocks (seconds -> minutes -> hours carry; enough for the demo window).

module ds3231_model #(
    parameter [6:0]   ADDR       = 7'h68,
    parameter integer SEC_CYCLES = 0
) (
    input wire clk,
    inout wire scl,
    inout wire sda
);
    reg [7:0] regs [0:18];
    initial begin
        regs[8'h00] = 8'h30;  // seconds 30
        regs[8'h01] = 8'h31;  // minutes 31
        regs[8'h02] = 8'h23;  // hours 23 (24-hour mode)
        regs[8'h03] = 8'h06;  // day of week
        regs[8'h04] = 8'h13;  // date 13
        regs[8'h05] = 8'h02;  // month 02
        regs[8'h06] = 8'h09;  // year (20)09
        regs[8'h07] = 8'h00; regs[8'h08] = 8'h00; regs[8'h09] = 8'h00; regs[8'h0A] = 8'h00;
        regs[8'h0B] = 8'h00; regs[8'h0C] = 8'h00; regs[8'h0D] = 8'h00;
        regs[8'h0E] = 8'h1C;  // control
        regs[8'h0F] = 8'h00;  // status: OSF = 0, time valid
        regs[8'h10] = 8'h00;  // aging offset
        regs[8'h11] = 8'h19;  // temperature MSB: 25 C
        regs[8'h12] = 8'h40;  // temperature LSB: bits 7:6 = 01 -> 0.25 C
    end

    reg sda_low = 1'b0;
    assign sda = sda_low ? 1'b0 : 1'bz;

    reg scl_d = 1'b1, sda_d = 1'b1;
    wire scl_s = (scl !== 1'b0);    // pulled-up line: z/1 read as 1
    wire sda_s = (sda !== 1'b0);
    always @(posedge clk) begin scl_d <= scl_s; sda_d <= sda_s; end

    wire scl_rise = scl_s & ~scl_d;
    wire scl_fall = ~scl_s & scl_d;
    wire start_c  = scl_s & scl_d & sda_d & ~sda_s;   // SDA falls while SCL high
    wire stop_c   = scl_s & scl_d & ~sda_d & sda_s;   // SDA rises while SCL high

    localparam IDLE = 2'd0, ADR = 2'd1, WR = 2'd2, RD = 2'd3;
    reg [1:0] st = IDLE;
    reg [3:0] bitcnt = 4'd0;
    reg [7:0] sr = 8'd0, txb = 8'd0, ptr = 8'd0;
    reg       first_wr = 1'b0, mack = 1'b0;

    integer nstarts = 0, nbytes_rd = 0, nbytes_wr = 0;

    function [7:0] nextp(input [7:0] p);
        nextp = (p >= 8'h12) ? 8'h00 : p + 8'h01;
    endfunction

    function [7:0] bcd_inc(input [7:0] v);
        bcd_inc = (v[3:0] == 4'd9) ? {v[7:4] + 4'd1, 4'd0} : v + 8'd1;
    endfunction

    // running clock (only when SEC_CYCLES > 0)
    integer sec_cnt = 0;
    always @(posedge clk) begin
        if (SEC_CYCLES > 0) begin
            if (sec_cnt == SEC_CYCLES - 1) begin
                sec_cnt = 0;
                if (regs[0] == 8'h59) begin
                    regs[0] <= 8'h00;
                    if (regs[1] == 8'h59) begin
                        regs[1] <= 8'h00;
                        regs[2] <= (regs[2] == 8'h23) ? 8'h00 : bcd_inc(regs[2]);
                    end else begin
                        regs[1] <= bcd_inc(regs[1]);
                    end
                end else begin
                    regs[0] <= bcd_inc(regs[0]);
                end
            end else begin
                sec_cnt = sec_cnt + 1;
            end
        end
    end

    always @(posedge clk) begin
        if (start_c) begin
            st <= ADR; bitcnt <= 4'd0; sda_low <= 1'b0;
            nstarts = nstarts + 1;
        end else if (stop_c) begin
            st <= IDLE; sda_low <= 1'b0;
        end else if (scl_rise) begin
            case (st)
                ADR, WR: if (bitcnt < 4'd8) begin sr <= {sr[6:0], sda_s}; bitcnt <= bitcnt + 4'd1; end
                RD: begin
                    if (bitcnt < 4'd8)       bitcnt <= bitcnt + 4'd1;          // master samples our bit
                    else if (bitcnt == 4'd8) begin mack <= ~sda_s; bitcnt <= 4'd9; end
                end
                default: ;
            endcase
        end else if (scl_fall) begin
            case (st)
                ADR: begin
                    if (bitcnt == 4'd8) begin
                        if (sr[7:1] == ADDR) begin sda_low <= 1'b1; bitcnt <= 4'd9; end
                        else st <= IDLE;                                 // not us: ignore
                    end else if (bitcnt == 4'd9) begin
                        bitcnt <= 4'd0;
                        if (sr[0]) begin                                 // read
                            st <= RD; txb <= regs[ptr]; sda_low <= ~regs[ptr][7];
                            nbytes_rd = nbytes_rd + 1;
                        end else begin                                   // write
                            st <= WR; first_wr <= 1'b1; sda_low <= 1'b0;
                        end
                    end
                end
                WR: begin
                    if (bitcnt == 4'd8) begin
                        if (first_wr) begin ptr <= sr; first_wr <= 1'b0; end
                        else begin regs[ptr] <= sr; ptr <= nextp(ptr); nbytes_wr = nbytes_wr + 1; end
                        sda_low <= 1'b1; bitcnt <= 4'd9;                 // ACK
                    end else if (bitcnt == 4'd9) begin
                        sda_low <= 1'b0; bitcnt <= 4'd0;
                    end
                end
                RD: begin
                    if (bitcnt < 4'd8)       sda_low <= ~txb[7 - bitcnt[2:0]];   // next data bit
                    else if (bitcnt == 4'd8) sda_low <= 1'b0;                     // release for master ACK
                    else if (bitcnt == 4'd9) begin
                        if (mack) begin                                           // master wants more
                            ptr <= nextp(ptr);
                            txb <= regs[nextp(ptr)];
                            sda_low <= ~regs[nextp(ptr)][7];
                            bitcnt <= 4'd0;
                            nbytes_rd = nbytes_rd + 1;
                        end else begin                                            // NACK: done
                            ptr <= nextp(ptr);
                            sda_low <= 1'b0;
                            st <= IDLE;
                        end
                    end
                end
                default: ;
            endcase
        end
    end
endmodule
