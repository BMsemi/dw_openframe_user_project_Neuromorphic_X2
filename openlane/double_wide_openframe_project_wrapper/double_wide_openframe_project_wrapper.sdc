# Based on the ChipFoundry Double-Wide wrapper constraints.
# SPDX-FileCopyrightText: 2026 ChipFoundry
# SPDX-License-Identifier: Apache-2.0
# The X2 interface uses a 10 MHz external clock and active-high reset.
create_clock -name wb_clk -period 100.000 [get_ports {gpio_in[55]}]

# Each pad pair forms a single analog net after X2 pad merging.
# Protect both BTerms at all stages. A secondary net may no longer exist.
set analog_bias_ports [get_ports {
    analog_io[19] analog_io[28]
    analog_io[30] analog_io[34]
    analog_io[18] analog_io[29]
    analog_io[20] analog_io[27]
    analog_io[24] analog_io[26]
    analog_io[31] analog_io[33]
    analog_io[37] analog_io[39]
    analog_io[40] analog_io[41]
    analog_io[42] analog_io[43]
    analog_io[44] analog_io[45]
    analog_io[46] analog_io[47]
}]
set analog_bias_nets [get_nets -quiet {
    analog_io[19] analog_io[28]
    analog_io[30] analog_io[34]
    analog_io[18] analog_io[29]
    analog_io[20] analog_io[27]
    analog_io[24] analog_io[26]
    analog_io[31] analog_io[33]
    analog_io[37] analog_io[39]
    analog_io[40] analog_io[41]
    analog_io[42] analog_io[43]
    analog_io[44] analog_io[45]
    analog_io[46] analog_io[47]
}]
set_ideal_network $analog_bias_ports
set_ideal_network $analog_bias_nets
if {[llength [info commands set_dont_touch]]} {
    set_dont_touch $analog_bias_nets
}
set_false_path -from $analog_bias_ports

# Apply digital design-rule limits to real digital drivers/ports only.  The
# eleven protected analog nets above carry continuous bias voltages, so applying
# slew/capacitance limits to them would both be physically meaningless and
# invite the resizer to break their required direct macro connections.
set digital_design_rule_ports {}
foreach port [get_ports *] {
    if {[lsearch -exact $analog_bias_ports $port] < 0} {
        lappend digital_design_rule_ports $port
    }
}
# OpenSTA accepts these constraints on designs/clocks/ports, not pin objects.
# Internal standard-cell outputs retain their Liberty max-transition/max-cap
# checks; these explicit limits cover the top-level digital interface.
set_max_transition 1.000 $digital_design_rule_ports
set_max_capacitance 0.200 $digital_design_rule_ports
set_max_fanout 16 [current_design]

# ChipFoundry pad transitions and constant GPIO configuration sources.
set_input_transition -max 0.38 [all_inputs]
set_input_transition -min 0.05 [all_inputs]
set_case_analysis 0 [get_ports {gpio_loopback_zero[*]}]
set_case_analysis 1 [get_ports {gpio_loopback_one[*]}]
set_false_path -from [get_ports {gpio_in[54] porb_l porb_h por_l resetb_l resetb_h}]

set_output_delay [expr 100 * 0.2] -clock [get_clocks wb_clk] [get_ports {gpio_out[*]}]
set_load 0.033442 [all_outputs]
set_clock_uncertainty 0.25 [get_clocks wb_clk]
set_clock_transition 0.15 [get_clocks wb_clk]
set_timing_derate -early 0.95
set_timing_derate -late 1.05

if { [info exists ::env(OPENLANE_SDC_IDEAL_CLOCKS)] && $::env(OPENLANE_SDC_IDEAL_CLOCKS) } {
    unset_propagated_clock [all_clocks]
} else {
    set_propagated_clock [all_clocks]
}
