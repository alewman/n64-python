<!-- SPDX-License-Identifier: MIT -->
# Save states (R3, 2026-12-10)

n64-rust's request R3 (its docs/requests.md) asked for a save-state format both tiers write
and read, owned by the specification. This is it: `src/n64_python/savestate.py` holds the
census (the specification), the writer and the reader; this page is the format as n64-rust
transcribes it; decisions.md "R3" records the choices and why. Provisional where it says
so; every choice is a format question, not a hardware one (no evidence tag applies: a save
state is the board's own record of itself, judged only by continuing identically).

## The census is the specification

Every part of the board has a census: the ordered list of its fields, each with its
encoding, and the list of its other attributes with the reason each is not state
(`savestate.CENSUS`, one `Record` per class; the VR4300's fields are vr4300-python's
`ChipState`, at the widths in `CPU_FIELDS`). The bytes follow from the census alone.
`census_markdown()` prints it; the copy at the end of this page is checked against it by
tests/test_savestate.py, so it is always current.

Attributes that are not state fall in six categories:

| Category | Meaning | Examples |
| --- | --- | --- |
| part | a part with its own census, written in its own chunk | `Board.vi`, `PI.devices`, `PIF.channels` |
| wiring | a link to another part, or a callback the board sets | `PI.mi`, `VI.wake`, `RSP.dmem` (the SP's DMEM, written once in `SP  `) |
| derived | rebuilt on load from state | `Rdram.pages` (`remap()`), `RDPCore._snap` (None), `Eeprom.size` |
| host | the host's side | `Rtc.now` (the clock), `Bus.log`, `RDPCore.log` (tracers) |
| identity | fixed by the cartridge's image, named by its CRC-32 | `Cartridge.rom`, `.header`, `.cic` |
| transient | at a fixed resting value whenever a step has finished; the writer refuses anything else | `BoardRSP.collision` (None), `Pipeline.spans` (empty), `N64.frozen` (None) |

## The container

All integers big-endian (the console's order).

```
"N64STATE"                      8 bytes
version                         u16 (1)
chunk ...                       in the fixed order below, each exactly once
"END " u32 4  u32 crc32         CRC-32 (zlib's, IEEE 802.3) of every byte before "END "
chunk = tag (4 ASCII bytes)  u32 length  payload (length bytes)
```

Chunk order: `ROW `, `CPU `, `RDRM`, `RI  `, `MI  `, `PI  `, `SP  `, `RSP `, `SI  `, `PIF `,
`AI  `, `VI  `, `DPC `, `RDP ` (the command processor, then its pipeline), `BRD ` (the
board's `next_event`, the DPS registers, the instruction count), `JOYB` (the five joybus
channels), `PIDV` (the PI's devices in bus order), `CART`, `END `.

Encodings (the census's `doc()` strings):

| Encoding | Bytes |
| --- | --- |
| `u8` `u16` `u32` `u64`, `i8` `i16` `i32` `i64` | the integer at that width, two's complement when signed; a value that does not fit is refused by the writer, never truncated |
| `bool` | one byte, 0 or 1 (any other byte refused) |
| `f64` | IEEE 754 binary64's bits as a u64 (the EEPROM's `busy_until`, in seconds of board time) |
| `bytes[n]` | n raw bytes; `u32 n, bytes[n]` when the length varies |
| `u32 n, utf-8[n]` | a string |
| `T[n]` | n items, no count; `T list (u32 n, then n)` when the count varies |
| `option<T>` | a presence byte (0 none, 1 present), then T |
| `option<u64> (none = -1)` | the same, for a field whose "none" is -1 in Python (the CPU's `delay_target`) |
| `(T1, T2, ...)` | the items in order |
| `u8 of 0=a 1=b ...` | one of a few names (the SI's transfer kind, FlashRAM's erase setup) |
| `record X` | X's fields in order (Tile, Image, an RDRAM Chip) |
| `device: u8 kind, then its fields` | 0 nothing (where allowed), else the kind's census below |

Device kinds: joybus 0x01 controller, 0x02 cartridge channel (its chips: 0x03 EEPROM, 0x04
RTC, which may also sit on a channel alone), paks 0x01 Controller Pak, 0x02 Rumble Pak; PI
0x01 cartridge (no payload: `CART` names it), 0x02 SRAM, 0x03 FlashRAM, 0x80 the ISViewer
(0x80-0xFF are a test host's devices, never a console part).

## What a reader refuses, what a writer refuses

A reader refuses: a wrong magic; any version but 2, apart from version 1, which the explicit
converter `convert_v1` brings to 2 first (2026-12-13: version 2 adds the RSP pipeline's
fields to the `RSP ` chunk, `cycle` to `_no_pair`; a version 1 state, written between
instructions, gets them at rest: cycle 0, every register ready, no load, no bubble, no pair;
never a lenient reader); an unknown, missing, repeated or misplaced
chunk; a payload not consumed to its last byte, or one that ends early; a bad CRC-32 or bytes
after `END `; an unknown device kind; a machine row that differs from the console's; a
cartridge whose CRC-32 or size differs; a console wired differently (another device kind on
a joybus channel, another chip list on channel 4, another count or order of PI devices, an
EEPROM of another capacity, an SRAM of another size). Everything is decoded and checked
before anything is written, so a refused state leaves the console untouched.

A writer refuses: a device whose census it does not have (an object of another class,
subclasses included); a value that does not fit its field (`VI.line: 1099511627776 does
not fit u32`), or of the wrong type (`AI.enabled: 1 where a bool is due`); a transient field
not at rest (save between steps, never inside one).

## Loading

- `save(machine)` returns the file's bytes (it only reads the machine).
- `load(machine, data)` loads into a console wired like the one saved, its devices blank or
  not: the host keeps its hands on its controllers and save chips. Lists and bytearrays are
  filled in place (the SP's DMEM is also the RSP's and the DPC's). Paks are made anew from
  the state (the player swaps them at run time); every other device is the console's own.
  Afterwards the derived state is rebuilt: `Rdram.remap()`, `RDPCore._snap = None`,
  `N64.frozen = None`.
- `restore(data, cart)` builds a fresh console of the state's row, inserts `cart`, makes
  each device blank as the state lists them (wired as `N64.plug` and `N64.fit_saves` wire
  them), then loads.
- The CPU is loaded through vr4300-python's own `restore(ChipState)`.
- Save between `run` calls, not inside an `until` callback: `N64.run` adds the call's
  instructions to `N64.instructions` only when it returns, so a state taken inside the
  callback is a true state with a stale instruction count (found writing the round trips,
  2026-12-10; the count changes nothing the board does, but a runner that counts from it
  continues the wrong number of instructions). n64-rust: check whether its `run` does the
  same.

Not in the state, by design: the ROM (named by CRC-32; never ROM bytes or firmware), the
host's clock for the RTC (a loaded RTC reads the host's clock from then on), the host's
input to come, tracers. In it, by design: battery contents (EEPROM, SRAM, FlashRAM,
Controller Pak), so a load never depends on the host's save files matching (R3's first
question; provisional); the host's switches `VI.render` and `AI.capture` with what they
produced (`VI.picture`, `last_picture`, `AI.samples`), so a run continues identically; a
host may change them after loading.

R3's second question, the RDP pipeline's census: the command processor's registers, TMEM,
tiles, the command being assembled and its counters, and the pipeline's `last_combined`,
`last_mem` and `pixels`. The spans waiting in the pipeline are transient: the DPC drains the
pipeline at the end of every transfer (rdp/interface.py `_run`), so between steps it is
empty unless the RDP froze, flushed or hung mid-transfer, where the writer refuses
(HYPOTHESIS that no game saves there matters: a host retries at the next step).

## What n64-rust transcribes

n64-rust's in-memory `Snapshot` (src/snapshot.rs at 9212edc) already carries nearly every
field; the file is new. To transcribe, field for field, in the order of the census below:

1. **The writer and reader** of this container: the magic, version 1, the chunk order, the
   CRC-32, every refusal above (the same messages are not required; the same refusals are).
   Check everything before writing anything (today's `restore_into` can leave a console
   part-written).
2. **Where fields sit differently from today's Snapshot:**
   - DMEM and IMEM are in `SP  ` (the SP interface owns them in the specification), not with
     the RSP's registers; `RSP ` has the core's registers at the census widths (`r` u32,
     `vr` u16, `acc` u64, `vco`/`vcc` u16, `vce` u8, `div_in`/`div_out` i32, `div_dp` u8,
     `pc` u16, `delay_target` i32: a value outside its width is refused, which also checks
     the Rust core's i64 fields hold what the Python's do).
   - `Rdram.pages` is derived (rebuilt with `remap()` on load), not written.
   - The bus's clock cell (`clock` in today's Snapshot) is not state in the specification
     (the board's time is the CPU's); set it from the loaded CPU's `time`.
   - `collision` (the RSP's) is transient: the writer refuses one that is set. `SpState`
     carries it today; drop it from the file.
   - The DPC is written field by field (`DPC `, then `RDP ` for the command processor and
     its pipeline), not as a clone; `RDPCore._snap` (Rust's equivalent, if any) is derived
     (cleared on load); the pipeline's spans are transient (refuse non-empty).
   - The CPU's `delay_target` is `option<u64>`, which is vr4300-rust's `Option<u64>`
     directly; `exc_code` i8, `fpu_dest` i8, the cache bits u8, the tags u32.
   - The EEPROM's capacity and an SRAM's size are wiring: a console with another refuses
     the state (today's `Eeprom::load` may differ).
   - The ISViewer is PI device kind 0x80; the cartridge kind 0x01 has no payload.
   - The machine row: `region` (string), `memory_mib` (u8), `vr4300_prid`, `mi_version`
     (u32); a console of another row refuses the state.
3. **The census test**, transcribed: every field of every Rust struct either in the census
   or declared not state with its category (a Rust test can list each struct's fields by
   hand and compare with the census table; a new field without a census line must fail).
4. **The round trips** of validation/run_savestate.py (the same cases), and the faults of
   scripts/seeded_faults.py `--savestate` in Rust's form.

## The cross-tier gate

The obligation (charter: "save states that load into a fresh console and continue
identically"), across tiers: **a state written by either tier loads into the other and
both continue identically.** Concretely, for each case of validation/run_savestate.py:

1. n64-python runs the case unbroken, writes the state at each save point (files) and the
   whole state at each compare point (files).
2. n64-rust loads each of n64-python's save-point files into a fresh console, runs to the
   compare point, writes the state: byte for byte equal to n64-python's compare-point file.
3. The same with the tiers swapped (n64-rust writes, n64-python loads and compares).
4. The lockstep's `--save-at-half` across tiers: one tier saves half way, the other loads and
   the per-slice lockstep lines continue identically.

n64-python's side exists: `validation/run_savestate.py --write DIR` keeps, for each case,
`DIR/<case>/manifest.json` (the case's name, its ROM's CRC-32, the devices to wire as
`wire()` spells them, and each pair `save_at`, `compare_at`, `save`, `compare`) beside the
files `save-<save_at>.n64state` (the state after `save_at` instructions of the unbroken
run) and `at-<compare_at>.n64state` (the whole state at `compare_at`). `--check DIR` loads
each `save` file into a freshly wired console with blank devices, runs to `compare_at`,
and compares its whole state with the `compare` file byte for byte (exit 1 on any
difference):

    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_savestate.py --python .venv-pypy/bin/python --jobs 2 --write DIR [--only CASE ...]
    PYPY_GC_NURSERY=1M nice taskset -c 0-19,21-31 .venv-pypy/bin/python validation/run_savestate.py --python .venv-pypy/bin/python --jobs 2 --check DIR

For n64-rust: steps 1-2 are its own `--check DIR` over a directory n64-python wrote (the
same manifest); step 3 is its `--write DIR` in this manifest's form, checked by n64-python's
`--check DIR`. Both tiers' `--check` take the cases the directory holds (n64-python's needs
`--carts` as well to look for the NO_INTRO_DIR cartridges' folders). Step 4 waits on
both tiers' lockstep reading states. The manifest's instruction counts are the board's
`N64.instructions` (retired instructions since power on, which the state carries in `BRD `).

## The census (generated: `savestate.census_markdown()`)

<!-- census:begin -->
**`ROW `** (MachineRow)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `region` | u32 n, utf-8[n] |
| 2 | `memory_mib` | u8 |
| 3 | `vr4300_prid` | u32 |
| 4 | `mi_version` | u32 |

**`CPU `** (ChipState)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `gpr` | u64[32] |
| 2 | `hi` | u64 |
| 3 | `lo` | u64 |
| 4 | `pc` | u64 |
| 5 | `delay_target` | option<u64> (none = -1) |
| 6 | `ll_bit` | u8 |
| 7 | `cp0` | u64[32] |
| 8 | `cp0_latch` | u64 |
| 9 | `tlb` | u64[160] |
| 10 | `nmi_pending` | u8 |
| 11 | `fpr` | u64[32] |
| 12 | `fcr0` | u32 |
| 13 | `fcr31` | u32 |
| 14 | `cop2_latch` | u64 |
| 15 | `exc_code` | i8 |
| 16 | `random_reset` | u32 |
| 17 | `icache_ptag` | u32[512] |
| 18 | `icache_valid` | u8[512] |
| 19 | `icache_data` | u32[4096] |
| 20 | `dcache_ptag` | u32[512] |
| 21 | `dcache_valid` | u8[512] |
| 22 | `dcache_dirty` | u8[512] |
| 23 | `dcache_data` | u8[8192] |
| 24 | `write_buffer` | u64 list (u32 n, then n) |
| 25 | `load_dest` | u8 |
| 26 | `fpu_dest` | i8 |
| 27 | `count_phase` | u32 |
| 28 | `ip7_due` | u64 |
| 29 | `time` | u64 |

**`RDRM`** (Rdram)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `size` | u32 |
| 2 | `chips` | (record Chip) list (u32 n, then n) |

**`RI  `** (RI)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `regs` | u32[8] |

**`MI  `** (MI)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `version` | u32 |
| 2 | `mode` | u32 |
| 3 | `interrupt` | u32 |
| 4 | `mask` | u32 |

**`PI  `** (PI)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `regs` | u32[13] |
| 2 | `len_readback` | u32 |
| 3 | `dma_until` | u64 |
| 4 | `io_until` | u64 |
| 5 | `io_pending` | option<(u32, u32)> |

**`SP  `** (SPInterface)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `status` | u32 |
| 2 | `next_spaddr` | u32 |
| 3 | `next_ramaddr` | u32 |
| 4 | `dma_spaddr` | u32 |
| 5 | `dma_ramaddr` | u32 |
| 6 | `dma_length` | u32 |
| 7 | `semaphore` | u32 |
| 8 | `time` | u64 |
| 9 | `cpu_access` | option<(u64, u8, u32, u32)> |
| 10 | `dmem` | bytes[4096] |
| 11 | `imem` | bytes[4096] |

**`RSP `** (BoardRSP)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `r` | u32[32] |
| 2 | `vr` | u16[8][32] |
| 3 | `acc` | u64[8] |
| 4 | `vco` | u16 |
| 5 | `vcc` | u16 |
| 6 | `vce` | u8 |
| 7 | `div_in` | i32 |
| 8 | `div_out` | i32 |
| 9 | `div_dp` | u8 |
| 10 | `pc` | u16 |
| 11 | `delay_target` | i32 |
| 12 | `instructions` | u64 |
| 13 | `cycle` | u64 |
| 14 | `_gpr_ready` | u64[32] |
| 15 | `_vr_ready` | u64[32] |
| 16 | `_load_at` | i64 |
| 17 | `_bubble_at` | u64 |
| 18 | `_pair_next` | bool |
| 19 | `_no_pair` | bool |

**`SI  `** (SI)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `dram_addr` | u32 |
| 2 | `latch` | u32 |
| 3 | `last_address` | u32 |
| 4 | `pending` | option<(u8 of 0=rd64b 1=wr64b 2=io, u64)> |
| 5 | `io_busy` | bool |
| 6 | `next_event` | u64 |

**`PIF `** (PIF)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `ram` | bytes[64] |
| 2 | `boot_terminated` | bool |
| 3 | `handshakes` | (u8, i8, bool) list (u32 n, then n) |

**`AI  `** (AI)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `dram_addr` | u32 |
| 2 | `length` | u32 |
| 3 | `enabled` | bool |
| 4 | `dacrate` | u32 |
| 5 | `bitrate` | u32 |
| 6 | `rate_epoch` | u64 |
| 7 | `playing` | option<(u32, u32, u64)> |
| 8 | `waiting` | option<(u32, u32)> |
| 9 | `carry` | bool |
| 10 | `capture` | bool |
| 11 | `samples` | (i16, i16) list (u32 n, then n) |
| 12 | `_sent` | u32 |
| 13 | `next_event` | u64 |

**`VI  `** (VI)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `regs` | u32[16] |
| 2 | `render` | bool |
| 3 | `on` | bool |
| 4 | `line_start` | u64 |
| 5 | `line` | u32 |
| 6 | `field` | u32 |
| 7 | `fields_seen` | u64 |
| 8 | `epoch` | u64 |
| 9 | `next_event` | u64 |
| 10 | `picture` | u32 n, bytes[n] list (u32 n, then n) |
| 11 | `last_picture` | option<(u32, u32, u32 n, bytes[n] list (u32 n, then n))> |
| 12 | `frames` | u64 |
| 13 | `_latched_v_video` | u32 |
| 14 | `_y_acc` | option<u32> |
| 15 | `_noise` | u32 |

**`DPC `** (DPC)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `start` | u32 |
| 2 | `end` | u32 |
| 3 | `current` | u32 |
| 4 | `active_end` | u32 |
| 5 | `pending_end` | u32 |
| 6 | `flags` | u32 |
| 7 | `start_pending` | bool |
| 8 | `end_pending` | bool |
| 9 | `pipe_busy` | bool |
| 10 | `clock_base` | u64 |
| 11 | `cmd_count` | u64 |
| 12 | `tmem_count` | u64 |
| 13 | `pipe_count` | u64 |
| 14 | `pipe_since` | u64 |
| 15 | `pipe_work` | u64 |
| 16 | `cycles_seen` | u64 |
| 17 | `tmem_seen` | u64 |
| 18 | `_at` | u64 |
| 19 | `busy_until` | u64 |
| 20 | `_run_base` | u64 |
| 21 | `_run_mark` | u64 |
| 22 | `syncs` | u64 list (u32 n, then n) |
| 23 | `next_event` | u64 |

**`RDP `** (RDPCore)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `tmem` | bytes[4096] |
| 2 | `tiles` | (record Tile)[8] |
| 3 | `color_image` | record Image |
| 4 | `texture_image` | record Image |
| 5 | `depth_addr` | u32 |
| 6 | `other_modes` | u64 |
| 7 | `scissor` | (u16, u16, u16, u16, u8, u8) |
| 8 | `fill_color` | u32 |
| 9 | `blend_color` | u32 |
| 10 | `fog_color` | u32 |
| 11 | `prim_color` | u64 |
| 12 | `env_color` | u32 |
| 13 | `combine` | u64 |
| 14 | `key_gb` | u64 |
| 15 | `key_r` | u32 |
| 16 | `convert` | u64 |
| 17 | `prim_depth` | u32 |
| 18 | `words` | u64 list (u32 n, then n) |
| 19 | `need` | u8 |
| 20 | `cycles` | u64 |
| 21 | `tmem_cycles` | u64 |
| 22 | `hung` | option<u32 n, utf-8[n]> |
| 23 | `now` | u64 |

**`RDP `** (Pipeline)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `last_combined` | i32[4] |
| 2 | `last_mem` | (i32[3], i32) |
| 3 | `pixels` | u64 |

**`BRD `** (Board)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `next_event` | u64 |

**`BRD `** (RegisterFile)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `regs` | u32[4] |

**`BRD `** (N64)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `instructions` | u64 |

**`JOYB`**: the five joybus channels in order, each device: u8 kind (0 nothing, 0x01 Controller, 0x02 CartridgeChannel, 0x03 Eeprom, 0x04 Rtc), then its fields

**`PIDV`**: the PI's devices in bus order, (device: u8 kind (0x01 Cartridge, 0x02 Sram, 0x03 FlashRam, 0x80 ISViewer), then its fields) list (u32 n, then n)

**`CART`**: the image's CRC-32 (u32), its size in bytes (u32)

**device kind 0x01** (Controller)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `buttons` | u16 |
| 2 | `x` | i16 |
| 3 | `y` | i16 |
| 4 | `pak` | device: u8 kind (0 nothing, 0x01 ControllerPak, 0x02 RumblePak), then its fields; made anew on load |
| 5 | `_pak_new` | bool |
| 6 | `_crc_error` | bool |

**device kind 0x02** (CartridgeChannel)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `chips` | (device: u8 kind (0x03 Eeprom, 0x04 Rtc), then its fields) list (u32 n, then n) |

**device kind 0x03** (Eeprom)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `kbits` | u8 |
| 2 | `data` | u32 n, bytes[n] |
| 3 | `busy_until` | f64 |

**device kind 0x04** (Rtc)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `control` | bytes[8] |
| 2 | `sram` | bytes[8] |
| 3 | `offset` | option<bytes[8]> |

**device kind 0x01** (ControllerPak)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `data` | bytes[32768] |

**device kind 0x02** (RumblePak)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `unlocked` | bool |
| 2 | `motor` | bool |

**device kind 0x01** (Cartridge)

| # | Field | Encoding |
| ---: | --- | --- |

**device kind 0x02** (Sram)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `data` | u32 n, bytes[n] |

**device kind 0x03** (FlashRam)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `data` | bytes[131072] |
| 2 | `manufacturer` | u16 |
| 3 | `device` | u16 |
| 4 | `word_addressed` | bool |
| 5 | `mode` | u8 |
| 6 | `status` | u8 |
| 7 | `page` | bytes[128] |
| 8 | `erase_setup` | option<(u8 of 0=chip 1=sector, u8)> |
| 9 | `_cir_high` | u16 |

**device kind 0x80** (ISViewer)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `mem` | bytes[65536] |
| 2 | `text` | u32 n, utf-8[n] list (u32 n, then n) |
| 3 | `changed` | bool |

**record** (Tile)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `fmt` | u16 |
| 2 | `size` | u16 |
| 3 | `line` | u16 |
| 4 | `addr` | u16 |
| 5 | `palette` | u16 |
| 6 | `clamp_t` | u16 |
| 7 | `mirror_t` | u16 |
| 8 | `mask_t` | u16 |
| 9 | `shift_t` | u16 |
| 10 | `clamp_s` | u16 |
| 11 | `mirror_s` | u16 |
| 12 | `mask_s` | u16 |
| 13 | `shift_s` | u16 |
| 14 | `sl` | u16 |
| 15 | `tl` | u16 |
| 16 | `sh` | u16 |
| 17 | `th` | u16 |

**record** (Image)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `fmt` | u8 |
| 2 | `size` | u8 |
| 3 | `width` | u16 |
| 4 | `addr` | u32 |

**record** (Chip)

| # | Field | Encoding |
| ---: | --- | --- |
| 1 | `data` | bytes[2097152] |
| 2 | `hidden` | bytes[2097152] |
| 3 | `regs` | u32[10] |
| 4 | `row` | u32 |

**Not state** (class, attribute: category, reason)

- N64.`row`: part, the machine row, chunk ROW
- N64.`board`: part, the board
- N64.`cpu`: part, the VR4300, chunk CPU
- N64.`cartridge`: part, named by its CRC-32, chunk CART
- N64.`frozen`: transient, a run stops when the bus freezes
- Board.`rdram`: part, the RDRAM
- Board.`mi`: part, the MI
- Board.`pi`: part, the PI
- Board.`sp`: part, the SP
- Board.`vi`: part, the VI
- Board.`ai`: part, the AI
- Board.`pif`: part, the PIF
- Board.`si`: part, the SI
- Board.`rdp`: part, the RDP
- Board.`bus`: part, the BUS
- Bus.`rdram`: wiring, a link the board wires
- Bus.`mi`: wiring, a link the board wires
- Bus.`pi`: wiring, a link the board wires
- Bus.`sp`: wiring, a link the board wires
- Bus.`vi`: wiring, a link the board wires
- Bus.`now`: wiring, a link the board wires
- Bus.`si`: wiring, a link the board wires
- Bus.`pif`: wiring, a link the board wires
- Bus.`ai`: wiring, a link the board wires
- Bus.`dpc`: wiring, a link the board wires
- Bus.`dps`: part, the DPS registers, chunk BRD
- Bus.`log`: host, a tracer's list of bus cycles
- RegisterFile.`name`: derived, the file's name, 'DPS'
- Rdram.`ri`: part, the RI, chunk RI
- Rdram.`pages`: derived, the page table: Rdram.remap() from the chips' registers
- RI.`rdram`: wiring, a link the board wires
- MI.`listener`: wiring, the CPU's Int0 pin
- PI.`rdram`: wiring, a link the board wires
- PI.`mi`: wiring, a link the board wires
- PI.`devices`: part, the PI's devices, chunk PIDV
- PI.`wake`: wiring, the board's scheduler
- SPInterface.`rdram`: wiring, a link the board wires
- SPInterface.`mi`: wiring, a link the board wires
- SPInterface.`now`: wiring, the board's clock
- SPInterface.`mem`: wiring, (dmem, imem), the same two arrays
- SPInterface.`dpc`: wiring, the DPC registers (the RSP's c8-c15)
- SPInterface.`rsp`: part, the RSP core, chunk RSP
- BoardRSP.`dmem`: wiring, the SP's DMEM (saved in chunk SP)
- BoardRSP.`imem`: wiring, the SP's IMEM (saved in chunk SP)
- BoardRSP.`cop0_read`: wiring, a link the board wires
- BoardRSP.`cop0_write`: wiring, a link the board wires
- BoardRSP.`on_break`: wiring, a link the board wires
- BoardRSP.`_handlers`: derived, the handler cache, keyed by instruction word
- BoardRSP.`_infos`: derived, the pipeline's per-word cache (rsp-python pipeline.op_info)
- BoardRSP.`_plan`: derived, the next instruction's issue cycle: None, next_issue recomputes it
- BoardRSP.`collision`: transient, set only while the board steps one RSP instruction
- SI.`pif`: part, the PIF, chunk PIF
- SI.`rdram`: wiring, a link the board wires
- SI.`mi`: wiring, a link the board wires
- SI.`wake`: wiring, the board's scheduler
- PIF.`channels`: part, the joybus devices, chunk JOYB
- PIF.`clock`: wiring, seconds of board time, for devices that keep time
- PIF.`cic`: identity, the cartridge's CIC, fixed by its IPL3 and header (cic.py); wired by insert
- PIF.`rom`: transient, the player's PIF boot ROM, mapped only from a PIF boot's power-on to its lockout (R4): a state is taken after the boot
- PIF.`received`: transient, the CIC's IPL2 checksum, held from power-on to command 0x40 (R4)
- PIF.`acquired`: transient, the CPU's IPL2 checksum, held from 0x20 to 0x40 (R4)
- PIF.`halt`: transient, set once the PIF has halted the CPU: a halted console
- AI.`mi`: wiring, a link the board wires
- AI.`rdram`: wiring, a link the board wires
- AI.`wake`: wiring, the board's scheduler
- VI.`mi`: wiring, a link the board wires
- VI.`rdram`: wiring, a link the board wires
- VI.`wake`: wiring, the board's scheduler
- DPC.`rdram`: wiring, a link the board wires
- DPC.`mi`: wiring, a link the board wires
- DPC.`dmem`: wiring, the SP's DMEM (the XBUS)
- DPC.`now`: wiring, the board's clock
- DPC.`core`: part, the command processor, chunk RDP
- DPC.`wake`: wiring, the board's scheduler
- RDPCore.`read`: wiring, the RDRAM port
- RDPCore.`write`: wiring, the RDRAM port
- RDPCore.`sync_full`: wiring, the SYNC_FULL pin
- RDPCore.`read_hidden`: wiring, the 9th-bit port
- RDPCore.`write_hidden`: wiring, the 9th-bit port
- RDPCore.`log`: host, a tracer's list of RDRAM writes
- RDPCore.`_snap`: derived, the attributes as the next primitive sees them: None, rebuilt
- RDPCore.`pipeline`: part, the pipeline, chunk RDP after the core
- Pipeline.`core`: wiring, a link the board wires
- Pipeline.`smp`: wiring, the texel reader over the core's TMEM
- Pipeline.`spans`: transient, spans wait only inside a transfer: the DPC drains the pipeline at its end
- Eeprom.`size`: derived, 512 or 2048 bytes, from kbits (a capacity: loading needs the same)
- Eeprom.`clock`: wiring, the PIF's clock
- Rtc.`now`: host, the host's clock (a fixed date by default)
- Cartridge.`rom`: identity, the image, named by its CRC-32 in chunk CART
- Cartridge.`size`: identity, the image, named by its CRC-32 in chunk CART
- Cartridge.`header`: identity, the image, named by its CRC-32 in chunk CART
- Cartridge.`ipl3_crc`: identity, the image, named by its CRC-32 in chunk CART
- Cartridge.`cic`: identity, the image, named by its CRC-32 in chunk CART
- Cartridge.`cic_known`: identity, the image, named by its CRC-32 in chunk CART
- VR4300.`bus`: wiring, the board's Bus
- VR4300.`ratio`: derived, the clock ratio, from the machine row (1:1.5)
- VR4300.`prid`: derived, PRId, from the machine row (and in cp0)
- VR4300.`nullify`: derived, the step's scratch, set before every handler (vr4300-python)
- VR4300.`return_target`: derived, the step's scratch (vr4300-python)
- VR4300.`next_pc`: derived, the step's scratch (vr4300-python)
- VR4300.`_handlers`: derived, the dispatch table
- VR4300.`exc_refill`: derived, set with an exception and cleared by its entry in one step
- VR4300.`exc_ce`: derived, set with an exception and cleared by its entry in one step
- VR4300.`xlat_cached`: derived, set by every translation for its own access (rung 4)
- VR4300.`_timing`: derived, the pipeline's time table (rung 5)
<!-- census:end -->
