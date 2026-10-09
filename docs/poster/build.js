// A3 landscape poster: Hardware OTP Token on a PicoRV32 RISC-V SoC (one slide, editable in Canva / PowerPoint)
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const path = require("path");
const { imageSize } = (() => { try { return require("image-size"); } catch (e) { return {}; } })();

const DIR = __dirname;
const NAVY = "123A63", ORANGE = "D9822B", TEAL = "2C9C8F", PURPLE = "7B55B0", INK = "1B2A33", MUTED = "4A5A63";
const HEAD = "Cambria", BODY = "Calibri";
const W = 16.54, H = 11.69;

async function icon(Comp, color = "FFFFFF", size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.defineLayout({ name: "A3L", width: W, height: H });
  pres.layout = "A3L";
  pres.title = "Hardware OTP Token on a PicoRV32 RISC-V SoC";
  pres.author = "Praaveen Hari G S";
  const s = pres.addSlide();
  s.background = { color: "FFFFFF" };

  const img = (file, x, y, w, h, extra = {}) =>
    s.addImage({ path: path.join(DIR, file), x, y, w, h, ...extra });
  const T = (text, o) => s.addText(text, { isTextBox: true, fontFace: BODY, color: INK, margin: 0, ...o });
  const pill = (label, x, y, w, color = NAVY) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 0.44, rectRadius: 0.22, fill: { color }, line: { color }, objectName: "pill " + label });
    T(label, { x, y, w, h: 0.44, fontFace: HEAD, fontSize: 18, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
  };
  const frame = (x, y, w, h, fill = "F5F8FC", line = "C9D6E3") =>
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: line, width: 1 } });

  // outer border
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.15, y: 0.15, w: W - 0.3, h: H - 0.3, rectRadius: 0.12, fill: { type: "none" }, line: { color: NAVY, width: 2.5 }, objectName: "border" });

  // ---------------------------------------------------------------- header
  for (const [x, label] of [[0.35, "College logo"], [W - 1.75, "Event / dept. logo"]]) {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 0.32, w: 1.4, h: 1.25, rectRadius: 0.08, fill: { color: "F2F5F8" }, line: { color: "9AA9B5", width: 1, dashType: "dash" }, objectName: label });
    T(label, { x, y: 0.32, w: 1.4, h: 1.25, fontSize: 11, color: "7A8893", align: "center", valign: "middle" });
  }
  T("Hardware OTP Token on a PicoRV32 RISC-V SoC", { x: 1.95, y: 0.3, w: W - 3.9, h: 0.62, fontFace: HEAD, fontSize: 36, bold: true, color: NAVY, align: "center" });
  T("Hardware-accelerated TOTP authentication with an on-chip TRNG, a write-only key vault and a bank web portal",
    { x: 1.95, y: 0.92, w: W - 3.9, h: 0.36, fontSize: 16, color: INK, align: "center", italic: true });
  T("Make-a-thon · Theme 1: RISC-V SoC and Embedded Integration · Department of ECE, Bannari Amman Institute of Technology",
    { x: 1.95, y: 1.27, w: W - 3.9, h: 0.3, fontSize: 12.5, color: MUTED, align: "center" });

  // ---------------------------------------------------------------- column 1
  const c1x = 0.4, c1w = 4.5;
  pill("Objectives", c1x, 1.78, c1w);
  T([
    { text: "Build a RISC-V SoC around an unmodified PicoRV32 on the Spartan-7 Boolean board, with our own blocks on its memory bus.", options: { bullet: true, breakLine: true } },
    { text: "Make a 6-digit TOTP code (RFC 6238) in hardware: an HMAC-SHA-1 accelerator, 15.9× faster than software.", options: { bullet: true, breakLine: true } },
    { text: "Protect the secret key: write-only key vault, keys born in an on-chip TRNG, PIN lock and hardware wipe.", options: { bullet: true, breakLine: true } },
    { text: "Show the real use: a bank website that verifies the token's codes and receives its security alerts.", options: { bullet: true } },
  ], { x: c1x + 0.05, y: 2.33, w: c1w - 0.1, h: 2.3, fontSize: 13, paraSpaceAfter: 5, valign: "top" });

  pill("Key features", c1x, 4.72, c1w);
  const feats = [
    [fa.FaMicrochip, ORANGE, "SHA-1 / HMAC accelerator", "1 round per clock, 82 cycles per block; HMAC midstates stay inside."],
    [fa.FaKey, ORANGE, "Write-only key vault", "Key never readable on the bus; BTN2 + BTN3 wipe it in hardware."],
    [fa.FaDice, PURPLE, "Ring-oscillator TRNG", "8 rings, von Neumann corrector, RCT + APT health tests; 160-bit keys."],
    [fa.FaClock, TEAL, "Trusted time over I²C", "Our I²C master reads the DS3231 RTC: UTC, coin-cell backed."],
    [fa.FaLock, NAVY, "PIN lock with alerts", "PIN on the switches, salted hash; 5 s / 10 s back-off; 3rd miss wipes; OLED alert with IST time."],
    [fa.FaUniversity, NAVY, "Bank web portal", "Password + OTP login, one-time codes, live alerts, owner-confirmed new key."],
  ];
  let fy = 5.27;
  for (const [Ic, col, title, desc] of feats) {
    s.addShape(pres.shapes.OVAL, { x: c1x + 0.02, y: fy + 0.04, w: 0.5, h: 0.5, fill: { color: col }, line: { color: col } });
    s.addImage({ data: await icon(Ic), x: c1x + 0.14, y: fy + 0.16, w: 0.26, h: 0.26 });
    T(title, { x: c1x + 0.65, y: fy, w: c1w - 0.65, h: 0.3, fontFace: HEAD, fontSize: 14, bold: true, color: NAVY });
    T(desc, { x: c1x + 0.65, y: fy + 0.29, w: c1w - 0.65, h: 0.48, fontSize: 11.5, color: INK, valign: "top" });
    fy += 0.79;
  }

  pill("Team", c1x, 10.08, c1w);
  T([
    { text: "Praaveen Hari G S  ·  [Reg. No.]", options: { breakLine: true } },
    { text: "[Member 2]  ·  [Reg. No.]", options: { breakLine: true } },
    { text: "[Member 3]  ·  [Reg. No.]", options: { breakLine: true } },
    { text: "Guide: [Mentor name]", options: { italic: true, color: MUTED } },
  ], { x: c1x + 0.1, y: 10.58, w: c1w - 0.2, h: 0.9, fontSize: 12.5, valign: "top" });

  // ---------------------------------------------------------------- column 2
  const c2x = 5.15, c2w = 6.6;
  pill("System architecture", c2x, 1.78, c2w);
  const aw = c2w, ah = aw * 1303 / 2405;
  img("arch.png", c2x, 2.3, aw, ah);

  pill("How one code is made", c2x, 6.0, c2w);
  const steps = [
    [fa.FaClock, TEAL, "DS3231 time", "UTC over I²C"],
    [fa.FaHourglassHalf, NAVY, "Time step", "T = ⌊unix / 30⌋"],
    [fa.FaShieldAlt, ORANGE, "HMAC-SHA-1", "key in the vault"],
    [fa.FaCut, NAVY, "Truncate", "RFC 4226, 31 bits"],
    [fa.FaHashtag, "C0392B", "6 digits", "on the display"],
    [fa.FaCheckCircle, TEAL, "Bank checks", "±30 s window"],
  ];
  const sw = c2w / steps.length;
  for (let i = 0; i < steps.length; i++) {
    const [Ic, col, t1, t2] = steps[i];
    const cx = c2x + i * sw + sw / 2;
    s.addShape(pres.shapes.OVAL, { x: cx - 0.28, y: 6.55, w: 0.56, h: 0.56, fill: { color: col }, line: { color: col } });
    s.addImage({ data: await icon(Ic), x: cx - 0.15, y: 6.68, w: 0.3, h: 0.3 });
    T(t1, { x: cx - sw / 2 + 0.02, y: 7.15, w: sw - 0.04, h: 0.25, fontSize: 12, bold: true, color: NAVY, align: "center" });
    T(t2, { x: cx - sw / 2 + 0.02, y: 7.39, w: sw - 0.04, h: 0.25, fontSize: 10.5, color: MUTED, align: "center" });
    if (i < steps.length - 1)
      s.addShape(pres.shapes.LINE, { x: cx + 0.34, y: 6.83, w: sw - 0.68, h: 0, line: { color: "7D8A92", width: 1.5, endArrowType: "triangle" } });
  }

  pill("Simulation and verification", c2x, 7.8, c2w);
  const cw = (c2w - 0.15) / 2;
  const sims = [
    ["sim_vault_derive.png", 2405, 872, "Key vault DERIVE: ipad / opad midstates"],
    ["sim_hmac_code.png", 2316, 849, "One code: inner + outer block, 82 cycles each"],
    ["sim_trng_word.png", 2599, 1288, "TRNG: sampling, von Neumann, 32-bit words"],
    ["sim_trng_health.png", 2524, 845, "TRNG fault injection: RCT and APT fail"],
  ];
  const rowY = [8.32, 9.62];
  for (let i = 0; i < 4; i++) {
    const [f, iw, ih, cap] = sims[i];
    const x0 = c2x + (i % 2) * (cw + 0.15), y0 = rowY[Math.floor(i / 2)];
    const maxh = 1.02;
    let w = cw, h = w * ih / iw;
    if (h > maxh) { h = maxh; w = h * iw / ih; }
    img(f, x0 + (cw - w) / 2, y0, w, h);
    T(cap, { x: x0, y: y0 + maxh + 0.02, w: cw, h: 0.22, fontSize: 10, color: MUTED, align: "center", italic: true });
  }
  T("All self-checking testbenches pass: SHA-1/HMAC 13/13 · TRNG 12/12 · I²C + RTC 4/4 · crypto path 6/6 (bit-identical to Python, Icarus = Vivado xsim) · full SoC with the real firmware matches Python hashlib/hmac.",
    { x: c2x, y: 10.95, w: c2w, h: 0.5, fontSize: 11, color: INK, align: "center", valign: "top" });

  // ---------------------------------------------------------------- column 3
  const c3x = 11.95, c3w = 4.2;
  pill("Prototype", c3x, 1.78, c3w);
  const bw = 2.85, bh = bw * 730 / 1015;
  img("board.jpg", c3x, 2.3, bw, bh, { rounding: false });
  T("Boolean board running the token: a live code on the display", { x: c3x, y: 2.3 + bh + 0.04, w: bw, h: 0.42, fontSize: 10, color: MUTED, italic: true, valign: "top" });
  const sx = c3x + bw + 0.12, sww = c3w - bw - 0.12;
  img("ds3231_cell.jpg", sx, 2.3, sww, sww * 528 / 652);
  T("DS3231 RTC", { x: sx, y: 2.3 + sww * 528 / 652 + 0.02, w: sww, h: 0.22, fontSize: 10, color: MUTED, align: "center", italic: true });
  const oy = 2.3 + sww * 528 / 652 + 0.3;
  img("oled.jpg", sx + 0.05, oy, sww - 0.1, (sww - 0.1) * 520 / 515);
  T("SSD1306 OLED", { x: sx, y: oy + (sww - 0.1) * 520 / 515 + 0.02, w: sww, h: 0.22, fontSize: 10, color: MUTED, align: "center", italic: true });

  pill("Bank web portal", c3x, 4.95, c3w);
  const kh = c3w * 760 / 1280;
  img("bank_account.png", c3x, 5.47, c3w, kh);
  T("Account page: the token's wrong-PIN alerts, with time", { x: c3x, y: 5.47 + kh + 0.03, w: c3w, h: 0.22, fontSize: 10, color: MUTED, italic: true, align: "center" });

  pill("Results", c3x, 8.25, c3w);
  const stats = [
    ["15.9×", "faster per code", ORANGE], ["255×", "SHA-1 core vs C", ORANGE], ["82", "cycles per block", ORANGE],
    ["8.86%", "LUTs used", NAVY], ["92 mW", "on-chip power", NAVY], ["+1.33 ns", "slack at 100 MHz", NAVY],
  ];
  const gw = (c3w - 0.2) / 3;
  for (let i = 0; i < 6; i++) {
    const [v, l, col] = stats[i];
    const x0 = c3x + (i % 3) * (gw + 0.1), y0 = 8.78 + Math.floor(i / 3) * 0.98;
    frame(x0, y0, gw, 0.88, "F5F8FC", "D3DDE7");
    T(v, { x: x0, y: y0 + 0.07, w: gw, h: 0.48, fontFace: HEAD, fontSize: 24, bold: true, color: col, align: "center" });
    T(l, { x: x0, y: y0 + 0.55, w: gw, h: 0.26, fontSize: 10.5, color: MUTED, align: "center" });
  }
  T("Codes match Google Authenticator and the RFC 6238 / 4226 test vectors. 2,888 LUT · 2,963 FF · 8.5 BRAM · 0 DSP on the XC7S50.",
    { x: c3x, y: 10.76, w: c3w, h: 0.7, fontSize: 11, color: INK, align: "center", valign: "top" });

  await pres.writeFile({ fileName: path.join(DIR, "OTP_Token_A3_Poster.pptx") });
  console.log("written");
})();
