// SPDX-License-Identifier: GPL-2.0-or-later
// Register mapped controls in the destination domain, before native player swap.
module atari5200_llapi_inputs (
    input wire clk_sys, reset,
    input wire [1:0] report_valid,
    input wire [103:0] report0, report1,
    input wire [31:0] usb_joy0, usb_joy1,
    input wire [15:0] usb_axes0, usb_axes1,
    output reg [31:0] joy0 = 0, joy1 = 0,
    output reg [15:0] axes0 = 0, axes1 = 0
);
    wire [31:0] mapped0, mapped1;
    wire [15:0] mapped_axes0, mapped_axes1;
    llapi_keypad_target #(.TARGET(1)) p0 (
        .report_valid(report_valid[0]), .report(report0), .usb_joy(usb_joy0),
        .usb_axes(usb_axes0), .joy(mapped0), .axes(mapped_axes0), .active()
    );
    llapi_keypad_target #(.TARGET(1)) p1 (
        .report_valid(report_valid[1]), .report(report1), .usb_joy(usb_joy1),
        .usb_axes(usb_axes1), .joy(mapped1), .axes(mapped_axes1), .active()
    );
    always @(posedge clk_sys or posedge reset) begin
        if (reset) begin joy0 <= 0; joy1 <= 0; axes0 <= 0; axes1 <= 0; end
        else begin
            joy0 <= mapped0; joy1 <= mapped1;
            axes0 <= mapped_axes0; axes1 <= mapped_axes1;
        end
    end
endmodule
