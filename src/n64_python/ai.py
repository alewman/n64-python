# SPDX-License-Identifier: MIT
"""The AI: audio DMA, its double buffer, the interrupt at a buffer's start, and the sample
stream it sends to the DAC (M3).

Source: n64brew: Audio Interface (pinned revision, CC BY-SA 4.0, facts only, tier 3), DOC
unless marked:

- AI_DRAM_ADDR (8-aligned) and AI_LENGTH (bits 17-3) set the next buffer; writing LENGTH
  queues it. Two buffers at most: one playing (BUSY), one waiting (FULL). The DMA feeds
  the DAC directly, so a buffer lasts its sample count times the sample period; 16-bit
  stereo only (4 bytes a sample). The interrupt fires when a buffer **starts**.
- The sample period is DACRATE + 1 VCLK (VCLK as the VI's: 535500000 / 11 per second on
  NTSC; the wiki's own example disagrees slightly, C6).
- AI_LENGTH reads the bytes remaining in the playing buffer; DRAM_ADDR, CONTROL, DACRATE
  and BITRATE read as a mirror of LENGTH; STATUS: FULL (bits 31 and 0), BUSY (30),
  ENABLED (25, AI_CONTROL's bit), bit 24 reads 1, COUNT (14-1); writing STATUS acknowledges
  the interrupt.
- The delayed-carry bug (OBSERVED by the wiki's authors; libdragon carries a workaround):
  when a buffer's last sample ends exactly on an 8 KiB boundary, the next buffer plays
  from its address + 0x2000.

HYPOTHESIS, each a choice no document makes: a buffer queued while DMA is disabled waits
and starts when CONTROL enables it; a third LENGTH write while FULL is dropped; LENGTH reads
the remaining bytes rounded down to 8 (its low three bits read 0: DOC) at whole samples;
COUNT counts down from DACRATE / 2 at VCLK and reloads (DOC: "starts at DACRATE/2, and
ticks towards 0, and then reloads"), from the moment DACRATE was written; WC and BC are
not modelled (read 0); a zero-length write queues nothing; a new DACRATE written while a
buffer plays holds from that moment, for the samples not yet sent.

Board time is the core's half-PClocks; VCLK conversions as vi.py.
"""

from __future__ import annotations

from .mi import AI as MI_AI

DRAM_ADDR, LENGTH, CONTROL, STATUS, DACRATE, BITRATE = range(6)
VCLK_NUM, VCLK_DEN = 357, 1375  # VCLK per board unit (vi.py)
NEVER = 1 << 62


class AI:
    def __init__(self, mi, rdram=None) -> None:
        self.mi = mi
        self.rdram = rdram
        self.dram_addr = 0
        self.length = 0
        self.enabled = False
        self.dacrate = 0
        self.bitrate = 0
        self.rate_epoch = 0
        self.playing: list[int] | None = None  # [address, length, start time]
        self.waiting: list[int] | None = None  # [address, length]
        self.carry = False  # the delayed carry owed to the next buffer
        self.capture = False  # keep the sample stream (``samples``) for hosts and judges
        self.samples: list[tuple[int, int]] = []
        self._sent = 0  # samples of the playing buffer already sent to ``samples``
        self.next_event = NEVER
        self.wake = lambda when: None  # the board's scheduler (machine.py)

    def _period_units(self) -> int:
        """One sample period in board units, rounded up (a VCLK count, exactly converted)."""
        return -(-(self.dacrate + 1) * VCLK_DEN // VCLK_NUM)

    def _end_time(self) -> int:
        address, length, start = self.playing
        samples = length // 4
        return start + -(-samples * (self.dacrate + 1) * VCLK_DEN // VCLK_NUM)

    def _played(self, now: int) -> int:
        """Whole samples of the playing buffer sent by ``now``."""
        start = self.playing[2]
        vclks = (now - start) * VCLK_NUM // VCLK_DEN
        return min(vclks // (self.dacrate + 1), self.playing[1] // 4)

    def _start(self, address: int, length: int, now: int) -> None:
        if self.carry:
            address = (address + 0x2000) & 0xFFFFFF  # the delayed carry (DOC, above)
            self.carry = False
        self.playing = [address, length, now]
        self._sent = 0
        self.mi.raise_(MI_AI)  # at the buffer's start (DOC)
        self.next_event = self._end_time()
        self.wake(self.next_event)

    def _send(self, upto: int) -> None:
        if not self.capture or self.rdram is None:
            self._sent = upto
            return
        address = self.playing[0]
        raw = self.rdram.dump((address + 4 * self._sent) & 0xFFFFFF, 4 * (upto - self._sent))
        for n in range(0, len(raw), 4):
            left = int.from_bytes(raw[n : n + 2], "big", signed=True)
            right = int.from_bytes(raw[n + 2 : n + 4], "big", signed=True)
            self.samples.append((left, right))
        self._sent = upto

    def update(self, now: int) -> None:
        while self.playing is not None:
            end = self._end_time()
            if now < end:
                self._send(self._played(now))
                self.next_event = end
                self.wake(self.next_event)
                return
            self._send(self.playing[1] // 4)
            address, length, _ = self.playing
            if (address + length) & 0x1FFF == 0:
                self.carry = True
            self.playing = None
            if self.waiting is not None and self.enabled:
                waiting, self.waiting = self.waiting, None
                self._start(waiting[0], waiting[1], end)
        self.next_event = NEVER

    def remaining(self, now: int) -> int:
        self.update(now)
        if self.playing is None:
            return 0
        return (self.playing[1] - 4 * self._played(now)) & 0x3FFF8

    def status(self, now: int) -> int:
        self.update(now)
        full = self.waiting is not None
        value = (1 << 24) | (int(self.enabled) << 25) | (int(self.playing is not None) << 30)
        if full:
            value |= (1 << 31) | 1
        half = self.dacrate // 2
        if self.bitrate and half:
            vclks = (now - self.rate_epoch) * VCLK_NUM // VCLK_DEN
            value |= ((half - vclks % (half + 1)) & 0x3FFF) << 1
        return value

    def read(self, offset: int, now: int) -> int:
        number = (offset >> 2) & 7
        if number == STATUS:
            return self.status(now)
        return self.remaining(now)  # LENGTH, and the write-only registers' mirror (DOC)

    def write(self, offset: int, value: int, now: int) -> None:
        number = (offset >> 2) & 7
        self.update(now)
        if number == DRAM_ADDR:
            self.dram_addr = value & 0xFFFFF8
        elif number == LENGTH:
            length = value & 0x3FFF8
            if length == 0:
                return
            if self.playing is None and self.enabled:
                self._start(self.dram_addr, length, now)
            elif self.waiting is None:
                self.waiting = [self.dram_addr, length]
        elif number == CONTROL:
            self.enabled = bool(value & 1)
            if self.enabled and self.playing is None and self.waiting is not None:
                waiting, self.waiting = self.waiting, None
                self._start(waiting[0], waiting[1], now)
        elif number == STATUS:
            self.mi.lower(MI_AI)
        elif number == DACRATE:
            rate = value & 0x3FFF
            if self.playing is not None and rate != self.dacrate:
                # the samples sent stay sent: the rest of the buffer plays from here at the
                # new rate, its end and interrupt moved to match (the sample under way
                # starts again: HYPOTHESIS)
                address, length, _ = self.playing
                sent = 4 * self._played(now)
                self.playing = [(address + sent) & 0xFFFFFF, length - sent, now]
                self._sent = 0
                self.dacrate = rate
                self.next_event = self._end_time()
                self.wake(self.next_event)
            self.dacrate = rate
            self.rate_epoch = now
        elif number == BITRATE:
            self.bitrate = value & 0xF

    def sample_rate(self) -> float:
        """Samples per second on NTSC (VCLK / (DACRATE + 1)), for hosts."""
        return 535_500_000 / 11 / (self.dacrate + 1)


__all__ = ["AI"]
