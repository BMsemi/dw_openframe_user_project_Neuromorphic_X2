# One X2 on Double-Wide OpenFrame

The wrapper contains a single GEN1 `Neuromorphic_X2_wb` 512 × 512 array at `mprj.u_wb_slave`. The [SPI bridge](../verilog/rtl/x2_spi_access.v) exposes the macro's Wishbone interface. Two pinless cells connect the primary power rings to the frame.

| Physical item | Location or dimensions |
|---|---|
| [ChipFoundry frame](https://github.com/chipfoundry/double_wide_openframe) | 7176 × 5188 µm |
| `double_wide_openframe_project_wrapper` | 6754.63 × 4766.63 µm |
| X2 macro | 3900 × 3750 µm, lower-left (1350, 600) µm in wrapper coordinates, orientation N |

The frame receives the hardened wrapper by cell name and position. Preserve the [RTL ports](../verilog/rtl/double_wide_openframe_project_wrapper.v), [pin template](../openlane/double_wide_openframe_project_wrapper/pin_template.def) and [fixed supply connections](power.md#power-distribution). The routing stage extends signal access into the wrapper while keeping the external overlaps in place.

## GPIO numbering

The [frame pinout](https://github.com/chipfoundry/double_wide_openframe/blob/c7d2880c0abd5d2a2f52a8a071e61217ab30f884/docs/pinout.md) gives bond coordinates in die coordinates. The north domain boundary falls between GPIOs 29 and 30.

| Edge | GPIOs | Increasing index | Pad analog supply | X2 use |
|---|---|---|---|---|
| East | 0–14 | Bottom to top | `vdda1` | Spare |
| North | 15–29 | Right to left | `vdda1` | Four bias pairs |
| North | 30–34 | Right to left | `vdda2` | Two bias pairs |
| West | 35–48 | Top to bottom | `vdda2` | Five bias pairs |
| South | 49–62 | Left to right | `vdda` | SPI, reset, clock and scan |

## Analog connections

**Both members of each pair share one net.** Use the [bias and package table](power.md#bias-sequence-and-bond-plan) for all eleven assignments and their power-up order. Resolve the [supply conflicts](power.md) before powering hardware.

The wrapper uses 22 ESD-protected `analog_io` terminals. The [GPIO control logic](../verilog/rtl/CF_gpio_config.v) sets mode 0 on these pads, disables their digital receivers and output drivers and leaves the analog multiplexer controls low. All `analog_noesd_io` terminals are unused.

[The route planner](../openlane/double_wide_openframe_project_wrapper/x2_plan.py) joins each pair outside the macro before distributing current to the stripes. The [interactive map](X2_analog_map.html) shows the planned paths.

| Entry | Shared conductor | X2 connections |
|---|---|---|
| North met2 pads | Horizontal met5 link feeding two met4 side rails | Six met5 crossbars per input contact each of its vertical met4 stripes through 2 × 2 via4 arrays. The 24 stripes receive 144 taps. |
| West met3 pads | Vertical met4 link feeding two met5 lines | The lines feed both ends of every horizontal met3 stripe. The 32 stripes receive 64 taps. |

The six north crossbars use three open met5 bands in the [macro LEF](../lef/Neuromorphic_X2_wb.lef). A crossing over a different net's stripe must have no via. Check all 208 planned tap sites against the streamed geometry. Multiple taps reduce the distance to a feed point. The load and the resistance of each path determine the voltage distribution.

## Digital GPIOs

Directions are relative to the wrapper. The [wrapper RTL](../verilog/rtl/double_wide_openframe_project_wrapper.v) assigns 11 digital signals. The other 30 GPIOs outside the analog pairs and these digital signals are spare inputs with no internal pull.

| GPIO | Direction | Function |
|---:|---|---|
| 49 | Input | `ScanInDR` |
| 50 | Input | `ScanInDL` |
| 51 | Input | SPI `CS_N`, active low |
| 52 | Input | SPI MOSI |
| 53 | Output | SPI MISO, output disabled when `CS_N` is high |
| 54 | Input | Active-high X2 and bridge reset |
| 55 | Input | Wishbone clock, 10 MHz |
| 56 | Input | SPI clock, mode 0 |
| 57 | Output | `ScanOutCC` |
| 58 | Input | `ScanInCC` |
| 59 | Input | `TM` |

## Reset and bring-up

Hold GPIO 54 high for at least three complete GPIO 55 clock cycles, 300 ns at 10 MHz. Keep `CS_N` high, SCLK idle low and Wishbone requests inactive during reset. The dedicated frame `resetb` pad and the frame power-on reset signals are separate from this GPIO reset. The wrapper uses GPIO 54 to reset the bridge and macro.

The physical connections tie `user_clk` to the Wishbone clock and `user_rst` to the macro reset. Confirm those ties, deassertion timing and the SPI-to-Wishbone clock crossing with the IP owner. The [X2 behavioral model and register specification](https://github.com/Baavanes/Neuromorphic_X2/blob/d674a4ac561ba488565240e0f75c6c9d33094e07/README.md#wishbone-access-and-startup) describes the three configuration writes required after reset.
