# X2 512 × 512 on double-wide OpenFrame

The [wrapper](../verilog/rtl/double_wide_openframe_project_wrapper.v) connects the 63-GPIO frame to one `Neuromorphic_X2_wb` macro. The host supplies a shared clock and an active-high reset. Each of the 11 analog inputs connects to two frame pads on the same net.

See the [customer integration steps](../README.md#connect-your-design) and [physical implementation checklist](flow.md#customer-implementation-checklist) before adding a master or changing GPIO modes.

## Digital GPIOs

Numbers in the [digital map](../openlane/double_wide_openframe_project_wrapper/x2_digital_map.json) are frame GPIO indices. Directions are relative to the chip.

| GPIO | Signal | Direction | Behavior |
| --- | --- | --- | --- |
| 49 | `ScanInDR` | In | Drive low for the functional test |
| 50 | `ScanInDL` | In | Drive low for the functional test |
| 51–53 | Spare | In | No internal pull |
| 54 | `RESET` | In | Active high, drives both macro reset inputs |
| 55 | `WB_CLK` | In | Continuous 10 MHz clock for `wb_clk_i` and `user_clk` |
| 56 | Spare | In | No internal pull |
| 57 | `ScanOutCC` | Out | Output driver always enabled |
| 58 | `ScanInCC` | In | Drive low for the functional test |
| 59 | `TM` | In | Drive low for functional mode |

The [pad configuration](../verilog/rtl/CF_gpio_config.v) uses frame loopback constants. Digital inputs have no internal pull (`DM=001`). GPIO 57 is the only push-pull output (`DM=110`). All 34 unassigned GPIOs are digital inputs without pulls.

## Power and analog wiring

The RTL connects `VDDC1` to `vccd1`, `VDDC2` to `vccd2`, `VDDA1` to `vdda`, `VDDA2` to `vdda1` and `VSS` to `vssd1`. The Double-Wide target for `VDDA1` is 3.30 V via `vdda`. Confirm X2 supports this target and resolve the separate [`VDDA2` supply mismatch](power.md#supply-map) before power-up. The testbench represents supplies with logic levels.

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

## Reset and Wishbone

Assert GPIO 54 for at least three full cycles of GPIO 55. The [macro wrapper](../verilog/rtl/x2_macro_wrapper.v) ties `wbs_cyc_i`, `wbs_stb_i`, `wbs_we_i`, `wbs_sel_i`, `wbs_adr_i` and `wbs_dat_i` low. It leaves `wbs_dat_o` and `wbs_ack_o` open. No GPIO issues commands. The macro cannot receive its initial configuration writes or execute array commands through this wrapper.

## Wrapper checks

Run from the repository root with Python 3, Icarus Verilog and `vvp` available.

```sh
python3 -B verification/test_x2_wrapper.py verilog/beh_model/Neuromorphic_X2_wb_beh.v
```

RTL simulation uses `X2_SIM_PAD_SHORTS` to check each pair in both directions. The [gate-level test](../verification/test_x2_gl.py) checks the directed primary-to-second aliases in an unpowered OpenROAD netlist with zero-delay cell models. Both tests exercise the digital path using the behavioral macro. Validate physical connectivity, analog behavior and timing separately.

## Timing limits and open checks

The [shared wrapper SDC](../openlane/double_wide_openframe_project_wrapper/double_wide_openframe_project_wrapper.sdc) sets a 100 ns clock on GPIO 55, protects the paired analog inputs and marks GPIO 54 as an asynchronous reset. It keeps the ChipFoundry pad transitions and loopback constants. Digital ports have a 1 ns transition limit and 0.2 pF capacitance limit. The fanout limit is 16.

Replace the example 20 ns output delay and load with your external timing budget and add input delays for synchronous inputs. The behavioral model ignores the separate macro inputs `user_clk` and `user_rst`. Confirm their operation against the hard macro.
