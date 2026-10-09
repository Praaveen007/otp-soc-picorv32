// i2c_master.v -- byte-level I2C master with memory-mapped registers.
//
//   0x00  PRESCALE  R/W  quarter-bit period - 1:  f_clk / (4 * f_SCL) - 1
//                        (249 -> 100 kHz, 61 -> ~400 kHz at 100 MHz)
//   0x08  TXDATA    W    byte to send (address+R/W or data)
//   0x0C  RXDATA    R    last byte read
//   0x10  CMD       W    bit0 START, bit1 STOP, bit2 WRITE, bit3 READ, bit4 NACK
//                        executed in the order START -> WRITE/READ -> STOP.
//                        NACK: after a READ, answer NACK (last byte) instead of ACK.
//   0x14  STATUS    R    bit0 BUSY, bit2 RX_NACK (slave did not acknowledge the last write)
//
// Open-drain outputs: scl_o / sda_o = 1 means "release" (pull-up makes it high),
// 0 means "drive low". The top level turns them into tri-states:
//     assign scl = scl_o ? 1'bz : 1'b0;
// SCL is checked after release, so a slave may stretch the clock.

module i2c_master (
    input  wire        clk,
    input  wire        rst,
    input  wire        sel,
    input  wire [3:0]  wstrb,
    input  wire [7:0]  addr,
    input  wire [31:0] wdata,
    output reg  [31:0] rdata,
    output reg         ready,
    output reg         scl_o,
    output reg         sda_o,
    input  wire        scl_i,
    input  wire        sda_i
);
    localparam S_IDLE = 2'd0, S_START = 2'd1, S_BIT = 2'd2, S_STOP = 2'd3;

    reg [15:0] prescale;
    reg [7:0]  txdata, rxdata, shreg;
    reg        rx_nack;

    reg [1:0]  state;
    reg [1:0]  phase;          // quarter of the current bit/condition
    reg [3:0]  bitn;           // 0..7 data bits, 8 = ACK bit
    reg        do_start, do_stop, do_write, do_read, do_nack;
    reg [15:0] qcnt;

    // input synchronisers
    reg [1:0] scl_s, sda_s;
    always @(posedge clk) begin
        scl_s <= {scl_s[0], scl_i};
        sda_s <= {sda_s[0], sda_i};
    end
    wire scl_in = scl_s[1];
    wire sda_in = sda_s[1];

    wire busy = (state != S_IDLE);
    wire qtick = (qcnt == 16'd0);

    // phase 1 releases SCL; phase 2 (the action that needs SCL high: START edge,
    // sampling, STOP edge) waits until SCL really is high (clock stretching)
    wire hold = (phase == 2'd2) && (state != S_IDLE) && !scl_in;

    always @(posedge clk) begin
        ready <= 1'b0;
        if (rst) begin
            prescale <= 16'd249;
            state <= S_IDLE; phase <= 2'd0; bitn <= 4'd0;
            scl_o <= 1'b1; sda_o <= 1'b1;
            rx_nack <= 1'b0; rxdata <= 8'd0; txdata <= 8'd0;
            qcnt <= 16'd0; rdata <= 32'd0;
            do_start <= 1'b0; do_stop <= 1'b0; do_write <= 1'b0; do_read <= 1'b0; do_nack <= 1'b0;
        end else begin
            // ---------------- bus interface ----------------
            if (sel && !ready) begin
                ready <= 1'b1;
                rdata <= 32'd0;
                if (|wstrb) begin
                    case (addr[7:2])
                        6'd0: prescale <= wdata[15:0];
                        6'd2: txdata   <= wdata[7:0];
                        6'd4: if (!busy) begin
                                  do_start <= wdata[0];
                                  do_stop  <= wdata[1];
                                  do_write <= wdata[2];
                                  do_read  <= wdata[3];
                                  do_nack  <= wdata[4];
                                  phase    <= 2'd0;
                                  bitn     <= 4'd0;
                                  qcnt     <= prescale;
                                  shreg    <= txdata;
                                  if (wdata[2]) rx_nack <= 1'b0;
                                  if (wdata[0])                state <= S_START;
                                  else if (wdata[2] | wdata[3]) state <= S_BIT;
                                  else if (wdata[1])           state <= S_STOP;
                              end
                        default: ;
                    endcase
                end else begin
                    case (addr[7:2])
                        6'd0:    rdata <= {16'd0, prescale};
                        6'd3:    rdata <= {24'd0, rxdata};
                        6'd5:    rdata <= {29'd0, rx_nack, 1'b0, busy};
                        default: rdata <= 32'd0;
                    endcase
                end
            end

            // ---------------- bit engine ----------------
            if (busy) begin
                if (!qtick) begin
                    qcnt <= qcnt - 16'd1;
                end else if (!hold) begin
                    qcnt <= prescale;
                    case (state)
                        // START (also repeated START): SDA high, SCL high, SDA low, SCL low
                        S_START: begin
                            case (phase)
                                2'd0: sda_o <= 1'b1;
                                2'd1: scl_o <= 1'b1;
                                2'd2: sda_o <= 1'b0;   // SDA falls while SCL is high
                                2'd3: scl_o <= 1'b0;
                            endcase
                            if (phase == 2'd3) begin
                                phase <= 2'd0;
                                if (do_write | do_read) state <= S_BIT;
                                else if (do_stop)       state <= S_STOP;
                                else                    state <= S_IDLE;
                            end else phase <= phase + 2'd1;
                        end

                        // one bit: set SDA while SCL low, release SCL, sample, pull SCL low
                        S_BIT: begin
                            case (phase)
                                2'd0: begin
                                    scl_o <= 1'b0;
                                    if (bitn == 4'd8)  sda_o <= do_read ? do_nack : 1'b1;
                                    else               sda_o <= do_read ? 1'b1 : shreg[7 - bitn[2:0]];
                                end
                                2'd1: scl_o <= 1'b1;
                                2'd2: begin
                                    if (bitn == 4'd8) begin
                                        if (do_write) rx_nack <= sda_in;   // 1 = no ACK from slave
                                    end else if (do_read) begin
                                        shreg[7 - bitn[2:0]] <= sda_in;
                                    end
                                end
                                2'd3: scl_o <= 1'b0;
                            endcase
                            if (phase == 2'd3) begin
                                phase <= 2'd0;
                                if (bitn == 4'd8) begin
                                    if (do_read) rxdata <= shreg;
                                    bitn <= 4'd0;
                                    if (do_stop) state <= S_STOP;
                                    else begin state <= S_IDLE; sda_o <= 1'b1; end
                                end else begin
                                    bitn <= bitn + 4'd1;
                                end
                            end else phase <= phase + 2'd1;
                        end

                        // STOP: SDA low, SCL high, SDA high (rises while SCL is high)
                        S_STOP: begin
                            case (phase)
                                2'd0: begin scl_o <= 1'b0; sda_o <= 1'b0; end
                                2'd1: scl_o <= 1'b1;
                                2'd2: sda_o <= 1'b1;
                                2'd3: ;
                            endcase
                            if (phase == 2'd3) begin
                                phase <= 2'd0;
                                state <= S_IDLE;
                            end else phase <= phase + 2'd1;
                        end

                        default: state <= S_IDLE;
                    endcase
                end
            end
        end
    end
endmodule
