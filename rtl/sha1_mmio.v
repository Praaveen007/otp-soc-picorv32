// sha1_mmio.v -- memory-mapped register wrapper for sha1_core, with a key vault.
//
// Bus: PicoRV32-style valid/ready. `sel` is mem_valid AND the address decode
// for this slave. The slave answers every access with a one-cycle `ready`,
// so the CPU never hangs, including on unused offsets (they read 0).
//
// Register map (byte offsets from the slave base, 0x3000_0000 in the SoC):
//   0x00        CTRL    W  bit0 START, bit1 INIT, bit2 SAVE_I, bit3 SAVE_O,
//                          bit4 LOAD_I, bit5 LOAD_O, bit6 DERIVE, bit7 WIPE
//                          (write one command at a time)
//   0x04        STATUS  R  bit0 BUSY, bit1 DONE, bit2 KEY_LOADED, bit3 SECRET
//   0x08        CYCLES  R  cycles taken by the last block (82 per block)
//   0x10..0x4C  MSG[i]  W  message word i (0..15), big-endian word value
//   0x50..0x60  DIGEST  R  H0..H4 (reads 0 while SECRET is set)
//   0x80..0xBC  KEY[i]  W  key word i (0..15), WRITE-ONLY: always reads 0
//
// Key vault:
//   The firmware writes the HMAC key into KEY[0..15] (zero-padded to 64 bytes) and
//   writes DERIVE. The block then, by itself, hashes (KEY xor 0x36..) into the inner
//   midstate and (KEY xor 0x5C..) into the outer midstate, clears the KEY and MSG
//   words, and sets KEY_LOADED. From then on the firmware computes HMACs with LOAD_I /
//   LOAD_O exactly as before, but it never sees the key or the midstates:
//     - KEY[i] cannot be read back,
//     - DIGEST reads 0 while SECRET is set: SECRET is set while H holds a midstate
//       (after DERIVE, LOAD_I, LOAD_O) and is cleared when a block finishes or on INIT.
//   WIPE (CTRL bit7) or the `wipe_in` pin (a board button) erases the key words, both
//   midstates, H and the message words in one cycle, and clears KEY_LOADED.
//   SAVE_I / SAVE_O (the old software-midstate path) overwrite the midstates, so they
//   clear KEY_LOADED too.

module sha1_mmio (
    input  wire        clk,
    input  wire        rst,
    input  wire        sel,
    input  wire [3:0]  wstrb,
    input  wire [7:0]  addr,
    input  wire [31:0] wdata,
    output reg  [31:0] rdata,
    output reg         ready,
    input  wire        wipe_in       // one-cycle pulse from the board's wipe button
);
    reg        cmd_start, cmd_init, cmd_save_i, cmd_save_o, cmd_load_i, cmd_load_o, cmd_wipe;
    reg        msg_we;
    reg [3:0]  msg_idx;
    reg [31:0] msg_data;

    wire         busy, done;
    wire [159:0] digest;
    wire [31:0]  cycles;

    sha1_core core (
        .clk        (clk),
        .rst        (rst),
        .cmd_start  (cmd_start),
        .cmd_init   (cmd_init),
        .cmd_save_i (cmd_save_i),
        .cmd_save_o (cmd_save_o),
        .cmd_load_i (cmd_load_i),
        .cmd_load_o (cmd_load_o),
        .cmd_wipe   (cmd_wipe),
        .msg_we     (msg_we),
        .msg_idx    (msg_idx),
        .msg_data   (msg_data),
        .busy       (busy),
        .done       (done),
        .digest     (digest),
        .cycles     (cycles)
    );

    // ---------------- key vault state ----------------
    reg [31:0] key [0:15];          // write-only key words
    reg        key_loaded;          // midstates hold a key derived inside the vault
    reg        secret;              // H holds key-derived state: DIGEST reads 0
    reg        busy_q;

    // DERIVE sequencer: two passes (ipad, then opad), then clear
    localparam [2:0] D_IDLE = 3'd0, D_FILL = 3'd1, D_INIT = 3'd2, D_START = 3'd3,
                     D_WAITB = 3'd4, D_WAITD = 3'd5, D_SAVE = 3'd6, D_CLEAR = 3'd7;
    reg [2:0]  dstate;
    reg        dpad;                // 0 = inner pass (0x36), 1 = outer pass (0x5C)
    reg [3:0]  didx;
    wire [31:0] pad = dpad ? 32'h5C5C5C5C : 32'h36363636;
    wire       deriving = (dstate != D_IDLE);

    wire [5:0] widx = addr[7:2];   // word index inside the 256-byte window
    wire       bus_new   = sel && !ready;
    wire       bus_write = bus_new && (|wstrb);
    wire       bus_wipe  = bus_write && (widx == 6'd0) && wdata[7];
    wire       wipe_now  = bus_wipe || wipe_in;

    integer i;
    always @(posedge clk) begin
        // command strobes last exactly one cycle
        cmd_start  <= 1'b0;
        cmd_init   <= 1'b0;
        cmd_save_i <= 1'b0;
        cmd_save_o <= 1'b0;
        cmd_load_i <= 1'b0;
        cmd_load_o <= 1'b0;
        cmd_wipe   <= 1'b0;
        msg_we     <= 1'b0;
        ready      <= 1'b0;
        busy_q     <= busy;

        if (rst) begin
            rdata      <= 32'd0;
            key_loaded <= 1'b0;
            secret     <= 1'b0;
            dstate     <= D_IDLE;
            dpad       <= 1'b0;
            didx       <= 4'd0;
            for (i = 0; i < 16; i = i + 1) key[i] <= 32'd0;
        end else begin
            // a block that the firmware started has finished: H is now a hash output
            if (busy_q && !busy && !deriving) secret <= 1'b0;

            // ------------------------------ bus side ------------------------------
            if (bus_new) begin
                ready <= 1'b1;
                rdata <= 32'd0;
                if (|wstrb) begin
                    if (widx == 6'd0) begin
                        if (!wdata[7] && !deriving) begin       // (WIPE is handled below)
                            cmd_start  <= wdata[0];
                            cmd_init   <= wdata[1];
                            cmd_save_i <= wdata[2];
                            cmd_save_o <= wdata[3];
                            cmd_load_i <= wdata[4];
                            cmd_load_o <= wdata[5];
                            if (wdata[1])           secret     <= 1'b0;   // H = public IV
                            if (wdata[4] | wdata[5]) secret     <= 1'b1;   // H = a midstate
                            if (wdata[2] | wdata[3]) key_loaded <= 1'b0;   // midstates replaced
                            if (wdata[6]) begin                          // DERIVE
                                dstate     <= D_FILL;
                                dpad       <= 1'b0;
                                didx       <= 4'd0;
                                secret     <= 1'b1;
                                key_loaded <= 1'b0;
                            end
                        end
                    end else if (widx >= 6'd4 && widx <= 6'd19 && !deriving) begin
                        msg_we   <= 1'b1;
                        msg_idx  <= widx[3:0] - 4'd4;   // offsets 0x10..0x4C -> 0..15
                        msg_data <= wdata;
                    end else if (widx >= 6'd32 && widx <= 6'd47 && !deriving) begin
                        key[widx[3:0]] <= wdata;        // offsets 0x80..0xBC -> 0..15
                    end
                end else begin
                    case (widx)
                        6'd1:  rdata <= {28'd0, secret, key_loaded, done, busy | cmd_start | deriving};
                        6'd2:  rdata <= cycles;
                        6'd20: rdata <= secret ? 32'd0 : digest[159:128];
                        6'd21: rdata <= secret ? 32'd0 : digest[127:96];
                        6'd22: rdata <= secret ? 32'd0 : digest[95:64];
                        6'd23: rdata <= secret ? 32'd0 : digest[63:32];
                        6'd24: rdata <= secret ? 32'd0 : digest[31:0];
                        default: rdata <= 32'd0;        // includes KEY[i]: write-only
                    endcase
                end
            end

            // ------------------------------ DERIVE sequencer ----------------------
            case (dstate)
                D_FILL: begin                  // MSG[i] <= KEY[i] xor pad, one word per clock
                    msg_we   <= 1'b1;
                    msg_idx  <= didx;
                    msg_data <= key[didx] ^ pad;
                    didx     <= didx + 4'd1;
                    if (didx == 4'd15) dstate <= D_INIT;
                end
                D_INIT:  begin cmd_init  <= 1'b1; dstate <= D_START; end
                D_START: begin cmd_start <= 1'b1; dstate <= D_WAITB; end
                D_WAITB: if (busy)  dstate <= D_WAITD;
                D_WAITD: if (!busy) dstate <= D_SAVE;
                D_SAVE: begin
                    didx <= 4'd0;
                    if (!dpad) begin cmd_save_i <= 1'b1; dpad <= 1'b1; dstate <= D_FILL; end
                    else       begin cmd_save_o <= 1'b1;               dstate <= D_CLEAR; end
                end
                D_CLEAR: begin                 // erase the key words and the padded key in MSG
                    msg_we    <= 1'b1;
                    msg_idx   <= didx;
                    msg_data  <= 32'd0;
                    key[didx] <= 32'd0;
                    didx      <= didx + 4'd1;
                    if (didx == 4'd15) begin
                        dstate     <= D_IDLE;
                        key_loaded <= 1'b1;    // H still holds the outer midstate: SECRET stays 1
                    end
                end
                default: ;
            endcase

            // ------------------------------ WIPE (wins over everything) ------------
            if (wipe_now) begin
                cmd_wipe   <= 1'b1;
                cmd_start  <= 1'b0;
                msg_we     <= 1'b0;
                dstate     <= D_IDLE;
                key_loaded <= 1'b0;
                secret     <= 1'b0;
                for (i = 0; i < 16; i = i + 1) key[i] <= 32'd0;
            end
        end
    end
endmodule
