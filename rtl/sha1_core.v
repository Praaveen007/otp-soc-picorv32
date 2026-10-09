// sha1_core.v -- SHA-1 compression engine with HMAC midstate registers.
//
// One SHA-1 round per clock. A block takes 82 cycles from START to DONE:
//   1 cycle  : load a..e from H0..H4
//   80 cycles: rounds 0..79
//   1 cycle  : H += a..e
//
// The message schedule is a 16-word shift register (W[t+16] is computed from
// W[t+13], W[t+8], W[t+2], W[t]), so only 16 words are stored instead of 80.
//
// Commands are one-cycle strobes and are ignored while busy:
//   cmd_init   : H <- SHA-1 initial value
//   cmd_save_i : inner midstate <- H      (after hashing K' xor ipad)
//   cmd_save_o : outer midstate <- H      (after hashing K' xor opad)
//   cmd_load_i : H <- inner midstate
//   cmd_load_o : H <- outer midstate
//   cmd_start  : compress the 16 words held in the schedule register into H
//   cmd_wipe   : erase H, both midstates and the message words (accepted even while busy)
//
// Message words are written through msg_we/msg_idx/msg_data while idle.
// Word 0 is the first 4 message bytes, big-endian (byte 0 in bits 31:24).

module sha1_core (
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
    output wire [159:0] digest,       // {H0, H1, H2, H3, H4}
    output reg  [31:0]  cycles        // cycles taken by the last block
);
    localparam [31:0] IV0 = 32'h67452301;
    localparam [31:0] IV1 = 32'hEFCDAB89;
    localparam [31:0] IV2 = 32'h98BADCFE;
    localparam [31:0] IV3 = 32'h10325476;
    localparam [31:0] IV4 = 32'hC3D2E1F0;

    reg [31:0]  h0, h1, h2, h3, h4;   // hash state
    reg [31:0]  a, b, c, d, e;        // working variables
    reg [31:0]  w [0:15];             // message schedule window, w[0] = W[t]
    reg [159:0] mid_i, mid_o;         // HMAC inner / outer midstates
    reg [6:0]   t;                    // round counter 0..79
    reg         final_add;            // high for the H += a..e cycle

    // ---- round logic (combinational) ------------------------------------
    wire [31:0] f = (t < 7'd20) ? ((b & c) | (~b & d))          // Ch
                  : (t < 7'd40) ? (b ^ c ^ d)                   // Parity
                  : (t < 7'd60) ? ((b & c) | (b & d) | (c & d)) // Maj
                  :               (b ^ c ^ d);                  // Parity

    wire [31:0] k = (t < 7'd20) ? 32'h5A827999
                  : (t < 7'd40) ? 32'h6ED9EBA1
                  : (t < 7'd60) ? 32'h8F1BBCDC
                  :               32'hCA62C1D6;

    // rotations are plain wiring in hardware
    wire [31:0] a_rotl5  = {a[26:0], a[31:27]};
    wire [31:0] b_rotl30 = {b[1:0],  b[31:2]};
    wire [31:0] temp     = a_rotl5 + f + e + k + w[0];

    wire [31:0] w_mix    = w[13] ^ w[8] ^ w[2] ^ w[0];
    wire [31:0] w_next   = {w_mix[30:0], w_mix[31]};             // ROTL1

    assign digest = {h0, h1, h2, h3, h4};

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
        end else if (cmd_wipe) begin       // key vault erase: nothing secret survives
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
                e <= d;
                d <= c;
                c <= b_rotl30;
                b <= a;
                a <= temp;
                for (i = 0; i < 15; i = i + 1)
                    w[i] <= w[i + 1];
                w[15] <= w_next;
                if (t == 7'd79)
                    final_add <= 1'b1;
                else
                    t <= t + 7'd1;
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
