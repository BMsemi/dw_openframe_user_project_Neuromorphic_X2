# Neuromorphic X2 on ChipFoundry Double-Wide OpenFrame

**X2NF3 is a no-fill reference for customer RTL development and physical integration.** It places one 512 × 512 GEN1 `Neuromorphic_X2_wb` in the 63-GPIO wrapper. You can inspect the routed design, simulate the interface and rebuild it before adding your own logic. The release contains no FPGA, processor, SPI controller or Wishbone master.

> [!WARNING]
> **Resolve supply compatibility before power-up.** The frame and X2 specify different voltages for two shared domains. Review the [open electrical checks](#open-electrical-checks) and [power and bond plan](docs/power.md) with the frame and IP owners. The supplied X2 GDS contains pin geometry only. This release has no production tapeout approval.

| To do this | Start here |
|---|---|
| Inspect routing in KLayout | [Routed wrapper GDS](gds/double_wide_openframe_project_wrapper.gds.gz) · [Routed DEF](def/double_wide_openframe_project_wrapper.def.gz) · [Analog route map](docs/X2_analog_map.html) |
| See the wrapper inside the 63-GPIO pad frame | [Assembled Double-Wide GDS](signoff/double_wide_openframe_project_wrapper/assembly/X2_only_assembled.gds.gz) · [Frame connectivity audit](signoff/double_wide_openframe_project_wrapper/assembled.json) |
| Start a customer design | [RTL check](#run-the-rtl-check) · [Integration steps](#connect-your-design) · [GPIO assignments](#gpio-assignments) · [Build](#build-the-wrapper) |
| Review verification coverage | [X2NF3 results and limitations](signoff/README.md) · [Checksums](signoff/views.json) |

The **wrapper** contains zero filler cells and zero decaps. It keeps 12 signal and clock buffers, 71 tie cells for the idle slave, four antenna diodes, 66 local well taps and the two fixed power bridges. Static pad controls use their own GPIO loopback signals directly. The packaged wrapper and assembled frame are alternative views of the same design. Instantiate X2 only once.

The published X2NF3 build passed Magic and KLayout DRC, Netgen LVS, layout XOR, antenna, gate simulation and connectivity checks. These results apply to the reference build. There are no constrained setup or hold paths in this configuration. Recheck timing and physical rules after adding customer logic.

## Run the RTL check

Use Git, Python 3 and Icarus Verilog (`iverilog` and `vvp`). This check runs without Docker or a PDK.

```bash
git clone https://github.com/BMsemi/dw_openframe_user_project_Neuromorphic_X2.git
cd dw_openframe_user_project_Neuromorphic_X2
python3 -B scripts/fetch_x2.py --check
python3 -B verification/test_x2_wrapper.py verilog/beh_model/Neuromorphic_X2_wb_beh.v
```

A passing run prints this line.

```text
PASS 11 pairs, 22 bidirectional alias checks, spare inputs, 10 MHz clocks, reset, scan wiring, idle Wishbone
```

The [testbench](verification/x2_dual_pad_tb.sv) drives each pad pair in both directions using logic levels. The test covers wiring only. It does not measure current capacity or exercise array transactions.

## Connect your design

First reproduce the standalone build on a clean branch. Use the [wrapper RTL](verilog/rtl/double_wide_openframe_project_wrapper.v) and [X2 wrapper](verilog/rtl/x2_macro_wrapper.v) as your starting point. The delivered GDS shows existing routing. Adding logic requires a new place-and-route run from source.

1. **Preserve the frame interface.** Keep the top name `double_wide_openframe_project_wrapper`, its ports, the [pin template](openlane/double_wide_openframe_project_wrapper/pin_template.def), `fixed_dont_change/` bridges and PDN file. The scripts look up `mprj.u_wb_slave` and the reset driver by instance name.
2. **Plan placement and routing.** The wrapper is 6754.63 × 4766.63 µm. X2 spans (1350, 600) to (5250, 4350) µm at orientation N. Reserve the [X2 LEF](lef/Neuromorphic_X2_wb.lef) obstructions, pin access, analog joins and feed lines, power ring, straps, rails and via landings. Use the DEF to check available space. Areas without fill may still contain wiring. Keep the 22 protected analog pads dedicated to X2.
3. **Include your RTL.** Instantiate the customer block inside the wrapper and add its sources to `VERILOG_FILES` in [config.json](openlane/double_wide_openframe_project_wrapper/config.json), the [RTL file list](verilog/includes/includes.rtl.openframe_user_project) and the [test runner](verification/test_x2_wrapper.py). For new hard macros include matching LEF, GDS, netlist, timing views, placement and supply connections. Update the instance checks in [x2_seed.py](openlane/double_wide_openframe_project_wrapper/x2_seed.py) for any additional blocks.
4. **Assign customer GPIOs.** Choose spare indices from the table below. Read `gpio_in[i]` for inputs. For each new output or bidirectional pad, update its mode and the corresponding `io_out` and `io_oeb` in the generated [GPIO configuration](verilog/rtl/CF_gpio_config.v). The reference feeds `scanout_cc` to `io_out` and enables only GPIO 57. Change the data source and output enable together. Update the pad map, testbench and extracted port expectations for any reassignment.
5. **Connect Wishbone if you need array access.** Route your master into `x2_macro_wrapper`. Replace the constant request inputs and open response ports at `u_wb_slave`. The standalone design holds all requests low, so it cannot configure or command the array.
6. **Adapt the physical flow and tests.** Follow the [customer implementation checklist](docs/flow.md#customer-implementation-checklist) before running the modified design. Replace the idle-slave assumptions in the [testbench](verification/x2_dual_pad_tb.sv) and [connection checks](verification/verify_x2_connections.py) with assertions for your own traffic and physical connections.

### Wishbone transactions

| Direction at X2 | Wishbone signals |
|---|---|
| Master to X2 | `wbs_cyc_i`, `wbs_stb_i`, `wbs_we_i`, `wbs_sel_i[3:0]`, `wbs_adr_i[31:0]`, `wbs_dat_i[31:0]` |
| X2 to master | `wbs_ack_o`, `wbs_dat_o[31:0]` |
| Already wired | `wb_clk_i` and `user_clk` share GPIO 55. `wb_rst_i` and `user_rst` share GPIO 54. |

Use address `0x30000004` and enable all four byte lanes (`wbs_sel_i = 4'hF`). Set `wbs_we_i` for writes and clear it for reads. Hold `wbs_cyc_i` and `wbs_stb_i` high with the request stable until `wbs_ack_o`, then release both before the next transfer. Sample read data on acknowledgment. A wrong address or partial byte select receives no ACK in the GEN1 model. A write ACK indicates FIFO acceptance. Command completion can come later.

The [behavioral model](verilog/beh_model/Neuromorphic_X2_wb_beh.v) accepts the first three writes after reset as configuration words. See BMsemi's [configuration words](https://github.com/BMsemi/Neuromorphic_X2/blob/ef0584ed14407d0f6971defa0ff5fd92004d1a8a/hdl/beh_model/README.md#configuration) and [command format](https://github.com/BMsemi/Neuromorphic_X2/blob/ef0584ed14407d0f6971defa0ff5fd92004d1a8a/hdl/beh_model/README.md#command-format).

## GPIO assignments

These are frame GPIO indices. Check the [frame pinout](docs/double_wide.md#gpio-numbering) when translating them to package pins.

| GPIO | Direction at chip | Function |
|---|---|---|
| 55 | Input | Shared 10 MHz clock |
| 54 | Input | Active-high reset. Hold high for at least three complete clock cycles (300 ns at 10 MHz). |
| 49, 50, 58 | Input | `ScanInDR`, `ScanInDL`, `ScanInCC`, respectively |
| 57 | Output | `ScanOutCC`, always enabled |
| 59 | Input | `TM`, low for functional mode |
| 0–17, 21–23, 25, 32, 35–36, 38, 48, 51–53, 56, 60–62 | Input | 34 spare inputs with no internal pull |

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

## Open electrical checks

| Item | Required before hardware release |
|---|---|
| Analog rail voltages | The [frame specification](https://github.com/chipfoundry/dw_openframe_user_project/blob/0e391a4e92e18fe1072d5cf8be33d04341287d36/docs/double_wide.md#power) describes `vdda` and `vdda1` as 3.3 V domains. They feed X2 `VDDA1` and `VDDA2`, specified at 3.00 V and 1.80 V respectively. Obtain approval for the pad supplies and logic thresholds at the required levels, or revise the mapping and rerun verification. |
| Pad and ESD limits | Verify the 2.00 V `VCC_SNEAK` input on GPIOs 18/29 against the proposed 1.80 V `vdda1` domain. Confirm clamp behavior, powered-off limits, sequencing, reference grounds and allowable pin voltages for every bias. Follow the [GEN1 requirements](https://github.com/BMsemi/Neuromorphic_X2/blob/ef0584ed14407d0f6971defa0ff5fd92004d1a8a/README.md#clock-reset-and-bias-connections). |
| Current and reliability | Supply DC and pulse loads, allowed voltage drop, package and bond models, pad ratings and thermal corners. Check current sharing, IR drop and electromigration through both bonds, the narrow pad exits, shared buses, vias and return paths. The [resistance estimates](signoff/double_wide_openframe_project_wrapper/X2_analog_pairs.csv) assume equal source voltages and a 1 mA load. They establish neither a current rating nor equal sharing. |
| Timing and implementation | Add actual clock and I/O constraints and characterized X2 corners. Check setup, hold, reset release, clock crossings, antenna, tap spacing, decap needs and density after placement. Use production macro views for device-level verification and repeat full-frame DRC, LVS, extraction and the applicable ChipFoundry precheck. |

## Build the wrapper

Follow the [ChipFoundry Double-Wide quick start](https://github.com/chipfoundry/dw_openframe_user_project/blob/0e391a4e92e18fe1072d5cf8be33d04341287d36/README.md#quick-start) with the X2-specific steps below. Use Linux, Git, Bash, Python 3 with pip, Docker for setup, simulation and precheck, and Nix for hardening. Run each step in the same shell and stop if a command fails.

### 1. Clone the project and install the ChipFoundry CLI

Use an active Python virtual environment. If you already cloned the project for the RTL check, start in its root directory and skip the first two commands.

```bash
git clone https://github.com/BMsemi/dw_openframe_user_project_Neuromorphic_X2.git
cd dw_openframe_user_project_Neuromorphic_X2
python3 -m pip install chipfoundry-cli
```

### 2. Initialize the Double-Wide project

Choose `double_wide` when prompted for the project type.

```bash
cf init
```

### 3. Set up the frame and verify the X2 files

```bash
cf setup
python3 -B scripts/fetch_x2.py --ensure
```

The second command checks the five files from [BMsemi/Neuromorphic_X2](https://github.com/BMsemi/Neuromorphic_X2) against the [input manifest](docs/inputs.json) and fetches any missing files.

### 4. Run the chip-level RTL simulation

```bash
cf verify --list
cf verify --all
```

### 5. Harden the macro, then the wrapper

ChipFoundry’s counter example runs `cf harden user_proj_counter` first. **Skip that command here.** This project uses the pre-hardened `Neuromorphic_X2_wb` macro verified in Step 3. The wrapper is the only hardening target in this checkout.

If you add a customer macro with its own `openlane/<macro>/config.json`, run `cf harden <macro>` with its actual name before hardening the wrapper.

Load the [X2 routing plugin](openlane/librelane_plugin_x2.py) and check the [wrapper configuration](openlane/double_wide_openframe_project_wrapper/config.json). Repeat the export in each new shell.

```bash
export PYTHONPATH="$PWD/openlane${PYTHONPATH:+:$PYTHONPATH}"
cf harden --list
cf harden double_wide_openframe_project_wrapper --list-from-steps
```

Confirm the list includes `X2.CheckInputs`, `X2.Seed`, `X2.Digital`, `X2.LocalTaps` and `X2.Verify`. These steps handle the analog pad pairs, supply connections and layout checks. Then harden the wrapper with a fresh run tag.

```bash
tag="X2_$(date -u +%Y%m%d_%H%M%S)"
cf harden double_wide_openframe_project_wrapper --use-nix --tag "$tag"
```

ChipFoundry exports the new GDS to `gds/double_wide_openframe_project_wrapper.gds` and reports to `signoff/double_wide_openframe_project_wrapper/`. The tagged run is in `openlane/double_wide_openframe_project_wrapper/runs/$tag/`.

### 6. Run the gate-level simulation and precheck

After hardening succeeds, test the exported gate netlist and run the complete precheck, including LVS.

```bash
cf verify --all --sim gl && cf precheck
```

See the [flow guide](docs/flow.md) for expected results and troubleshooting. The [full-frame assembly check](docs/flow.md#verification-and-artifacts) is a separate step.

### Inspecting the published layout

Use a **separate clean checkout** to inspect the archived X2NF3 layout. `python3 -B scripts/restore_views.py --check` verifies the [published checksums](signoff/views.json). `python3 -B scripts/restore_views.py` unpacks the wrapper GDS, powered netlist and other archived files. Open `gds/double_wide_openframe_project_wrapper.gds` in KLayout. The separate `gds/Neuromorphic_X2_wb.gds` contains only X2 pin geometry. A fresh `cf harden` writes new plain files alongside the archived compressed copies.

## Design inputs and sources

The wrapper includes five files from [BMsemi/Neuromorphic_X2](https://github.com/BMsemi/Neuromorphic_X2). The [input manifest](docs/inputs.json) pins the commit, upstream paths and SHA-256 checksums. `python3 -B scripts/fetch_x2.py --check` verifies them offline. `--ensure` restores missing files and stops on local edits. To deliberately replace local copies with the pinned originals, run `python3 -B scripts/fetch_x2.py` without options.

Use the [X2 GDS](gds/Neuromorphic_X2_wb.gds), [LEF](lef/Neuromorphic_X2_wb.lef), [Liberty file](lib/Neuromorphic_X2_wb.lib) and [Verilog stub](verilog/gl/Neuromorphic_X2_wb.v) for physical integration. Use the [behavioral model](verilog/beh_model/Neuromorphic_X2_wb_beh.v) for simulation.

| Source | Role |
|---|---|
| [ChipFoundry user project](https://github.com/chipfoundry/dw_openframe_user_project/tree/0e391a4e92e18fe1072d5cf8be33d04341287d36) | Base repository, dimensions, ports, pin template and primary power grid |
| [Neuromorphic X2](https://github.com/BMsemi/Neuromorphic_X2/tree/ef0584ed14407d0f6971defa0ff5fd92004d1a8a) | GEN1 GDS, LEF, Liberty, Verilog stub and Wishbone behavioral model |
| [December tapeout](https://github.com/Baavanes/sky130-reram-fpga/tree/a6075b73201a99774b70ba514738c18539344885) | Analog launch widths, via arrays and power connection reference |
| [Double-Wide frame](https://github.com/chipfoundry/double_wide_openframe/tree/c7d2880c0abd5d2a2f52a8a071e61217ab30f884) | External harness for assembly verification |

The X2 GDS exposes the macro pins. Wrapper checks stop at those pins. Internal array behavior, pad current limits, package resistance and electromigration need separate verification.
