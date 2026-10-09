// sha1_core_unrolled.v -- SHA-1 compression engine, R rounds per clock (design-space study).
//
// Same ports, commands, midstates and wipe as sha1_core.v, so it is a drop-in
// replacement. ROUNDS_PER_CLK = R chains R copies of the round logic in one clock:
//
//   R = 1 : 1 + 80 + 1 = 82 cycles per block   (identical behaviour to sha1_core.v)
//   R = 2 : 1 + 40 + 1 = 42 cycles per block
//   R = 4 : 1 + 20 + 1 = 22 cycles per block
//
// R must divide 20, so all R rounds of one clock fall in the same 20-round stage
// (same f function and K constant); 1, 2, 4 and 5 are valid.
//
// Message schedule: the 16-word window is extended by R new words per clock,
//   W[t+16+j] = ROTL1( W[t+13+j] ^ W[t+8+j] ^ W[t+2+j] ^ W[t+j] ),  j = 0 .. R-1
// (for j >= 3 the term W[t+13+j] is itself one of the new words: the chain handles it),
// and then the window slides by R.
//
// The board design keeps sha1_core.v (R = 1). This file exists to measure the
// area / speed trade-off (scripts/sha1_dse.sh, scripts/sha1_dse_vivado.tcl).

module sha1_core_unrolled #(
    parameter integer ROUNDS_PER_CLK = 2
) (
    input  wire         clk,
    input  wire         rst,          // synchronous, active-high

    input  wire         cmd_start,
    input  wire         cmd_init,
    input  wire         cmd_save_i,
    input  wire         cmd_save_o,
    input  wire         cmd_load_i,
    input  wire         cmd_load_o,
    input  wire         cmd_wipe,

    input  wire         msg_we,
    input  wire [3:0]   msg_idx,
    input  wire [31:0]  msg_data,

    output reg          busy,
    output reg          done,
    output wire [159:0] digest,
    output reg  [31:0]  cycles
);
    localparam integer R = ROUNDS_PER_CLK;
    localparam [31:0] IV0 = 32'h67452301;
    localparam [31:0] IV1 = 32'hEFCDAB89;
    localparam [31:0] IV2 = 32'h98BADCFE;
    localparam [31:0] IV3 = 32'h10325476;
    localparam [31:0] IV4 = 32'hC3D2E1F0;

    reg [31:0]  h0, h1, h2, h3, h4;
    reg [31:0]  a, b, c, d, e;
    reg [31:0]  w [0:15];
    reg [159:0] mid_i, mid_o;
    reg [6:0]   t;                    // first round of this clock: 0, R, 2R, ...
    reg         final_add;

    assign digest = {h0, h1, h2, h3, h4};

    // ---- R rounds of combinational logic, chained ---------------------------
    reg [31:0] ext [0:15+R];          // schedule window + R new words
    reg [31:0] xa, xb, xc, xd, xe;    // working variables after each round
    reg [31:0] f, k, temp, mix;
    integer j;
    always @(*) begin
        for (j = 0; j < 16; j = j + 1)
            ext[j] = w[j];
        for (j = 0; j < R; j = j + 1) begin
            mix        = ext[13 + j] ^ ext[8 + j] ^ ext[2 + j] ^ ext[j];
            ext[16 + j] = {mix[30:0], mix[31]};                  // ROTL1
        end
        // R divides 20, so every round of this clock is in the stage of round t
        if      (t < 7'd20) k = 32'h5A827999;
        else if (t < 7'd40) k = 32'h6ED9EBA1;
        else if (t < 7'd60) k = 32'h8F1BBCDC;
        else                k = 32'hCA62C1D6;
        xa = a; xb = b; xc = c; xd = d; xe = e;
        for (j = 0; j < R; j = j + 1) begin
            if      (t < 7'd20) f = (xb & xc) | (~xb & xd);             // Ch
            else if (t < 7'd40) f = xb ^ xc ^ xd;                       // Parity
            else if (t < 7'd60) f = (xb & xc) | (xb & xd) | (xc & xd);  // Maj
            else                f = xb ^ xc ^ xd;                       // Parity
            temp = {xa[26:0], xa[31:27]} + f + xe + k + ext[j];
            xe = xd;
            xd = xc;
            xc = {xb[1:0], xb[31:2]};                                   // ROTL30
            xb = xa;
            xa = temp;
        end
    end

    // ---- state ---------------------------------------------------------------
    integer i;
    always @(posedge clk) begin
        if (rst) begin
            busy      <= 1'b0;
            done      <= 1'b0;
            final_add <= 1'b0;
            t         <= 7'd0;
            cycles    <= 32'd0;
            {h0, h1, h2, h3, h4} <= {IV0, IV1, IV2, IV3, IV4};
            mid_i     <= 160'd0;
            mid_o     <= 160'd0;
        end else if (cmd_wipe) begin
            busy      <= 1'b0;
            done      <= 1'b0;
            final_add <= 1'b0;
            t         <= 7'd0;
            {h0, h1, h2, h3, h4} <= {IV0, IV1, IV2, IV3, IV4};
            {a, b, c, d, e} <= 160'd0;
            mid_i     <= 160'd0;
            mid_o     <= 160'd0;
            for (i = 0; i < 16; i = i + 1)
                w[i] <= 32'd0;
        end else if (busy) begin
            cycles <= cycles + 32'd1;
            if (final_add) begin
                h0 <= h0 + a;
                h1 <= h1 + b;
                h2 <= h2 + c;
                h3 <= h3 + d;
                h4 <= h4 + e;
                final_add <= 1'b0;
                busy      <= 1'b0;
                done      <= 1'b1;
            end else begin
                a <= xa; b <= xb; c <= xc; d <= xd; e <= xe;
                for (i = 0; i < 16; i = i + 1)
                    w[i] <= ext[i + R];
                if (t == 7'd80 - R)
                    final_add <= 1'b1;
                else
                    t <= t + R;
            end
        end else begin
            if (msg_we)
                w[msg_idx] <= msg_data;
            if (cmd_init)
                {h0, h1, h2, h3, h4} <= {IV0, IV1, IV2, IV3, IV4};
            else if (cmd_load_i)
                {h0, h1, h2, h3, h4} <= mid_i;
            else if (cmd_load_o)
                {h0, h1, h2, h3, h4} <= mid_o;
            if (cmd_save_i) mid_i <= {h0, h1, h2, h3, h4};
            if (cmd_save_o) mid_o <= {h0, h1, h2, h3, h4};
            if (cmd_start) begin
                a      <= h0;
                b      <= h1;
                c      <= h2;
                d      <= h3;
                e      <= h4;
                t      <= 7'd0;
                busy   <= 1'b1;
                done   <= 1'b0;
                cycles <= 32'd1;
            end
        end
    end
endmodule
