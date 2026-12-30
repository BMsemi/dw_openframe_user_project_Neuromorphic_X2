# Neuromorphic X2 on ChipFoundry Double-Wide OpenFrame

This reference wrapper connects one [512 × 512 X2 macro](https://github.com/BMsemi/Neuromorphic_X2) to 29 of the frame’s 63 GPIOs, leaving **34 GPIOs for your design**. The wrapper has no filler or decap cells. Wishbone stays idle until you connect a master.

[Routed wrapper GDS](gds/double_wide_openframe_project_wrapper.gds.gz) · [Routed DEF](def/double_wide_openframe_project_wrapper.def.gz) · [Assembled frame GDS](signoff/double_wide_openframe_project_wrapper/assembly/X2_only_assembled.gds.gz) · [Verification reports](signoff/README.md)

> [!WARNING]
> The X2 GDS contains pin geometry only. Resolve the [supply voltage conflicts](#open-electrical-checks) before power-up. Use production macro views for tapeout.

## Run the RTL check

From the [cloned repository](#1-clone-the-project-and-install-the-cli), check the original wiring with Python 3 and Icarus Verilog. This test runs without Docker or a PDK.

```bash
python3 -B scripts/fetch_x2.py --check
python3 -B verification/test_x2_wrapper.py verilog/beh_model/Neuromorphic_X2_wb_beh.v
```

## Connect your design

1. **Add your RTL** to the [top-level wrapper](verilog/rtl/double_wide_openframe_project_wrapper.v). Register the sources in [config.json](openlane/double_wide_openframe_project_wrapper/config.json), the [RTL file list](verilog/includes/includes.rtl.openframe_user_project) and the [test runner](verification/test_x2_wrapper.py).
2. **Preserve the frame interface.** Keep the top-level name and ports, [pin template](openlane/double_wide_openframe_project_wrapper/pin_template.def), fixed power bridges, power grid and instance names `mprj.u_wb_slave` and `mprj.u_macro_rst_buf`. Check the routed DEF and [X2 LEF](lef/Neuromorphic_X2_wb.lef) for existing routes and obstructions before placing your logic.
3. **Assign [spare GPIOs](#gpio-assignments)** in the top-level wrapper. For each output, set the [pad mode](verilog/rtl/CF_gpio_config.v), `io_out` and `io_oeb` together.
4. **Connect a Wishbone master** for array access. In [x2_macro_wrapper.v](verilog/rtl/x2_macro_wrapper.v), replace the tied-low requests and connect `wbs_ack_o` and `wbs_dat_o` to your master. Use address `0x30000004` with `wbs_sel_i = 4'hF`. Hold each request stable until `wbs_ack_o`. The first three writes after reset configure X2. See the [Wishbone protocol and command format](https://github.com/BMsemi/Neuromorphic_X2/blob/ef0584ed14407d0f6971defa0ff5fd92004d1a8a/hdl/beh_model/README.md#wishbone-transfers).
5. **Update tests and timing constraints** for your design, then [rebuild the wrapper](#build-the-wrapper). Follow the [implementation checklist](docs/flow.md#customer-implementation-checklist) for additional macros, power connections, taps and fill.

## GPIO assignments

All numbers are [frame GPIO indices](docs/double_wide.md#gpio-numbering).

| GPIO | Function |
|---|---|
| 55 | Shared 10 MHz clock for `wb_clk_i` and `user_clk` |
| 54 | Active-high reset for `wb_rst_i` and `user_rst`. Hold high for at least three clock cycles (300 ns at 10 MHz). |
| 49, 50, 58 | Scan inputs `ScanInDR`, `ScanInDL`, `ScanInCC`, respectively |
| 57 | `ScanOutCC` output, always enabled |
| 59 | `TM` input. Drive low for functional mode. |
| 0–17, 21–23, 25, 32, 35–36, 38, 48, 51–53, 56, 60–62 | Spare inputs with no internal pull |

### Analog connections and power

**Bond both pads of each pair to the same external source.** The wrapper shorts each pair before routing it to X2. Reserve all 22 protected analog GPIOs.

| North input | GPIO pair | West input | GPIO pair |
|---|---|---|---|
| `VCC_SNEAK` | 18, 29 | `Vbias` | 37, 39 |
| `Vcc_read` | 19, 28 | `Iref` | 40, 41 |
| `Vcc_wl_read` | 20, 27 | `Vcomp` | 42, 43 |
| `Vcc_wl_set` | 24, 26 | `Bias_comp2` | 44, 45 |
| `Vcc_set` | 30, 34 | `dc_bias` | 46, 47 |
| `Vcc_wl_reset` | 31, 33 | — | — |

Each vertical M4 stripe has six tap locations. Each horizontal M3 stripe has taps at both ends. Open the [analog route map](docs/X2_analog_map.html) locally to trace the planned connections. See the [bond plan and bias sequence](docs/power.md#bias-sequence-and-bond-plan) for voltages and power-up order.

## Build the wrapper

Follow the [ChipFoundry Double-Wide flow](docs/flow.md) on Linux with Git, Bash, a Python 3 virtual environment, Docker and Nix with flakes enabled. Use the same shell for all steps. Stop if a command fails.

### 1. Clone the project and install the CLI

```bash
git clone https://github.com/BMsemi/dw_openframe_user_project_Neuromorphic_X2.git
cd dw_openframe_user_project_Neuromorphic_X2
python3 -m pip install chipfoundry-cli
```

### 2. Initialize the project

Select `double_wide` when prompted.

```bash
cf init
```

### 3. Set up the frame and verify X2

```bash
cf setup
python3 -B scripts/fetch_x2.py --ensure
```

The script checks the five [pinned X2 files](docs/inputs.json) and fetches missing copies.

### 4. Run the chip-level RTL simulation

```bash
cf verify --list
cf verify --all
```

### 5. Harden the macro, then the wrapper

X2 is already hardened. Skip the template's `cf harden user_proj_counter` example. If you added a macro with its own OpenLane configuration, run `cf harden <macro>` with its name first.

```bash
export PYTHONPATH="$PWD/openlane${PYTHONPATH:+:$PYTHONPATH}"
cf harden --list
cf harden double_wide_openframe_project_wrapper --list-from-steps
```

Confirm that the step list includes the [X2 plugin](openlane/librelane_plugin_x2.py) stages `X2.CheckInputs`, `X2.Seed`, `X2.Digital`, `X2.LocalTaps` and `X2.Verify`.

```bash
tag="X2_$(date -u +%Y%m%d_%H%M%S)"
cf harden double_wide_openframe_project_wrapper --use-nix --tag "$tag"
```

### 6. Verify the gate-level design

```bash
cf verify --all --sim gl
```

Find the new GDS under `openlane/double_wide_openframe_project_wrapper/runs/$tag/final/gds/` and review the [verification reports](docs/flow.md#verification-and-artifacts).

**After integrating your design**, move the archived `gds/double_wide_openframe_project_wrapper.gds.gz` out of the precheck copy to avoid overwriting the new `.gds`. Then run `cf precheck` on the integrated design.

## Open electrical checks

- **Check the [supply map](docs/power.md#supply-map) before power-up.** ChipFoundry specifies 3.30 V for `vdda`, `vdda1` and `vdda2`. The wrapper connects `vdda` directly to X2 `VDDA1` (3.00 V) and `vdda1` to `VDDA2` (1.80 V). **Do not apply 3.30 V to either X2 supply pin.** Verify the 2.00 V `VCC_SNEAK` input against the final `vdda1` pad voltage.
- **Check analog current sharing, voltage drop and electromigration** against [pad and bond limits](docs/power.md#current-capacity) using your actual loads.
- **Verify timing, DRC, LVS and full-frame connectivity** on the integrated layout. The reference has no constrained setup or hold paths.
