# Single 512 × 512 X2 on ChipFoundry Double-Wide

The [routed wrapper GDS](../gds/double_wide_openframe_project_wrapper.gds.gz) and the reports here come from the same single-X2 run. The wrapper has **one** `Neuromorphic_X2_wb` instance, the two standard frame power bridges and the standard cells needed for wiring and control. It has no SPI bridge, Wishbone master, FPGA or processor. The X2 slave stays idle. Each of the 11 analog inputs connects permanently to two protected pads. Bond each pair to the same source.

[Pad map](../docs/X2_analog_map.html) · [Analog connections](double_wide_openframe_project_wrapper/X2_analog_pairs.csv) · [Tap comparison](double_wide_openframe_project_wrapper/X2_tap_comparison.csv) · [Published file checksums](views.json)

## Layouts and extracted files

Use `make check-views` to verify the downloads and `make views` to unpack them. The [wrapper GDS](../gds/double_wide_openframe_project_wrapper.gds.gz) is the integration layout.

| File | Contents |
|---|---|
| [Assembled Double-Wide GDS](double_wide_openframe_project_wrapper/assembly/X2_only_assembled.gds.gz) | The wrapper placed in the pinned ChipFoundry pad frame for inspection. [Assembly checks and hashes](double_wide_openframe_project_wrapper/assembled.json) cover frame connectivity. Full-chip foundry signoff remains separate. |
| [Magic GDS](double_wide_openframe_project_wrapper/reports/X2D/final/mag_gds/double_wide_openframe_project_wrapper.magic.gds.gz) | Independent stream of the same wrapper used for the XOR check. |
| [Extracted SPICE](double_wide_openframe_project_wrapper/reports/X2D/final/spice/double_wide_openframe_project_wrapper.spice.gz) | Magic extraction used for wrapper LVS and the pad-pair check. |
| [OpenDB database](double_wide_openframe_project_wrapper/reports/X2D/final/odb/double_wide_openframe_project_wrapper.odb.xz) | Final routed and filled design for inspection in the OpenROAD version from this build. |
| [Verilog header](double_wide_openframe_project_wrapper/reports/X2D/final/vh/double_wide_openframe_project_wrapper.vh) | Generated wrapper port declaration. |

## What the VM built

The VM ran LibreLane 2.4.6 Classic using the [OpenLane configuration](../openlane/double_wide_openframe_project_wrapper/config.json) and SKY130A revision `0fe599b2afb6708d281543108caf8310912f54af`. The [source revision](https://github.com/BMsemi/dw_openframe_user_project_Neuromorphic_X2/commit/994d763e3c353de1896fe81aca74eeb03899ff67) includes the final buffer placement script. The [input manifest](../docs/inputs.json) identifies the ChipFoundry frame and pinned X2 files. The X2 GDS is an abstract pin view. These checks cover the wrapper up to those pins.

The 3900 × 3750 µm X2 sits at (1350, 600) µm in the 6754.63 × 4766.63 µm wrapper, orientation N. Assembly translates the wrapper by (210.685, 210.685) µm. The working database extends the frame pin access 2.5 µm inward. The pin template, fixed power cells and nominal analog route plan are unchanged.

The build started from `6f3e29e` and ran through clock-tree synthesis under `X2ONLY_CTS`. Extracted load and slew violations prompted movement of the existing reset and scan buffers on GPIOs 54, 49 and 58. The final run reused that CTS database and repeated placement legalization, global routing (`X2D_GRT`), detailed routing, extraction and all subsequent checks (`X2D`). The RTL and timing limits stayed fixed. See the [build instructions](../docs/flow.md), [measurements and sources](double_wide_openframe_project_wrapper/X2_metrics.json) and [raw reports](double_wide_openframe_project_wrapper/reports/X2D/).

## Physical and functional verification

| Check | Result |
|---|---|
| [Cell inventory](double_wide_openframe_project_wrapper/reports/X2D/10-odb-cellfrequencytables/cell.rpt) | One X2, 71 low tie-offs for Wishbone inputs and five antenna diodes. |
| [Analog routing and LEF obstructions](double_wide_openframe_project_wrapper/analog.json) | 11 pairs joined outside X2. All 56 stripes connected at 208 tap sites. No prohibited metal overlaps on LI or met1–met5. |
| [Power connectivity](double_wide_openframe_project_wrapper/power.json) | 470 of 470 X2 supply rectangles, 52 frame access windows and 14 distinct rails. |
| [GDS and DEF connections](double_wide_openframe_project_wrapper/nets.json) | 1,320 logical nets matched 1,320 physical networks. No opens or shorts. All 606 required X2 rectangles, 1,248 frame pins and 907 standard-cell placements matched. The 32 Wishbone read-data outputs and acknowledge are intentionally open. |
| [Assembled frame](double_wide_openframe_project_wrapper/assembled.json) | 63 protected and 63 unprotected GPIO paths, 22 ESD terminals and 24 supply bonds verified. |
| [Post-route checks](double_wide_openframe_project_wrapper/reports/logs/metrics.log) | Zero detailed-routing errors, critical disconnected pins, antenna violations, power-grid connectivity errors or slew, capacitance and fanout violations. |
| [Timing by corner](double_wide_openframe_project_wrapper/X2_timing.csv) | All nine extracted scenarios ran. Setup and hold slack are **N/A** because OpenSTA found no constrained paths. See the [raw corner reports](double_wide_openframe_project_wrapper/reports/X2D/12-openroad-stapostpnr/). |
| [RTL](double_wide_openframe_project_wrapper/reports/logs/rtl.log) and [gate-level simulation](double_wide_openframe_project_wrapper/reports/logs/gates.log) | Pad aliases and controls, spare inputs, 10 MHz clocks, reset, scan wiring and idle Wishbone passed. Tests use the behavioral X2 model without SDF. |
| [Stream comparison](double_wide_openframe_project_wrapper/reports/X2D/16-checker-xor/state_out.json) | Zero Magic versus KLayout XOR differences. |
| [Magic DRC](double_wide_openframe_project_wrapper/reports/X2D/17-magic-drc/reports/drc_violations.magic.rpt) and [extraction](double_wide_openframe_project_wrapper/reports/X2D/22-checker-illegaloverlap/state_out.json) | Zero design-rule errors and zero illegal overlaps on the original stream. |
| [KLayout DRC](double_wide_openframe_project_wrapper/reports/X2D/20-checker-klayoutdrc/state_out.json) | Zero errors using a [verified compact copy](double_wide_openframe_project_wrapper/reports/X2D/18-klayout-drc/drc_only.json) with tiled mcon checks. All 1,768,044 placements matched, with zero geometry or label differences. |
| [Extracted SPICE pins](double_wide_openframe_project_wrapper/reports/logs/spice_ports.log) | 1,248 pins and exactly the 11 intended zero-ohm pad pairs. |
| [Netgen LVS](double_wide_openframe_project_wrapper/reports/X2D/23-netgen-lvs/reports/lvs.netgen.rpt) | Wrapper circuits match uniquely. The X2 internals are black-boxed. |

## Analog network

The north met2 neck is 0.50 µm. Ordinary launches use 1.30 µm met3 and 1.60 µm met4 or met5. The common buses widen to 3.20 µm. `VCC_SNEAK` uses a 3.00 µm entry and 4.00 µm met5 bus. The analog network contains 44 via2, 1,874 via3 and 1,090 via4 cuts.

- The six north pairs join on met5 before splitting to two met4 rails. Six met5 crossbars feed each vertical met4 stripe through 2 × 2 via4 arrays. The 24 stripes have 144 landings across three clear met5 bands.
- The five west pairs join first on met4. Two met5 lines reach both ends of the 32 horizontal met3 stripes through 64 arrays of 8 × 3 via3 cuts.

| Bias | GPIO pair | V | Taps | Estimated pad share | Peak loss, mV/mA | Worst variation within one stripe, mV/mA |
|---|---|---:|---:|---:|---:|---:|
| Vcc_read | 19 + 28 | 0.30 | 36 | 52.54% / 47.46% | 14.518 | 3.154 |
| Vcc_set | 30 + 34 | 3.30 | 36 | 64.2% / 35.8% | 16.809 | 4.072 |
| VCC_SNEAK | 18 + 29 | 2.00 | 36 | 52.92% / 47.08% | 9.664 | 3.145 |
| Vcc_wl_read | 20 + 27 | 0.70 | 12 | 51.68% / 48.32% | 19.283 | 4.918 |
| Vcc_wl_set | 24 + 26 | 1.80 | 12 | 49.75% / 50.25% | 22.924 | 4.956 |
| Vcc_wl_reset | 31 + 33 | 2.60 | 12 | 58.51% / 41.49% | 21.684 | 5.069 |
| Vbias | 37 + 39 | 1.60 | 16 | 27.26% / 72.74% | 18.665 | 5.993 |
| Iref | 40 + 41 | 1.00 | 16 | 53.45% / 46.55% | 16.457 | 5.296 |
| Vcomp | 42 + 43 | 0.90 | 16 | 47.39% / 52.61% | 16.588 | 5.676 |
| Bias_comp2 | 44 + 45 | 0.60 | 8 | 62.35% / 37.65% | 23.289 | 8.968 |
| dc_bias | 46 + 47 | 1.50 | 8 | 61.33% / 38.67% | 29.892 | 9.055 |

[The nominal resistance model](double_wide_openframe_project_wrapper/resistance.json) assumes an equal source voltage at both wrapper edges and a uniform 1 mA total load across the stripes of one input at a time. Values are normalized estimates. The model omits pad and package resistance, internal devices, transients, heating and current crowding. Negative tap values mean local reverse flow through part of the mesh. Neither equal sharing nor a safe current rating follows from the contact count.

For a controlled comparison the model keeps the same wires and pad pair and opens all contacts except one level on each stripe. Using all six levels lowers peak loss on all six vertical signals. Versus the northmost contact alone, worst along-stripe variation falls on five of the six. On `Vcc_set` it rises from 3.800 to 4.072 mV/mA while peak loss falls from 21.402 to 16.809 mV/mA. A single optimally chosen central contact level gives a smaller along-stripe variation on all six vertical signals but a larger peak loss. The delivered layout retains multiple contacts as requested. A load-specific extraction is needed to optimize the tradeoff.

## Issues and actions before release

1. **Resolve pad supplies before power-up.** The reference mapping connects `VDDA1` to `vdda` at 3.0 V and `VDDA2` to `vdda1` at 1.8 V. The standard frame describes both analog domains as 3.3 V. GPIOs 18 and 29 also carry a 2.0 V `VCC_SNEAK` input in the 1.8 V domain. Confirm pad, ESD clamp and sequencing limits with the owners before energizing or revise the rail mapping. See [power and bond plan](../docs/power.md).
2. **Verify actual load and reliability.** Obtain per-input DC and pulse profiles, allowed droop, pad and bond ratings, via current limits and thermal corners. Check the met2 necks, common sections after each join, return paths and ESD network. The flow performs power connectivity checks. Current-based IR drop and electromigration remain open.
3. **Use the production macro for signoff.** The supplied X2 GDS is an abstract pin view. Device-level macro LVS, characterized corner timing and final chip-level checks need the corresponding signoff views. The successful frame connectivity audit covers geometry at the interface.
4. **Establish timing coverage for the integrated design.** The supplied configuration clocks both macro inputs from GPIO 55. The slave command inputs are tied low. All 18 min/max reports say `No paths found`. The large positive raw slack values are tool placeholders, shown as `null` in the metrics and `N/A` in the CSV. The macro has one Liberty model across scenarios. Add the customer's actual clocks and I/O constraints, then verify setup, hold, reset release and clock-domain crossings. The 10 MHz simulation checks wiring only.
5. **Count coincident vias once.** [The GDS audit](double_wide_openframe_project_wrapper/via_repetitions.json) found 88 repeated met4–met5 via references at overlapping `VDDA1` rectangles. Magic ignores the repeated instances. They add no parallel capacity and none fall at an analog tap site.

