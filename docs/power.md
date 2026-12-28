# X2 power and external biases

**Resolve two supply conflicts before power-up.** In this wrapper, the frame nets `vdda` and `vdda1` power X2 pins that require 3.00 V and 1.80 V respectively. The [ChipFoundry template](https://github.com/chipfoundry/dw_openframe_user_project/blob/0e391a4e92e18fe1072d5cf8be33d04341287d36/docs/double_wide.md#power) describes both as 3.3 V analog domains. Applying 3.3 V to either would exceed the listed X2 tolerance. Get confirmation from the frame and IP owners that the pad domains can run at the X2 voltages, or revise the supply mapping and repeat the layout checks.

## Supply map

The [wrapper RTL](../verilog/rtl/double_wide_openframe_project_wrapper.v) and [macro power hooks](../openlane/double_wide_openframe_project_wrapper/config.json) connect the five X2 supply terminals as follows.

| X2 terminal | Wrapper rail | X2 nominal | Review item |
|---|---|---:|---|
| `VSS` | `vssd1` | 0.00 V | Common reference for X2 voltages. Check return impedance and ground offsets across domains. |
| `VDDA1` | `vdda` | 3.00 V | Shared with the south GPIO analog domain, including the digital interface pads. |
| `VDDA2` | `vdda1` | 1.80 V | Shared with the east and part of the north pad ring. Check the 2.00 V `VCC_SNEAK` path in this domain. |
| `VDDC1` | `vccd1` | 1.80 V | Also powers the wrapper logic. |
| `VDDC2` | `vccd2` | 1.80 V | Separate digital rail. The IP also calls this terminal `VCCD2`. |

The [GEN1 specification](https://github.com/Baavanes/Neuromorphic_X2/blob/d674a4ac561ba488565240e0f75c6c9d33094e07/README.md#clock-reset-and-bias-connections) gives a ±50 mV tolerance relative to nominal, referenced to `VSS`. Budget source error, pad and wire drops, and return-path voltage together. Absolute maximum ratings and powered-off limits need separate confirmation.

## Bias sequence and bond plan

Each pair of protected `analog_io` terminals is shorted inside the wrapper. **Bond both pads and feed them from one source per pair.** Independent voltage drivers on the same pair can contend. The pad domain identifies the surrounding pad supply. Each bias has its own signal net.

Follow the IP's sequence after resolving supply compatibility. Connect `VSS` first. Establish `VDDA1`, `VDDA2`, `VDDC1` and `VDDC2` before applying the biases in the order below. Coordinate this with the [frame power-on reset requirements](https://github.com/chipfoundry/double_wide_openframe/blob/c7d2880c0abd5d2a2f52a8a071e61217ab30f884/docs/datasheet.md#pad-behaviour-at-power-up). The digital supplies must be valid before the frame releases pad control.

| Order | X2 bias | Nominal | Bond both GPIOs | Pad analog rail |
|---:|---|---:|---|---|
| 1 | `VCC_SNEAK` | 2.00 V | 18 and 29 | `vdda1` |
| 2 | `Vcc_read` | 0.30 V | 19 and 28 | `vdda1` |
| 3 | `Vcc_set` | 3.30 V | 30 and 34 | `vdda2` |
| 4 | `Vcc_wl_read` | 0.70 V | 20 and 27 | `vdda1` |
| 5 | `Vcc_wl_set` | 1.80 V | 24 and 26 | `vdda1` |
| 6 | `Vcc_wl_reset` | 2.60 V | 31 and 33 | `vdda2` |
| 7 | `dc_bias` | 1.50 V | 46 and 47 | `vdda2` |
| 8 | `Iref` | 1.00 V | 40 and 41 | `vdda2` |
| 9 | `Vbias` | 1.60 V | 37 and 39 | `vdda2` |
| 10 | `Vcomp` | 0.90 V | 42 and 43 | `vdda2` |
| 11 | `Bias_comp2` | 0.60 V | 44 and 45 | `vdda2` |

Keep `VCC_SNEAK` externally biased during operation. Its 2.00 V nominal exceeds the 1.80 V required on `vdda1` by 0.20 V. Confirm the permitted pad voltage, clamp current and behavior during ramps and power loss. The IP leaves ramp times, settling times, split-supply operation and shutdown order open. Obtain these limits before defining a board sequence.

Use [the pair map](../openlane/double_wide_openframe_project_wrapper/x2_pad_map.json) with the [frame bond locations](https://github.com/chipfoundry/double_wide_openframe/blob/c7d2880c0abd5d2a2f52a8a071e61217ab30f884/docs/pinout.md). GPIO indices and package pin numbers are separate identifiers. Check all 22 analog bonds, the digital signals and the frame's 24 power and ground bond pads against the selected package.

## Power distribution

The [standard PDN script](../openlane/double_wide_openframe_project_wrapper/fixed_dont_change/pdn_cfg.tcl) places both connection cells in orientation N. The cells connect the two outer met3 windows of each east supply pad to the corresponding 20 µm met4 ring leg through via3 arrays.

| Cell | Lower-left position in wrapper µm | Ring | Middle window on this pad |
|---|---|---|---|
| `dw_vccd1_connection` | (6710.515, 4327.510) | Inner `vccd1` | `vssd1` |
| `dw_vssd1_connection` | (6710.515, 2088.510) | Outer `vssd1` | `vccd1` |

The [X2 grid script](../openlane/double_wide_openframe_project_wrapper/x2_grid.py) routes the middle windows separately and builds inner rings for the other twelve rails. Keep all 14 rail names electrically distinct inside the wrapper. Check 52 met3 supply windows at the frame boundary. These windows include multiple accesses for a single physical pad.

The [routing stage](../openlane/double_wide_openframe_project_wrapper/x2_seed.py) extends 161 horizontal met3 supply contacts to collectors east of X2. The 309 met4 contacts meet met5 straps in the openings defined by the [X2 LEF](../lef/Neuromorphic_X2_wb.lef). Check all 470 supply shapes on the streamed GDS. The connection cells have pinless LEFs. The script adds a copy of their metal and via geometry to the in-memory power check after writing the physical design.

## When the connection macros have to be replaced

Keep `fixed_dont_change/`, `pin_template.def`, the die and core boundaries, ring layers and ring settings together. If a new frame revision moves the pads or ring legs, check the via landing areas again and use matched cell views. Bridging all three met3 windows on either east supply pad would short the two primary rails.

## Current capacity

The [route estimator](../verification/estimate_x2_resistance.py) uses equal source voltages and a uniformly distributed 1 mA total load per signal. It predicts wiring drop and current split under that assumption. Actual current sharing depends on the macro load, protected pad resistance, package and board. Include DC and pulse currents, pulse lengths, duty cycles, temperature and metal and via limits in the electrical review. A connected pair can still carry unequal currents. The behavioral simulation cannot establish a current rating.
