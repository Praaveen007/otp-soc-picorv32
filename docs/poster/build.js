// A3 landscape poster, BIT-poster style: logo block, condensed uppercase title,
// navy pill headers with outline-icon badges, framed panels, navy line icons.
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const tb = require("react-icons/tb");
const path = require("path");

const DIR = __dirname;
const NAVY = "123A63", BLUE = "1F5FAE", INK = "1B2A33", MUTED = "4F5F69", PANEL = "F3F7FC", LINE = "123A63";
const HEAD = "Oswald", BODY = "Arial";
const W = 16.54, H = 11.69;

const cache = {};
async function icon(name, color = NAVY) {
  const k = name + color;
  if (cache[k]) return cache[k];
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(tb[name], { color: "#" + color, size: 256, strokeWidth: 1.6 }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return (cache[k] = "image/png;base64," + buf.toString("base64"));
}

(async () => {
  const pres = new pptxgen();
  pres.defineLayout({ name: "A3L", width: W, height: H });
  pres.layout = "A3L";
  pres.title = "Hardware OTP Token on a PicoRV32 RISC-V SoC";
  pres.author = "Praaveen Hari G S";
  const s = pres.addSlide();
  s.background = { color: "FFFFFF" };

  const T = (text, o) => s.addText(text, { isTextBox: true, fontFace: BODY, color: INK, margin: 0, ...o });
  const img = (file, x, y, w, h, o = {}) => s.addImage({ path: path.join(DIR, file), x, y, w, h, ...o });
  const box = (x, y, w, h, o = {}) => s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: "FFFFFF" }, line: { color: "B8C7D6", width: 0.75 }, ...o });

  // panel with a pill header sitting on its top edge, badge with an outline icon on the left
  async function panel(title, iconName, x, y, w, h) {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.06, fill: { color: PANEL }, line: { color: LINE, width: 1.25 }, objectName: "panel " + title });
    const pw = Math.min(w - 0.5, 0.42 + title.length * 0.135 + 0.5), px = x + (w - pw) / 2 + 0.12, py = y - 0.22;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: px, y: py, w: pw, h: 0.44, rectRadius: 0.22, fill: { color: NAVY }, line: { color: NAVY }, objectName: "header " + title });
    T(title.toUpperCase(), { x: px + 0.3, y: py, w: pw - 0.36, h: 0.44, fontFace: HEAD, fontSize: 15, bold: true, color: "FFFFFF", align: "center", valign: "middle", charSpacing: 1 });
    s.addShape(pres.shapes.OVAL, { x: px - 0.26, y: py - 0.06, w: 0.56, h: 0.56, fill: { color: "FFFFFF" }, line: { color: NAVY, width: 2 } });
    s.addImage({ data: await icon(iconName), x: px - 0.15, y: py + 0.05, w: 0.34, h: 0.34 });
  }
  const bullets = (items, o) => T(items.map((t, i) => ({ text: t, options: { bullet: { indent: 12 }, breakLine: i < items.length - 1 } })),
    { fontSize: 11.5, paraSpaceAfter: 4, valign: "top", lineSpacingMultiple: 1.05, ...o });
  async function iconRow(iconName, title, desc, x, y, w, ih = 0.3) {
    s.addImage({ data: await icon(iconName, BLUE), x, y: y + 0.02, w: ih, h: ih });
    T([{ text: title, options: { bold: true, color: NAVY, breakLine: !!desc } }].concat(desc ? [{ text: desc, options: { color: MUTED, fontSize: 10.5 } }] : []),
      { x: x + ih + 0.12, y, w: w - ih - 0.12, h: 0.5, fontSize: 11.5, valign: "top" });
  }

  // outer frame
  s.addShape(pres.shapes.RECTANGLE, { x: 0.18, y: 0.18, w: W - 0.36, h: H - 0.36, fill: { type: "none" }, line: { color: NAVY, width: 2.25 }, objectName: "frame" });

  // ---------------------------------------------------------------- header
  s.addShape(pres.shapes.RECTANGLE, { x: 0.38, y: 0.36, w: 4.95, h: 1.36, fill: { color: "F7F9FB" }, line: { color: "9AA9B5", width: 1, dashType: "dash" }, objectName: "college logo area" });
  T("College logo and name\n(place here)", { x: 0.38, y: 0.36, w: 4.95, h: 1.36, fontSize: 12, color: "8A97A1", align: "center", valign: "middle" });
  s.addShape(pres.shapes.LINE, { x: 5.55, y: 0.42, w: 0, h: 1.24, line: { color: NAVY, width: 1.5 } });
  T("HARDWARE OTP TOKEN ON A\nPICORV32 RISC-V SOC", { x: 5.78, y: 0.3, w: 6.75, h: 1.08, fontFace: HEAD, fontSize: 32, bold: true, color: NAVY, valign: "middle", lineSpacingMultiple: 0.95 });
  T("Hardware-accelerated TOTP authentication  |  RISC-V  |  Spartan-7 FPGA  |  100 MHz", { x: 5.8, y: 1.38, w: 6.8, h: 0.3, fontSize: 12, color: BLUE, bold: true });
  const strip = [["TbCpu", "RISC-V SoC on FPGA"], ["TbShieldLock", "Hardware crypto vault"], ["TbDice5", "On-chip TRNG keys"], ["TbBuildingBank", "Bank web portal"]];
  for (let i = 0; i < 4; i++) {
    const x = 12.75 + (i % 2) * 1.82, y = 0.42 + Math.floor(i / 2) * 0.66;
    s.addImage({ data: await icon(strip[i][0]), x, y, w: 0.42, h: 0.42 });
    T(strip[i][1], { x: x + 0.5, y: y - 0.02, w: 1.28, h: 0.46, fontSize: 10.5, bold: true, color: NAVY, valign: "middle" });
  }

  // ---------------------------------------------------------------- columns
  const cw = 3.84, gap = 0.17, X = [0.38, 0.38 + cw + gap, 0.38 + 2 * (cw + gap), 0.38 + 3 * (cw + gap)];
  const top = 2.12;

  // column 1
  await panel("Objectives", "TbTargetArrow", X[0], top, cw, 2.95);
  bullets([
    "To design a RISC-V SoC around an unmodified PicoRV32 on the Spartan-7 Boolean board, with custom blocks on its memory bus.",
    "To generate RFC 6238 TOTP codes with a hardware HMAC-SHA-1 accelerator.",
    "To protect the secret key with a write-only key vault, TRNG-generated keys, a PIN lock and a hardware wipe.",
    "To demonstrate real use: a bank website that verifies the codes and receives the token's alerts.",
  ], { x: X[0] + 0.18, y: top + 0.38, w: cw - 0.32, h: 2.5 });

  await panel("Take aways", "TbBulb", X[0], 5.35, cw, 2.5);
  bullets([
    "Built a complete SoC: PicoRV32 + 3 custom MMIO blocks (SHA-1/HMAC vault, I²C master, TRNG).",
    "HMAC per code 15.9× faster than optimised software; SHA-1 core 255×.",
    "TRNG health tests (RCT, APT) verified on silicon and by fault injection.",
    "Codes match Google Authenticator and the RFC test vectors.",
  ], { x: X[0] + 0.18, y: 5.73, w: cw - 0.32, h: 2.05 });

  await panel("System visualisation", "TbWaveSine", X[0], 8.13, cw, 3.2);
  const sims = [["sim_vault_derive.png", 2405, 872, "Key vault DERIVE", "ipad / opad midstates"],
                ["sim_hmac_code.png", 2316, 849, "One OTP code", "inner + outer, 82 cycles each"],
                ["sim_trng_word.png", 2599, 1288, "TRNG words", "von Neumann, READY / DATA"],
                ["sim_trng_health.png", 2524, 845, "TRNG fault injection", "RCT and APT both fail"]];
  for (let i = 0; i < 4; i++) {
    const [f, iw, ih, t1, t2] = sims[i];
    const y = 8.5 + i * 0.7, tw = 1.75, th = 0.6;
    box(X[0] + 0.15, y, tw, th);
    let w = tw - 0.04, h = w * ih / iw; if (h > th - 0.04) { h = th - 0.04; w = h * iw / ih; }
    img(f, X[0] + 0.15 + (tw - w) / 2, y + (th - h) / 2, w, h);
    T([{ text: t1, options: { bold: true, color: NAVY, breakLine: true } }, { text: t2, options: { color: MUTED, fontSize: 10 } }],
      { x: X[0] + 2.02, y: y + 0.06, w: cw - 2.12, h: 0.5, fontSize: 11, valign: "top" });
  }

  // column 2
  await panel("Development board", "TbCpu", X[1], top, cw, 4.25);
  const bw = cw - 0.3, bh = bw * 1390 / 2270;
  box(X[1] + 0.15, top + 0.38, bw, bh, { line: { color: NAVY, width: 1 } });
  img("board_live.jpg", X[1] + 0.15, top + 0.38, bw, bh);
  T("Live on the board: OLED status and the 6-digit code", { x: X[1] + 0.15, y: top + 0.42 + bh, w: bw, h: 0.24, fontSize: 10, color: MUTED, italic: true, align: "center" });
  const py = top + 0.92 + bh;
  img("ds3231_cell.jpg", X[1] + 0.2, py, 0.95, 0.95 * 528 / 652);
  T([{ text: "DS3231 RTC", options: { bold: true, color: NAVY, breakLine: true } }, { text: "I²C 0x68, UTC time", options: { color: MUTED, fontSize: 10 } }], { x: X[1] + 1.2, y: py + 0.1, w: 0.95, h: 0.6, fontSize: 10.5 });
  img("oled.jpg", X[1] + 2.15, py, 0.76, 0.76 * 520 / 515);
  T([{ text: "SSD1306", options: { bold: true, color: NAVY, breakLine: true } }, { text: "OLED alerts", options: { color: MUTED, fontSize: 10 } }], { x: X[1] + 2.95, y: py + 0.1, w: 0.85, h: 0.6, fontSize: 10.5 });

  await panel("Key modules & interfaces", "TbPlugConnected", X[1], 6.67, cw, 4.66);
  const mods = [
    ["TbCpu", "PicoRV32 RV32I core", "unmodified, 100 MHz, C firmware"],
    ["TbShieldLock", "SHA-1 / HMAC accelerator", "0x4000_0000 · 1 round per clock"],
    ["TbKey", "Write-only key vault", "key never readable; BTN2+BTN3 wipe"],
    ["TbDice5", "Ring-oscillator TRNG", "0x6000_0000 · 8 rings, health tests"],
    ["TbClock", "I²C master", "DS3231 RTC + SSD1306 OLED, 400 kHz"],
    ["TbDeviceDesktop", "UART 115200", "bootloader, console, bank link"],
    ["TbToggleLeft", "GPIO", "16 switches (PIN), 4 buttons, 16 LEDs"],
    ["TbNumbers", "7-segment display", "8 digits: the 6-digit code"],
  ];
  for (let i = 0; i < mods.length; i++) await iconRow(mods[i][0], mods[i][1], mods[i][2], X[1] + 0.2, 7.03 + i * 0.535, cw - 0.3);

  // column 3
  await panel("System architecture", "TbTopologyStar3", X[2], top, cw, 2.95);
  const aw = cw - 0.24, ah = aw * 1303 / 2405;
  box(X[2] + 0.12, top + 0.4, aw, ah);
  img("arch.png", X[2] + 0.12, top + 0.4, aw, ah);
  T("One shared valid/ready bus; each block answers its own address range", { x: X[2] + 0.12, y: top + 0.44 + ah, w: aw, h: 0.4, fontSize: 10, color: MUTED, italic: true, align: "center" });

  await panel("Working principle", "TbRoute", X[2], 5.35, cw, 2.5);
  const steps = ["DS3231 gives UTC time over I²C", "Time step T = ⌊unix / 30⌋", "HMAC-SHA-1(key, T) in the accelerator", "Truncate to 6 digits, show on the display", "Bank recomputes and compares the code"];
  for (let i = 0; i < steps.length; i++) {
    const y = 5.74 + i * 0.41;
    s.addShape(pres.shapes.OVAL, { x: X[2] + 0.2, y, w: 0.3, h: 0.3, fill: { color: NAVY }, line: { color: NAVY } });
    T(String(i + 1), { x: X[2] + 0.2, y, w: 0.3, h: 0.3, fontSize: 11, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
    T(steps[i], { x: X[2] + 0.62, y: y - 0.02, w: cw - 0.75, h: 0.34, fontSize: 11.5, valign: "middle" });
  }

  await panel("Bank web portal", "TbWorldWww", X[2], 8.13, cw, 3.2);
  const kw = cw - 0.24, kh = kw * 760 / 1280;
  box(X[2] + 0.12, 8.5, kw, kh);
  img("bank_account.png", X[2] + 0.12, 8.5, kw, kh);
  T("Password + OTP login · one-time codes · live token alerts · owner-confirmed new key", { x: X[2] + 0.12, y: 8.55 + kh, w: kw, h: 0.55, fontSize: 10.5, color: INK, align: "center", valign: "top" });

  // column 4
  await panel("Specifications", "TbListDetails", X[3], top, cw, 3.3);
  const spec = [["FPGA", "Spartan-7 XC7S50-1CSGA324C"], ["CPU", "PicoRV32 RV32I @ 100 MHz"], ["Memory", "2 KB boot ROM + 32 KB RAM"],
    ["Crypto", "HMAC-SHA-1, 82 cycles/block"], ["Code", "TOTP RFC 6238, 6 digits, 30 s"], ["TRNG", "8 ring oscillators, 768-bit pool"],
    ["Timing", "WNS +1.327 ns, WHS +0.039 ns"], ["Power", "0.092 W total on-chip"]];
  for (let i = 0; i < spec.length; i++) {
    const y = top + 0.36 + i * 0.355;
    T(spec[i][0], { x: X[3] + 0.18, y, w: 0.8, h: 0.32, fontSize: 11, bold: true, color: NAVY, valign: "middle" });
    T(spec[i][1], { x: X[3] + 0.98, y, w: cw - 1.1, h: 0.32, fontSize: 11, valign: "middle" });
    if (i < spec.length - 1) s.addShape(pres.shapes.LINE, { x: X[3] + 0.18, y: y + 0.335, w: cw - 0.36, h: 0, line: { color: "C9D6E3", width: 0.75 } });
  }

  // FPGA utilisation: drawn bars (stay editable in Canva), values from the Vivado summary
  await panel("FPGA utilisation", "TbChartBar", X[3], 5.7, cw, 2.32);
  const util = [["LUT", "2,888 / 32,600", 8.86], ["LUTRAM", "56 / 9,600", 0.58], ["FF", "2,963 / 65,200", 4.54], ["BRAM", "8.5 / 75", 11.33], ["IO", "65 / 210", 30.95]];
  const bx = X[3] + 0.84, bwid = 1.05;
  for (let i = 0; i < util.length; i++) {
    const y = 6.06 + i * 0.34;
    T(util[i][0], { x: X[3] + 0.18, y, w: 0.68, h: 0.26, fontSize: 10.5, bold: true, color: NAVY, valign: "middle" });
    s.addShape(pres.shapes.RECTANGLE, { x: bx, y: y + 0.05, w: bwid, h: 0.16, fill: { color: "DCE6F0" }, line: { color: "DCE6F0", width: 0.5 }, objectName: "track " + util[i][0] });
    s.addShape(pres.shapes.RECTANGLE, { x: bx, y: y + 0.05, w: Math.max(0.02, bwid * util[i][2] / 100), h: 0.16, fill: { color: BLUE }, line: { color: BLUE, width: 0.5 }, objectName: "bar " + util[i][0] });
    T([{ text: util[i][2].toFixed(2) + "%  ", options: { bold: true, color: NAVY } }, { text: util[i][1], options: { color: MUTED, fontSize: 9 } }],
      { x: bx + bwid + 0.08, y, w: cw - (bx - X[3]) - bwid - 0.12, h: 0.26, fontSize: 10, valign: "middle" });
  }
  T("DSP 0 / 120  ·  bars to 100% of the XC7S50", { x: X[3] + 0.18, y: 7.74, w: cw - 0.36, h: 0.22, fontSize: 9.5, color: MUTED, italic: true, align: "center" });

  await panel("Results", "TbRocket", X[3], 8.3, cw, 1.42);
  const stats = [["15.9×", "faster per code"], ["255×", "SHA-1 core vs C"], ["82", "cycles per block"]];
  for (let i = 0; i < 3; i++) {
    const x = X[3] + 0.15 + i * ((cw - 0.3) / 3), w = (cw - 0.3) / 3;
    T(stats[i][0], { x, y: 8.58, w, h: 0.55, fontFace: HEAD, fontSize: 25, bold: true, color: NAVY, align: "center", valign: "middle" });
    T(stats[i][1], { x, y: 9.12, w, h: 0.26, fontSize: 10, color: MUTED, align: "center" });
  }
  T("Codes match Google Authenticator", { x: X[3] + 0.15, y: 9.4, w: cw - 0.3, h: 0.24, fontSize: 10, color: INK, bold: true, align: "center" });

  await panel("Team members", "TbUsers", X[3], 10.0, cw, 1.33);
  T([{ text: "Praaveen Hari G S  [Reg. No.]", options: { breakLine: true } }, { text: "[Member 2]  [Reg. No.]", options: { breakLine: true } },
     { text: "[Member 3]  [Reg. No.]", options: { breakLine: true } }, { text: "Guide: [Name, Designation]", options: { bold: true, color: NAVY } }],
    { x: X[3] + 0.18, y: 10.3, w: 2.55, h: 0.98, fontSize: 10.5, valign: "top", paraSpaceAfter: 1 });
  img("qr.png", X[3] + 2.88, 10.27, 0.8, 0.8);
  T("GitHub", { x: X[3] + 2.78, y: 11.08, w: 1.0, h: 0.18, fontSize: 9, bold: true, color: NAVY, align: "center" });

  await pres.writeFile({ fileName: path.join(DIR, "OTP_Token_A3_Poster.pptx") });
  console.log("written");
})();
