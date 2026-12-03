// SPDX-License-Identifier: GPL-2.0-or-later
// Exercise the real registered consumer against native 5200 control names.
// Documentary source reports do not establish physical adapter compatibility.
`timescale 1ns/1ps
module tb_atari5200_inputs;
    reg clk_sys = 0;
    always #10 clk_sys = ~clk_sys;
    reg reset = 0;
    reg [1:0] valid = 0;
    reg [103:0] report0 = 0, report1 = 0;
    reg [31:0] usb0 = 32'ha5f81234, usb1 = 32'h5af85678;
    reg [15:0] usb_axes0 = 16'h7142, usb_axes1 = 16'h9e31;
    wire [31:0] joy0, joy1;
    wire [15:0] axes0, axes1;
    integer checks = 0;

    atari5200_llapi_inputs dut (
        .clk_sys(clk_sys), .reset(reset), .report_valid(valid), .report0(report0), .report1(report1),
        .usb_joy0(usb0), .usb_joy1(usb1), .usb_axes0(usb_axes0), .usb_axes1(usb_axes1),
        .joy0(joy0), .joy1(joy1), .axes0(axes0), .axes1(axes1)
    );

    // rtl/common/a8core/ps2_to_atari5200.vhdl and rtl/atari5200top.vhd.
    localparam integer FIRE1=4, FIRE2=5, STAR=6, HASH=7,
        START=8, PAUSE=9, KEYPAD_RESET=10, ZERO=11, ONE=12;

    function integer supported(input integer id);
        case (id)
            1,4,6,11,14,34,43,47: supported=1;
            default: supported=0;
        endcase
    endfunction
    function integer axis_controller(input integer id);
        axis_controller = id==6 || id==14;
    endfunction
    function integer owns(input integer id, input integer control);
        begin
            owns=0;
            if(control<6) owns=id!=43;
            else if(control==STAR || control==HASH || (control>=ZERO && control<=20)) owns=id!=4;
            else if(control==START) owns=id==6 || id==11 || id==34 || id==47;
            else if(control==PAUSE) owns=id==6 || id==11 || id==47;
            else if(control==KEYPAD_RESET) owns=id==6;
        end
    endfunction
    // Enumerate source button labels into the native destination slots. There
    // is deliberately no shared mask/table with the decoder under test.
    function integer control_for_raw(input integer id, input integer bit_number);
        begin
            control_for_raw=-1;
            if(id!=4 && bit_number>=8 && bit_number<=16)
                control_for_raw=ONE+bit_number-8;
            else if(id!=4 && bit_number==17) control_for_raw=STAR;
            else if(id!=4 && bit_number==18) control_for_raw=ZERO;
            else if(id!=4 && bit_number==19) control_for_raw=HASH;
            else case(id)
                11: case(bit_number)
                    7: control_for_raw=FIRE1; // Jaguar A
                    1: control_for_raw=FIRE2; // Jaguar B
                    4: control_for_raw=START; // Option
                    5: control_for_raw=PAUSE;
                endcase
                47: case(bit_number)
                    2: control_for_raw=FIRE1; // NTT Y
                    0: control_for_raw=FIRE2; // NTT B
                    4: control_for_raw=START; // Select (explicit mapping choice)
                    5: control_for_raw=PAUSE; // Start (explicit mapping choice)
                endcase
                14: case(bit_number)
                    1: control_for_raw=FIRE1; // Intellivision top
                    0: control_for_raw=FIRE2; // bottom left
                endcase
                34: case(bit_number)
                    0: control_for_raw=FIRE1; // SAC yellow
                    1: control_for_raw=FIRE2; // SAC red
                    3: control_for_raw=START; // SAC blue
                endcase
                6: case(bit_number)
                    0: control_for_raw=FIRE1;
                    1: control_for_raw=FIRE2;
                    4: control_for_raw=START;
                    5: control_for_raw=PAUSE;
                    2: control_for_raw=KEYPAD_RESET;
                endcase
                1,4: case(bit_number)
                    0: control_for_raw=FIRE1;
                    1: control_for_raw=FIRE2;
                endcase
            endcase
        end
    endfunction
    function [3:0] hat_directions(input integer hat);
        begin
            hat_directions=0;
            if(hat==1 || hat==2 || hat==3) hat_directions[0]=1;
            if(hat==5 || hat==6 || hat==7) hat_directions[1]=1;
            if(hat==3 || hat==4 || hat==5) hat_directions[2]=1;
            if(hat==0 || hat==1 || hat==7) hat_directions[3]=1;
        end
    endfunction
    function [103:0] packet(input integer id, input [23:0] buttons,
                           input integer hat, input integer x, input integer y);
        reg [103:0] p;
        begin
            p=104'hffffffffffffffffffffffffff;
            p[103:96]=id; p[95:72]=buttons; p[71:64]=hat;
            p[7:0]=x; p[15:8]=y;
            packet=p;
        end
    endfunction
    function [31:0] expected_joy(input bit is_valid, input [103:0] p,
                                input [31:0] usb);
        reg [31:0] answer;
        integer id, destination;
        begin
            answer=usb; id=p[103:96];
            if(is_valid && supported(id)) begin
                for(integer c=0;c<32;c=c+1)
                    if(owns(id,c)) answer[c]=0;
                if(id!=43 && !axis_controller(id)) answer[3:0]=hat_directions(p[71:64]);
                for(integer b=0;b<24;b=b+1) begin
                    destination=control_for_raw(id,b);
                    if(destination>=0) answer[destination]=p[72+b];
                end
            end
            expected_joy=answer;
        end
    endfunction
    function [15:0] expected_axes(input bit is_valid, input [103:0] p,
                                  input [15:0] usb);
        reg [7:0] signed_x,signed_y;
        begin
            expected_axes=usb;
            if(is_valid && supported(p[103:96]) && p[103:96]!=43) begin
                expected_axes=0;
                if(axis_controller(p[103:96])) begin
                    // Arithmetic oracle, independent of RTL's sign-bit XOR.
                    signed_x=int'(p[7:0])-128; signed_y=int'(p[15:8])-128;
                    expected_axes={signed_y,signed_x};
                end
            end
        end
    endfunction
    task verify;
        reg [31:0] expected0,expected1,previous0,previous1;
        reg [15:0] expected_a0,expected_a1,previous_a0,previous_a1;
        begin
            expected0=reset?0:expected_joy(valid[0],report0,usb0);
            expected1=reset?0:expected_joy(valid[1],report1,usb1);
            expected_a0=reset?0:expected_axes(valid[0],report0,usb_axes0);
            expected_a1=reset?0:expected_axes(valid[1],report1,usb_axes1);
            previous0=joy0;previous1=joy1;
            previous_a0=axes0;previous_a1=axes1;
            #1;
            if(joy0!==previous0 || joy1!==previous1 || axes0!==previous_a0 || axes1!==previous_a1)
                $fatal(1,"consumer outputs changed outside clk_sys without reset");
            @(posedge clk_sys); #1;
            if(joy0!==expected0 || joy1!==expected1 || axes0!==expected_a0 || axes1!==expected_a1)
                $fatal(1,"5200 types=%0d/%0d valid=%b joy=%h/%h expected=%h/%h axes=%h/%h expected=%h/%h",
                    report0[103:96],report1[103:96],valid,joy0,joy1,expected0,expected1,
                    axes0,axes1,expected_a0,expected_a1);
            checks=checks+1;
            @(negedge clk_sys);
        end
    endtask

    initial begin
        @(negedge clk_sys); verify();
        valid=3;
        for(integer id=0;id<256;id=id+1) begin
            report0=packet(id,24'hffffff,1,0,255);
            report1=packet(255-id,24'hffffff,7,255,0);verify();
        end
        for(integer id=0;id<256;id=id+1) if(supported(id)) begin
            for(integer polarity=0;polarity<2;polarity=polarity+1) begin
                usb0=polarity?32'hffffffff:0;usb1=polarity?0:32'hffffffff;
                for(integer b=0;b<24;b=b+1) begin
                    report0=packet(id,24'd1<<b,8,128,128);
                    report1=packet(id,24'd1<<(23-b),8,128,128);verify();
                    report0=packet(id,0,8,128,128);report1=packet(id,0,8,128,128);verify();
                end
            end
            for(integer hat=0;hat<256;hat=hat+1) begin
                report0=packet(id,0,hat,128,128);
                report1=packet(id,0,255-hat,128,128);verify();
            end
            // All 256 coordinates on each axis of each physical port. This
            // catches lost low bits, swapped axes and asymmetric centring.
            for(integer axis=0;axis<256;axis=axis+1) begin
                usb_axes0={8'd128,8'(axis)};usb_axes1={8'(axis),8'd128};
                report0=packet(id,0,3,axis,128);
                report1=packet(id,0,5,128,axis);verify();
                report0=packet(id,0,3,128,axis);
                report1=packet(id,0,5,axis,128);verify();
            end
            valid=0;verify();valid=3;verify();
        end
        usb0=32'hc9a1a155;usb1=32'h361e5eaa;usb_axes0=16'h12de;usb_axes1=16'he971;
        for(integer a=0;a<256;a=a+1) if(supported(a))
            for(integer b=0;b<256;b=b+1) if(supported(b)) begin
                report0=packet(a,24'h055182,1,31,223);
                report1=packet(b,24'h0aa241,5,191,63);verify();
                valid=2;verify();valid=1;verify();valid=3;verify();
            end
        // A 5200's Reset is a normal console key, never the consumer reset pin.
        usb0=0;usb1=0;valid=3;
        report0=packet(6,24'h000004,8,128,128);
        report1=packet(6,24'h000004,8,128,128);verify();
        if(joy0!==32'h00000400 || joy1!==32'h00000400 || reset!==0)
            $fatal(1,"raw 5200 Reset did not remain solely native JOY bit 10");
        // Hardware reset clears all registered outputs immediately, between
        // destination edges, even when both reports still contain held inputs.
        #2;reset=1;#1;
        if(joy0!==0 || joy1!==0 || axes0!==0 || axes1!==0)
            $fatal(1,"asynchronous reset failed to neutralize consumer");
        checks=checks+1;verify();
        valid=0;reset=0;verify();
        valid=3;verify();
        $display("RESULT {\"test\":\"atari5200_registered_inputs\",\"checks\":%0d,\"status\":\"PASS\"}",checks);
        $finish;
    end
    initial begin #2000000;$fatal(1,"Atari5200 input test timeout");end
endmodule
