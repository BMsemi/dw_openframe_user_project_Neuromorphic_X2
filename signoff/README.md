# Verification of the no-fill X2 wrapper

**Run `X2NF3` passed the standalone wrapper checks.** [Download the wrapper](../gds/double_wide_openframe_project_wrapper.gds.gz) or [open the assembly](double_wide_openframe_project_wrapper/assembly/X2_only_assembled.gds.gz). The wrapper GDS has SHA-256 `97b0044f9aa87d225401ad9977f55a893929560a62930652212e49ce010c32a0` after decompression. The production macro, customer design, full-chip qualification and electrical limits remain outside this result.

## Layouts and extracted files

Run `python3 -B scripts/restore_views.py --check` in a clean checkout to verify the [published hashes](views.json). Use `python3 -B scripts/restore_views.py` to restore compressed views. If a previously unpacked file has a different checksum, start from a clean checkout. See the [customer guide](../README.md#connect-your-design) before changing the design.

| View | Contents |
|---|---|
| [DEF](../def/double_wide_openframe_project_wrapper.def.gz) · [LEF](../lef/double_wide_openframe_project_wrapper.lef) | Routing and wrapper abstract from the same implementation |
| [Powered netlist](../verilog/gl/double_wide_openframe_project_wrapper.v.gz) · [Unpowered netlist](double_wide_openframe_project_wrapper/nl/double_wide_openframe_project_wrapper.nl.v.gz) · [Verilog header](double_wide_openframe_project_wrapper/reports/X2NF3/final/vh/double_wide_openframe_project_wrapper.vh) | Routed connections and interface |
| [OpenDB](double_wide_openframe_project_wrapper/reports/X2NF3/final/odb/double_wide_openframe_project_wrapper.odb.xz) · [Magic layout](../mag/double_wide_openframe_project_wrapper.mag.xz) · [Magic GDS](double_wide_openframe_project_wrapper/reports/X2NF3/final/mag_gds/double_wide_openframe_project_wrapper.magic.gds.gz) · [Extracted SPICE](double_wide_openframe_project_wrapper/reports/X2NF3/final/spice/double_wide_openframe_project_wrapper.spice.gz) | Implementation database and independent stream and extraction |
| [Constraints](double_wide_openframe_project_wrapper/sdc/double_wide_openframe_project_wrapper.sdc) · [SPEF](../spef/multicorner) · [Liberty](../lib/multicorner) · [SDF](double_wide_openframe_project_wrapper/sdf) | Wrapper views for the extracted scenarios. The top-level Liberty and SPEF copies use nominal RC and typical timing. |

## What the VM built

The X2 GDS, LEF, Liberty file and behavioral model in the [current input manifest](../docs/inputs.json) are byte-identical to the X2NF3 inputs. The wrapper now uses the BMsemi stub with the same 129 pins in a different declaration order. For the original X2NF3 stub, see [the archived version](https://github.com/BMsemi/dw_openframe_user_project_Neuromorphic_X2/blob/6120605a5abadefff77661eb45ca82d64fb08aad/verilog/gl/Neuromorphic_X2_wb.v). The layout and reports below are from the original run.

X2NF3 used LibreLane 2.4.6 and SKY130A revision `0fe599b2afb6708d281543108caf8310912f54af`. It uses one worker, no compact DRC and no mcon deck tiling. The implementation started from `d7332fa` with the no-fill changes in this revision. The original `X2NF1` placement and global-route checkpoint supplied the input to `X2NF3`. The [previous runner](https://github.com/BMsemi/dw_openframe_user_project_Neuromorphic_X2/blob/5f137651ae3e4ddd051441944e14c20f7dcd8452/run_double_openframe_flow.sh) used separate stages. The current [ChipFoundry flow](../docs/flow.md) integrates X2 through a LibreLane plugin and uses a shared wrapper SDC. These archived reports do not certify a new build or replace `cf precheck`.

The [GDS inventory](double_wide_openframe_project_wrapper/reports/X2NF3/gds_inventory.json) contains one X2 and two power bridges, 71 idle bus tie cells, 12 buffers, four antenna diodes and 66 well taps. There are **zero decaps and zero fillers** in the wrapper. One contact cell per isolated well keeps the 66 wells tied. The [well placement log](double_wide_openframe_project_wrapper/reports/logs/wellties.log) records placement checks. The unused `wbs_ack_o` has a named, single-terminal net so Netgen sees the scalar port. It drives no load or external pin.

A [clean VM rebuild](double_wide_openframe_project_wrapper/reports/rebuild/comparison.json) with a fresh run directory returned zero. The routed DEF, powered and unpowered netlists, route plan, analog, power and connection reports matched byte for byte. The two GDS streams differed only in their library and structure timestamps. [Additional step reports](double_wide_openframe_project_wrapper/reports/rebuild/X2NF3), including cell counts, XOR and individual corner checks, come from that clean rebuild. The original stream and original signoff reports remain under the paths listed below.

## Physical and functional verification

The [summary](double_wide_openframe_project_wrapper/X2_metrics.json) identifies the exact routed GDS and DEF. Review the [raw metrics](double_wide_openframe_project_wrapper/reports/X2NF3/final/metrics.json) and [manufacturability report](double_wide_openframe_project_wrapper/reports/X2NF3/28-misc-reportmanufacturability/manufacturability.rpt) with the limits below.

| Evidence | Result and scope |
|---|---|
| [Detailed routing](double_wide_openframe_project_wrapper/reports/X2NF3/01-openroad-detailedrouting/openroad-detailedrouting.log) · [Antenna](double_wide_openframe_project_wrapper/reports/X2NF3/03-openroad-checkantennas-1/openroad-checkantennas-1.log) | Zero detailed-route errors and zero violating antenna nets and pins after repair. Global routing flagged intermediate congestion. The final detailed routing and connectivity checks passed. |
| [Magic DRC](double_wide_openframe_project_wrapper/reports/X2NF3/16-magic-drc/reports/drc_violations.magic.rpt) · [KLayout DRC](double_wide_openframe_project_wrapper/reports/X2NF3/17-klayout-drc/reports/drc_violations.klayout.json) · [XOR and electrical metrics](double_wide_openframe_project_wrapper/reports/X2NF3/final/metrics.json) | Zero reported DRC errors, illegal overlaps and stream differences. Zero max capacitance, transition or fanout violations. |
| [Netgen LVS](double_wide_openframe_project_wrapper/reports/X2NF3/22-netgen-lvs/reports/lvs.netgen.rpt) · [JSON](double_wide_openframe_project_wrapper/reports/X2NF3/22-netgen-lvs/reports/lvs.netgen.json) | Circuits match uniquely. X2 internals are a black box. The 33 unused Wishbone responses are intentionally open. |
| [RTL simulation](double_wide_openframe_project_wrapper/reports/logs/rtl.log) · [Gate simulation](double_wide_openframe_project_wrapper/reports/logs/gates.log) · [SPICE port audit](double_wide_openframe_project_wrapper/reports/logs/spice_ports.log) | Idle Wishbone, scan, clock, reset, spare inputs and paired analog controls passed. The extraction preserves all 1,248 ports and verifies the 11 analog pairs and 818 direct GPIO control connections. |
| [Wrapper connectivity](double_wide_openframe_project_wrapper/nets.json) · [Log](double_wide_openframe_project_wrapper/reports/logs/connections.log) | 503 tracked nets and 503 clusters, zero missing or split nets and zero shorted clusters. All 606 required X2 rectangles connect. |
| [Analog](double_wide_openframe_project_wrapper/analog.json) · [Power](double_wide_openframe_project_wrapper/power.json) · [Geometry log](double_wide_openframe_project_wrapper/reports/logs/geometry.log) | All 56 analog and 470 supply rectangles connect. Zero forbidden overlaps with the LEF obstructions. |
| [Assembled frame](double_wide_openframe_project_wrapper/assembled.json) | The 63 protected and 63 unprotected paths, 22 assigned ESD terminals, 24 supply bonds, 14 distinct supply rails and 52 supply windows passed the interface audit. This audit covers analog and power connectivity. |
| [Timing by corner](double_wide_openframe_project_wrapper/X2_timing.csv) · [Min and max reports](double_wide_openframe_project_wrapper/reports/X2NF3/11-openroad-stapostpnr) | All 18 reports say `No paths found`. Setup and hold slack are unavailable. STA requires customer logic, realistic constraints and characterized X2 views. |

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

1. **Verify the [supply map](../docs/power.md#supply-map) before power-up.** The direct `vdda` connection sets a 3.30 V design target for `VDDA1`. Confirm the IP supports that target. Resolve the separate mismatch between the 3.30 V `vdda1` frame domain and the 1.80 V `VDDA2` pin. Check pad and clamp limits for the 2.00 V `VCC_SNEAK` input on GPIOs 18 and 29. Connectivity checks cannot establish voltage compatibility.
2. **Verify actual load and reliability.** Obtain per-input DC and pulse profiles, allowed droop, pad and bond ratings, via current limits and thermal corners. Check the met2 necks, common sections after each join, return paths and ESD network. The flow performs power connectivity checks. Current-based IR drop and electromigration remain open.
3. **Use the production macro for signoff.** The supplied X2 GDS is an abstract pin view. Device-level macro LVS, characterized corner timing and final chip-level checks need the corresponding signoff views. The successful frame connectivity audit covers geometry at the interface.
4. **Establish timing coverage for the integrated design.** The supplied configuration clocks both macro inputs from GPIO 55. The slave command inputs are tied low. All 18 min/max reports say `No paths found`. The large positive raw slack values are tool placeholders, shown as `null` in the metrics and `N/A` in the CSV. The macro has one Liberty model across scenarios. Add the customer's actual clocks and I/O constraints, then verify setup, hold, reset release and clock-domain crossings. The 10 MHz simulation checks wiring only.
5. **Count coincident vias once.** [The GDS audit](double_wide_openframe_project_wrapper/via_repetitions.json) found 88 repeated met4–met5 via references at overlapping `VDDA1` rectangles. Magic ignores the repeated instances. They add no parallel capacity and none fall at an analog tap site.

