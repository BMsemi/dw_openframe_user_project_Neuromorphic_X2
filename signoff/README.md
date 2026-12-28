# Single 512 × 512 X2 on ChipFoundry Double-Wide

**Historical results for the build at 2813c45.** These checks predate removal of the bridge and do not validate the current RTL. The wrapper contains one `mprj.u_wb_slave` X2, an SPI-to-Wishbone bridge and the two stock physical power bridges. The design excludes the customer FPGA, X1 macros and template counter. Each of the 11 analog inputs has a permanent pair of protected GPIO connections. Bond both pads to the same source.

[Interactive pad map](../docs/X2_analog_map.html) · [Connections and predicted current split](double_wide_openframe_project_wrapper/X2_analog_pairs.csv) · [Tap comparison](double_wide_openframe_project_wrapper/X2_tap_comparison.csv) · [Source revisions and SHA-256](../docs/inputs.json)

## What the VM built

The local branch `x2-single-dual-feed` starts at [ChipFoundry 0e391a4](https://github.com/chipfoundry/dw_openframe_user_project/tree/0e391a4e92e18fe1072d5cf8be33d04341287d36). The four imported views match [X2 d674a4a](https://github.com/Baavanes/Neuromorphic_X2/tree/d674a4ac561ba488565240e0f75c6c9d33094e07) byte for byte. The [December reference](https://github.com/Baavanes/sky130-reram-fpga/tree/a6075b73201a99774b70ba514738c18539344885) informed supply assignments, analog entry widths and via arrays. The frame check used [ChipFoundry c7d2880](https://github.com/chipfoundry/double_wide_openframe/tree/c7d2880c0abd5d2a2f52a8a071e61217ab30f884).

The 3900 × 3750 µm macro sits at (1350, 600) µm in the 6754.63 × 4766.63 µm wrapper, orientation N. The assembled frame translates the wrapper by (210.685, 210.685) µm. The pin template and fixed power cells are unchanged. The flow extends signal access 2.5 µm inward in the working database. The power grid retains the stock 20 µm core rings and adds connections to all X2 supply terminals.

The original local flow source revision before publication was `902f0cd67e442881caef890648cb4a0056b9547c`. The cocotb VM ran LibreLane 2.4.6 Classic from the user project's `openlane` configuration with SKY130A revision `0fe599b2afb6708d281543108caf8310912f54af`. The implementation ran in stages. A fresh template run reproduced the seeded DEF, analog plan, clock-tree DEF and digital repair DEF byte for byte. The retained implementation used global routing X2T5, detailed routing X2T12 and the filled extraction and stream-out X2FINAL. Magic and KLayout checks branched from the same post-XOR design to run concurrently. See [reproduction instructions](../docs/flow.md), the [measurement sources](double_wide_openframe_project_wrapper/X2_metrics.json), [timing by corner](double_wide_openframe_project_wrapper/X2_timing.csv) and [raw reports](double_wide_openframe_project_wrapper/reports/).

## Physical and functional verification

| Check | Result |
|---|---|
| [Analog metal and LEF obstructions](double_wide_openframe_project_wrapper/analog.json) | All 11 pairs joined outside X2. All 56 stripes connected at 208 tap sites. No forbidden overlaps on LI or met1–met5. |
| [Power](double_wide_openframe_project_wrapper/power.json) | 470 of 470 X2 supply rectangles connected, 52 frame access windows on 14 distinct rails. |
| [Wrapper interconnect](double_wide_openframe_project_wrapper/nets.json) | 2,218 DEF nets matched 2,218 extracted metal networks without opens or shorts. All 639 X2 rectangles, 129 terminals, 1,248 frame pins and 2,017 standard-cell placements matched. |
| [Full frame geometry](double_wide_openframe_project_wrapper/assembled.json) | 63 protected and 63 unprotected paths located, 22 ESD terminals assigned, 24 supply bonds verified. |
| OpenROAD after detailed routing | Zero detailed-routing, critical disconnect, antenna, setup, hold, capacitance, fanout or slew violations under the applied constraints. |
| STA after extraction | Nine wrapper scenarios, worst setup +93.955 ns and hold +0.308 ns. The IP has one Liberty model, reused across scenarios. |
| RTL and filled gate-level tests | Pad controls, reset, scan, 1 MHz SPI, 10 MHz Wishbone, READ at (511, 511), empty and drained FIFO passed. Gate simulation used the behavioral X2 model without SDF. |
| Magic and KLayout stream comparison | Zero XOR differences. |
| KLayout DRC | Zero errors in the geometry-verified compact copy. |
| Magic DRC and extraction | Zero design-rule errors and zero illegal overlaps on the original GDS. |
| SPICE port audit | 1,248 ports, exactly 11 zero-ohm aliases matching the approved pad pairs. |
| Netgen LVS | [Circuits match uniquely](double_wide_openframe_project_wrapper/reports/X2LVS/03-netgen-lvs/reports/lvs.netgen.rpt). No device, pin, property or net mismatches. |

The recorded flow ran in branches. X2FINAL exited 143 after the finished Magic DRC when its duplicate KLayout step was stopped. [X2MAGIC](double_wide_openframe_project_wrapper/reports/logs/X2MAGIC.log) ran the Magic checker and [X2SIGN](double_wide_openframe_project_wrapper/reports/X2SIGN/02-checker-klayoutdrc/state_out.json) ran the KLayout checker. The first parallel SPICE extraction exceeded the VM memory limit. The X2LVS run restarted from the KLayout checkpoint with the same layout and powered netlist. The X2LVS summary covers KLayout DRC. The verified zero count for Magic DRC is in the [Magic checker state](double_wide_openframe_project_wrapper/reports/X2MAGIC/01-checker-magicdrc/state_out.json). The [port audit](double_wide_openframe_project_wrapper/reports/logs/SPICEFINAL.log) uses the resulting SPICE. The [RTL and gate checks](double_wide_openframe_project_wrapper/reports/logs/FINALCHECK.log) use the filled implementation.

The separate connectivity audit checks explicit body assignments against companion metal terminals and well labels on 64/5 and 64/59. Device and substrate connectivity are outside its metal model. The DRC-only KLayout copy grouped 1,650,429 tap, decap and filler instances. All 1,776,288 expanded placements and all 101 original cell definitions matched, with zero shape or label differences. Three mcon queries used 200 µm tiles and 2 µm borders. The original GDS was used for the physical connectivity audits and Magic extraction.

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
4. **Check asynchronous interfaces.** Input and output delay budgets, clock-domain crossing behavior, reset release and startup ownership need review. See [interface assumptions](../docs/your_design.md). The implementation split four overloaded clock leaves, buffered TM, added digital antenna protection and moved the GPIO 49 buffer and diode 69 µm toward the pad. Global routing reported congestion and some exterior pin-access warnings. Detailed routing and the endpoint audit cleared.
5. **Count coincident vias once.** [The GDS audit](double_wide_openframe_project_wrapper/via_repetitions.json) found 88 repeated met4–met5 via references at overlapping `VDDA1` rectangles. Magic ignores the repeated instances. They add no parallel capacity and none fall at an analog tap site.

