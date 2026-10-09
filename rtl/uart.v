// uart.v -- 8N1 UART with memory-mapped TX and a 64-byte RX FIFO.
//
// TX register layout matches the kit's uart_tx.v as used by the reference
// hello.c (data at +0x00, status bit 0 = busy), so the same uart_putc works.
// RX is our addition for provisioning the key and time from the laptop. The
// FIFO lets the laptop type while the firmware is busy (printing, I2C reads).
//
//   0x00  TXDATA  W  byte to send (ignored while busy)
//         RXDATA  R  same as 0x08 (the mentor's bootloader reads RX at +0x0)
//   0x04  STATUS  R  bit0 TX_BUSY, bit1 RX_VALID (FIFO not empty), bit2 RX_OVERRUN
//   0x08  RXDATA  R  oldest received byte; reading pops it and clears RX_OVERRUN
//
// DIV = f_clk / baud. 868 gives 115200 baud at 100 MHz.

module uart_mmio #(
    parameter integer DIV = 868
) (
    input  wire        clk,
    input  wire        rst,
    input  wire        sel,
    input  wire [3:0]  wstrb,
    input  wire [7:0]  addr,
    input  wire [31:0] wdata,
    output reg  [31:0] rdata,
    output reg         ready,
    output wire        tx,
    input  wire        rx
);
    // ---------------- transmitter ----------------
    reg [9:0]  tx_shift = 10'h3FF;   // {stop, data[7:0], start}, LSB goes out first
    reg [3:0]  tx_bits  = 4'd0;      // bits left to send
    reg [31:0] tx_cnt   = 32'd0;
    wire       tx_busy  = (tx_bits != 4'd0);
    assign tx = tx_shift[0];

    // ---------------- receiver + FIFO -------------------
    reg [2:0]  rx_sync = 3'b111;     // 2-flop synchroniser + previous value
    wire       rx_s    = rx_sync[1];
    reg        rx_active = 1'b0;
    reg [3:0]  rx_bitn = 4'd0;
    reg [31:0] rx_cnt  = 32'd0;
    reg [7:0]  rx_sr   = 8'd0;
    reg        rx_overrun = 1'b0;

    reg [7:0]  fifo [0:63];
    reg [5:0]  wr_ptr = 6'd0, rd_ptr = 6'd0;
    reg [6:0]  count  = 7'd0;
    wire       rx_valid = (count != 7'd0);

    wire do_tx_write = sel && !ready && (|wstrb) && (addr[7:2] == 6'd0);
    wire do_rx_read  = sel && !ready && !(|wstrb) && (addr[7:2] == 6'd2 || addr[7:2] == 6'd0);
    wire pop         = do_rx_read && rx_valid;
    reg  push;                       // a byte finished this cycle (set below)

    always @(posedge clk) begin
        ready <= 1'b0;
        push   = 1'b0;
        if (rst) begin
            tx_shift <= 10'h3FF; tx_bits <= 4'd0; tx_cnt <= 32'd0;
            rx_sync <= 3'b111; rx_active <= 1'b0; rx_overrun <= 1'b0;
            wr_ptr <= 6'd0; rd_ptr <= 6'd0; count <= 7'd0;
            rdata <= 32'd0;
        end else begin
            // bus access
            if (sel && !ready) begin
                ready <= 1'b1;
                case (addr[7:2])
                    6'd1:    rdata <= {29'd0, rx_overrun, rx_valid, tx_busy};
                    6'd0,
                    6'd2:    rdata <= rx_valid ? {24'd0, fifo[rd_ptr]} : 32'd0;   // +0x0 too: mentor bootloader layout
                    default: rdata <= 32'd0;
                endcase
            end

            // TX
            if (do_tx_write && !tx_busy) begin
                tx_shift <= {1'b1, wdata[7:0], 1'b0};
                tx_bits  <= 4'd10;
                tx_cnt   <= DIV - 1;
            end else if (tx_busy) begin
                if (tx_cnt == 0) begin
                    tx_shift <= {1'b1, tx_shift[9:1]};
                    tx_bits  <= tx_bits - 4'd1;
                    tx_cnt   <= DIV - 1;
                end else begin
                    tx_cnt <= tx_cnt - 1;
                end
            end

            // RX: sample each bit in its middle
            rx_sync <= {rx_sync[1:0], rx};
            if (!rx_active) begin
                if (rx_sync[2] && !rx_s) begin       // falling edge = start bit
                    rx_active <= 1'b1;
                    rx_bitn   <= 4'd0;
                    rx_cnt    <= DIV / 2;            // move to the middle of the start bit
                end
            end else if (rx_cnt == 0) begin
                rx_cnt <= DIV - 1;
                if (rx_bitn == 4'd0) begin
                    if (rx_s) rx_active <= 1'b0;     // glitch, not a real start bit
                    else      rx_bitn   <= 4'd1;
                end else if (rx_bitn <= 4'd8) begin
                    rx_sr   <= {rx_s, rx_sr[7:1]};    // LSB first
                    rx_bitn <= rx_bitn + 4'd1;
                end else begin                       // stop bit
                    rx_active <= 1'b0;
                    if (rx_s) push = 1'b1;
                end
            end else begin
                rx_cnt <= rx_cnt - 1;
            end

            // FIFO bookkeeping: push and pop may happen in the same cycle
            if (pop) begin
                rd_ptr     <= rd_ptr + 6'd1;
                rx_overrun <= 1'b0;
            end
            if (push && (count != 7'd64 || pop)) begin
                fifo[wr_ptr] <= rx_sr;
                wr_ptr       <= wr_ptr + 6'd1;
            end else if (push) begin
                rx_overrun <= 1'b1;                  // FIFO full: byte lost
            end
            count <= count + ((push && (count != 7'd64 || pop)) ? 7'd1 : 7'd0) - (pop ? 7'd1 : 7'd0);
        end
    end
endmodule
