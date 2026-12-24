<!-- SPDX-License-Identifier: MIT -->
# The PIF, the CIC and the boot

Sources: n64brew: PIF-NUS, CIC-NUS, Initial Program Load, ROM Header (CC BY-SA 4.0, facts
only, tier 3; the PIF and CIC pages rest on decapped firmware dumps and logic-analyser
captures: DIE-derived and MEASURED by their authors, not by us).

**The firmware rule.** The PIF's boot ROM (IPL1 + IPL2, 1984 bytes), the PIF's own SM5
firmware, the CIC's SM5 firmware and Nintendo's IPL3s (in 1,093+ cartridge headers) are
Nintendo's. None is committed, copied, disassembled or read here. The wiki's pages include an
IPL1 disassembly listing (with a copyright warning) and the firmware projects
(GenericHeroGuy/pif-sm5-rom, UltraCIC_C, UltraPIF_MCU, PifChecksum) are transcriptions of
Nintendo code: **those parts and projects are excluded** (sources-n64.md).

## What the board must do at power-on

The real sequence (PIF-NUS > Console startup; Initial Program Load):

1. The VR4300 starts at 0xBFC00000 (the PIF ROM). The CIC sends the PIF its region nibble, two
   seeds (identical in every known CIC) and a 6-byte checksum, scrambled.
2. IPL1 (in the PIF ROM) does basic RCP init (it stops the RSP, clears PI, VI and AI state) and
   copies IPL2 into IMEM; IPL2 reads the boot information the PIF wrote at PIF RAM 0x24-0x27,
   sets PI domain 1 from the header, loads IPL3 (ROM 0x40-0xFFF) into DMEM, has the PIF compare
   its checksum (PIF command 0x20/0x40: a mismatch halts the CPU), and jumps to DMEM.
3. IPL3 (the cartridge's) initialises RDRAM, copies 1 MiB from ROM 0x1000 to the header's entry
   point (adjusted by -0x100000 for 6103, -0x200000 for 6106; 7102's is fixed), checks the
   header's 64-bit check code, resets the RSP, clears interrupts, wipes DMEM/IMEM, and jumps.
4. The game must send PIF command 0x08 ("terminate boot") within about 5 s or the PIF
   freezes the console.

Two ways the board can do this, without Nintendo code in the repository:

- **A: a player-supplied PIF ROM**, read in place by path (`N64_PIF_ROM`, like
  pcengine-python's `PCE_SYSCARD`), run on the VR4300 core; IPL3 from the cartridge. Every
  cycle as the hardware, but needs the PIF's checksum and CIC behaviour modelled from the
  wiki's description (the seeds and checksums are tabulated per CIC on PIF-NUS: facts).
- **B: a functional boot (HLE)**: the board performs IPL1-IPL2's observable effects directly
  (register and RCP state, IPL3 copied to DMEM, PC = 0xA4000040) and then runs the
  cartridge's IPL3 on the core; or, further, performs IPL3's effects too (RDRAM sized, 1 MiB
  copied, the registers IPL3 leaves, then PC = entry). Charter axis B: a functional model of
  firmware, judged against a run of the real firmware (A) where a player has it.
- With a homebrew ROM built on libdragon, IPL3 is libdragon's open IPL3 (Unlicense): A with
  that IPL3, or B for IPL1-2 only, involves no Nintendo code at all. nemu64-test boots this way.

What IPL3 leaves for the game (registers s3-s7, sp, and the boot variables at 0x80000300:
osTvType, osRomType, osResetType, osCicId, osVersion, osMemSize) is only partly on the pinned
pages (osMemSize at 0x80000318, or 0x800003F0 for 6105). MAME's trace at the entry point shows
`s4` = 1 (TV type), `s6` = 0x3F (the seed), `sp` = 0xA4001FF0 (vr4300-python mame-oracle.md;
tier 5 OBSERVED). The full list for option B is U9.

## As built (R4, 2026-12-12): both ways

- **B, the default:** `N64.boot` (boot.py). Since R4 it copies cartridge 0x40-0xFFF only
  (C15 settled by A). A 6105 IPL3 needs `ra` as IPL2 leaves it; since the R4 addendum
  (Aubrey's ruling, 2026-12-12) B sets it as observed on A: 0xFFFFFFFFA4001550 on the
  NTSC PIF ROM, 0xFFFFFFFFA4001554 on the PAL one, the same for every CIC (OBSERVED,
  boot.py effect 6). 6105 cartridges boot both ways.
- **A, the PIF boot:** `N64.pif_boot(cart, pif_rom)`, the ROM from `MAME_ROMPATH`
  (pif_rom.py `find_pif_rom_mame`); the CPU from its reset vector; pif.py models the PIF's
  power-on (the CIC's exchange from cic.py, the region check, the boot word, the command
  byte left 0), lockout (0x10), acquire (0x20) and run checksum (0x40: a mismatch freezes
  the machine). The real IPL2, run with the documented seeds, passes the PIF's compare
  against the documented checksums for 6101, 6102 (Nintendo's and libdragon's IPL3s), 6103,
  6105 and 6106: the PIF-NUS table checked by the firmware itself.
- **The judge:** validation/run_pif_boot.py: both boots at the IPL3's first instruction
  and at the game's, field by field, and MAME 0.285's handover registers (status.md, "R4").
  At the game's entry the two boots agree in RDRAM, DMEM, IMEM, the caches and every
  register but time and the PIF's command byte (and, with libdragon's IPL3, the entropy it
  draws from C0_COUNT).
- **U10 narrowed (2026-12-23):** the run-mode 6105 challenge is answered by a rule observed
  in ares ("The 6105 challenge" below); other CICs invert (DOC). Banjo-Tooie (USA) sends one
  challenge at its 93rd field and, unanswered, never drew; Jet Force Gemini (USA) sends one
  within 2,000 fields and played on without it.

## PIF RAM and the joybus frame (PIF-NUS > RAM-based communication protocol)

- 64 bytes at 0x1FC007C0; byte 0x3F is the command byte (a bitmask the PIF clears when done):
  boot mode 0x08 terminate boot, 0x10 ROM lockout, 0x20 acquire checksum, 0x40 run checksum;
  run mode 0x01 configure joybus frame, 0x02 the CIC-6105 challenge (15 bytes at 0x30), bits
  0x04/0x08 joybus timing flags. Bit 0x80: set by 0x20 when the checksum is taken (DOC);
  the page also says the PIF sets it at power-on, which the board does not (R4: a PIF boot
  with it set never reaches lockout; MAME and ares leave the byte 0 there).
- The frame is **parsed** when 0x01 is seen (by DMA or a direct write) and **executed only on
  an SI RD64B**, channels in reverse order 4 down to 0, replies written in place; channels 0-3
  are the controller ports, 4 is the cartridge (EEPROM, RTC).
- Per channel: TX length, RX length, TX bytes, RX bytes; escape bytes 0x00 skip channel,
  0xFD reset pulse, 0xFE end of frame, 0xFF padding; at execute time RX gets 0x80 (no device)
  or 0x40 (timeout) in its top bits.

## The CIC

A Sharp SM5 on every cartridge. After boot it runs a loop of 2-bit commands from the PIF;
only 6105/7105 implement the real challenge/response, the others return the bit-inverted
challenge (CIC-NUS). The CIC needs no firmware in an emulator: its observable behaviour is the
seed, the checksum value and (6105) the challenge algorithm, all described as facts on the
wiki; the published forms of the challenge's algorithm this project knows of, UltraCIC_C
among them, are transcriptions of Nintendo firmware: excluded (no search for others was made). **U10: how to answer the 6105 challenge without that
transcription** (Zelda OoT/MM, Banjo-Tooie, Perfect Dark use 6105: 56 images in the census).
Answered on 2026-12-23 by observing ares as a closed box (below); what remains of U10 is
whether the console answers as ares does.

## The 6105 challenge (OBSERVED in ares, 2026-12-23)

**How it was found.** ares v148 (emu-tools `tools/ares`) answered challenges sent by a small
program of ours (validation/cic_probe.py): for each one, 64 bytes written to PIF RAM by SI
DMA (the challenge at 0x30, 0x02 at 0x3F), read back once, printed on the IS-Viewer. ares
wires a 6105 only to a cartridge whose IPL3 is the 6105's, so the program runs behind the
IPL3 of the player's own 6105 cartridge, read from the romset in memory, never printed or
committed; the probe ROM stays in the run's folder. ares's `ares/n64/cic/` was not opened
(sources.md: its lineage is not established). The batches and the hypotheses. Only H1, H7
and H8 were written before their batch was run; H2 to H6 were formed and tested on batch 1
after it had been seen (a fit, not a prediction); batch 0's "the answer settles" is not in the
notebook (the repeat was recorded as a finding from batch 1's first run):

| Batch | Challenges | Hypothesis (when: see above) | Result |
| --- | --- | --- | --- |
| 0 | the zero challenge read 1, 2, 3 and 64 times | the answer settles | **no**: ares leaves 0x02 set and answers again on every SI read, on what PIF RAM holds then (two reads give the answer's answer: confirmed on 3 challenges); one read is the answer |
| 1 | 1,070: zero (three times and at the end), each single nibble at each place, the 16 repeated nibbles, 300 random pairs differing at one place | H1: a function of the challenge, causal (the answer at a place depends on the challenge up to that place) | holds: repeats agree; no change ever moved an earlier answer nibble, and it always moved the one at its place |
| 1 | (the same) | H2: a[i] a function of (a[i-1], c[i]) | fails: 3,269 conflicts of 31,030 |
| 1 | (the same) | H3, H4: a[i] = m c[i] + k[i] mod 16 with m odd | holds with m = 5 at every place (the 450 single changes, the 300 pairs) |
| 1 | (the same) | H5, H6: k[i] = a table entry for a[i-1], from one of two tables chosen by a bit | holds for 1,070 of 1,070 with the rule below |
| 2 | 5,000 random (nibbles, seed 20261223), never seen | H7: the rule predicts every answer (predictions written before the run) | 5,000 of 5,000 |
| 3 | 1,000 of batch 2 with an NTSC header (ares's 6105, not its 7105) | H8: the 6105 and the 7105 answer alike | 1,000 of 1,000 identical |
| sweep | `--structured`, `--random 5000` (bytes), `--random 1000 --seed 7 --pal` | the board's `answer_6105` | 7,070 of 7,070 |

**The rule** (cic.py `answer_6105`). Over the 30 nibbles, most significant first: answer
nibble a = 5 c + key (mod 16), c the challenge's nibble. The first key is 0xB. Each next key
is the entry for the answer nibble just made in one of two tables (table 0:
`4 7 A 7 E 5 E 1 C F 8 F 6 3 6 9`, table 1: `4 1 A 7 E 5 E 1 C 9 8 5 6 3 C 9`; they differ at
1, 9, B and E). The table starts at 0; from the second answer nibble on, the answer nibble
before the one just made chooses it: 0, 2, 3, 5, 6, 8 choose table 1; 4, 7, A, C, D, F
table 0; 1 and 9 keep it; B and E change it. One state bit and the last key: a small state,
as the repeated challenges' short periods (2 to 6 nibbles) suggested.

**What it is and is not.** OBSERVED in ares: 14,140 answers counting repeats,
11,000 of them random challenges the fit had not seen (5,000 predicted in a file before they
were asked, 6,000 compared with the rule in code). It is ares's answer; whether the console's 6105
answers the same is not known here (U10 narrowed). ares answers at once (18,622 Count ticks
from the write to the read, constant: its time, not the console's, whose CIC takes a timeout
of 0x0A0A loop iterations, CIC-NUS). The PIF clearing 0x02 after the answer is the board's
HYPOTHESIS (ares does not; the wiki does not say).

**Three small findings of the board** (from the review of 2026-12-24; none is a game seen to
fail):

- *A challenge written word by word with the command word first is answered wrongly.* The
  PIF runs its commands after every word written (pif.py `write_word`), so writing 0x3C
  (the challenge's last three bytes and 0x02) before 0x30, 0x34 and 0x38 answers what RAM
  held then and clears the bit; the twelve bytes written after stay as written (OBSERVED,
  the board). In rising order, and by SI DMA, the answer is right. ares, answering at the
  read, would be right in both orders. Games send the block by SI DMA as far as this
  project has seen.
- *A save state taken before this change by a 6105 game* holds 0x02 set and an unanswered
  challenge (and so does every state of a Rust tier that has no `answer_6105` yet). After a
  restore nothing happens until the next write: an SI DMA write replaces all 64 bytes and
  the stale bit with them; a single word write instead answers the old challenge then.
  Harmless as far as seen; not tried through savestate.py. The format needs no new version:
  the CIC is identity and the answer immediate, so no state lies between.
- *The answer takes no time on the board*: it is in PIF RAM when the write ends. ares takes
  18,622 Count ticks (its time), the console's CIC longer (CIC-NUS's timeout); a program
  that read at once would see an answer a console could not have yet (HYPOTHESIS that none
  does).

**Memory disclosed.** The agent that did the work said, before the first batch, that it
recalled the general shape of a published form of this algorithm (a nibble at a time, a
small key, two sixteen-entry tables, a multiply-add) and parts of it; after the two tables
were fitted it found them familiar, and cannot say how much of that is recall and how much
is recognition. Both halves hold at once: the evidence is the batches' recorded answers, and
the hypotheses tested on them were chosen by an agent who recalled the shape. Every step can
be reached from the records by dependency tests alone; an independent reviewer, who also
recalls a published form, did so and reached the same rule. Neither memory was checked
against any source (provenance.md, "The 6105 challenge").

## CIC identification for the census

The census (census.md) groups IPL3s by CRC-32 and names each group by an anchor title from
the CIC-NUS table. This is identification, not emulation; the board needs the seed (from the
CIC type) only for options A and B above.

## Reset

The reset button: the PIF raises pre-NMI (INT2 on the VR4300), about 500 ms later NMI; **the
RCP is not reset**, so software must quiesce it (PIF-NUS > Console Reset). The PIF must be
told 0x08 again after every soft reset.
