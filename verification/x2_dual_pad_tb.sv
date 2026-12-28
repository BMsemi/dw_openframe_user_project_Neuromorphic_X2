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

    task automatic check_input_pad(input integer i);
        begin
            if ({gpio_dm2[i],gpio_dm1[i],gpio_dm0[i],gpio_inp_dis[i],gpio_oeb[i],
                 gpio_analog_en[i],gpio_analog_sel[i],gpio_analog_pol[i]} !== 8'b00101000)
                $fatal(1,"GPIO %0d must be a digital input without pulls",i);
        end
    endtask

    task automatic check_connections;
        begin
            #1;
            if ({`X2_INST .wb_clk_i, `X2_INST .user_clk} !== {2{gpio_in[55]}})
                $fatal(1,"macro clock map");
            if ({`X2_INST .wb_rst_i, `X2_INST .user_rst} !== {2{gpio_in[54]}})
                $fatal(1,"macro reset map");
            if ({`X2_INST .wbs_cyc_i, `X2_INST .wbs_stb_i, `X2_INST .wbs_we_i,
                 `X2_INST .wbs_sel_i, `X2_INST .wbs_adr_i, `X2_INST .wbs_dat_i} !== 71'b0)
                $fatal(1,"unused Wishbone inputs must be tied low");
            if ({`X2_INST .ScanInDR, `X2_INST .ScanInDL,
                 `X2_INST .ScanInCC, `X2_INST .TM} !==
                {gpio_in[49], gpio_in[50], gpio_in[58], gpio_in[59]})
                $fatal(1,"scan input or test mode map");
            if (gpio_oeb !== ~(63'b1 << 57) ||
                {gpio_dm2[57],gpio_dm1[57],gpio_dm0[57],gpio_inp_dis[57]} !== 4'b1101 ||
                gpio_out[57] !== `X2_INST .ScanOutCC)
                $fatal(1,"only GPIO 57 should drive the scan output");
            check_input_pad(51);
            check_input_pad(52);
            check_input_pad(53);
            check_input_pad(56);
        end
    endtask

    integer i;
    initial begin
        #4;
        gpio_in[54] = 1;
        repeat (4) begin
            @(posedge gpio_in[55]);
            check_connections();
            @(negedge gpio_in[55]);
            check_connections();
        end
        gpio_in[54] = 0;
        check_connections();
        check_all_pairs();

        // Exercise the four spare inputs independently of scan and test mode.
        for (i = 0; i < 16; i = i + 1) begin
            {gpio_in[51],gpio_in[52],gpio_in[53],gpio_in[56]} = i[3:0];
            @(posedge gpio_in[55]);
            check_connections();
            @(negedge gpio_in[55]);
            check_connections();
        end
        {gpio_in[51],gpio_in[52],gpio_in[53],gpio_in[56]} = 4'b0;
        for (i = 0; i < 4; i = i + 1) begin
            {gpio_in[49],gpio_in[50],gpio_in[58],gpio_in[59]} = 4'b1 << i;
            check_connections();
        end
        {gpio_in[49],gpio_in[50],gpio_in[58],gpio_in[59]} = 4'b0;

        // The model ties ScanOutCC low. Exercise the pad path at both levels.
        force `X2_INST .ScanOutCC = 1'b1;
        check_connections();
        if (gpio_out[57] !== 1'b1) $fatal(1,"scan output high");
        release `X2_INST .ScanOutCC;
        check_connections();
        if (gpio_out[57] !== 1'b0) $fatal(1,"scan output low");
`ifdef X2_GATE
        $display("PASS GL 11 directed aliases, 22 analog pad controls, spare inputs, 10 MHz clocks, reset, scan wiring, idle Wishbone");
`else
        $display("PASS 11 pairs, 22 bidirectional alias checks, spare inputs, 10 MHz clocks, reset, scan wiring, idle Wishbone");
`endif
        $finish;
    end

    initial #5000 $fatal(1,"timeout");
endmodule
`undef X2_INST

`default_nettype wire
