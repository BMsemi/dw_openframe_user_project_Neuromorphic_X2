# X2 512 × 512 on double-wide OpenFrame

The [wrapper](../verilog/rtl/double_wide_openframe_project_wrapper.v) connects the 63-GPIO frame to one `Neuromorphic_X2_wb` macro through an [SPI-to-Wishbone bridge](../verilog/rtl/x2_spi_access.v). The host supplies both clocks and an active-high reset. Each of the 11 analog inputs connects to two frame pads on the same net.

## Digital GPIOs

Numbers in the [digital map](../openlane/double_wide_openframe_project_wrapper/x2_digital_map.json) are frame GPIO indices. Directions are relative to the chip.

| GPIO | Signal | Direction | Behavior |
| --- | --- | --- | --- |
| 49 | `ScanInDR` | In | Drive low for the functional test |
| 50 | `ScanInDL` | In | Drive low for the functional test |
| 51 | `CS_N` | In | Active-low SPI select, idle high |
| 52 | `MOSI` | In | Host sends the command and payload |
| 53 | `MISO` | Out | High impedance while GPIO 51 is high |
| 54 | `RESET` | In | Active high, resets the bridge and both macro reset inputs |
| 55 | `WB_CLK` | In | Continuous 10 MHz clock for `wb_clk_i` and `user_clk` |
| 56 | `SPI_SCLK` | In | 1 MHz SPI clock, idle low |
| 57 | `ScanOutCC` | Out | Output driver always enabled |
| 58 | `ScanInCC` | In | Drive low for the functional test |
| 59 | `TM` | In | Drive low for functional mode |

The [pad configuration](../verilog/rtl/CF_gpio_config.v) uses frame loopback constants. Digital inputs have no internal pull (`DM=001`). Both outputs use push-pull drive (`DM=110`). GPIO 53 takes its active-low output enable directly from GPIO 51. All 30 unassigned GPIOs are digital inputs without pulls.

## Power and analog wiring

The RTL connects `VDDC1` to `vccd1`, `VDDC2` to `vccd2`, `VDDA1` to `vdda`, `VDDA2` to `vdda1` and `VSS` to `vssd1`. Confirm the macro supply limits, bias levels and power sequence against the frame and board before applying power. The testbench represents supplies with logic levels.

**Connect both pads of each pair to the same external source.** The [physical flow](../openlane/double_wide_openframe_project_wrapper/x2_merge_pads.py) joins the two protected `analog_io` terminals on one net. Independent drivers could contend. The wrapper leaves `analog_noesd_io` unused and disables digital input and output on all 22 analog pads (`DM=000`, `gpio_inp_dis=1`, `gpio_oeb=1`).

| X2 input | Primary GPIO | Second GPIO |
| --- | ---: | ---: |
| `Vcc_read` | 19 | 28 |
| `Vcc_set` | 30 | 34 |
| `VCC_SNEAK` | 18 | 29 |
| `Vcc_wl_read` | 20 | 27 |
| `Vcc_wl_set` | 24 | 26 |
| `Vcc_wl_reset` | 31 | 33 |
| `Vbias` | 37 | 39 |
| `Iref` | 40 | 41 |
| `Vcomp` | 42 | 43 |
| `Bias_comp2` | 44 | 45 |
| `dc_bias` | 46 | 47 |

The [pair map](../openlane/double_wide_openframe_project_wrapper/x2_pad_map.json) gives the primary pad first. See the [route viewer](X2_analog_map.html) for physical paths. Verify current sharing, voltage drop and current limits across pads, routes and vias separately.

## Reset and SPI framing

1. Hold `CS_N` high, `SPI_SCLK` low and the test and scan inputs low. Start the continuous 10 MHz clock.
2. Drive GPIO 54 high for at least three full GPIO 55 periods (300 ns at 10 MHz). The testbench holds it high for 400 ns. The frame power-on and master reset inputs do not reset X2.
3. Release GPIO 54 low with SPI idle. Send the three configuration writes below before any array command.

Use **SPI mode 0, MSB first**, with exactly 40 clocks per low pulse of `CS_N`. Send one opcode byte followed by four payload bytes, high byte first. The bridge samples MOSI on rising edges and changes MISO on falling edges. Every transfer accesses Wishbone address `0x30000004` with all four byte lanes selected.

| Opcode | MOSI payload | Action |
| --- | --- | --- |
| `0x60` | 32-bit word | The final rising edge captures a configuration word or an array command for a Wishbone write. |
| `0x40` | Four zero bytes | Ignore MISO during the opcode. Sample the 32-bit Wishbone response on rising edges 9 through 40 of this frame. |

The bridge decodes only the upper nibble. A read starts on the fourth rising edge so the response can arrive during the opcode. Keep the clock ratio and allow the bridge to finish each request. There is no external busy pin or retry handshake. Raising `CS_N` clears the stored write data. The testbench allows 600 ns from selection to the first rising edge, 700 ns from the final rising edge to deselection and 1 µs deselected between frames. These intervals describe the simulation stimulus.

## Configuration and array access

The [X2 behavioral model](../verilog/beh_model/Neuromorphic_X2_wb_beh.v) treats the first three accepted writes after reset as configuration. Reset again to restart configuration.

| Write | Payload fields | Test value |
| --- | --- | --- |
| 1 | SET targets 1 and 2 in bits `[15:0]` and `[31:16]` | `0x08000800` |
| 2 | RESET targets 1 and 2 in bits `[15:0]` and `[31:16]` | `0x0E230E23` |
| 3 | Cycle count `[9:0]`, counter value `[19:10]`, TDC timeout `[26:20]`, TDC dead time `[31:30]` | `0x42000401` |

Subsequent writes use this command format.

| Bits | Meaning |
| --- | --- |
| `31:30` | `00` cell RESET, `01` READ, `10` COMPUTE, `11` SET |
| `29:21` | Row, 0 through 511 |
| `20:12` | Global column, 0 through 511 |
| `11` | Select status on Wishbone reads when set. Clear for result FIFO reads. |
| `10` | COMPUTE across all 32 columns in the selected bank |
| `9` | Last COMPUTE packet, launches the operation |
| `8` | Reserved, send zero |
| `7:0` | PWM value |

**An array READ takes a write followed by a read.** Send the array command with `0x60`, allow the operation to complete, then fetch the result with `0x40`. With bit 11 clear, an empty FIFO returns `0xA0000000`. A result contains zeros in `[31:25]`, mode in `[24:23]`, column in `[22:14]`, coarse count in `[13:8]` and fine count in `[7:0]`. With bit 11 set, reads return the status code in `[2:0]` and leave the FIFO intact.

The model produces automatic readback for SET and cell RESET. COMPUTE launches on the final marker or the 32nd packet and flushes unread responses at launch. Drain any results you need before starting a new COMPUTE. A different command discards a partial COMPUTE sequence.

### Reproduce the corner-cell test

After the three configuration writes, the [testbench](../verification/x2_dual_pad_tb.sv) sends these frames. Expected values and the extra 20 µs wait apply to the behavioral model.

| MOSI bytes in order | Expected result |
| --- | --- |
| `40 00 00 00 00` | Empty FIFO, `0xA0000000` |
| `60 7F FF F0 1A` | Request READ at row 511, column 511, PWM `0x1A`. Wait an additional 20 µs. |
| `40 00 00 00 00` | READ result `0x00FFCE3D` |
| `40 00 00 00 00` | Drained FIFO, `0xA0000000` |

Run from the repository root with Python 3, Icarus Verilog and `vvp` available.

```sh
python3 -B verification/test_x2_wrapper.py verilog/beh_model/Neuromorphic_X2_wb_beh.v
```

RTL simulation uses `X2_SIM_PAD_SHORTS` to check each pair in both directions. The [gate-level test](../verification/test_x2_gl.py) checks the directed primary-to-second aliases in an unpowered OpenROAD netlist with zero-delay cell models. Both tests exercise the digital path using the behavioral macro. Validate physical connectivity, analog behavior and timing separately.

## Timing limits and open checks

The [placement and routing constraints](../openlane/double_wide_openframe_project_wrapper/pnr.sdc) and [signoff constraints](../openlane/double_wide_openframe_project_wrapper/signoff.sdc) declare GPIO 55 and GPIO 56 asynchronous with periods of 100 ns and 1000 ns. Both protect the analog terminals as ideal networks, exclude paths from those inputs, set digital port limits of 1 ns transition and 0.2 pF capacitance, and limit design fanout to 16.

The SDC files omit external input and output delay budgets. Review SPI setup and hold, reset recovery and removal, and the multi-bit transfers between the two clock domains before hardware use. The bridge uses asynchronous reset release and samples data across the clock domains without a full request and acknowledge handshake. The behavioral model also ignores the separate macro inputs `user_clk` and `user_rst`. Confirm their operation against the hard macro.
