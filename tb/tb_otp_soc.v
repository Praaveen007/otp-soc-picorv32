// tb_otp_soc.v -- full-system simulation of the OTP token SoC.
//
// What it models around the FPGA:
//   * the laptop: decodes the real UART TX waveform into text, and types
//     commands back on UART RX whenever the firmware prints "UART> "
//   * the DS3231 RTC on the I2C bus (open drain, pull-ups)
//   * the board: decodes the multiplexed 7-segment pins back into digits,
//     and reports LED changes
//   * the person holding the token: sets the PIN on the switches, presses BTN0,
//     and presses BTN3+BTN2 to wipe the key
//   * the upload step (v4): after reset the mentor's bootloader waits (LEDs = 0x0001);
//     the testbench sends build/otp.bin exactly like host/upload.py does
//     (4-byte little-endian length, then the bytes) and waits for the 'K' ack.
// The simulation ends when the firmware writes 0x7000_0000.
`timescale 1ns/1ps
module tb_otp_soc;
    localparam integer UART_DIV = 25;             // 4 Mbaud in simulation (868 = 115200 on the board)
    localparam integer BIT_NS   = UART_DIV * 10;  // 100 MHz clock -> 10 ns per cycle

    reg clk = 1'b0;
    always #5 clk = ~clk;                         // 100 MHz
    reg resetn = 1'b0;

    wire        tx;
    reg         rx = 1'b1;
    wire [15:0] led;
    reg  [15:0] sw  = 16'h0000;
    reg  [3:0]  btn = 4'h0;
    wire [7:0]  an;
    wire [6:0]  seg;
    tri1        scl, sda;                         // I2C pull-up resistors
    wire        sim_done, trap;

    otp_soc #(
        .ROM_WORDS(512),
        .BOOTROM("build/bootloader.hex"),
        .APP_WORDS(8192),
        .UART_DIV(UART_DIV),
        .SCAN_DIV(16),
        .DEBOUNCE_DIV(16)
    ) dut (
        .clk(clk), .resetn(resetn),
        .uart_tx(tx), .uart_rx(rx),
        .led(led), .sw(sw), .btn(btn),
        .an(an), .seg(seg),
        .i2c_scl(scl), .i2c_sda(sda),
        .sim_done(sim_done), .trap(trap)
    );

    // the RTC runs fast: 1 simulated second = 100,000 cycles = 1 ms, so a 30 s
    // TOTP window passes in 30 ms of simulation (firmware built with TICK_CYCLES=100000)
    ds3231_model #(.SEC_CYCLES(100_000)) rtc (.clk(clk), .scl(scl), .sda(sda));
    integer seg_changes = 0, code_changes = 0;

    integer uart_log, board_log;
    initial begin
        uart_log  = $fopen("build/uart.log", "w");
        board_log = $fopen("build/board.log", "w");
    end

    // ---------------- laptop side: UART TX decoder ----------------
    reg [47:0] last6 = 48'd0;       // last 6 characters, to spot the prompt
    reg        prompt = 1'b0;
    reg [7:0]  ch;
    integer    i;
    always begin
        @(negedge tx);
        #(BIT_NS / 2);              // middle of the start bit
        for (i = 0; i < 8; i = i + 1) begin
            #(BIT_NS);
            ch[i] = tx;
        end
        #(BIT_NS);                  // stop bit
        $write("%c", ch);
        $fwrite(uart_log, "%c", ch);
        last6 = {last6[39:0], ch};
        if (last6 == "UART> ") prompt = 1'b1;
    end

    // ---------------- laptop side: typed commands on UART RX ----------------
    task send_byte(input [7:0] b);
        integer k;
        begin
            rx = 1'b0; #(BIT_NS);
            for (k = 0; k < 8; k = k + 1) begin rx = b[k]; #(BIT_NS); end
            rx = 1'b1; #(BIT_NS);
        end
    endtask

    task send_line(input string s);
        integer k;
        begin
            for (k = 0; k < s.len(); k = k + 1) send_byte(s[k]);
            send_byte(8'h0A);
        end
    endtask

    // ---------------- upload: what host/upload.py does ----------------
    reg [7:0] img [0:32767];
    integer   img_len = 0, fd, cbyte, u;
    reg       uploaded = 1'b0;
    initial begin
        fd = $fopen("build/otp.bin", "rb");
        if (fd == 0) begin $display("[TB] build/otp.bin missing"); $finish; end
        cbyte = $fgetc(fd);
        while (cbyte != -1) begin img[img_len] = cbyte; img_len = img_len + 1; cbyte = $fgetc(fd); end
        $fclose(fd);
        wait (resetn);
        wait (led == 16'h0001);                 // bootloader: "waiting for an upload"
        $display("[TB] bootloader waiting (LEDs 0x0001); uploading otp.bin, %0d bytes   (t = %0.3f ms)",
                 img_len, $realtime / 1.0e6);
        $fwrite(board_log, "%0.3f ms UPLOAD %0d bytes\n", $realtime / 1.0e6, img_len);
        send_byte(img_len[7:0]);  send_byte(img_len[15:8]);
        send_byte(img_len[23:16]); send_byte(img_len[31:24]);
        for (u = 0; u < img_len; u = u + 1) send_byte(img[u]);
        uploaded = 1'b1;
        $display("[TB] upload sent   (t = %0.3f ms)", $realtime / 1.0e6);
    end

    // The script: '#PINxxxx' = set the switches and press BTN0, '#WIPE' = press BTN3+BTN2,
    // anything else is typed on the UART. Each step waits for the "UART> " prompt.
    localparam integer NSTEP = 32;
    string cmds [0:NSTEP-1];
    integer ncmd = 0;
    initial begin
        cmds[0]  = "#PIN1111";                 // wrong PIN: alert, 2 tries left, 5 s wait
        cmds[1]  = "#PIN1234";                 // owner PIN: unlock, told about 1 failed try
        cmds[2]  = "T59";                      // (sent after the code has rolled over once)
        cmds[3]  = "T1111111109";              // RFC 6238 test times
        cmds[4]  = "T2000000000";
        cmds[5]  = "H0";                       // RFC 4226 counter 0
        cmds[6]  = "R";                        // raw RTC registers
        cmds[7]  = "D1791477877";              // set the RTC (what "sync" sends): 2026-10-08 16:44:37 UTC
        cmds[8]  = "R";                        // read back: the new time, OSF = 0
        cmds[9]  = "K4249542d53617468792d4d616b656174686f6e";   // new key "BIT-Sathy-Makeathon"
        cmds[10] = "T1234567890";              // same time, new key -> new code
        cmds[11] = "N";                        // TRNG: random words + health
        cmds[12] = "G";                        // new key generated on-chip by the TRNG, shown once
        cmds[13] = "T1234567890";              // same time, TRNG key -> another code (checked in Python)
        cmds[14] = "#WIPE";                    // hardware wipe button
        cmds[15] = "T59";                      // refused: no key
        cmds[16] = "K3132333435363738393031323334353637383930";  // refused: after a wipe only Z
        cmds[17] = "z";                        // re-enrol (small letter works too)
        cmds[18] = "#PIN0000";                 // not the owner: alert, 5 s wait
        cmds[19] = "#PIN1234";                 // owner PIN -> new TRNG key + QR, PIN unchanged
        cmds[20] = "#PIN1234";                 // unlock with the same PIN
        cmds[21] = "T59";                      // new key: NOT 287082
        cmds[22] = "P4321";                    // refused: the PIN cannot be changed (echo hidden)
        cmds[23] = "L";                        // lock now
        cmds[24] = "#PIN0000";                 // three wrong PINs: 5 s, 10 s, wipe
        cmds[25] = "#PIN0000";
        cmds[26] = "#PIN0000";
        cmds[27] = "z";                        // a stranger tries to re-enrol ...
        cmds[28] = "#PIN0000";                 // ... three wrong PINs: token blocked
        cmds[29] = "#PIN0000";
        cmds[30] = "#PIN0000";
        cmds[31] = "Q";
    end

    task press(input [3:0] which);
        begin
            #(20 * BIT_NS);
            btn = which;
            #500_000;                           // hold 0.5 ms: longer than any firmware loop pass
            btn = 4'h0;
            #600_000;                           // stay released 0.6 ms: an RTC read over I2C takes
                                                // ~0.25 ms, and the firmware must see the release
        end
    endtask

    task do_step(input string c);
        string hx;
        begin
            $fwrite(board_log, "%0.3f ms TYPED %s\n", $realtime / 1.0e6, c);
            if (c.substr(0, 3) == "#PIN") begin
                hx = c.substr(4, 7);
                sw = hx.atohex();
                $display("\n            [USER] switches = %04h, press BTN0   (t = %0.3f ms)", sw, $realtime / 1.0e6);
                press(4'b0001);
            end else if (c == "#WIPE") begin
                $display("\n            [USER] press BTN3+BTN2 (wipe)   (t = %0.3f ms)", $realtime / 1.0e6);
                press(4'b1100);
            end else begin
                #(20 * BIT_NS);
                send_line(c);
            end
        end
    endtask

    // step 2 waits until the unlocked display has rolled over by itself once, and then for
    // the prompt printed AFTER that rollover (older prompts are dropped, so the script never
    // runs one step ahead of the firmware)
    reg armed2 = 1'b0;
    always @(posedge clk) begin
        if (ncmd == 2 && code_changes >= 2 && !armed2) begin
            armed2 = 1'b1;
            prompt = 1'b0;
        end
        if (prompt && (ncmd != 2 || armed2)) begin
            prompt = 1'b0;
            if (ncmd < NSTEP)                 do_step(cmds[ncmd]);
            ncmd = ncmd + 1;
        end
    end

    // ---------------- board side: 7-segment decoder ----------------
    function [7:0] seg2char(input [6:0] s);   // s = active-high {g,f,e,d,c,b,a}
        case (s)
            7'h3F: seg2char = "0"; 7'h06: seg2char = "1"; 7'h5B: seg2char = "2"; 7'h4F: seg2char = "3";
            7'h66: seg2char = "4"; 7'h6D: seg2char = "5"; 7'h7D: seg2char = "6"; 7'h07: seg2char = "7";
            7'h7F: seg2char = "8"; 7'h6F: seg2char = "9"; 7'h77: seg2char = "A"; 7'h7C: seg2char = "b";
            7'h39: seg2char = "C"; 7'h5E: seg2char = "d"; 7'h79: seg2char = "E"; 7'h71: seg2char = "F";
            default: seg2char = "?";
        endcase
    endfunction

    function is_code(input [63:0] t);   // "  dddddd": a 6-digit code on the display
        integer k;
        begin
            is_code = (t[63:48] == "  ");
            for (k = 0; k < 6; k = k + 1)
                if (t[8*k +: 8] < "0" || t[8*k +: 8] > "9") is_code = 1'b0;
        end
    endfunction
    reg [7:0]  disp [0:7];
    reg [63:0] shown = "        ", scan_str, prev_scan = 64'd0;
    reg [7:0]  an_prev = 8'hFF;
    integer    blank_cnt = 0;
    // all digits off (token locked): no scan reaches digit 0, so detect the blank picture here
    always @(posedge clk) begin
        if (an == 8'hFF) blank_cnt = blank_cnt + 1; else blank_cnt = 0;
        if (blank_cnt == 2000 && shown != "        " && seg_changes > 0) begin
            shown = "        ";
            seg_changes = seg_changes + 1;
            $display("\n            [BOARD 7-SEG] |%s|   (t = %0.3f ms, display off)", shown, $realtime / 1.0e6);
            $fwrite(board_log, "%0.3f ms 7SEG %s\n", $realtime / 1.0e6, shown);
        end
    end
    integer    stable = 0, d;
    initial for (d = 0; d < 8; d = d + 1) disp[d] = " ";   // blanked digits never light up

    always @(posedge clk) begin
        // decode only from the pins: which single digit is enabled (active-low anodes)?
        for (d = 0; d < 8; d = d + 1)
            if (an == ~(8'd1 << d)) disp[d] = seg2char(~seg);
        // each time the scan comes back to digit 0, compare the 8-character picture
        if (an == 8'hFE && an_prev != 8'hFE) begin
            scan_str = {disp[7], disp[6], disp[5], disp[4], disp[3], disp[2], disp[1], disp[0]};
            if (scan_str == prev_scan) stable = stable + 1; else stable = 0;
            prev_scan = scan_str;
            for (d = 0; d < 8; d = d + 1) disp[d] = " ";   // a blanked digit must not keep its old value
            blank_cnt = 0;
            if (stable == 2 && scan_str != shown) begin
                shown = scan_str;
                seg_changes = seg_changes + 1;
                if (is_code(shown)) code_changes = code_changes + 1;
                $display("\n            [BOARD 7-SEG] |%s|   (t = %0.3f ms)", shown, $realtime / 1.0e6);
                $fwrite(board_log, "%0.3f ms 7SEG %s\n", $realtime / 1.0e6, shown);
            end
        end
        an_prev = an;
    end

    // ---------------- I2C activity (each START seen by the RTC model) ----------------
    always @(rtc.nstarts)
        if (rtc.nstarts > 0) $fwrite(board_log, "%0.3f ms I2C START #%0d\n", $realtime / 1.0e6, rtc.nstarts);

    // ---------------- board side: LEDs ----------------
    reg [15:0] led_prev = 16'h0000;
    always @(posedge clk) begin
        if (led != led_prev) begin
            led_prev <= led;
            $fwrite(board_log, "%0.3f ms LED %b\n", $realtime / 1.0e6, led);
        end
    end

    // ---------------- waveform: the first SHA-1 block ("abc") ----------------
    reg dumping = 1'b0, dumped = 1'b0;
    integer after_done = 0;
    initial begin
        $dumpfile("build/sha_block.vcd");
        $dumpvars(0, tb_otp_soc.clk);
        $dumpvars(1, tb_otp_soc.dut);
        $dumpvars(1, tb_otp_soc.dut.sha_u);
        $dumpvars(1, tb_otp_soc.dut.sha_u.core);
        $dumpoff;
    end
    always @(posedge clk) begin
        if (!dumped && !dumping && dut.sha_u.sel) begin
            dumping <= 1'b1;
            $dumpon;
        end
        if (dumping && dut.sha_u.core.done) begin
            after_done = after_done + 1;
            if (after_done == 250) begin    // long enough to see all 5 digest reads
                $dumpoff;
                dumping <= 1'b0;
                dumped  <= 1'b1;
            end
        end
    end

    // ---------------- end conditions ----------------
    initial begin
        repeat (10) @(posedge clk);
        resetn = 1'b1;
    end
    always @(posedge clk) begin
        if (sim_done) begin
            #(2 * BIT_NS);
            $display("\n[TB] firmware wrote 0x7000_0000 -> done at %0.3f ms (%0d cycles), RTC model: %0d STARTs, %0d bytes read",
                     $realtime / 1.0e6, $time / 10, rtc.nstarts, rtc.nbytes_rd);
            $fwrite(board_log, "%0.3f ms DONE\n", $realtime / 1.0e6);
            $fclose(uart_log);
            $fclose(board_log);
            $finish;
        end
        if (trap) begin
            $display("\n[TB] CPU TRAP at %0.3f ms", $realtime / 1.0e6);
            $finish;
        end
    end
    initial begin
        #400_000_000;               // 400 ms safety net
        $display("\n[TB] TIMEOUT");
        $finish;
    end
endmodule
