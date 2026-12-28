`timescale 1ns/1ps

`ifdef USE_POWER_PINS
    `define USE_PG_PIN
`endif

module x2_macro_wrapper (
`ifdef USE_PG_PIN
   inout         VDDC1,
   inout         VDDC2,
   inout         VDDA1,
   inout         VDDA2,
   inout         VSS,
`endif
    input  wire        clk,        // 10 MHz WB clock
    input  wire        rst,        // active high

    input  wire        ScanInCC,
    input  wire        ScanInDL,
    input  wire        ScanInDR,
    input  wire        TM,
    output wire        ScanOutCC,

    input  wire        Iref,
    input  wire        Vcc_read,
    input  wire        Vcomp,
    input  wire        Bias_comp2,
    input  wire        Vcc_wl_read,
    input  wire        Vcc_wl_set,
    input  wire        Vbias,
    input  wire        Vcc_wl_reset,
    input  wire        Vcc_set,
    input  wire        dc_bias,
    input  wire        VCC_SNEAK
);

    // Keep the hard macro's two reset pins on a short, dedicated branch.
    // In synthesis this is a real standard-cell driver; RTL simulation keeps
    // the same logical behavior without requiring a standard-cell model.
    wire        macro_rst;
`ifdef __pnr__
    (* keep = 1 *)
    sky130_fd_sc_hd__buf_12 u_macro_rst_buf (
        .A              (rst),
        .X              (macro_rst)
    );
`else
    assign macro_rst = rst;
`endif

    Neuromorphic_X2_wb u_wb_slave (
`ifdef USE_PG_PIN
        .VDDC1           (VDDC1),
        .VDDC2           (VDDC2),
        .VDDA1           (VDDA1),
        .VDDA2           (VDDA2),
        .VSS             (VSS),
`endif
        .wb_clk_i        (clk),
        .wb_rst_i        (macro_rst),
        .user_clk        (clk),
        .user_rst        (macro_rst),
        // No bus master. Keep requests inactive and leave responses unused.
        .wbs_stb_i       (1'b0),
        .wbs_cyc_i       (1'b0),
        .wbs_we_i        (1'b0),
        .wbs_sel_i       (4'b0),
        .wbs_dat_i       (32'b0),
        .wbs_adr_i       (32'b0),
        .wbs_dat_o       (),
        .wbs_ack_o       (),

        .ScanInCC        (ScanInCC),
        .ScanInDL        (ScanInDL),
        .ScanInDR        (ScanInDR),
        .TM              (TM),
        .ScanOutCC       (ScanOutCC),

        .Iref            (Iref),
        .Vcc_read        (Vcc_read),
        .Vcomp           (Vcomp),
        .Bias_comp2      (Bias_comp2),
        .Vcc_wl_read     (Vcc_wl_read),
        .Vcc_wl_set      (Vcc_wl_set),
        .Vbias           (Vbias),
        .Vcc_wl_reset    (Vcc_wl_reset),
        .Vcc_set         (Vcc_set),
        .dc_bias         (dc_bias),
        .VCC_SNEAK       (VCC_SNEAK)
    );

endmodule
