// SPDX-FileCopyrightText: 2026 ChipFoundry
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//      http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.
//
// SPDX-License-Identifier: Apache-2.0

`default_nettype none

/*
 * Neuromorphic X2 512 x 512 in the double-wide OpenFrame user area.
 * Keep the harness interface and fixed pin locations in
 * openlane/double_wide_openframe_project_wrapper/pin_template.def.
 *
 * GPIOs 49 through 59 carry scan, SPI, active-high reset and the user clock.
 * The SPI bridge drives both macro clocks from GPIO 55 and both resets from
 * GPIO 54. The frame reset pins do not reset X2.
 *
 * All 63 pads use CF_gpio_config. Eleven pairs share protected analog nets.
 * Unassigned pads are digital inputs without pulls. See docs/your_design.md
 * for the pad map, startup sequence and SPI transactions.
 */

module double_wide_openframe_project_wrapper (
`ifdef USE_POWER_PINS
    inout vddio,    // Common 3.3V ESD supply
    inout vssio,    // Common ESD ground
    inout vccd,     // Common 1.8V supply
    inout vssd,     // Common digital ground
    inout vdda,     // Frame analog rail connected to X2 VDDA1
    inout vssa,     // User area 0 analog ground
    inout vdda1,    // Frame analog rail connected to X2 VDDA2
    inout vssa1,    // User area 1 analog ground
    inout vccd1,    // User area 1 1.8V supply
    inout vssd1,    // User area 1 digital ground
    inout vdda2,    // User area 2 3.3V supply
    inout vssa2,    // User area 2 analog ground
    inout vccd2,    // User area 2 1.8V supply
    inout vssd2,    // User area 2 digital ground
`endif

    // Frame power-on / master reset
    input  porb_h,      // power-on reset, sense inverted, 3.3V domain
    input  por_l,       // power-on reset, noninverted, 1.8V domain
    input  porb_l,      // power-on reset, sense inverted, 1.8V domain
    input  resetb_h,    // master reset, sense inverted, 3.3V domain
    input  resetb_l,    // master reset, sense inverted, 1.8V domain

    // User project ID, programmed in the frame's user_id_programming block
    input  [31:0] mask_rev,

    // X2 uses the 1.8 V gpio_in path. The 3.3 V gpio_in_h path is unused.
    input  [62:0] gpio_in,
    input  [62:0] gpio_in_h,
    input  [62:0] gpio_loopback_one,
    input  [62:0] gpio_loopback_zero,
    output [62:0] gpio_out,
    output [62:0] gpio_oeb,
    output [62:0] gpio_inp_dis,

    // GPIO pad configuration (see sky130_fd_io__gpiov2)
    output [62:0] gpio_ib_mode_sel,
    output [62:0] gpio_vtrip_sel,
    output [62:0] gpio_slow_sel,
    output [62:0] gpio_holdover,
    output [62:0] gpio_analog_en,
    output [62:0] gpio_analog_sel,
    output [62:0] gpio_analog_pol,
    output [62:0] gpio_dm0,
    output [62:0] gpio_dm1,
    output [62:0] gpio_dm2,

    // Direct pad connections
    inout  [62:0] analog_io,
    inout  [62:0] analog_noesd_io
);

    // Drive GPIO 54 high for at least three full GPIO 55 cycles (300 ns).
    localparam integer GPIO_USER_RST   = 54;
    localparam integer GPIO_SPI_MISO   = 53;
    localparam integer GPIO_SPI_MOSI   = 52;
    localparam integer GPIO_SPI_CS_N   = 51;
    localparam integer GPIO_SPI_SCLK   = 56;
    localparam integer GPIO_SCAN_IN_DR = 49;
    localparam integer GPIO_SCAN_IN_DL = 50;
    localparam integer GPIO_SCAN_OUT   = 57;
    localparam integer GPIO_SCAN_IN_CC = 58;
    localparam integer GPIO_TM         = 59;
    localparam integer GPIO_USER_CLK   = 55;


    // The physical flow joins each pair of protected analog pads on one net.
    // Simulation uses tran so the testbench can drive either pad of a pair.
    localparam [62:0] GPIO_ANALOG_PADS =
        (63'b1 << 19) | (63'b1 << 28) | // Vcc_read
        (63'b1 << 30) | (63'b1 << 34) | // Vcc_set
        (63'b1 << 18) | (63'b1 << 29) | // VCC_SNEAK
        (63'b1 << 20) | (63'b1 << 27) | // Vcc_wl_read
        (63'b1 << 24) | (63'b1 << 26) | // Vcc_wl_set
        (63'b1 << 31) | (63'b1 << 33) | // Vcc_wl_reset
        (63'b1 << 37) | (63'b1 << 39) | // Vbias
        (63'b1 << 40) | (63'b1 << 41) | // Iref
        (63'b1 << 42) | (63'b1 << 43) | // Vcomp
        (63'b1 << 44) | (63'b1 << 45) | // Bias_comp2
        (63'b1 << 46) | (63'b1 << 47); // dc_bias

`ifdef X2_SIM_PAD_SHORTS
    tran (analog_io[19], analog_io[28]); // Vcc_read
    tran (analog_io[30], analog_io[34]); // Vcc_set
    tran (analog_io[18], analog_io[29]); // VCC_SNEAK
    tran (analog_io[20], analog_io[27]); // Vcc_wl_read
    tran (analog_io[24], analog_io[26]); // Vcc_wl_set
    tran (analog_io[31], analog_io[33]); // Vcc_wl_reset
    tran (analog_io[37], analog_io[39]); // Vbias
    tran (analog_io[40], analog_io[41]); // Iref
    tran (analog_io[42], analog_io[43]); // Vcomp
    tran (analog_io[44], analog_io[45]); // Bias_comp2
    tran (analog_io[46], analog_io[47]); // dc_bias
`endif

    wire spi_miso;
    wire scanout_cc;

    x2_spi_access mprj (
`ifdef USE_POWER_PINS
        .VDDC1(vccd1),
        .VDDC2(vccd2),
        .VDDA1(vdda),
        .VDDA2(vdda1),
        .VSS(vssd1),
`endif
        .clk(gpio_in[GPIO_USER_CLK]),
        .rst(gpio_in[GPIO_USER_RST]),
        .spi_sclk(gpio_in[GPIO_SPI_SCLK]),
        .spi_cs_n(gpio_in[GPIO_SPI_CS_N]),
        .spi_mosi(gpio_in[GPIO_SPI_MOSI]),
        .spi_miso(spi_miso),
        .ScanInCC(gpio_in[GPIO_SCAN_IN_CC]),
        .ScanInDL(gpio_in[GPIO_SCAN_IN_DL]),
        .ScanInDR(gpio_in[GPIO_SCAN_IN_DR]),
        .TM(gpio_in[GPIO_TM]),
        .ScanOutCC(scanout_cc),
        .Vcc_read(analog_io[19]),
        .Vcc_set(analog_io[30]),
        .VCC_SNEAK(analog_io[18]),
        .Vcc_wl_read(analog_io[20]),
        .Vcc_wl_set(analog_io[24]),
        .Vcc_wl_reset(analog_io[31]),
        .Vbias(analog_io[37]),
        .Iref(analog_io[40]),
        .Vcomp(analog_io[42]),
        .Bias_comp2(analog_io[44]),
        .dc_bias(analog_io[46])
    );


    genvar i;
    generate for (i = 0; i < 63; i = i + 1) begin : pad
        localparam [2:0] MODE = GPIO_ANALOG_PADS[i] ? 3'd0 :
                                (i == GPIO_SPI_MISO || i == GPIO_SCAN_OUT) ? 3'd4 : 3'd1;
        wire fixed_oeb;
        CF_gpio_config #(.MODE(MODE)) cfg (
            .gpio_in(gpio_in[i]), .io_in(),
            .io_out(i == GPIO_SPI_MISO ? spi_miso : scanout_cc),
            .io_oeb(gpio_loopback_one[i]),
            .gpio_zero(gpio_loopback_zero[i]), .gpio_one(gpio_loopback_one[i]),
            .gpio_dm({gpio_dm2[i], gpio_dm1[i], gpio_dm0[i]}),
            .gpio_inp_dis(gpio_inp_dis[i]), .gpio_oeb_out(fixed_oeb),
            .gpio_out_val(gpio_out[i]), .gpio_analog_en(gpio_analog_en[i]),
            .gpio_analog_sel(gpio_analog_sel[i]), .gpio_analog_pol(gpio_analog_pol[i]),
            .gpio_ib_mode_sel(gpio_ib_mode_sel[i]), .gpio_vtrip_sel(gpio_vtrip_sel[i]),
            .gpio_slow_sel(gpio_slow_sel[i]), .gpio_holdover(gpio_holdover[i])
        );
        assign gpio_oeb[i] = i == GPIO_SPI_MISO ? gpio_in[GPIO_SPI_CS_N] : fixed_oeb;
    end endgenerate
endmodule
`default_nettype wire
