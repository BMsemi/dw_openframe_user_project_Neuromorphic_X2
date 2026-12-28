// GEN1 512x512 X2 physical macro. Simulation uses the matched behavioral model.
`timescale 1ns/1ps
(* blackbox *)
module Neuromorphic_X2_wb (
`ifdef USE_POWER_PINS
    inout VDDC1, VDDC2, VDDA1, VDDA2, VSS,
`endif
    input user_clk, user_rst,
    input wb_clk_i, wb_rst_i,
    input wbs_stb_i, wbs_cyc_i, wbs_we_i,
    input [3:0] wbs_sel_i,
    input [31:0] wbs_dat_i, wbs_adr_i,
    output [31:0] wbs_dat_o,
    output wbs_ack_o,
    input ScanInCC, ScanInDL, ScanInDR, TM,
    output ScanOutCC,
    input Iref, Vcc_read, Vcomp, Bias_comp2,
    input Vcc_wl_read, Vcc_wl_set, Vbias, Vcc_wl_reset, Vcc_set,
    input dc_bias, VCC_SNEAK
);
endmodule
