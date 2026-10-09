# OTP token SoC v4 (mentor's UART-bootloader flow) -- build + simulation
#   make fw      build/otp.bin  (the app you upload with host/upload.py)
#   make boot    build/bootloader.hex (the mentor's bootloader, baked into the bitstream)
#   make unit    unit tests: SHA-1 core, I2C master + DS3231 model
#   make sim     firmware + full-system simulation (about 2 minutes)
#   make check   compare every output with Python hashlib/hmac
#   make synth   Yosys resource estimates for Xilinx 7-series (not a substitute for Vivado)
#
# Firmware toolchain: xPack GNU RISC-V GCC 15.2.0-1 (the organizers' package) by default,
# with riscv-none-elf-gcc on PATH. clang + lld is optional: make TOOLCHAIN=clang ...

BUILD        := build
TOOLCHAIN    ?= gcc
RISCV_PREFIX ?= riscv-none-elf-
# RTC refresh period in CPU cycles. 100000 matches the simulation's fast RTC
# (1 ms per simulated second). For the board use: make TICK_CYCLES=100000000
TICK_CYCLES  ?= 100000

RTL := rtl/otp_soc.v rtl/picorv32.v rtl/sha1_core.v rtl/sha1_mmio.v rtl/uart.v rtl/gpio7seg.v rtl/i2c_master.v rtl/trng.v
FW_SRC := fw/start.S fw/main.c fw/otp.c fw/drivers.c fw/libgcc_min.c
FW_DEPS := $(FW_SRC) fw/soc.h fw/otp.h fw/link.ld

ARCH_FLAGS := -march=rv32i_zicsr -mabi=ilp32
COMMON     := $(ARCH_FLAGS) -ffreestanding -fno-builtin -nostdlib -Wall -Wextra -DTICK_CYCLES=$(TICK_CYCLES)u

.PHONY: all fw boot unit sim check synth page waves clean
all: unit sim check
fw: $(BUILD)/otp.bin
boot: $(BUILD)/bootloader.hex

$(BUILD):
	mkdir -p $(BUILD)/synth

# ---------------- firmware ----------------
ifeq ($(TOOLCHAIN),gcc)
$(BUILD)/firmware.elf: $(FW_DEPS) | $(BUILD)
	$(RISCV_PREFIX)gcc $(COMMON) -Os -T fw/link.ld -Wl,--gc-sections -o $@ $(FW_SRC) -lgcc
	$(RISCV_PREFIX)size $@
$(BUILD)/firmware.bin: $(BUILD)/firmware.elf
	$(RISCV_PREFIX)objcopy -O binary $< $@
else
CLANG := clang --target=riscv32-unknown-elf $(COMMON) -mno-relax
$(BUILD)/firmware.elf: $(FW_DEPS) | $(BUILD)
	$(CLANG) -Os -c fw/start.S   -o $(BUILD)/start.o
	$(CLANG) -Os -c fw/main.c    -o $(BUILD)/main.o
	$(CLANG) -Os -c fw/otp.c     -o $(BUILD)/otp.o
	$(CLANG) -Os -c fw/drivers.c -o $(BUILD)/drivers.o
	$(CLANG) -O1 -c fw/libgcc_min.c -o $(BUILD)/libgcc_min.o
	$(CLANG) -fuse-ld=lld -Wl,-T,fw/link.ld -Wl,--gc-sections -o $@ \
	    $(BUILD)/start.o $(BUILD)/main.o $(BUILD)/otp.o $(BUILD)/drivers.o $(BUILD)/libgcc_min.o
	llvm-size $@
$(BUILD)/firmware.bin: $(BUILD)/firmware.elf
	llvm-objcopy -O binary $< $@
endif

$(BUILD)/otp.bin: $(BUILD)/firmware.bin
	cp $< $@
	@echo "otp.bin: `wc -c < $@` bytes (app RAM holds 32768)"

$(BUILD)/bootloader.hex: bootloader/main.c bootloader/start.s bootloader/sections.ld | $(BUILD)
	$(MAKE) -C bootloader TOOLCHAIN_PREFIX=$(RISCV_PREFIX)
	cp bootloader/bootloader.hex $@

# ---------------- simulation ----------------
unit: | $(BUILD)
	iverilog -g2012 -o $(BUILD)/tb_sha1_mmio.vvp tb/tb_sha1_mmio.v rtl/sha1_mmio.v rtl/sha1_core.v
	vvp -N $(BUILD)/tb_sha1_mmio.vvp
	iverilog -g2012 -o $(BUILD)/tb_i2c.vvp tb/tb_i2c.v tb/ds3231_model.v rtl/i2c_master.v
	vvp -N $(BUILD)/tb_i2c.vvp
	iverilog -g2012 -o $(BUILD)/tb_trng.vvp tb/tb_trng.v rtl/trng.v
	vvp -N $(BUILD)/tb_trng.vvp
	iverilog -g2012 -o $(BUILD)/tb_crypto_path.vvp tb/tb_crypto_path.v rtl/trng.v rtl/sha1_mmio.v rtl/sha1_core.v
	vvp -N $(BUILD)/tb_crypto_path.vvp
	python3 scripts/check_crypto_path.py $(BUILD)/crypto_path.txt

sim: $(BUILD)/otp.bin $(BUILD)/bootloader.hex
	iverilog -g2012 -o $(BUILD)/tb_otp_soc.vvp tb/tb_otp_soc.v tb/ds3231_model.v $(RTL)
	vvp -N $(BUILD)/tb_otp_soc.vvp | tee $(BUILD)/sim_stdout.txt

check:
	python3 scripts/golden_check.py $(BUILD)
	python3 scripts/vcd2json.py $(BUILD)

page: check synth
	python3 scripts/make_page.py $(BUILD) $(BUILD)/otp_soc_sim.html

waves: unit
	python3 scripts/plot_waves.py

# ---------------- resource estimates ----------------
synth: | $(BUILD)
	yosys -q -p "read_verilog -sv rtl/sha1_mmio.v rtl/sha1_core.v; synth_xilinx -family xc7 -top sha1_mmio -flatten; tee -o $(BUILD)/synth/sha1_mmio.stat stat"
	yosys -q -p "read_verilog -sv rtl/i2c_master.v; synth_xilinx -family xc7 -top i2c_master -flatten; tee -o $(BUILD)/synth/i2c_master.stat stat"
	yosys -q -p "read_verilog -sv rtl/uart.v; synth_xilinx -family xc7 -top uart_mmio -flatten; tee -o $(BUILD)/synth/uart_mmio.stat stat"
	yosys -q -p "read_verilog -sv rtl/gpio7seg.v; synth_xilinx -family xc7 -top gpio7seg -flatten; tee -o $(BUILD)/synth/gpio7seg.stat stat"
	yosys -q -p "read_verilog -sv -DSYNTHESIS rtl/trng.v; synth_xilinx -family xc7 -top trng_mmio -flatten; tee -o $(BUILD)/synth/trng.stat stat"
	cd $(BUILD) && yosys -q -p "read_verilog -sv $(addprefix ../,$(RTL)); synth_xilinx -family xc7 -top otp_soc -flatten; tee -o synth/otp_soc.stat stat"

clean:
	rm -rf $(BUILD)
