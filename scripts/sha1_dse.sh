#!/bin/sh
# sha1_dse.sh -- design-space study of the SHA-1 core: 1, 2 and 4 rounds per clock.
# For each R: unit test (FIPS/RFC vectors), full-system simulation with the real
# firmware + golden_check against Python, and a Yosys area estimate.
# The board design is not touched: each run uses a temporary copy of sha1_mmio.v
# whose core instance is swapped for sha1_core_unrolled #(.ROUNDS_PER_CLK(R)).
# usage: sh scripts/sha1_dse.sh   (after "make fw boot": needs build/otp.bin, build/bootloader.hex)
set -e
ROOT=$(pwd)
OUT=$ROOT/build/dse
mkdir -p $OUT
for R in 1 2 4; do
  D=$OUT/r$R; mkdir -p $D/build/synth
  CYC=$((1 + 80 / R + 1))
  sed "s/sha1_core core (/sha1_core_unrolled #(.ROUNDS_PER_CLK($R)) core (/" rtl/sha1_mmio.v > $D/sha1_mmio_r.v
  sed "s/32'd82/32'd$CYC/; s/(expected 82)/(expected $CYC)/; s#build/tb_sha1_mmio.vcd#build/tb.vcd#" tb/tb_sha1_mmio.v > $D/tb_sha1_mmio_r.v
  cp build/otp.bin build/bootloader.hex $D/build/
  ( cd $D
    iverilog -g2012 -o unit.vvp tb_sha1_mmio_r.v sha1_mmio_r.v $ROOT/rtl/study/sha1_core_unrolled.v
    vvp -N unit.vvp > unit.txt
    iverilog -g2012 -o soc.vvp $ROOT/tb/tb_otp_soc.v $ROOT/tb/ds3231_model.v $ROOT/rtl/otp_soc.v $ROOT/rtl/picorv32.v \
        sha1_mmio_r.v $ROOT/rtl/study/sha1_core_unrolled.v $ROOT/rtl/uart.v $ROOT/rtl/gpio7seg.v $ROOT/rtl/i2c_master.v $ROOT/rtl/trng.v
    vvp -N soc.vvp > build/sim_stdout.txt
    python3 $ROOT/scripts/golden_check.py build > golden.txt
    yosys -q -p "read_verilog -sv $ROOT/rtl/study/sha1_core_unrolled.v; chparam -set ROUNDS_PER_CLK $R sha1_core_unrolled; synth_xilinx -family xc7 -top sha1_core_unrolled -flatten; tee -o core.stat stat" > /dev/null
  ) &
done
wait
echo "R  unit  golden  block(hw, core)  cycles_per_code  LUT  FF  CARRY4   (LUT/FF: Yosys estimate, core only)"
for R in 1 2 4; do
  D=$OUT/r$R
  unit=$(grep -q "ALL TESTS PASSED" $D/unit.txt && echo PASS || echo FAIL)
  gold=$(tail -1 $D/golden.txt | cut -d' ' -f1)
  blk=$(grep -o "hw [0-9]* (core [0-9]*)" $D/build/uart.log | head -1)
  code=$(grep -o "sw-cached [0-9]*  hw [0-9]*" $D/build/uart.log | head -1 | awk '{print $4}')
  lut=$(awk '/LUT[1-6] /{s+=$2} END{print s}' $D/core.stat)
  ff=$(awk '/FD[RSCP]E /{s+=$2} END{print s}' $D/core.stat)
  c4=$(awk '/CARRY4/{print $2}' $D/core.stat)
  echo "$R  $unit  $gold  $blk  $code  $lut  $ff  $c4"
done
