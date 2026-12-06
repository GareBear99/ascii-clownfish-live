"""Bounded SPSC primitives for the reef glass window.

Two channel shapes, matching the two kinds of traffic in the reef:

* **Snapshots** (unit state for rendering) -> :class:`TripleBuffer`.
  Latest-wins: a slow consumer never builds up a backlog, it just skips
  to the newest snapshot.  Unread snapshots that get superseded are
  counted as ``coalesced`` (alias ``dropped``), never queued.

* **Ticks / commands** (ordered events) -> :class:`SPSCRing`.
  A fixed-capacity ring that never grows.  The full policy is explicit:
  ``policy="reject"`` for commands (``push`` returns ``False`` when full,
  nothing is silently lost, the caller applies backpressure) and
  ``policy="drop_oldest"`` / :meth:`SPSCRing.push_latest` for ticks
  (the stale tick is evicted, counted as ``dropped``, the newest tick
  is always admitted).

Both are single-producer / single-consumer by contract: exactly one
thread publishes/pushes and exactly one thread acquires/pops per
channel.  ``stats()`` may be called from any thread.

Thread-safety / locking discipline:

* The producer builds/fills a value *outside* any lock (in its own
  code, before ``publish``/``push``), then fills the spare slot.
  The lock is held only for the O(1) index swap / index update and
  counter bookkeeping -- never while user code runs, never across a
  callback, so there is no lock ordering to get wrong.
* In :class:`TripleBuffer` the three slot indices (write / latest /
  read) are always a permutation of ``(0, 1, 2)``.  The producer only
  ever writes the write slot and swaps write<->latest; the consumer
  only ever swaps read<->latest.  The producer therefore can never
  overwrite the snapshot the consumer is currently holding, and the
  consumer can never observe a half-written ("torn") slot.
* Storage is preallocated and fixed: 3 slots for a triple buffer,
  ``capacity`` slots for a ring.  Nothing appends, so depth is bounded
  by construction and there is no queue to leak.  Ring slots are
  cleared on pop/evict so popped items are not retained.

Values must be treated as immutable once published: publish a fresh
object (or a fresh copy) rather than mutating a published snapshot in
place.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional, Tuple

__all__ = ["TripleBuffer", "SPSCRing", "UnitChannels", "UNIT_NAMES"]

UNIT_NAMES: Tuple[str, str, str] = ("clownfish", "minnows", "starfish")

_MISSING = object()


class TripleBuffer:
    """Latest-wins snapshot channel with exactly 3 slots.

    Producer: :meth:`publish` writes the spare slot, then atomically
    swaps it to "latest".  If the previous latest was never acquired it
    is coalesced away (counted, not queued), so a fast producer and a
    slow consumer stay bounded at one unread snapshot.

    Consumer: :meth:`acquire` swaps the latest slot into the consumer's
    read slot and returns ``(seq, value)``; if nothing newer than
    ``after_seq`` exists it returns ``(after_seq, None)``.  A snapshot
    is delivered at most once, even if the caller passes a stale
    ``after_seq``.  :meth:`wait` blocks until a newer snapshot exists
    or the timeout expires.
    """

    SLOTS = 3

    def __init__(self, name: str) -> None:
        self.name = str(name)
        self._slots: List[Any] = [None, None, None]
        self._slot_seq: List[int] = [0, 0, 0]
        # Invariant: (_write_idx, _latest_idx, _read_idx) is always a
        # permutation of (0, 1, 2).  _write_idx is producer-owned (only
        # publish() changes it); _read_idx is consumer-owned.
        self._write_idx = 0
        self._latest_idx = 1
        self._read_idx = 2
        self._seq = 0            # last published seq (0 = nothing yet)
        self._acquired_seq = 0   # last seq handed to the consumer
        self._published = 0
        self._acquired = 0
        self._coalesced = 0
        self._max_depth = 0
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)

    # -- producer side -------------------------------------------------
    def publish(self, value: Any) -> int:
        """Publish ``value`` as the latest snapshot; return its seq.

        ``value`` was built/filled by the producer before this call,
        outside any lock.  The spare slot is filled outside the lock
        too (the consumer never touches the write slot); the lock is
        taken only to stamp the seq and swap write<->latest.
        """
        write_idx = self._write_idx  # producer-owned, stable here
        self._slots[write_idx] = value  # fill spare, no lock held
        with self._cond:
            self._seq += 1
            seq = self._seq
            self._slot_seq[write_idx] = seq
            # Superseding an unread latest coalesces it away.
            old_latest_seq = self._slot_seq[self._latest_idx]
            if old_latest_seq > self._acquired_seq:
                self._coalesced += 1
            # Atomic swap: spare becomes latest, old latest becomes
            # the next spare.  The read slot is never touched here.
            self._write_idx, self._latest_idx = self._latest_idx, write_idx
            self._published += 1
            depth = 1 if seq > self._acquired_seq else 0
            if depth > self._max_depth:
                self._max_depth = depth
            self._cond.notify_all()
            return seq

    # -- consumer side -------------------------------------------------
    def _acquire_locked(self, after_seq: int) -> Tuple[int, Any]:
        latest_seq = self._slot_seq[self._latest_idx]
        if latest_seq <= after_seq or latest_seq <= self._acquired_seq:
            return (after_seq, None)
        # Swap latest into the consumer's read slot; the old read slot
        # becomes "latest" (stale) and, after the next publish, the
        # producer's spare.  Until then the producer cannot touch the
        # snapshot being returned.
        self._read_idx, self._latest_idx = self._latest_idx, self._read_idx
        seq = self._slot_seq[self._read_idx]
        value = self._slots[self._read_idx]
        self._acquired_seq = seq
        self._acquired += 1
        return (seq, value)

    def acquire(self, after_seq: int = 0) -> Tuple[int, Any]:
        """Return ``(seq, value)`` for the newest snapshot newer than
        ``after_seq``, or ``(after_seq, None)`` if there is none."""
        with self._lock:
            return self._acquire_locked(after_seq)

    def wait(self, after_seq: int = 0,
             timeout: Optional[float] = None) -> Tuple[int, Any]:
        """Block until a snapshot newer than ``after_seq`` is available.

        Returns ``(seq, value)`` on success, ``(after_seq, None)`` on
        timeout.  ``timeout=None`` waits indefinitely; ``timeout=0``
        is a non-blocking poll (same as :meth:`acquire`).
        """
        if timeout is not None and timeout < 0:
            raise ValueError("timeout must be >= 0 or None")
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._cond:
            while True:
                seq, value = self._acquire_locked(after_seq)
                if seq != after_seq:  # value itself may legitimately be None
                    return (seq, value)
                if deadline is not None:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return (after_seq, None)
                    self._cond.wait(remaining)
                else:
                    self._cond.wait()

    # -- introspection -------------------------------------------------
    def stats(self) -> Dict[str, Any]:
        with self._lock:
            latest_seq = self._slot_seq[self._latest_idx]
            depth = 1 if latest_seq > self._acquired_seq else 0
            return {
                "name": self.name,
                "slots": self.SLOTS,
                "published": self._published,
                "acquired": self._acquired,
                "coalesced": self._coalesced,
                "dropped": self._coalesced,  # alias: superseded unread
                "depth": depth,              # unread snapshots: 0 or 1
                "max_depth": self._max_depth,
                "latest_seq": self._seq,
                "acquired_seq": self._acquired_seq,
            }

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        s = self.stats()
        return (f"TripleBuffer({self.name!r}, published={s['published']}, "
                f"acquired={s['acquired']}, coalesced={s['coalesced']})")


class SPSCRing:
    """Bounded single-producer/single-consumer ring, power-of-two size.

    Full policy (explicit, chosen at construction):

    * ``policy="reject"`` (commands): :meth:`push` returns ``False``
      when full and counts ``rejected``.  Nothing is dropped silently;
      the producer decides whether to retry or shed load.
    * ``policy="drop_oldest"`` (ticks): :meth:`push` evicts the oldest
      item when full, counts it as ``dropped``, and always returns
      ``True`` -- the newest tick is the one that matters.

    :meth:`push_latest` (alias :meth:`drop_oldest`) always applies the
    drop-oldest behaviour regardless of the ring's policy, so a tick
    producer can state its intent at the call site.

    The buffer is preallocated at ``capacity`` and never grows.
    Invariant: ``pushed == popped + dropped + depth`` at all times
    (``rejected`` pushes were never admitted and are not in ``pushed``).
    """

    POLICIES = ("reject", "drop_oldest")

    def __init__(self, name: str, capacity: int,
                 policy: str = "reject") -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int):
            raise ValueError(f"capacity must be an int, got {capacity!r}")
        if capacity < 1 or (capacity & (capacity - 1)) != 0:
            raise ValueError(
                f"capacity must be a power of two >= 1, got {capacity}")
        if policy not in self.POLICIES:
            raise ValueError(
                f"policy must be one of {self.POLICIES}, got {policy!r}")
        self.name = str(name)
        self.capacity = capacity
        self.policy = policy
        self._mask = capacity - 1
        self._buf: List[Any] = [None] * capacity
        self._head = 0  # consumer index (monotonic)
        self._tail = 0  # producer index (monotonic); depth = tail-head
        self._pushed = 0
        self._popped = 0
        self._rejected = 0
        self._dropped = 0
        self._max_depth = 0
        self._lock = threading.Lock()

    # -- producer side -------------------------------------------------
    def _push_locked(self, item: Any, drop_oldest: bool) -> bool:
        depth = self._tail - self._head
        if depth >= self.capacity:
            if not drop_oldest:
                self._rejected += 1
                return False
            # Evict the oldest item to admit the newest.
            self._buf[self._head & self._mask] = None
            self._head += 1
            self._dropped += 1
            depth -= 1
        self._buf[self._tail & self._mask] = item
        self._tail += 1
        self._pushed += 1
        if depth + 1 > self._max_depth:
            self._max_depth = depth + 1
        return True

    def push(self, item: Any) -> bool:
        """Push ``item`` honouring the ring's full policy.

        Returns ``True`` if admitted.  Under ``policy="reject"``
        returns ``False`` when full (item not stored, ``rejected``
        incremented); under ``policy="drop_oldest"`` always ``True``.
        """
        with self._lock:
            return self._push_locked(
                item, drop_oldest=(self.policy == "drop_oldest"))

    def push_latest(self, item: Any) -> bool:
        """Push a tick, evicting the oldest item if the ring is full.

        Always returns ``True``: the latest tick is always admitted,
        the evicted stale tick is counted in ``dropped``.
        """
        with self._lock:
            return self._push_locked(item, drop_oldest=True)

    def drop_oldest(self, item: Any) -> bool:
        """Alias for :meth:`push_latest` (drop-oldest tick push)."""
        return self.push_latest(item)

    # -- consumer side -------------------------------------------------
    def pop(self) -> Any:
        """Return the oldest item, or ``None`` if the ring is empty."""
        with self._lock:
            if self._tail == self._head:
                return None
            idx = self._head & self._mask
            item = self._buf[idx]
            self._buf[idx] = None  # do not retain popped items
            self._head += 1
            self._popped += 1
            return item

    def drain(self, max: Optional[int] = None, *,
              max_items: Optional[int] = None) -> List[Any]:
        """Pop up to ``max`` items (all of them if ``max`` is None),
        oldest first, as a list."""
        limit = max_items if max_items is not None else max
        if limit is not None and limit < 0:
            raise ValueError("drain max must be >= 0 or None")
        with self._lock:
            depth = self._tail - self._head
            count = depth if limit is None else min(limit, depth)
            out: List[Any] = []
            for _ in range(count):
                idx = self._head & self._mask
                out.append(self._buf[idx])
                self._buf[idx] = None
                self._head += 1
            self._popped += count
            return out

    # -- introspection -------------------------------------------------
    def __len__(self) -> int:
        with self._lock:
            return self._tail - self._head

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "name": self.name,
                "capacity": self.capacity,
                "policy": self.policy,
                "depth": self._tail - self._head,
                "max_depth": self._max_depth,
                "pushed": self._pushed,
                "popped": self._popped,
                "rejected": self._rejected,
                "dropped": self._dropped,
            }

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        s = self.stats()
        return (f"SPSCRing({self.name!r}, capacity={self.capacity}, "
                f"depth={s['depth']}, policy={self.policy!r})")


class UnitChannels:
    """One snapshot buffer + one tick ring per reef unit.

    Units are ``clownfish``, ``minnows`` and ``starfish``.  Each unit's
    snapshot channel is a :class:`TripleBuffer` (latest-wins) and its
    tick channel is an :class:`SPSCRing` with the drop-oldest tick
    policy, so no unit can ever accumulate an unbounded backlog.
    """

    def __init__(self, tick_capacity: int = 64) -> None:
        self._snapshots: Dict[str, TripleBuffer] = {
            unit: TripleBuffer(f"{unit}.snapshot") for unit in UNIT_NAMES
        }
        self._ticks: Dict[str, SPSCRing] = {
            unit: SPSCRing(f"{unit}.ticks", tick_capacity,
                           policy="drop_oldest")
            for unit in UNIT_NAMES
        }

    @staticmethod
    def _check(unit: str) -> str:
        if unit not in UNIT_NAMES:
            raise KeyError(
                f"unknown unit {unit!r}; expected one of {UNIT_NAMES}")
        return unit

    def snapshot_buffer(self, unit: str) -> TripleBuffer:
        return self._snapshots[self._check(unit)]

    def tick_ring(self, unit: str) -> SPSCRing:
        return self._ticks[self._check(unit)]

    def __getitem__(self, unit: str) -> Tuple[TripleBuffer, SPSCRing]:
        """``channels[unit]`` -> ``(snapshot TripleBuffer, tick SPSCRing)``."""
        self._check(unit)
        return (self._snapshots[unit], self._ticks[unit])

    def publish_unit(self, unit: str, snapshot: Any,
                     tick: Any = _MISSING) -> int:
        """Publish one unit update; return the snapshot seq.

        The snapshot goes to the unit's triple buffer (latest-wins)
        and, if ``tick`` is given, the tick goes to the unit's ring
        via ``push_latest`` (drop-oldest when full).  Omitting
        ``tick`` publishes a snapshot only.
        """
        self._check(unit)
        seq = self._snapshots[unit].publish(snapshot)
        if tick is not _MISSING:
            self._ticks[unit].push_latest(tick)
        return seq

    def acquire_unit(self, unit: str,
                     after_seq: int = 0) -> Tuple[int, Any]:
        """Consumer side: newest snapshot for ``unit`` (see
        :meth:`TripleBuffer.acquire`)."""
        return self.snapshot_buffer(unit).acquire(after_seq)

    def drain_ticks(self, unit: str,
                    max: Optional[int] = None) -> List[Any]:
        """Consumer side: drain up to ``max`` ticks for ``unit``."""
        return self.tick_ring(unit).drain(max)

    def stats(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
        return {
            unit: {
                "snapshot": self._snapshots[unit].stats(),
                "ticks": self._ticks[unit].stats(),
            }
            for unit in UNIT_NAMES
        }
