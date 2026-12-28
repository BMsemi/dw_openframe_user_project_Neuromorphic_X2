// Functional RTL or gate-level test. Analog pins use logic levels for alias checks.
`timescale 1ns/1ps
`default_nettype none
`ifdef X2_GATE
`define X2_INST dut.\mprj.u_wb_slave
`else
`define X2_INST dut.mprj.u_wb_slave
`endif

module x2_dual_pad_tb;
    reg [62:0] gpio_in = 0;
    reg [62:0] analog_driver = {63{1'bz}};
    wire [62:0] gpio_out, gpio_oeb, gpio_inp_dis;
    wire [62:0] gpio_dm0, gpio_dm1, gpio_dm2;
    wire [62:0] analog_io, analog_noesd_io;
    wire [62:0] gpio_analog_en, gpio_analog_sel, gpio_analog_pol;
    supply1 vdd;
    supply0 vss;
    assign analog_io = analog_driver;

    double_wide_openframe_project_wrapper dut (
`ifndef X2_GATE
        .vddio(vdd), .vssio(vss), .vdda(vdd), .vssa(vss),
        .vdda1(vdd), .vssa1(vss), .vdda2(vdd), .vssa2(vss),
        .vccd(vdd), .vssd(vss), .vccd1(vdd), .vssd1(vss), .vccd2(vdd), .vssd2(vss),
`endif
        .porb_h(1'b1), .por_l(1'b0), .porb_l(1'b1),
        .resetb_h(1'b1), .resetb_l(1'b1), .mask_rev(32'b0),
        .gpio_in(gpio_in), .gpio_in_h(63'b0),
        .gpio_loopback_one({63{1'b1}}), .gpio_loopback_zero(63'b0),
        .gpio_out(gpio_out), .gpio_oeb(gpio_oeb), .gpio_inp_dis(gpio_inp_dis),
        .gpio_ib_mode_sel(), .gpio_vtrip_sel(), .gpio_slow_sel(), .gpio_holdover(),
        .gpio_analog_en(gpio_analog_en), .gpio_analog_sel(gpio_analog_sel),
        .gpio_analog_pol(gpio_analog_pol),
        .gpio_dm0(gpio_dm0), .gpio_dm1(gpio_dm1), .gpio_dm2(gpio_dm2),
        .analog_io(analog_io), .analog_noesd_io(analog_noesd_io)
    );
    always #50 gpio_in[55] = ~gpio_in[55];

    // Generated from x2_pad_map.json by the test runner.
`include "x2_test_map.vh"

    task automatic check_pair(input integer idx, input integer a, input integer b);
        reg [62:0] expected;
        reg [10:0] internal;
        begin
            expected = {63{1'bz}};
            expected[a] = 1'b1;
            expected[b] = 1'b1;
            internal = {11{1'bz}};
            internal[idx] = 1'b1;
            analog_driver[a] = 1'b1;
            #1;
            if (analog_io !== expected || analog_pins !== internal)
                $fatal(1,"bad pad alias or pin %0d -> %0d",a,b);
            if (analog_noesd_io !== {63{1'bz}})
                $fatal(1,"unprotected pad coupled to %0d",a);
            if ({gpio_dm2[a],gpio_dm1[a],gpio_dm0[a],gpio_inp_dis[a],gpio_oeb[a],
                 gpio_analog_en[a],gpio_analog_sel[a],gpio_analog_pol[a]} !== 8'b00011000)
                $fatal(1,"wrong analog pad control %0d",a);
            if ({gpio_dm2[b],gpio_dm1[b],gpio_dm0[b],gpio_inp_dis[b],gpio_oeb[b],
                 gpio_analog_en[b],gpio_analog_sel[b],gpio_analog_pol[b]} !== 8'b00011000)
                $fatal(1,"wrong analog pad control %0d",b);
            analog_driver[a] = 1'bz;
            #1;
        end
    endtask

    integer accepted = 0;
    always @(posedge gpio_in[55]) begin
        if (gpio_in[54] && `X2_INST .wbs_cyc_i === 1'b1)
            $fatal(1,"write/read during reset");
        if (`X2_INST .wbs_ack_o && !gpio_in[54]) begin
            if ({`X2_INST .wbs_cyc_i,`X2_INST .wbs_stb_i,`X2_INST .wbs_sel_i} !== 6'b111111 ||
                `X2_INST .wbs_adr_i !== 32'h3000_0004)
                $fatal(1,"bad WB transfer");
            accepted = accepted + 1;
        end
    end

    task automatic spi(input [39:0] frame, output reg [31:0] result);
        integer i;
        begin
            gpio_in[51] = 0;
            #100;
            if (gpio_oeb[53] !== 0) $fatal(1,"MISO not enabled");
            for (i = 39; i >= 0; i = i-1) begin
                gpio_in[52] = frame[i];
                #500;
                gpio_in[56] = 1;
                if (i < 32) result[i] = gpio_out[53];
                #500;
                gpio_in[56] = 0;
            end
            #200;
            gpio_in[51] = 1;
            #1000;
            if (gpio_oeb[53] !== 1) $fatal(1,"MISO not released");
        end
    endtask

    reg [31:0] result;
    initial begin
        gpio_in[51] = 1;
        #4;
        gpio_in[54] = 1;
        #400;
        if (`X2_INST .wb_rst_i !== 1'b1) $fatal(1,"macro reset");
        gpio_in[54] = 0;
        #200;
        check_all_pairs();
        gpio_in[49] = 1;
        gpio_in[58] = 1;
        #1;
        if ({`X2_INST .ScanInDR, `X2_INST .ScanInDL,
             `X2_INST .ScanInCC, `X2_INST .TM} !== 4'b1010 ||
             gpio_oeb[57] !== 1'b0) $fatal(1,"scan map");
        gpio_in[49] = 0;
        gpio_in[58] = 0;
        spi({8'h60,32'h0800_0800},result);
        spi({8'h60,32'h0E23_0E23},result);
        spi({8'h60,32'h4200_0401},result);
        spi({8'h40,32'b0},result);
        if (result !== 32'hA000_0000) $fatal(1,"empty FIFO read %h",result);
        spi({8'h60,2'b01,9'd511,9'd511,4'b0,8'h1A},result);
        #20000;
        spi({8'h40,32'b0},result);
        if (result !== {7'b0,2'b01,9'd511,14'h0E3D}) $fatal(1,"READ(511,511) %h",result);
        spi({8'h40,32'b0},result);
        if (result !== 32'hA000_0000 || accepted != 7)
            $fatal(1,"FIFO drain %h, WB transfer count %0d",result,accepted);
`ifdef X2_GATE
        $display("PASS GL 11 directed aliases, 22 pad controls, reset, scan, SPI at 1 MHz, WB at 10 MHz, READ(511,511), empty and drained FIFO");
`else
        $display("PASS 11 pairs, 22 bidirectional alias checks, pad control, reset, scan, SPI at 1 MHz, WB at 10 MHz, READ(511,511), empty and drained FIFO");
`endif
        $finish;
    end

    initial #500000 $fatal(1,"timeout");
endmodule
`undef X2_INST

`default_nettype wire
