# Building the single-X2 wrapper

## Requirements

Use a Linux host with Bash, Make, Python 3, Git, Docker and the SKY130A installation under `PDK_ROOT`. The tested setup uses `ghcr.io/librelane/librelane:2.4.6` and the Ciel revision `0fe599b2afb6708d281543108caf8310912f54af`. The runner accepts a PDK parent containing `sky130A/libs.tech` or a Ciel cache containing `ciel/sky130/versions/<revision>`. Allow several GB for run directories and enough RAM or swap for global routing, extraction and DRC. The standalone build has 87 signal, tie and diode instances plus 66 local well contacts.

```bash
export PDK_ROOT="$HOME/.ciel"
export X2_JOBS=1 X2_COMPACT_DRC=0 X2_TILE_MCON=0
make verify
make harden TAG=X2_run01
make verify-gl TAG=X2_run01
```

Choose a new tag for each build. To place the runs outside the checkout, export `X2_RUNS_DIR` to an absolute path writable by your user. Running `bash run_double_openframe_flow.sh harden X2_run01` is equivalent to the hardening target.

The [configuration](../openlane/double_wide_openframe_project_wrapper/config.json) uses ChipFoundry's LibreLane Classic flow. Calling the configuration on its own omits the custom physical stages needed by this design. The build sources X2 from [BMsemi/Neuromorphic_X2](https://github.com/BMsemi/Neuromorphic_X2) at the commit in [inputs.json](inputs.json). The runner verifies all five SHA-256 checksums and retrieves missing files before starting Docker. Use `make check-ip` for an offline check or `make fetch-ip` to replace the five local copies from GitHub. The fetch reads `hdl/NEUROMORPHIC_X2_stub.v` into `verilog/gl/Neuromorphic_X2_wb.v` and maps `hdl/beh_model/` to `verilog/beh_model/`. The three physical views keep their upstream paths. The behavioral file supplies simulation only. The Verilog stub defines the macro for synthesis.

## Implementation stages

1. Run RTL smoke tests, pad-map checks and the resistance model regression. Start Classic through `Odb.ApplyDEFTemplate` with one placed X2, the original frame pin template and fixed power bridges.
2. Run [x2_seed.py](../openlane/double_wide_openframe_project_wrapper/x2_seed.py) on the database. Extend pad access inward by 2.5 µm and check the power-bridge clearance without moving the exterior pad interface. Merge both BTerms for every input. Generate power connections and analog special wires. The geometry checks use the X2 LEF obstructions and actual pin rectangles. The power-grid connectivity check includes the metal of the two GDS-only bridges in an analysis copy after writing the implementation database.
3. Perform placement, repair and CTS. [x2_digital.py](../openlane/double_wide_openframe_project_wrapper/x2_digital.py) buffers TM and splits any clock leaves driving more than 16 sinks. It checks the reset and scan connections, then moves the existing GPIO 54, 49 and 58 buffers to balance the pad load and transition time at the X2 pins. OpenROAD legalizes and checks placement.
4. Continue global routing, antenna repair and timing optimization. Recheck pad capacitance and macro input slew after extraction. The placements depend on this frame, X2 orientation and pin map. Revisit them if your integration changes these inputs.
5. Run [x2_local_taps.py](../openlane/double_wide_openframe_project_wrapper/x2_local_taps.py) on the post-global-route database. Check placement, run detailed routing without filler or decap insertion and verify antennas. Extract RC, run multi-corner STA, write both GDS streams, compare XOR and run DRC and LVS. Magic represents shorted terminals with zero-ohm links. The [port check](../verification/verify_x2_spice.py) verifies the 11 analog pairs and 818 direct GPIO controls as connected groups. Only the two pinless power bridges are flattened in Netgen. X2 remains a black box.
6. Verify the original KLayout stream, actual DEF endpoints, SPICE ports and gate simulation. Generate a wrapper LEF from OpenDB. Review nonzero metrics and all errors before accepting any output.

The only clock is GPIO 55 at 10 MHz. See the [interface limitations](your_design.md) for external timing. The supplied X2 Liberty view is reused across standard-cell corners. This does not establish X2 timing across voltage and temperature. The run checks grid connectivity. It does not perform current-based rail signoff.

## Customer implementation checklist

The default build implements the standalone no-fill layout. After adding logic, review each of these items on your integration branch.

- **Placement and supplies.** Keep the fixed power bridges and check the core floorplan, macro PDN connections and all supply domains. Check new block obstructions against the actual analog and power paths. Use the [digital placement helper](../openlane/double_wide_openframe_project_wrapper/x2_digital.py) only after reviewing its assumed reset, scan, TM and clock topology.
- **Well contacts, endcaps and density.** The reference disables `RUN_FILL_INSERTION` and `RUN_TAP_ENDCAP_INSERTION`. [x2_local_taps.py](../openlane/double_wide_openframe_project_wrapper/x2_local_taps.py) groups sparse cells, places local body contacts, removes the reference’s unloaded clock inverter and keeps the unused `wbs_ack_o` visible to LVS. Once you connect the bus or populate the rows, replace that step with the appropriate tap/endcap and fill strategy. For the standard flow, enable both insertion flags, remove the local-tap invocation and its `grep` and `grt=("$fixed/wellties/state.json")` override in [the runner](../run_double_openframe_flow.sh). Pass the original post-global-route state to detailed routing. Review decap requirements, well spacing, rail continuity and foundry density separately.
- **GPIO and bus.** `SYNTH_DIRECT_WIRE_BUFFERING=false` keeps the static GPIO control aliases. Verify the intended pad states and signal drive after changes. Update [SPICE port groups](../verification/verify_x2_spice.py), [bus endpoint checks](../verification/verify_x2_connections.py), [gate tests](../verification/test_x2_gl.py) and [simulation stimuli](../verification/x2_dual_pad_tb.sv) together. Test reset, the three startup writes, ACK timing and real read/write traffic.
- **Timing and final checks.** Update [pnr.sdc](../openlane/double_wide_openframe_project_wrapper/pnr.sdc) and [signoff.sdc](../openlane/double_wide_openframe_project_wrapper/signoff.sdc) for actual clocks, delays and external loads. Inspect min/max paths and exceptions for each corner. Rerun the [wrapper checks](../signoff/README.md), assemble the new frame, and complete the [electrical reviews](../README.md#open-electrical-checks) before release.

## Analog geometry and current estimates

The [pad map](../openlane/double_wide_openframe_project_wrapper/x2_pad_map.json) controls the 11 disjoint pairs. The reference launch is 1.30 µm on met3 and 1.60 µm on met4 or met5. The north protected pad neck is 0.50 µm on met2. The ordinary launch uses 1 × 3 via2 and 4 × 3 via3 arrays. The north `VCC_SNEAK` entry uses 3.00 µm met3 and met4 with 1 × 7 via2 and 7 × 7 via3 arrays. Common distribution buses use 3.20 µm, increased to 4.00 µm on the `VCC_SNEAK` met5 bus. See the [tap topology](double_wide.md#analog-connections).

The resistor network assumes equal pad source voltages and 1 mA total distributed uniformly over the stripes of one terminal. It uses nominal SKY130 sheet and cut resistances. Negative tap current means that point of the pin returns current into the distribution mesh in the model. Package and ESD paths, macro loading, temperature, local crowding and allowable current density need additional models. Two bonds and multiple contacts alone give no guarantee of an even split.

The [tap comparison](../verification/compare_x2_taps.py) keeps both pad sources and the full distribution wiring. It opens all but one feed level in the model, sweeps the available levels and compares the result with all taps connected. The first three voltage columns in `X2_tap_comparison.csv` describe the largest voltage difference **within one stripe**. A negative reduction indicates greater variation. The last three columns describe peak voltage loss anywhere on that input. The best single level may differ between the two measures. No alternative layout is fabricated by this calculation.

## Verification and artifacts

Under `openlane/double_wide_openframe_project_wrapper/runs` the directories end in `_PDN`, `_FIXED`, `_CTS`, `_GRT` and the plain tag. The final run contains the streamed views and individual tool reports. Inspect `_FIXED/x2_routes.json`, `x2_resistance.json`, `analog.json`, `power.json`, `x2_connections.json`, `spice_ports.log`, `gates.log`, `metrics.log` and `exit_code`. The build fails on missing checks, residual antenna, fanout, slew, capacitance or timing violations, critical opens, geometry failures, DRC errors or LVS mismatches.

The no-fill defaults are `X2_COMPACT_DRC=0` and `X2_TILE_MCON=0`. The KLayout check uses the original hierarchy and unmodified PDK deck. Keep compact DRC off for this reference because it expects a populated filler hierarchy. The LibreLane 2.4.6 helper quotes signed coordinates in the Magic feedback parser and preserves the original feedback and netlists.

To check assembly separately, install Python with `klayout.db` and obtain [the pinned frame GDS](https://github.com/chipfoundry/double_wide_openframe/blob/c7d2880c0abd5d2a2f52a8a071e61217ab30f884/gds/double_wide_chip_io.gds.gz). Decompress it as `double_wide_chip_io.gds`. Run from the checkout with new output paths.

```bash
design=double_wide_openframe_project_wrapper
cfg=openlane/$design
runs=${X2_RUNS_DIR:-$cfg/runs}
tag=X2_run01
python3 verification/assemble_x2_dw.py double_wide_chip_io.gds \
    "$runs/$tag"/*-klayout-streamout/"$design.klayout.gds" \
    "$cfg/pin_template.def" lef/Neuromorphic_X2_wb.lef \
    "$runs/${tag}_FIXED/x2_routes.json" X2_assembled.gds --report assembled.json
```

The metal audit checks explicit VPB and VNB body assignments against the paired power terminals and GDS well labels on 64/5 and 64/59. These sit outside the LI-to-met5 metal probe. Use the extracted Magic SPICE and Netgen comparison to assess substrate and well connectivity.

The assembly audit probes the frame interconnect and bias and power paths. Full-chip foundry checks, pad reliability, package review and device-level macro verification remain separate requirements.
