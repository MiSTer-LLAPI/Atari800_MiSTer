# Atari 5200 LLAPI controller integration

## Status

This is an experimental source integration on Atari800_MiSTer base
`87b8f4093f18b859dc619608161a2c5f3f677609`. The dedicated `Atari5200_LLAPI`
project adds two LLAPI input ports. The ordinary `Atari5200` and `Atari800`
projects retain their original input paths. Source checks and synthetic
simulations do not establish an accepted FPGA implementation, RBF, physical
adapter compatibility or Update All publication.

Controller identity selects each mapping automatically. No controller-profile
menu or Controller Guide screen is added. Existing native menus, keyboard,
console reset, four-player support, mouse options, video and clock settings
remain in place.

## Source controllers and native actions

Controller IDs come from the pinned manufacturer's
[DeviceBuddy lookup](https://github.com/ulao/DeviceBuddy/blob/ebebde02951e61784d5d69d52e54f45d07fdb6ca/bliss_box_api.js).
Buttons use the selected FW3/4 contract in its
[mapping table](https://docs.google.com/spreadsheets/d/1Bk3j5kaKfV1tOfzCq3GLKFsff027RdmwOuSfBLM3Ims/edit),
rows 74–81. Raw button indices below start at zero. Mapping controls from another
console into Atari 5200 functions is an explicit choice of this integration.

| Source controller | ID | Fire 1 | Fire 2 | Start | Pause | Reset key | Keypad | Movement |
|---|---:|---|---|---|---|---|---|---|
| Atari 5200 | 6 | Upper fire, raw0 | Lower fire, raw1 | raw4 | raw5 | raw2 | LLAPI | Full XY |
| Jaguar | 11 | A, raw7 | B, raw1 | Option, raw4 | Pause, raw5 | USB | LLAPI | HAT |
| Coleco | 1 | Left, raw0 | Right, raw1 | USB | USB | USB | LLAPI | HAT |
| Coleco SAC | 34 | Yellow, raw0 | Red, raw1 | Blue, raw3 | USB | USB | LLAPI | HAT |
| Intellivision | 14 | Top, raw1 | Bottom left, raw0 | USB | USB | USB | LLAPI | Full XY |
| Atari keypad | 43 | USB | USB | USB | USB | USB | LLAPI | USB |
| SNES NTT Data | 47 | Y, raw2 | B, raw0 | Select, raw4 | Start, raw5 | USB | LLAPI | HAT |
| Atari 7800 | 4 | Left, raw0 | Right, raw1 | USB | USB | USB | USB | HAT |

Every `USB` entry uses the same physical player's existing HPS input. The NTT
Select-to-Start and Start-to-Pause assignments are deliberate mappings, not a
claim that the source button labels match the target console. Jaguar C, SAC
Purple, Intellivision Bottom Right and NTT A have no third fire slot on this
two-fire target; they do not alias another function. SAC spinner/rotary functions,
NTT extra-key services and other unassigned raw bits are not implemented.

The native input word is defined by the unchanged
[Atari 5200 wrapper](https://github.com/MiSTer-devel/Atari800_MiSTer/blob/87b8f4093f18b859dc619608161a2c5f3f677609/rtl/atari5200top.vhd)
and
[keypad scanner](https://github.com/MiSTer-devel/Atari800_MiSTer/blob/87b8f4093f18b859dc619608161a2c5f3f677609/rtl/common/a8core/ps2_to_atari5200.vhdl):

| Native JOY bits | Function | LLAPI source |
|---|---|---|
| 0–3 | Right, Left, Down, Up | HAT-derived directions for digital controllers |
| 4–5 | Fire 1, Fire 2 | Per-controller actions above |
| 6 | Star | raw17 / Clear / Atari keypad position 10 |
| 7 | Hash | raw19 / Enter / Atari keypad position 12 |
| 8 | Start | Per-controller function above, or USB |
| 9 | Pause | Per-controller function above, or USB |
| 10 | Reset key | Atari 5200 raw2, or USB |
| 11 | 0 | raw18 / Atari keypad position 11 |
| 12–20 | 1–9 | raw8–16 respectively |

The 5200 controller's **Reset is a normal console key at JOY bit 10**. It reaches
the existing keypad scanner, exactly as the native USB Reset key does. It is not
wired to `RESET`, `RESET_N`, cold reset, or the LLAPI consumer's reset input.
All keypad slots remain independent at the input boundary; the original
controller-select and POKEY scanning behaviour remains inside the native core.

Atari 7800 has no keypad; high raw bits cannot fabricate one. Standard SNES ID 27,
Famicom NTT ID 71 and Atari 7800 Flashback ID 77 are separate types and do not
inherit these mappings. Unsupported, invalid, disconnected or timed-out reports
select the complete same-player USB input and axes.

## Preserve the full native analog input

Atari 5200 and Intellivision sources use the first two eight-bit LLAPI axis
bytes, with unsigned midpoint 128 translated to signed midpoint zero. All 256
values survive on each axis: 0 becomes -128, 128 becomes 0, and 255 becomes 127.
These sources do not also generate HAT/D-pad events. The resulting signed bytes
reach the native JOYxX/JOYxY ports and the unchanged
[potentiometer conversion](https://github.com/MiSTer-devel/Atari800_MiSTer/blob/87b8f4093f18b859dc619608161a2c5f3f677609/rtl/common/a8core/pot_from_signed.vhdl).
No new dead zone, range clamp, polarity reversal or digital reduction is added.

HAT values 0–7 produce the eight compass directions for digital sources; other
values are neutral. Their analog pair is centred, allowing the existing native
digital-direction/potentiometer behaviour to operate without a competing USB
axis. The keypad-only Atari source retains USB or the existing P1 mouse for
movement.

Axis order, centre and orientation remain documentary assumptions until actual
adapter reports are captured. The selected manufacturer table and the pinned
[Atari 5200 DeviceBuddy layout](https://github.com/ulao/DeviceBuddy/blob/ebebde02951e61784d5d69d52e54f45d07fdb6ca/controllers/atari5200.layout)
disagree on some function/axis labels. This implementation follows the stated
FW3/4 raw-button contract and uses the first XY pair; it does not silently merge
the alternatives or infer calibration. Physical 5200 centre/extremes and
Intellivision disc positions must be checked before compatibility is claimed.

## Physical ports, mouse and player swap

LLAPI port 0 composes with HPS player 0; LLAPI port 1 composes with HPS player 1.
Only functions present on the detected controller replace the USB functions.
For example, an Atari 7800 supplies directions and both fires while USB keeps
the entire keypad and Start/Pause/Reset. An Atari keypad supplies only keypad
slots, keeping both fires, all console function keys and movement from USB.

The existing P1 `j0`, `ax` and `ay` mouse/USB expressions feed this composition.
Their mouse fire buttons, axis positions, inversion options and native movement
logic are retained wherever the LLAPI source lacks that function. The native
USB direction-enable condition (`joya_n != 16'hffff`) is applied to each physical
USB contribution before composition and before swap. It cannot suppress an
LLAPI-owned HAT merely because the USB analog device reports that sentinel.
In the dedicated variant, this also makes the mask follow its physical USB
port when players are swapped.

The existing `status[5]` swap selects the two complete composed words and axis
pairs after registration. No controls are borrowed across the two physical
ports. Native players 3 and 4 retain their original USB words, analog inputs and
direction-enable masks. The HPS mouse/keyboard ports and native keypad scanner
remain unchanged.

`atari5200_llapi_inputs` registers both words and both axis pairs in `clk_sys`.
This adds one input cycle for LLAPI and fallback USB in this dedicated variant.
Hardware reset or PLL-unlocked immediately clears these registers; a controller
Reset button does not. The nominal existing system clock is 28.636364 MHz.
The core's original NTSC-rate PLL reconfiguration remains unchanged; every
supported runtime clock configuration still needs physical timing validation.

## Transport and USER_IO

Each accepted report is a coherent 104-bit bundle: controller type, 24 buttons,
and all 72 analog/HAT bits. Independent snapshots and request/acknowledge
mailboxes transfer each port from the existing 50 MHz root clock to `clk_sys`.
Mapping occurs after the transfer. Partial packets never update native inputs.
Invalidity, link faults and timeout release the LLAPI contribution. Hardware
reset or OSD entry begins a fresh mailbox epoch, preventing stale held input
from returning after that boundary. USB fallback becomes visible through the
registered consumer.

The Enhanced 1.2 transport remains byte-identical with SHA256
`e25b23648bab350b452ddf95bc0c02bc0d53407a7751d3ca95de125f6c5de88a`.
Automatic mode commands, configuration writes and raw commands are disabled.
The full raw mailboxes are retained for physical timing audit; fitted register
inventory, asynchronous handshake paths and bounded data paths must be checked
on a real Quartus fit.

The dedicated variant owns open-drain latch/data pairs on USER_IO pins 0/1 and
4/5. The bridge controls pin 2's mode indication and releases pins 3/6. Under
`ATARI5200_LLAPI` only, `sys/sys_top.v` excludes the `SW[1]` HDMI-audio override on
shared pins 2/4/5 and reads the actual pins. Normal HDMI audio keeps its original
outputs. The ordinary builds retain their original USER_IO/audio-switch code.

## Reproduce the input checks

From the repository root, with Icarus Verilog and `vvp` installed:

```sh
python3 llapi/tests/run_atari5200_checks.py --output /tmp/atari5200-llapi-checks
```

Explicit tool paths can be supplied with `--iverilog` and `--vvp`. These checks:

- Compare both modified wrappers with the exact base after preprocessing with
  LLAPI disabled, and verify enabled transport/native wiring.
- Preserve the menu, Enhanced 1.2 driver, Atari800 wrapper, native keypad
  scanner, analog conversion, PLL source and ordinary project.
- Simulate the actual target and registered consumer with every type ID,
  every raw button and release, all HAT bytes, every axis value on both ports,
  USB complements, mixed-port validity and asynchronous reset.
- Execute the actual preprocessed native consumer and player-port expressions
  for mouse fallback, both physical direction masks and both swap positions,
  while checking players 3/4 remain unchanged.
- Simulate the actual USER_IO assignments with open-drain peers and both
  audio-switch positions.

The resulting `ATARI5200_VALIDATION.json` records source hashes and each result.
The common transport tests, timing-report regression and build gates are
separate checks. Input simulations do not elaborate the complete mixed-language
core or replace fitting, static timing or hardware validation. The dedicated
project is `Atari5200_LLAPI.qpf`; its existing native constraints and the new
LLAPI constraints must be evaluated on the fitted implementation. RBF release
and Update All inclusion require separately recorded build and validation
results.

## Experimental build evidence

The raw mailbox retains all 104 payload bits for the physical CDC audit, even
when this target does not use a particular source field. Quartus 20 can omit
fanout-free registers from its timing netlist despite preserving the physical
registers with `noprune`. A preserved destination-clock parity observer consumes
every captured payload bit, with self-feedback and an update enable. It does
not feed the handshake or any gameplay output. The strict register inventory
also requires this observer; the 210 data-path and four handshake bounds remain
unchanged. This establishes observability for the real fitted check, not an
automatic CDC pass.

The workflow runs native-input, transport and gate regressions before compiling
`Atari5200_LLAPI` in a pinned Quartus container. A local build uses:

```sh
python3 llapi/build_candidate.py --revision Atari5200_LLAPI --output /tmp/atari5200-build-new
```

The output directory must be new or empty, and source files must be committed.
`BUILD.json` records the commit/tree, hashes of all tracked files, tool log,
original reports, actual compiled settings and generated build ID. A new RBF
is retained under `experimental/` even if compilation or a later gate fails;
its accompanying receipt records that failure. An old or empty RBF is never
packaged as a new result.

Nominal candidate acceptance requires successful compilation with a fresh RBF,
a fresh full-core STA report with nonnegative setup, hold, recovery, removal
and minimum-pulse-width results, and the structured 210-path physical CDC gate
bound to this revision and its common RTL hashes. Full-core STA retains the
native project's operating-condition configuration; the CDC reporter separately
checks every available corner. The nominal fit does not accept the alternate
runtime NTSC rates. Runtime-clock coverage and hardware validation remain
pending, `stable_accepted` remains false, and the workflow does not publish to
Update All.
