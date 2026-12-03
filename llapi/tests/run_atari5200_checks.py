#!/usr/bin/env python3
"""Check the native Atari 5200 boundary and simulate its registered LLAPI inputs."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
BASE = "87b8f4093f18b859dc619608161a2c5f3f677609"
DRIVER_SHA256 = "e25b23648bab350b452ddf95bc0c02bc0d53407a7751d3ca95de125f6c5de88a"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(command: list[str], output: Path, name: str) -> subprocess.CompletedProcess:
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    (output / (name + ".stdout.log")).write_text(result.stdout)
    (output / (name + ".stderr.log")).write_text(result.stderr)
    if result.returncode:
        raise RuntimeError(f"{name} returned {result.returncode}: {result.stderr[-2000:]}")
    return result


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def normalized(data: bytes) -> bytes:
    return b"\n".join(line.rstrip() for line in data.splitlines() if line.strip())


def instance(text: str, declaration: str) -> tuple[dict[str, str], str]:
    found = re.findall(re.escape(declaration) + r"\s*\((.*?)\n\);", text, re.S)
    if len(found) != 1:
        raise RuntimeError(f"Expected exactly one {declaration} instance")
    body = re.sub(r"//[^\n]*", "", found[0])
    ports = {}
    offset = 0
    while match := re.search(r"\.(\w+)\s*\(", body[offset:]):
        start = offset + match.end()
        end, depth = start, 1
        while end < len(body) and depth:
            if body[end] == "(":
                depth += 1
            elif body[end] == ")":
                depth -= 1
            end += 1
        if depth:
            raise RuntimeError(f"Unbalanced {declaration} port {match.group(1)}")
        ports[match.group(1)] = re.sub(r"\s+", "", body[start:end - 1])
        offset = end
    return ports, declaration + " (" + found[0] + "\n);"


def wiring_bench(top: str, native: dict[str, str], consumer_text: str) -> str:
    """Use actual wrapper expressions to exercise mouse, masks and player swap."""
    declarations = []
    for signal in ["joy_d1ena", "joy_d2ena", "joy_d3ena", "joy_d4ena", "ax", "ay", "j0"]:
        matches = re.findall(r"wire\s+(?:\[[^]]+\]\s+)?" + signal + r"\s*=[^;]*;", top)
        if len(matches) != 1:
            raise RuntimeError(f"Expected one native {signal} declaration")
        declarations.append(matches[0])
    observation = []
    for p in range(1, 5):
        observation.append(f"wire [20:0] n{p} = {native[f'JOY{p}']};")
        for axis in ("X", "Y"):
            observation.append(f"wire [7:0] n{p}{axis} = {native[f'JOY{p}{axis}']};")
    return '''`timescale 1ns/1ps
module tb_actual_input_wiring;
reg clk_sys=0;
always #10 clk_sys=~clk_sys;
reg RESET=0,locked=1,emu=0;
reg [63:0] status=0;
reg [20:0] joy_0=21'h155a5f,joy_1=21'h0aa5af,joy_2=21'h1a35ac,joy_3=21'h05ca53;
reg [15:0] joya_0=16'h1234,joya_1=16'habcd,joya_2=16'hffff,joya_3=16'h9876;
reg [24:0] ps2_mouse=25'h000002;
reg signed [8:0] mx=9'h063,my=9'h1a2;
reg [1:0] llapi_report_valid=0;
reg [103:0] llapi_report0=0,llapi_report1=0;
wire [31:0] llapi_joy0,llapi_joy1;
wire [15:0] llapi_axes0,llapi_axes1;
integer checks=0;
''' + "\n".join(declarations) + "\n" + consumer_text + "\n" + "\n".join(observation) + '''
function [103:0] report_for(input integer scenario);
  reg [103:0] p;
  begin
    p=0;p[71:64]=0;p[7:0]=19;p[15:8]=222;
    case(scenario)
      0:p[103:96]=0;
      1:begin p[103:96]=4;p[72]=1;end
      2:begin p[103:96]=43;p[80]=1;end
      3:begin p[103:96]=6;p[80]=1;p[74]=1;end
    endcase
    report_for=p;
  end
endfunction
function [20:0] physical_fallback(input integer port_number);
  reg [20:0] j;
  begin
    j=port_number==0?joy_0:joy_1;
    if(port_number==0 && emu) begin j[4]=ps2_mouse[0];j[5]=ps2_mouse[1];end
    if((port_number==0?joya_0:joya_1)==16'hffff) j[3:0]=0;
    physical_fallback=j;
  end
endfunction
function [20:0] expected_word(input integer scenario,input integer port_number);
  reg [20:0] j;
  begin
    j=physical_fallback(port_number);
    case(scenario)
      1:begin j[3:0]=4'b1000;j[4]=1;j[5]=0;end
      2:begin j[7:6]=0;j[20:11]=0;j[12]=1;end
      3:begin j=0;j[12]=1;j[10]=1;end
    endcase
    expected_word=j;
  end
endfunction
function [15:0] expected_axes(input integer scenario,input integer port_number);
  reg [15:0] a;
  begin
    a=port_number==0?joya_0:joya_1;
    if(port_number==0 && emu) begin a[7:0]=mx[7:0];a[15:8]=my[7:0];end
    if(scenario==1) a=0;
    if(scenario==3) a=16'h5e93; // unsigned X=19,Y=222 -> signed -109,+94.
    expected_axes=a;
  end
endfunction
reg [20:0] want0,want1;
reg [15:0] want_a0,want_a1;
initial begin
  for(integer first=0;first<4;first=first+1)
    for(integer second=0;second<4;second=second+1)
      for(integer disabled=0;disabled<4;disabled=disabled+1)
        for(integer mouse=0;mouse<2;mouse=mouse+1)
          for(integer swapped=0;swapped<2;swapped=swapped+1) begin
            @(negedge clk_sys);
            status[5]=swapped;emu=mouse;
            joya_0=disabled[0]?16'hffff:16'h1234;
            joya_1=disabled[1]?16'hffff:16'habcd;
            llapi_report_valid={second!=0,first!=0};
            llapi_report0=report_for(first);llapi_report1=report_for(second);
            want0=expected_word(first,0);want1=expected_word(second,1);
            want_a0=expected_axes(first,0);want_a1=expected_axes(second,1);
            @(posedge clk_sys);#1;
            if(n1!==(swapped?want1:want0) || n2!==(swapped?want0:want1) ||
               {n1Y,n1X}!==(swapped?want_a1:want_a0) ||
               {n2Y,n2X}!==(swapped?want_a0:want_a1))
              $fatal(1,"actual wrapper lost physical-port masks, mouse fallback or swap");
            if(n3!==(joy_2 & 21'h1ffff0) || n4!==joy_3 ||
               {n3Y,n3X}!==joya_2 || {n4Y,n4X}!==joya_3)
              $fatal(1,"players3/4 changed");
            checks=checks+1;
          end
  $display("RESULT {\\"test\\":\\"actual_atari5200_input_wiring\\",\\"checks\\":%0d,\\"status\\":\\"PASS\\"}",checks);
  $finish;
end
endmodule
'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iverilog", default="iverilog")
    parser.add_argument("--vvp", default="vvp")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    iverilog, vvp = shutil.which(args.iverilog), shutil.which(args.vvp)
    if not iverilog or not vvp:
        parser.error("Icarus Verilog and vvp are required")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    expected_changed = {"Atari5200.sv", "sys/sys_top.v"}
    base_files = set(git("ls-tree", "-r", "--name-only", BASE).decode().splitlines())
    changed = set(git("diff", "--name-only", BASE, "--").decode().splitlines()) & base_files
    if changed != expected_changed:
        raise RuntimeError(f"Unexpected changes to native core: {sorted(changed)}")
    actual_files = set(git("ls-files", "--cached", "--others", "--exclude-standard").decode().splitlines())
    allowed_new = {"Atari5200_LLAPI.qsf", "Atari5200_LLAPI.qpf", ".github/workflows/llapi-controller-profiles.yml",
                   "sys/pll_q20.qip"}
    unexpected = [name for name in actual_files - base_files
                  if name not in allowed_new and not name.startswith("llapi/")]
    if unexpected:
        raise RuntimeError(f"Files outside the Atari5200 LLAPI scope: {sorted(unexpected)}")
    pll_forwarding = [line.strip() for line in (ROOT / "sys/pll_q20.qip").read_text().splitlines()
                      if line.strip() and not line.lstrip().startswith("#")]
    if pll_forwarding != ["source [file join $::quartus(qip_path) pll_q17.qip]"]:
        raise RuntimeError("Quartus 20 must reuse the unchanged native PLL bundle")
    if sha((ROOT / "llapi/rtl/llapi_protocol.sv").read_bytes()) != DRIVER_SHA256:
        raise RuntimeError("Enhanced 1.2 driver bytes changed")
    original_menu = re.findall(rb"localparam CONF_STR = \{.*?\n\};", git("show", f"{BASE}:Atari5200.sv"), re.S)
    current_menu = re.findall(rb"localparam CONF_STR = \{.*?\n\};", (ROOT / "Atari5200.sv").read_bytes(), re.S)
    if len(current_menu) != 1 or current_menu != original_menu:
        raise RuntimeError("Atari5200 menu/status allocation changed")

    macro_off, base_text = [], {}
    with tempfile.TemporaryDirectory(prefix="atari5200-llapi-scope-") as temporary:
        temp = Path(temporary)
        (temp / "build_id.v").write_text('`define BUILD_DATE "000000"\n')
        for name in sorted(expected_changed):
            base_path = temp / (name.replace("/", "_") + ".base.sv")
            base_path.write_bytes(git("show", f"{BASE}:{name}"))
            results = []
            for label, source in (("base", base_path), ("current", ROOT / name)):
                preprocessed = temp / f"{base_path.stem}.{label}.pp"
                run([iverilog, "-g2012", "-E", "-I", str(temp), "-I", str(ROOT),
                     "-o", str(preprocessed), str(source)], output, f"preprocess-{base_path.stem}-{label}")
                results.append(normalized(preprocessed.read_bytes()))
                if label == "base":
                    base_text[name] = preprocessed.read_text()
            if results[0] != results[1]:
                raise RuntimeError(f"Default macro-off input changed: {name}")
            macro_off.append({"source": name, "identical": True, "sha256": sha(results[0])})
        macro_on = {}
        for name in sorted(expected_changed):
            destination = output / (name.replace("/", "_") + ".llapi.pp")
            run([iverilog, "-g2012", "-E", "-DATARI5200_LLAPI=1",
                 "-I", str(temp), "-I", str(ROOT), "-o", str(destination), str(ROOT / name)],
                output, "preprocess-llapi-" + name.replace("/", "_"))
            macro_on[name] = destination.read_text()

    top = macro_on["Atari5200.sv"]
    native, _ = instance(top, "atari5200top atari5200top")
    original_native, _ = instance(base_text["Atari5200.sv"], "atari5200top atari5200top")
    hps, _ = instance(top, "hps_io #(.CONF_STR(CONF_STR)) hps_io")
    original_hps, _ = instance(base_text["Atari5200.sv"], "hps_io #(.CONF_STR(CONF_STR)) hps_io")
    if hps != original_hps:
        raise RuntimeError("HPS USB/mouse/keyboard input wiring changed")
    bridge, _ = instance(top, "llapi_raw_bridge llapi_bridge")
    consumer, consumer_text = instance(top, "atari5200_llapi_inputs llapi_inputs")
    expected_bridge = {
        "clk_50m": "CLK_50M", "clk_sys": "clk_sys", "reset_async": "RESET||!locked",
        "osd_active": "OSD_STATUS", "vblank": "VBlank_o", "user_in": "USER_IN", "user_out": "USER_OUT",
        "report_valid": "llapi_report_valid", "report0": "llapi_report0", "report1": "llapi_report1",
    }
    if bridge != expected_bridge:
        raise RuntimeError(f"Unexpected raw bridge wiring: {bridge}")
    expected_consumer = {
        "clk_sys": "clk_sys", "reset": "RESET||!locked", "report_valid": "llapi_report_valid",
        "report0": "llapi_report0", "report1": "llapi_report1",
        "usb_joy0": "{11'd0,j0&{17'h1ffff,{4{joy_d1ena}}}}",
        "usb_joy1": "{11'd0,joy_1&{17'h1ffff,{4{joy_d2ena}}}}",
        "usb_axes0": "{ay,ax}", "usb_axes1": "joya_1",
        "joy0": "llapi_joy0", "joy1": "llapi_joy1", "axes0": "llapi_axes0", "axes1": "llapi_axes1",
    }
    if consumer != expected_consumer:
        raise RuntimeError(f"Consumer physical-port/USB/mouse wiring changed: {consumer}")
    expected_replaced = {
        "JOY1": "status[5]?llapi_joy1[20:0]:llapi_joy0[20:0]",
        "JOY2": "status[5]?llapi_joy0[20:0]:llapi_joy1[20:0]",
        "JOY1X": "status[5]?llapi_axes1[7:0]:llapi_axes0[7:0]",
        "JOY1Y": "status[5]?llapi_axes1[15:8]:llapi_axes0[15:8]",
        "JOY2X": "status[5]?llapi_axes0[7:0]:llapi_axes1[7:0]",
        "JOY2Y": "status[5]?llapi_axes0[15:8]:llapi_axes1[15:8]",
    }
    if native != (original_native | expected_replaced):
        raise RuntimeError("Native player swap, players3/4, clock, reset or keyboard wiring changed")
    if native["RESET_N"] != "~reset" or not re.search(r"wire\s+reset\s*=\s*RESET\s*;", top):
        raise RuntimeError("LLAPI must not become a core-reset source")
    if re.search(r"assign\s+USER_OUT\s*=", top):
        raise RuntimeError("Dedicated USER_OUT has an extra assignment driver")
    system = macro_on["sys/sys_top.v"]
    emu, _ = instance(system, "emu emu")
    if emu.get("CLK_50M") != "FPGA_CLK2_50":
        raise RuntimeError("LLAPI transport lost the original 50MHz root clock")

    # These are the actual preprocessed native pin assignments, not a surrogate.
    pin_assignments = re.findall(r"assign\s+(?:USER_IO|user_in)(?:\[[^]]+\])?\s*=[^;]*;", system)
    pin_logic = "\n".join(pin_assignments)
    if len(pin_assignments) != 8 or "SW[1]" in pin_logic or "HDMI_" in pin_logic:
        raise RuntimeError("Dedicated USER_IO ownership/readback is not exclusive")
    pins_bench = output / "tb_actual_user_io.sv"
    pins_bench.write_text('''`timescale 1ns/1ps
module tb_actual_user_io;
reg [6:0] user_out=127,peer=127;
reg [3:0] SW=0;
reg HDMI_I2S=0,HDMI_SCLK=1,HDMI_LRCLK=0;
tri1 [6:0] USER_IO;
wire [6:0] user_in;
integer checks=0;
genvar p;
generate for(p=0;p<7;p=p+1) begin: peer_pins
  assign USER_IO[p]=peer[p]?1'bz:1'b0;
end endgenerate
''' + pin_logic + '''
initial begin
  for(integer a=0;a<128;a=a+1)
    for(integer b=0;b<128;b=b+1)
      for(integer sw=0;sw<2;sw=sw+1) begin
        user_out=a;peer=b;SW=sw?4'b0010:4'b0000;
        HDMI_I2S=sw;HDMI_SCLK=!sw;HDMI_LRCLK=sw;
        #1;
        if(user_in!==(user_out & peer)) $fatal(1,"USER_IO ownership/readback failure");
        checks=checks+1;
      end
  $display("RESULT {\\"test\\":\\"actual_atari5200_user_io\\",\\"checks\\":%0d,\\"status\\":\\"PASS\\"}",checks);
  $finish;
end
endmodule
''')
    native_bench = output / "tb_actual_input_wiring.sv"
    native_bench.write_text(wiring_bench(top, native, consumer_text))
    inputs_rtl = [ROOT / f"llapi/rtl/{name}.sv" for name in
                  ["llapi_keypad_source", "llapi_keypad_target", "atari5200_llapi_inputs"]]
    tests = []
    for name, top_name, sources in [
        ("registered-inputs", "tb_atari5200_inputs", inputs_rtl + [ROOT / "llapi/tests/tb_atari5200_inputs.sv"]),
        ("actual-input-wiring", "tb_actual_input_wiring", inputs_rtl + [native_bench]),
        ("actual-user-io", "tb_actual_user_io", [pins_bench]),
    ]:
        binary = output / (name + ".vvp")
        run([iverilog, "-g2012", "-s", top_name, "-o", str(binary)] + [str(p) for p in sources], output, name + "-compile")
        result = run([vvp, str(binary)], output, name + "-run")
        records = [json.loads(line[7:]) for line in result.stdout.splitlines() if line.startswith("RESULT ")]
        if len(records) != 1 or records[0].get("status") != "PASS":
            raise RuntimeError(f"Missing successful {name} result")
        tests.append(records[0])
    qsf = (ROOT / "Atari5200_LLAPI.qsf").read_text()
    if not all(token in qsf for token in ["source Atari5200.qsf", '"ATARI5200_LLAPI=1"',
              "QIP_FILE llapi/llapi.qip", "SYSTEMVERILOG_FILE llapi/rtl/atari5200_llapi_inputs.sv",
              "source llapi/cdc_assignments.qsf"]):
        raise RuntimeError("Dedicated Quartus project does not include its consumer and preservation contract")
    result = {
        "status": "PASS_ATARI5200_SOURCE_AND_SIMULATION_ONLY",
        "checked_at": datetime.now(timezone.utc).isoformat(), "base_commit": BASE,
        "accepted_driver_sha256": DRIVER_SHA256, "modified_native_files": sorted(changed),
        "macro_off_comparisons": macro_off, "macro_on_native_ports": native,
        "macro_on_consumer_ports": consumer, "macro_on_bridge_ports": bridge,
        "menu_sha256": sha(current_menu[0]), "actual_user_io_logic_sha256": sha(pin_logic.encode()),
        "tests": tests,
        "source_files_sha256": {str(p.relative_to(ROOT)): sha(p.read_bytes())
             for p in sorted((ROOT / "llapi/rtl").glob("*.sv"))},
        "native_preserved_sha256": {name: sha((ROOT / name).read_bytes()) for name in
             ["Atari800.sv", "rtl/atari5200top.vhd", "rtl/common/a8core/ps2_to_atari5200.vhdl",
              "rtl/common/a8core/pot_from_signed.vhdl", "rtl/pll/pll_0002.v", "Atari5200.qsf"]},
        "fpga_compiled": False, "physical_cdc_accepted": False, "hardware_tested": False,
        "limits": ["Synthetic reports; actual adapter firmware, axis orientation and calibration remain unverified",
                   "Input wrapper and pin logic simulated; mixed-language complete core not elaborated",
                   "Native keypad scanner, pot conversion, player3/4 and reset code preserved",
                   "New full raw mailbox still requires fitted physical CDC/STA validation",
                   "No Quartus build, RBF generation or Update All publication by these checks"],
    }
    (output / "ATARI5200_VALIDATION.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"status": result["status"], "tests": tests, "macro_off_comparisons": len(macro_off)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
