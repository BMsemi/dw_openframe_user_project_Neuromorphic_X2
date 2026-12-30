// X2 declaration for ChipFoundry LVS. Regenerate from the pinned stub with
// iverilog -g2012 -E -DUSE_POWER_PINS -o lvs/double_wide_openframe_project_wrapper/Neuromorphic_X2_wb.powered.v verilog/gl/Neuromorphic_X2_wb.v
`timescale 1ns/1ps

(* blackbox *)
module Neuromorphic_X2_wb (
    // Wishbone classic subordinate
    input         wb_clk_i,
    input         wb_rst_i,
    input         wbs_stb_i,
    input         wbs_cyc_i,
    input         wbs_we_i,
    input  [3:0]  wbs_sel_i,
    input  [31:0] wbs_dat_i,
    input  [31:0] wbs_adr_i,
    output [31:0] wbs_dat_o,
    output        wbs_ack_o,

    // User clock, reset and test interface
    input         user_clk,
    input         user_rst,
    input         ScanInCC,
    input         ScanInDL,
    input         ScanInDR,
    output        ScanOutCC,
    input         TM,

    inout         VSS,
    inout         VDDA1,
    inout         VDDA2,
    inout         VDDC1,
    inout         VDDC2,

    // Analog inputs. See the per-pin voltages and sequence in README.md.
    input         Vcc_wl_read,
    input         Vcc_wl_set,
    input         Vcc_wl_reset,
    input         Vcc_set,
    input         Vcc_read,
    input         dc_bias,
    input         Iref,
    input         Vbias,
    input         Vcomp,
    input         Bias_comp2,
    input         VCC_SNEAK
);
endmodule
