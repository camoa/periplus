"""A line on standard error when one rule or span runs long on one file, and a stop when one
match of a rutter's pattern runs past the time limit.

Python's ``re`` keeps the interpreter lock for the whole of one search, so a watching thread gets
no turn while a runaway pattern backtracks. The search does check for signals as it goes, so a
one-shot timer's handler runs in the middle of it: it writes the line and lets the search go on,
or raises ``PatternTooSlow`` and ends the search.

A step is one rule or span on one file, and holds many matches; only one match that runs long
is stopped, so a healthy rule on a large file is never stopped for its many matches. While a
match runs no Python code runs on the thread. So when two ticks of the timer find the same
pattern call at the same instruction, and a profile hook set at the first tick saw no call
between them, both ticks fell inside one match.

The timer reads the clock, so it may only end a run: nothing it does reaches a map that is
written, or the report of one.
"""

from __future__ import annotations

import signal
import sys
import threading
import time
from collections.abc import Mapping
from types import CodeType, FrameType, FunctionType, TracebackType
from typing import Any

__all__ = ["DEFAULT_PATTERN_TIME_LIMIT", "DEFAULT_SLOW_AFTER", "PatternTooSlow", "SlowWatch"]

#: Seconds one rule or span may spend on one file before the line is written.
DEFAULT_SLOW_AFTER = 10.0

#: Seconds of processor time one match of one pattern may run before the map stops.
DEFAULT_PATTERN_TIME_LIMIT = 60.0


class PatternTooSlow(Exception):
    """One match of the pattern ``key`` ran past ``limit`` seconds of processor time in the step
    ``what`` on ``file``."""

    def __init__(self, what: str, file: str, key: str, limit: float) -> None:
        super().__init__(f"{what} on {file}: {key}")
        self.what, self.file, self.key, self.limit = what, file, key, limit


class SlowWatch:
    """Times each step, one rule or span on one file, while it is entered as a context.

    ``begin`` ends the step before it and starts the next; ``end`` ends the last. A step that
    passes ``after`` seconds writes one line as it passes them, and one more with its time when
    it ends. With a ``limit`` above 0, one match that runs ``limit`` seconds of processor time
    raises ``PatternTooSlow``. ``keys`` names the pattern key each engine function that calls a
    pattern applies, by its code, or by its code and its caller's code; a function not named there
    is not a pattern match. Off a platform with ``setitimer``, or off the main thread, where a
    handler cannot be set, nothing is written and nothing is stopped.
    """

    def __init__(
        self,
        after: float,
        limit: float = 0.0,
        keys: Mapping[CodeType | tuple[CodeType, CodeType], str] | None = None,
    ) -> None:
        self._after = after
        self._limit = limit
        # A tick a quarter of the limit stops a match before 1.25 times the limit.
        self._tick = limit / 4
        self._keys = keys or {}
        self._on = hasattr(signal, "setitimer") and (
            threading.current_thread() is threading.main_thread()
        )
        self._step: tuple[str, str, float] | None = None
        self._warned = False
        self._previous: Any = None
        # The pattern call the last tick found, its instruction and the processor time when it was
        # first found.
        self._call: tuple[FrameType, int, float] | None = None
        self._moved = True

    def __enter__(self) -> SlowWatch:
        if self._on:
            self._previous = signal.signal(signal.SIGALRM, self._alarm)
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._on:
            self.end()
            signal.signal(signal.SIGALRM, self._previous)

    def begin(self, what: str, file: str) -> None:
        """End the step running, if any, and start timing ``what`` on ``file``."""
        if not self._on:
            return
        self.end()
        self._step, self._warned = (what, file, time.monotonic()), False
        signal.setitimer(signal.ITIMER_REAL, min(self._after, self._tick or self._after))

    def end(self) -> None:
        """Stop timing the step running, writing its time if its line was written."""
        if not self._on or self._step is None:
            return
        signal.setitimer(signal.ITIMER_REAL, 0)
        self._settle()
        what, file, began = self._step
        self._step = None
        if self._warned:
            _write(f"{what} on {file}: took {time.monotonic() - began:.2f} s")

    def _alarm(self, signum: int, frame: FrameType | None) -> None:
        step = self._step
        if step is None:
            return
        what, file, began = step
        now = time.monotonic()
        if self._limit and frame is not None:
            self._guard(what, file, frame, time.process_time())
        # A signal raised just before its step ended can run in the next step, and the timer's
        # clock is not the monotonic one: either way the step is not late yet, so wait the rest.
        left = self._after - (now - began)
        if not self._warned and left <= 0:
            self._warned = True
            _write(f"{what} on {file}: {now - began:.2f} s so far, still running")
        waits = [self._tick] if self._limit else []
        waits += [left] if not self._warned and left > 0 else []
        if waits:
            signal.setitimer(signal.ITIMER_REAL, min(waits))

    def _guard(self, what: str, file: str, frame: FrameType, now: float) -> None:
        """Raise ``PatternTooSlow`` when ``frame`` is in the one pattern call it was in at the
        tick that began the count, ``limit`` seconds of processor time or more ago, ``now`` being
        the processor time; else begin the count anew. Time the process does not run, on a
        loaded or a suspended machine, does not count."""
        key, call = self._key(frame), self._call
        # Another profile hook, as a profiler's, is left alone, and the count waits for it.
        if key is None or self._moved and sys.getprofile() is not None:
            self._settle()
            return
        if call is None or self._moved or call[0] is not frame or call[1] != frame.f_lasti:
            self._settle()
            self._call, self._moved = (frame, frame.f_lasti, now), False
            sys.setprofile(self._moving)
            return
        if now - call[2] >= self._limit:
            self._settle()
            raise PatternTooSlow(what, file, key, self._limit)

    def _settle(self) -> None:
        """Forget the call counted, and take the profile hook away if it is still set."""
        if not self._moved:
            sys.setprofile(None)
        self._call, self._moved = None, True

    def _moving(self, frame: FrameType, event: str, arg: object) -> None:
        """A profile hook: any call or return outside this watch means the match ended."""
        if frame.f_code in _OWN:
            return
        self._moved = True
        sys.setprofile(None)

    def _key(self, frame: FrameType) -> str | None:
        """The pattern key of the engine function ``frame`` runs, or of the one that holds it
        when ``frame`` is a comprehension or a generator expression."""
        while frame.f_code.co_name.startswith("<") and frame.f_back is not None:
            frame = frame.f_back
        caller = frame.f_back
        if caller is not None and (frame.f_code, caller.f_code) in self._keys:
            return self._keys[(frame.f_code, caller.f_code)]
        return self._keys.get(frame.f_code)


def _write(line: str) -> None:
    sys.stderr.write(f"periplus map: slow: {line}\n")
    sys.stderr.flush()


#: The code of the watch itself, whose calls and returns as a tick runs are no sign of a match
#: ending.
_OWN = frozenset(
    [_write.__code__]
    + [f.__code__ for f in vars(SlowWatch).values() if isinstance(f, FunctionType)]
)

