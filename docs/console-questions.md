<!-- SPDX-License-Identifier: MIT -->
# Questions for a real Nintendo 64

Not run on a console. Whether and when is the owner's decision.

## How long does the RDP work?

**The picture it decides.** In GoldenEye 007's opening the blood falls at 30 pictures a second on
this board and at 60 in ares (status.md, 2026-12-19). The game waits for the RDP's interrupt.
Here the RDP takes the time of `rdp/timing.py` (DOC: 1 or 2 cycles a pixel), the interrupt
comes after the field's end and the game drops to half its rate; in ares the RDP takes no time.

**The program.** `validation/rdp_time_probe.py --out DIR` writes `DIR/rdp-time.z64`: our code and
libdragon's open IPL3, nothing of Nintendo's. It draws rectangles of 320 x 240, each list ended by
SYNC_FULL, and counts from the write of DPC_END to the DP interrupt with CP0 Count (46.875 MHz: three
ticks to four RCP cycles). Eight rows of hexadecimal, two columns (the same set read twice). A
photograph of the screen is the whole answer.

| Row | List | This board (first column) | ares v148 (OBSERVED) |
| --- | --- | --- | --- |
| 1 | SYNC_FULL alone | 0000003E | 00000026 |
| 2 | FILL, 16-bit | 00003916 | 0000000E |
| 3 | 1-cycle, 16-bit | 0000E1D7 | 0000000D |
| 4 | 2-cycle, 16-bit | 0001C38B | 0000000E |
| 5 | 2-cycle, 16-bit, blended with memory | 0001C38B | 0000000D |
| 6 | 1-cycle, 16-bit, depth test and write | 0000E1D6 | 0000000E |
| 7 | 1-cycle, 32-bit | 0000E1D7 | 0000000D |
| 8 | 1-cycle, 16-bit, two rectangles | 0001C38A | 0000000E |

A difference of a few ticks is the polling loop's. Row 1's first reading is higher than its second on both.

**What each reading says.**

| Reading | Meaning | What follows |
| --- | --- | --- |
| all rows near row 1 | the RDP takes no time that a game can see | ares is right, GoldenEye's blood falls at 60; the time table goes |
| rows 2-8 as this board's | the table holds as it stands, memory costs nothing | GoldenEye at 30 |
| rows 3 and 4 as this board's, 5-7 higher | memory stalls the pixels | GoldenEye at 30; the excess of each row is the cost to add: reading (5), depth (6), a wider pixel (7) |
| rows 2-4 higher too | writing alone, or the VI's share of the memory, stalls it | GoldenEye at 30 or slower |
| row 8 not twice row 3 (less row 1) | the cost has a fixed part for each rectangle | a term the table lacks |
| rows below this board's, not near row 1 | DOC's cycles a pixel are wrong | the table is wrong; GoldenEye turns to 60 at roughly 0.6 of row 4 or below (an estimate from one profiled frame) |

**Expected, HYPOTHESIS:** the third or fourth line. The document calls 1 and 2 cycles the pipeline's
best rate, with memory stalls on top.

A capture of GoldenEye's opening from power-on would answer for the game alone, not for the table.

## How many dots are black at the ends of a line?

**The picture it decides.** Every game's. This board leaves the first 8 dots after H_START black and
shows the rest up to H_END; ares also leaves the last 7 black (1,659 dots of a 640 x 237 picture).
DOC says "several" for the left end and calls H_END the first black pixel; the 8 is ares's.

**The program.** `validation/vi_edge_probe.py --out DIR` writes `DIR/vi-edge.z64` (ours, with
libdragon's open IPL3). A grey window narrower than usual, so that a television hides none of it, with
a white staircase of 16 steps down each side: step c is the c-th column from that end. A missing step is
a blanked column. Four settings follow one another, about 4 seconds each, numbered by the white squares
in the middle. A close photograph of each side in each setting is the answer.

| Squares | Setting | Steps missing, left and right: this board | ares v148 (OBSERVED) |
| --- | --- | --- | --- |
| 1 | one dot a column, AA_MODE 3 | 8, 0 | 8, 7 |
| 2 | the same, AA_MODE 1 | 8, 0 | 8, 7 |
| 3 | two dots a column | 4, 0 | 4, 3 |
| 4 | as 1, the window 13 dots later | 8, 0 | 8, 7 |

| Reading | Meaning |
| --- | --- |
| right 0 | DOC's H_END holds; ares's 7 are its own |
| right 7 | ares is right: the board blanks them too |
| left other than 8, the same in 1, 2 and 4 | the count is that number |
| 2 differs from 1 | the AA filter's fetches set the count |
| 3 not half of 1 | the count goes by frame-buffer columns, not dots |
| 4 differs from 1 | the count depends on H_START |

**Expected, HYPOTHESIS:** left about 8 in all, right 0.
