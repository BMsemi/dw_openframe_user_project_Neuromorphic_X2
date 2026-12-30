# Building the single-X2 wrapper

## Requirements

Follow [ChipFoundry’s Double-Wide flow](https://github.com/chipfoundry/dw_openframe_user_project/blob/0e391a4e92e18fe1072d5cf8be33d04341287d36/docs/flow.md). Use Linux, Bash, Git, Python 3 with pip, Docker and Nix with flakes enabled. Keep the [template flake](../flake.nix) and lock file at CI2511 (LibreLane 2.4.6). CLI releases that fetch the flow directly should resolve the same version. Use Nix for wrapper hardening so LibreLane can discover the project plugin. Allow several GB for run directories and sufficient memory for extraction and DRC.

From a new checkout, activate a Python virtual environment and install `chipfoundry-cli`. Run `cf init` and select `double_wide`. Leave the generated `.cf/project.json` local. `cf setup` installs the Double-Wide harness under `caravel/`, SKY130A under `dependencies/pdks/`, the simulation tools and the LibreLane environment. The X2NF3 baseline used SKY130A revision `0fe599b2afb6708d281543108caf8310912f54af`. Check the installed PDK and tool versions before comparing results.

## Run the ChipFoundry flow

The [quick start](../README_CF_FLOW_COMMANDS.md) includes the clone and setup commands. For an initialized checkout, run these commands from its root.

```bash
python3 -B scripts/fetch_x2.py --ensure
export PYTHONPATH="$PWD/openlane${PYTHONPATH:+:$PYTHONPATH}"
design=double_wide_openframe_project_wrapper
tag="X2_$(date -u +%Y%m%d_%H%M%S)"

cf harden --list
cf harden "$design" --list-from-steps
cf verify --list

# Continue after confirming all five X2 steps are listed.
cf verify --all &&
    cf harden "$design" --use-nix --tag "$tag" &&
    cf verify --all --sim gl &&
    cf precheck
```

- **IP.** X2 ships pre-hardened. `--ensure` checks the five inputs against [inputs.json](inputs.json) and retrieves missing copies from [BMsemi/Neuromorphic_X2](https://github.com/BMsemi/Neuromorphic_X2). The physical views keep their upstream paths. The Verilog stub and simulation model map from `hdl/` to `verilog/gl/` and `verilog/beh_model/` respectively. `cf harden --list` should show only the wrapper.
- **Simulation.** `cf verify x2` selects the [X2 pad test](../verilog/dv/cocotb/x2/x2.py). The two `--all` lists select that same test in RTL and gate mode. It drives the shared clock, reset and scan inputs through the pad models and checks GPIO 57 and the output enables. The [include lists](../verilog/includes) use the default GPIO 0 pass-through supplied by the [frame](https://github.com/chipfoundry/double_wide_openframe/blob/c7d2880c0abd5d2a2f52a8a071e61217ab30f884/lvs/double_wide_chip_io/CF_owire_id_passthrough.v). The X2 steps also probe the macro pins and paired analog nets in direct wrapper simulations.
- **Hardening.** Export `PYTHONPATH` in each new shell. Confirm that `--list-from-steps` includes the five X2 steps below. If a step is missing, check that `$PWD/openlane` is on the path in the same shell, the CLI sees `double_wide` and the pinned LibreLane environment is available. Keep the [plugin](../openlane/librelane_plugin_x2.py) and [config](../openlane/double_wide_openframe_project_wrapper/config.json) together. Removing the substitutions bypasses essential routing. Use a fresh tag because reusing a tag can overwrite an earlier run.
- **Precheck.** Review the newly exported plain wrapper GDS and powered Verilog before `cf precheck`. Use `cf precheck --list-checks` to inspect the checks. The complete precheck includes boundary XOR, GPIO settings and LVS against the frame. Resolve every failure and repeat the check after changes. No submission is required to run the local flow.

## Implementation stages

The wrapper uses the template’s Classic flow, fixed pin DEF, PDN Tcl, two power bridges, die and core dimensions. Unlike the example counter shell, this wrapper has standard cells for reset, clock distribution and other connections. It keeps synthesis, CTS, local well contacts and a wrapper LVS check. The X2 [SDC](../openlane/double_wide_openframe_project_wrapper/double_wide_openframe_project_wrapper.sdc) applies the template pad transitions and loopback constants, a 100 ns clock on GPIO 55, reset on GPIO 54 and the analog exclusions.

| Registered step | Position in Classic | Purpose |
|---|---|---|
| `X2.CheckInputs` | Before Yosys reads the design | Check IP hashes, routing plan, resistance estimates, well checks and direct RTL wiring |
| `X2.Seed` | After applying the pin template | Join the 11 pad pairs, route analog and supply nets, check power, and write the route plan |
| `X2.Digital` | After CTS | Adjust clock, reset, TM and scan buffering |
| `X2.LocalTaps` | Immediately before detailed routing | Place local well contacts without adding fillers or decaps |
| `X2.Verify` | After Classic’s manufacturability report | Check the streamed GDS, DEF, extracted SPICE, gates and metrics, then write the wrapper LEF |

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
- **Well contacts, endcaps and density.** The reference disables `RUN_FILL_INSERTION` and `RUN_TAP_ENDCAP_INSERTION`. [x2_local_taps.py](../openlane/double_wide_openframe_project_wrapper/x2_local_taps.py) groups sparse cells, places local body contacts, removes the reference’s unloaded clock inverter and keeps the unused `wbs_ack_o` visible to LVS. Once you connect the bus or populate the rows, replace that step with the appropriate tap/endcap and fill strategy. Update the insertion flags in the wrapper config and remove the `X2.LocalTaps` substitution when using standard tap insertion. Review decap requirements, well spacing, rail continuity and foundry density separately.
- **GPIO and bus.** `SYNTH_DIRECT_WIRE_BUFFERING=false` keeps the static GPIO control aliases. Verify the intended pad states and signal drive after changes. Update [SPICE port groups](../verification/verify_x2_spice.py), [bus endpoint checks](../verification/verify_x2_connections.py), [gate tests](../verification/test_x2_gl.py) and [simulation stimuli](../verification/x2_dual_pad_tb.sv) together. Test reset, the three startup writes, ACK timing and real read/write traffic.
- **Timing and final checks.** Update the [shared wrapper SDC](../openlane/double_wide_openframe_project_wrapper/double_wide_openframe_project_wrapper.sdc) for actual clocks, delays and external loads. Inspect min/max paths and exceptions for each corner. Rerun the [wrapper checks](../signoff/README.md), assemble the new frame, and complete the [electrical reviews](../README.md#open-electrical-checks) before release.

## Analog geometry and current estimates

The [pad map](../openlane/double_wide_openframe_project_wrapper/x2_pad_map.json) controls the 11 disjoint pairs. The reference launch is 1.30 µm on met3 and 1.60 µm on met4 or met5. The north protected pad neck is 0.50 µm on met2. The ordinary launch uses 1 × 3 via2 and 4 × 3 via3 arrays. The north `VCC_SNEAK` entry uses 3.00 µm met3 and met4 with 1 × 7 via2 and 7 × 7 via3 arrays. Common distribution buses use 3.20 µm, increased to 4.00 µm on the `VCC_SNEAK` met5 bus. See the [tap topology](double_wide.md#analog-connections).

The resistor network assumes equal pad source voltages and 1 mA total distributed uniformly over the stripes of one terminal. It uses nominal SKY130 sheet and cut resistances. Negative tap current means that point of the pin returns current into the distribution mesh in the model. Package and ESD paths, macro loading, temperature, local crowding and allowable current density need additional models. Two bonds and multiple contacts alone give no guarantee of an even split.

The [tap comparison](../verification/compare_x2_taps.py) keeps both pad sources and the full distribution wiring. It opens all but one feed level in the model, sweeps the available levels and compares the result with all taps connected. The first three voltage columns in `X2_tap_comparison.csv` describe the largest voltage difference **within one stripe**. A negative reduction indicates greater variation. The last three columns describe peak voltage loss anywhere on that input. The best single level may differ between the two measures. No alternative layout is fabricated by this calculation.

## Verification and artifacts

ChipFoundry exports the plain GDS, DEF, LEF, gate netlist, Liberty and parasitics to the project directories. Check the new `signoff/double_wide_openframe_project_wrapper/metrics.csv` and `openlane-signoff/`. Files already present in the [X2NF3 archive](../signoff/README.md) describe the earlier reference build.

| Under `openlane/$design/runs/$tag/` | What to inspect |
|---|---|
| `*-x2-seed/` | `x2_routes.json`, `x2_resistance.json`, `X2_tap_comparison.csv` and grid reports |
| `*-x2-verify/` | `analog.json`, `power.json`, `x2_connections.json`, SPICE, gate and metrics logs |
| `final/` | `gds/`, `def/`, `lef/`, `nl/`, `pnl/` and `metrics.json` |

Check the CLI exit status, detailed routing errors, DRC, LVS, antenna, XOR and the X2 reports. Inspect actual constrained paths for the integrated design. After a successful hardening run, `bash scripts/sync_views_from_run.sh "$tag"` optionally exports the final views and X2 reports to a new `build/$tag/` directory. This copy is independent of precheck.

To view X2NF3 without rebuilding, use `python3 -B scripts/restore_views.py` in a separate clean clone. This checks published hashes and unpacks the reference files, including the powered Verilog required for `cf verify --all --sim gl`. Keep archived compressed copies separate from any new customer release.

To check assembly separately, install Python with `klayout.db` and obtain [the pinned frame GDS](https://github.com/chipfoundry/double_wide_openframe/blob/c7d2880c0abd5d2a2f52a8a071e61217ab30f884/gds/double_wide_chip_io.gds.gz). Decompress it as `double_wide_chip_io.gds`. Run from the checkout with new output paths.

```bash
design=double_wide_openframe_project_wrapper
cfg=openlane/$design
runs=$cfg/runs
: "${tag:?Set tag to the completed run}"
python3 verification/assemble_x2_dw.py double_wide_chip_io.gds \
    "$runs/$tag"/*-klayout-streamout/"$design.klayout.gds" \
    "$cfg/pin_template.def" lef/Neuromorphic_X2_wb.lef \
    "$runs/$tag"/*-x2-seed/x2_routes.json X2_assembled.gds --report assembled.json
```

The metal audit checks explicit VPB and VNB body assignments against the paired power terminals and GDS well labels on 64/5 and 64/59. These sit outside the LI-to-met5 metal probe. Use the extracted Magic SPICE and Netgen comparison to assess substrate and well connectivity.

The assembly audit probes the frame interconnect and bias and power paths. Full-chip foundry checks, pad reliability, package review and device-level macro verification remain separate requirements.
