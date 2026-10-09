// gpio7seg.v -- LEDs, switches, buttons and an 8-digit multiplexed 7-segment display.
//
//   0x00  LED     R/W  [15:0] LEDs
//   0x04  SW      R    [15:0] slide switches (synchronised)
//   0x08  BTN     R    [3:0]  push buttons (synchronised + debounced)
//   0x18  DIGITS  R/W  8 hex nibbles, digit 0 = bits [3:0] = rightmost digit
//   0x1C  BLANK   R/W  [7:0] 1 = digit off
//
// btn_state is the debounced button level, for hardware that must react to a
// button without the CPU (the key-vault wipe).
//
// Display outputs are active-low (common-anode style): an[i] = 0 enables
// digit i, seg = {g,f,e,d,c,b,a}, 0 = segment on. Check the Boolean board
// manual for the real polarity and pin map before writing the XDC.

module gpio7seg #(
    parameter integer SCAN_DIV     = 100_000,  // cycles per digit (1 kHz at 100 MHz)
    parameter integer DEBOUNCE_DIV = 1_000_000 // 10 ms at 100 MHz
) (
    input  wire        clk,
    input  wire        rst,
    input  wire        sel,
    input  wire [3:0]  wstrb,
    input  wire [7:0]  addr,
    input  wire [31:0] wdata,
    output reg  [31:0] rdata,
    output reg         ready,
    output reg  [15:0] led,
    input  wire [15:0] sw,
    input  wire [3:0]  btn,
    output reg  [7:0]  an,
    output reg  [6:0]  seg,
    output wire [3:0]  btn_state
);
    reg [31:0] digits;
    reg [7:0]  blank;

    // input synchronisers (two flip-flops each)
    reg [15:0] sw_s1, sw_s2;
    reg [3:0]  btn_s1, btn_s2, btn_db;
    assign btn_state = btn_db;
    reg [31:0] db_cnt;

    always @(posedge clk) begin
        sw_s1  <= sw;  sw_s2  <= sw_s1;
        btn_s1 <= btn; btn_s2 <= btn_s1;
        // debounce: accept the button state only when it has been stable for DEBOUNCE_DIV cycles
        if (btn_s2 == btn_db) db_cnt <= 32'd0;
        else if (db_cnt == DEBOUNCE_DIV - 1) begin btn_db <= btn_s2; db_cnt <= 32'd0; end
        else db_cnt <= db_cnt + 32'd1;
        if (rst) begin btn_db <= 4'd0; db_cnt <= 32'd0; end
    end

    // bus
    always @(posedge clk) begin
        ready <= 1'b0;
        if (rst) begin
            led <= 16'd0; digits <= 32'd0; blank <= 8'hFF; rdata <= 32'd0;
        end else if (sel && !ready) begin
            ready <= 1'b1;
            if (|wstrb) begin
                case (addr[7:2])
                    6'd0: led    <= wdata[15:0];
                    6'd6: digits <= wdata;
                    6'd7: blank  <= wdata[7:0];
                    default: ;
                endcase
                rdata <= 32'd0;
            end else begin
                case (addr[7:2])
                    6'd0:    rdata <= {16'd0, led};
                    6'd1:    rdata <= {16'd0, sw_s2};
                    6'd2:    rdata <= {28'd0, btn_db};
                    6'd6:    rdata <= digits;
                    6'd7:    rdata <= {24'd0, blank};
                    default: rdata <= 32'd0;
                endcase
            end
        end
    end

    // display multiplexing: one digit at a time, fast enough to look steady
    reg [31:0] scan_cnt;
    reg [2:0]  scan_idx;
    wire [3:0] nibble = digits[scan_idx*4 +: 4];

    function [6:0] hex7;   // active-high {g,f,e,d,c,b,a}
        input [3:0] v;
        case (v)
            4'h0: hex7 = 7'h3F; 4'h1: hex7 = 7'h06; 4'h2: hex7 = 7'h5B; 4'h3: hex7 = 7'h4F;
            4'h4: hex7 = 7'h66; 4'h5: hex7 = 7'h6D; 4'h6: hex7 = 7'h7D; 4'h7: hex7 = 7'h07;
            4'h8: hex7 = 7'h7F; 4'h9: hex7 = 7'h6F; 4'hA: hex7 = 7'h77; 4'hB: hex7 = 7'h7C;
            4'hC: hex7 = 7'h39; 4'hD: hex7 = 7'h5E; 4'hE: hex7 = 7'h79; default: hex7 = 7'h71;
        endcase
    endfunction

    always @(posedge clk) begin
        if (rst) begin
            scan_cnt <= 32'd0; scan_idx <= 3'd0; an <= 8'hFF; seg <= 7'h7F;
        end else begin
            if (scan_cnt == SCAN_DIV - 1) begin
                scan_cnt <= 32'd0;
                scan_idx <= scan_idx + 3'd1;
            end else begin
                scan_cnt <= scan_cnt + 32'd1;
            end
            an  <= blank[scan_idx] ? 8'hFF : ~(8'd1 << scan_idx);
            seg <= ~hex7(nibble);
        end
    end
endmodule
