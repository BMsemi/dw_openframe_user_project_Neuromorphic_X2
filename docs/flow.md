# Building the single-X2 wrapper

## Requirements

Use a Linux host with Bash, Docker and the SKY130A installation under `PDK_ROOT`. The tested setup uses `ghcr.io/librelane/librelane:2.4.6` and the Ciel revision `0fe599b2afb6708d281543108caf8310912f54af`. The runner accepts a PDK parent containing `sky130A/libs.tech` or a Ciel cache containing `ciel/sky130/versions/<revision>`. Use a local disk with space for several gigabytes of intermediate views and allow ample RAM and swap for filler insertion, DRC and extraction. The double-wide wrapper has over a million physical cells after filling.

```bash
export PDK_ROOT="$HOME/.ciel"
export X2_JOBS=4
make verify
make harden TAG=X2_run01
make verify-gl TAG=X2_run01
```

Choose a new tag for each build. To place the runs outside the checkout, export `X2_RUNS_DIR` to an absolute path writable by your user. Running `bash run_double_openframe_flow.sh harden X2_run01` is equivalent to the hardening target.

The [configuration](../openlane/double_wide_openframe_project_wrapper/config.json) uses ChipFoundry's LibreLane Classic flow. Calling the configuration on its own omits the custom physical stages needed by this design. The build uses [these pinned inputs](inputs.json). Check the SHA-256 values before substituting views. The behavioral file supplies simulation only. The Verilog stub defines the macro for synthesis.

## Implementation stages

1. Run RTL smoke tests, pad-map checks and the resistance model regression. Start Classic through `Odb.ApplyDEFTemplate` with one placed X2, the original frame pin template and fixed power bridges.
2. Run [x2_seed.py](../openlane/double_wide_openframe_project_wrapper/x2_seed.py) on the database. Extend pad access inward by 2.5 µm and clear conflicting endcaps without moving the exterior pad interface. Merge both BTerms for every input. Generate power connections and analog special wires. The geometry checks use the X2 LEF obstructions and actual pin rectangles. The power-grid connectivity check includes the metal of the two GDS-only bridges in an analysis copy after writing the implementation database.
3. Perform placement, repair and CTS. [x2_digital.py](../openlane/double_wide_openframe_project_wrapper/x2_digital.py) splits clock leaves driving more than 16 sinks, buffers TM and protects a long SPI data connection. OpenROAD legalizes the changes.
4. Continue global routing, antenna repair and timing optimization. [x2_protect.py](../openlane/double_wide_openframe_project_wrapper/x2_protect.py) shortens the GPIO 49 scan input by moving the first buffer and diode 69 microns towards the pad. It places local digital antenna cells at sites derived from post-route reports. It verifies the affected pins and nets against the pinned synthesis. Re-evaluate these sites if the RTL, synthesis, floorplan or tools change.
5. Run detailed routing, antenna checks, filler insertion, RC extraction, multi-corner STA, stream-out, XOR, DRC and LVS. Magic reads via geometry at the parent level for pin aliases and emits zero-ohm links for physically shorted ports. Only the two pinless power bridges are flattened in Netgen. The X2 macro remains a black box.
6. Verify the original KLayout stream, actual DEF endpoints, SPICE ports and gate simulation. Generate a wrapper LEF from OpenDB. Review nonzero metrics and all errors before accepting any output.

The exposed clocks are 10 MHz on GPIO 55 and 1 MHz on GPIO 56. They are constrained as asynchronous domains. See [interface limitations](your_design.md) for the remaining work on external timing and clock-domain crossings. The supplied X2 Liberty view is reused across standard-cell corners. This does not establish X2 timing across voltage and temperature. The run checks grid connectivity. It does not perform current-based rail signoff.

## Analog geometry and current estimates

The [pad map](../openlane/double_wide_openframe_project_wrapper/x2_pad_map.json) controls the 11 disjoint pairs. The reference launch is 1.30 µm on met3 and 1.60 µm on met4 or met5. The north protected pad neck is 0.50 µm on met2. The ordinary launch uses 1 × 3 via2 and 4 × 3 via3 arrays. The north `VCC_SNEAK` entry uses 3.00 µm met3 and met4 with 1 × 7 via2 and 7 × 7 via3 arrays. Common distribution buses use 3.20 µm, increased to 4.00 µm on the `VCC_SNEAK` met5 bus. See the [tap topology](double_wide.md#analog-connections).

The resistor network assumes equal pad source voltages and 1 mA total distributed uniformly over the stripes of one terminal. It uses nominal SKY130 sheet and cut resistances. Negative tap current means that point of the pin returns current into the distribution mesh in the model. Package and ESD paths, macro loading, temperature, local crowding and allowable current density need additional models. Two bonds and multiple contacts alone give no guarantee of an even split.

The [tap comparison](../verification/compare_x2_taps.py) keeps both pad sources and the full distribution wiring. It opens all but one feed level in the model, sweeps the available levels and compares the result with all taps connected. The first three voltage columns in `X2_tap_comparison.csv` describe the largest voltage difference **within one stripe**. A negative reduction indicates greater variation. The last three columns describe peak voltage loss anywhere on that input. The best single level may differ between the two measures. No alternative layout is fabricated by this calculation.

## Verification and artifacts

Under `openlane/double_wide_openframe_project_wrapper/runs` the directories end in `_PDN`, `_FIXED`, `_CTS`, `_GRT` and the plain tag. The final run contains the streamed views and individual tool reports. Inspect `_FIXED/x2_routes.json`, `x2_resistance.json`, `analog.json`, `power.json`, `x2_connections.json`, `spice_ports.log`, `gates.log`, `metrics.log` and `exit_code`. The build fails on missing checks, residual antenna, fanout, slew, capacitance or timing violations, critical opens, geometry failures, DRC errors or LVS mismatches.

The default `X2_COMPACT_DRC=1` uses a DRC-only copy with repeated physical cells in arrays. The conversion checks placement counts, cell geometry and labels. Three mcon queries in the hash-checked KLayout deck use 200 µm tiles with 2 µm borders. The original streams remain the input for XOR, Magic, assembly and the electrical checks. On a larger machine repeat with `X2_COMPACT_DRC=0 X2_TILE_MCON=0` for the unmodified KLayout deck and hierarchy. The LibreLane 2.4.6 helper quotes signed coordinates in the Magic feedback parser. It preserves the raw feedback and netlists.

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
