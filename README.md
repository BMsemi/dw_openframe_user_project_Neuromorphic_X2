# Neuromorphic X2 on ChipFoundry Double-Wide OpenFrame

This project integrates one **512 × 512 GEN1 X2** macro into ChipFoundry’s 63-GPIO Double-Wide OpenFrame. The checkout includes the X2 macro files, wrapper RTL, routing scripts and tests.

**The current RTL has no SPI interface or Wishbone master.** You can test clock, reset, scan wiring and all 11 analog pad pairs. The X2 Wishbone slave stays idle until you [connect your own master](#connect-your-design). Without one, the wrapper cannot configure the array or issue commands.

Use the [routed wrapper GDS](gds/double_wide_openframe_project_wrapper.gds.gz) for integration or open the [assembled Double-Wide GDS](signoff/double_wide_openframe_project_wrapper/assembly/X2_only_assembled.gds.gz) to inspect the wrapper inside the pad frame. Both layouts use the same single-X2 build. The [verification reports](signoff/README.md) cover the wrapper and include a separate frame connectivity check. The macro GDS exposes pins only. The wrapper has no constrained setup or hold paths in this configuration. Review [timing coverage and electrical limits](signoff/README.md#issues-and-actions-before-release) before integrating your design.

[Run the RTL check](#run-the-rtl-check) · [Connect your design](#connect-your-design) · [GPIO assignments](#gpio-assignments) · [Build the wrapper](#build-the-wrapper)

## Run the RTL check

Use Git, Python 3 and Icarus Verilog (`iverilog` and `vvp`). This check runs without Docker or a PDK.

```bash
git clone https://github.com/BMsemi/dw_openframe_user_project_Neuromorphic_X2.git
cd dw_openframe_user_project_Neuromorphic_X2
python3 -B verification/test_x2_wrapper.py verilog/beh_model/Neuromorphic_X2_wb_beh.v
```

A passing run prints this line.

```text
PASS 11 pairs, 22 bidirectional alias checks, spare inputs, 10 MHz clocks, reset, scan wiring, idle Wishbone
```

The [testbench](verification/x2_dual_pad_tb.sv) drives each pad pair in both directions using logic levels. The test covers wiring only. It does not measure current capacity or exercise array transactions.

## Connect your design

The [frame wrapper](verilog/rtl/double_wide_openframe_project_wrapper.v) instantiates [`x2_macro_wrapper`](verilog/rtl/x2_macro_wrapper.v) as `mprj`. The X2 instance is `mprj.u_wb_slave`. Keep that instance path and the frame’s top-level ports when using the supplied placement and routing scripts.

If your design needs array access, make these changes in your integration branch.

1. **Connect the bus.** Replace the constant inputs and open outputs at `u_wb_slave` in [x2_macro_wrapper.v](verilog/rtl/x2_macro_wrapper.v). Connect your master to the signals below.
2. **Include your RTL.** Add new source files to `VERILOG_FILES` in [config.json](openlane/double_wide_openframe_project_wrapper/config.json) and the [simulation file list](verilog/includes/includes.rtl.openframe_user_project). The [standalone test runner](verification/test_x2_wrapper.py) also lists its source files explicitly.
3. **Update the checks.** The [testbench](verification/x2_dual_pad_tb.sv) expects idle bus inputs and the [layout checker](verification/verify_x2_connections.py) expects the 33 response pins to be open. Replace those expectations with checks for your transactions and routed connections. Review [timing constraints](docs/your_design.md#timing-limits-and-open-checks) for any new clocks or I/O.

| Direction at X2 | Wishbone signals |
|---|---|
| Master to X2 | `wbs_cyc_i`, `wbs_stb_i`, `wbs_we_i`, `wbs_sel_i[3:0]`, `wbs_adr_i[31:0]`, `wbs_dat_i[31:0]` |
| X2 to master | `wbs_ack_o`, `wbs_dat_o[31:0]` |
| Already wired | `wb_clk_i` and `user_clk` share GPIO 55. `wb_rst_i` and `user_rst` share GPIO 54. |

Use address `0x30000004` and enable all four byte lanes (`wbs_sel_i = 4'hF`). Set `wbs_we_i` for writes and clear it for reads. Hold `wbs_cyc_i` and `wbs_stb_i` high with the request stable until `wbs_ack_o`, then release both before the next transfer. Sample read data on acknowledgment.

The [behavioral model](verilog/beh_model/Neuromorphic_X2_wb_beh.v) accepts the first three writes after reset as configuration words. See the [GEN1 register and startup guide](https://github.com/Baavanes/Neuromorphic_X2/blob/d674a4ac561ba488565240e0f75c6c9d33094e07/README.md#wishbone-access-and-startup) for the configuration words and command format.

## GPIO assignments

These are frame GPIO indices. Check the [frame pinout](docs/double_wide.md#gpio-numbering) when translating them to package pins.

| GPIO | Direction at chip | Function |
|---|---|---|
| 55 | Input | Shared 10 MHz clock |
| 54 | Input | Active-high reset. Hold high for at least three complete clock cycles (300 ns at 10 MHz). |
| 49, 50, 58 | Input | `ScanInDR`, `ScanInDL`, `ScanInCC`, respectively |
| 57 | Output | `ScanOutCC`, always enabled |
| 59 | Input | `TM`, low for functional mode |
| 51–53, 56 | Input | Spare inputs with no internal pull |

The [digital map](openlane/double_wide_openframe_project_wrapper/x2_digital_map.json) assigns seven signals. The 22 analog pads and 34 spare inputs account for the remaining GPIOs.

### Analog connections and power

**Bond both GPIOs in each row to the same external source.** The physical flow joins the two protected `analog_io` terminals before routing to X2. Independent drivers on the same pair can contend.

| X2 input | GPIO pair | Frame edge |
|---|---|---|
| `VCC_SNEAK` | 18 and 29 | North |
| `Vcc_read` | 19 and 28 | North |
| `Vcc_set` | 30 and 34 | North |
| `Vcc_wl_read` | 20 and 27 | North |
| `Vcc_wl_set` | 24 and 26 | North |
| `Vcc_wl_reset` | 31 and 33 | North |
| `dc_bias` | 46 and 47 | West |
| `Iref` | 40 and 41 | West |
| `Vbias` | 37 and 39 | West |
| `Vcomp` | 42 and 43 | West |
| `Bias_comp2` | 44 and 45 | West |

> [!IMPORTANT]
> **Resolve the supply conflicts before power-up.** The frame’s `vdda` and `vdda1` domains need review against X2’s `VDDA1` and `VDDA2` requirements. The `VCC_SNEAK` pad voltage also needs review. See the [supply map, bias sequence and bond plan](docs/power.md).

Open [docs/X2_analog_map.html](docs/X2_analog_map.html) locally in a browser to trace each pair. The map shows the planned routes. North inputs use six 2 × 2 via4 arrays per vertical M4 stripe. West inputs use 8 × 3 via3 arrays at both ends of each horizontal M3 stripe. Verify all 208 planned taps against the new GDS. See the [routing details](docs/double_wide.md#analog-connections) and [machine-readable pad map](openlane/double_wide_openframe_project_wrapper/x2_pad_map.json).

## Build the wrapper

Use Linux, Bash, Make, Docker and an installed SKY130A PDK. The [flow guide](docs/flow.md) lists the pinned PDK revision and resource requirements. Use the Make targets below to run LibreLane 2.4.6. Running `config.json` alone skips the custom analog and power routing steps.

From the repository root, set `PDK_ROOT` to your Ciel cache or the directory containing `sky130A/`. Even `make verify` checks for the PDK. Running `make` without a target starts hardening.

```bash
export PDK_ROOT="$HOME/.ciel"
tag="X2_$(date -u +%Y%m%d_%H%M%S)"
make verify && make harden TAG="$tag"
```

Use a fresh tag for each build. The hardening flow includes a gate-level check. The default run directory is `openlane/double_wide_openframe_project_wrapper/runs/`. Set `X2_RUNS_DIR` before running Make to use a different location.

| Location under the run directory | What to review |
|---|---|
| `<tag>_FIXED/` | Check that `exit_code` contains `0`. Review `analog.json`, `power.json`, `x2_connections.json`, `gates.log` and `metrics.log`. |
| `<tag>/` | Review DRC, LVS, XOR, antenna and timing results. The final design files are under `final/`. |

After a successful build, use the same tag to repeat the gate test and export the results to a new `build/<tag>/` directory.

```bash
make verify-gl TAG="$tag" && bash scripts/sync_views_from_run.sh "$tag"
```

For full-frame assembly, follow the [assembly instructions](docs/flow.md#verification-and-artifacts) with the new wrapper GDS and its matching route plan.

### Inspecting the published layout

Run `make check-views` to verify the [checksums](signoff/views.json). Run `make views` in a clean checkout to restore the compressed files. Open `gds/double_wide_openframe_project_wrapper.gds` in KLayout for the routed wrapper. The separate `gds/Neuromorphic_X2_wb.gds` contains only the X2 pin geometry. If an older copy is already unpacked, use a fresh checkout to avoid mixing layouts.

## Design inputs and sources

The [input manifest](docs/inputs.json) records revisions and checksums. Use the [X2 GDS](gds/Neuromorphic_X2_wb.gds), [LEF](lef/Neuromorphic_X2_wb.lef), [Liberty file](lib/Neuromorphic_X2_wb.lib) and [Verilog stub](verilog/gl/Neuromorphic_X2_wb.v) for physical integration. Use the [behavioral model](verilog/beh_model/Neuromorphic_X2_wb_beh.v) for simulation.

| Source | Role |
|---|---|
| [ChipFoundry user project](https://github.com/chipfoundry/dw_openframe_user_project/tree/0e391a4e92e18fe1072d5cf8be33d04341287d36) | Base repository, dimensions, ports, pin template and primary power grid |
| [Neuromorphic X2](https://github.com/Baavanes/Neuromorphic_X2/tree/d674a4ac561ba488565240e0f75c6c9d33094e07) | GEN1 GDS, LEF, Liberty and Wishbone behavioral model |
| [December tapeout](https://github.com/Baavanes/sky130-reram-fpga/tree/a6075b73201a99774b70ba514738c18539344885) | Analog launch widths, via arrays and power connection reference |
| [Double-Wide frame](https://github.com/chipfoundry/double_wide_openframe/tree/c7d2880c0abd5d2a2f52a8a071e61217ab30f884) | External harness for assembly verification |

The X2 GDS exposes the macro pins. Wrapper checks stop at those pins. Internal array behavior, pad current limits, package resistance and electromigration need separate verification.
