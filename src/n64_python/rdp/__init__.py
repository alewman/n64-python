# SPDX-License-Identifier: MIT
"""The RDP (Reality Display Processor), a board package (decision 3: one machine uses it,
so it stays in the board behind a pin-shaped interface: command words in, RDRAM
transactions out, the DP interrupt).

- ``interface.DPC``: the DPC registers and the command DMA (RDRAM or DMEM over the XBUS),
  the pending transfer, the counters, the DP interrupt through the MI;
- ``core.RDPCore``: the command processor: its RDRAM port (read, write) and its SYNC_FULL
  pin;
- ``pipeline``: 1- and 2-cycle mode (M4b): spans to pixels, the one-pixel lags and the
  unsynced-attribute corruption (decision 4), on ``raster`` (the edge walker, coverage,
  attribute interpolation, the perspective divide), ``texture`` (sampling, filters, TLUT,
  LOD) and ``pixel`` (combiner, alpha fixups, dither, blender, coverage, Z);
- ``timing``: the RDP's timing as one table (HYPOTHESIS until M6), the lags and the
  corruption table as data.

M4a (era3-46): the front end, FILL and COPY, rectangles, TMEM loads. M4b (era3-47): 1- and
2-cycle mode. See docs/rdp.md, "M4a as built" and "M4b as built".
"""

from .core import RDPCore, command_length
from .interface import DPC

__all__ = ["DPC", "RDPCore", "command_length"]
