// otp_soc_board.v -- board wrapper: maps otp_soc ports to the Boolean XDC names.
// Reset = BTN1 (BTN0 is the PIN submit button). Display is active-low, DP off.
module otp_soc_board (
    input  wire        clk,
    input  wire [15:0] sw,
    output wire [15:0] led,
    input  wire [3:0]  btn,
    output wire [3:0]  D0_a,
    output wire [7:0]  D0_seg,
    output wire [3:0]  D1_a,
    output wire [7:0]  D1_seg,
    input  wire        uart_rx,
    output wire        uart_tx,
    inout  wire        i2c_scl,
    inout  wire        i2c_sda
);
    wire [7:0] an;
    wire [6:0] seg;
    wire       trap, sim_done;

    // Full path: Vivado synthesis does not search the project for $readmemh files.
    // Change it if your bundle is in another folder (forward slashes).
    otp_soc #(
        .BOOTROM("D:/Codex/v3/otp_soc_v4/board_build/bootloader.hex")
    ) soc (
        .clk(clk), .resetn(~btn[1]),
        .uart_tx(uart_tx), .uart_rx(uart_rx),
        .led(led), .sw(sw), .btn(btn),
        .an(an), .seg(seg),
        .i2c_scl(i2c_scl), .i2c_sda(i2c_sda),
        .sim_done(sim_done), .trap(trap)
    );

    assign D0_a   = an[3:0];
    assign D1_a   = an[7:4];
    assign D0_seg = {1'b1, seg};   // DP off (active low)
    assign D1_seg = {1'b1, seg};
endmodule
