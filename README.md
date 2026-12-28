# Neuromorphic X2 on ChipFoundry Double-Wide OpenFrame

This integration places one 512 × 512 GEN1 `Neuromorphic_X2_wb` in the standard `double_wide_openframe_project_wrapper`. The wrapper connects clock, reset, scan, test mode and the analog pins. The X2 Wishbone slave stays idle. No external command path is connected. There is no FPGA fabric, X1 instance or example counter.

**Review the [supply and bias constraints](docs/power.md) before powering hardware.** Each pair of analog GPIOs is permanently shorted in the layout. Connect both bonds to a common external source. The frame supply assignments and current limits require electrical review.

## Previous physical build

**The bundled wrapper GDS, gate netlist, timing views and signoff reports are from [2813c45](https://github.com/BMsemi/dw_openframe_user_project_Neuromorphic_X2/commit/2813c45d82973f5d62115ddd6d20a974389cf97c). They still contain the old bridge or describe that build. A new physical run is required for the current RTL.**

The [VM run report](signoff/README.md) covers that previous implementation. The wrapper passed Magic DRC, KLayout DRC, XOR and Netgen LVS. All nine extracted wrapper timing scenarios met the applied constraints. The paired pads and multiple taps reduce peak loss in the nominal model. Current capacity, pad-voltage compatibility and production macro signoff remain open.

[Routing map](docs/X2_analog_map.html) · [GPIO pairs](signoff/double_wide_openframe_project_wrapper/X2_analog_pairs.csv) · [Tap comparison](signoff/double_wide_openframe_project_wrapper/X2_tap_comparison.csv) · [Timing](signoff/double_wide_openframe_project_wrapper/X2_timing.csv) · [LVS report](signoff/double_wide_openframe_project_wrapper/reports/X2LVS/03-netgen-lvs/reports/lvs.netgen.rpt)

The routed GDS, DEF, Magic layout, netlists and SPEF files are losslessly compressed. The LEF and timing libraries are available directly. To restore the original filenames in a fresh checkout, use Python 3.9 or newer.

```bash
git clone https://github.com/BMsemi/dw_openframe_user_project_Neuromorphic_X2.git
cd dw_openframe_user_project_Neuromorphic_X2
make check-views
make views
```

The restore command checks SHA-256 values before writing. It leaves existing matching files in place and stops if any destination differs. The assembly script in the [flow guide](docs/flow.md) uses the separate ChipFoundry padframe.

## Routing

[Open the interactive routing map](docs/X2_analog_map.html) in a local browser to isolate an input and inspect its two pads, common conductor and taps. The map renders the planned metal. The flow separately checks the streamed GDS.

- Six north inputs use 12 protected GPIOs. Each pair joins outside X2 on met5. Two met4 side rails supply six met5 crossbars through clear windows in the macro LEF. Each of the 24 vertical stripes has six 2 × 2 via4 arrays.
- Five west inputs use 10 protected GPIOs. Each pair joins on met4. Two met5 feeds serve both ends of each of 32 horizontal met3 stripes through 8 × 3 via3 arrays.
- The standard pin template, fixed power cells and ChipFoundry PDN script remain in place. The flow adds X2 power feeds and checks connectivity for all 14 frame rails.

## Build

Use Docker, the LibreLane 2.4.6 image and an installed SKY130A PDK. The ChipFoundry project stores the configuration in `openlane/`. The custom stages are required for the analog connections. Read the [flow guide](docs/flow.md) for the PDK revision, storage requirements, acceptance checks and optional assembly.

```bash
export PDK_ROOT="$HOME/.ciel"
make verify
make harden TAG=X2_run01
make verify-gl TAG=X2_run01
```

See the [frame and GPIO map](docs/double_wide.md), [clock, reset and scan wiring](docs/your_design.md) and [power guide](docs/power.md).

## Inputs

| Source | Role |
|---|---|
| [ChipFoundry user project](https://github.com/chipfoundry/dw_openframe_user_project/tree/0e391a4e92e18fe1072d5cf8be33d04341287d36) | Base repository, dimensions, ports, pin template and primary power grid |
| [Neuromorphic X2](https://github.com/Baavanes/Neuromorphic_X2/tree/d674a4ac561ba488565240e0f75c6c9d33094e07) | GEN1 GDS, LEF, Liberty and Wishbone behavioral model |
| [December tapeout](https://github.com/Baavanes/sky130-reram-fpga/tree/a6075b73201a99774b70ba514738c18539344885) | Analog launch widths, via arrays and power connection reference |
| [Double-Wide frame](https://github.com/chipfoundry/double_wide_openframe/tree/c7d2880c0abd5d2a2f52a8a071e61217ab30f884) | External harness for assembly verification |

X2 is a physical black box. This flow can verify wrapper connections to its pins. The macro's internal implementation, full corner characterization, pad current, package resistance and electromigration require separate data and review.
