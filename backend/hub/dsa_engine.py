"""
Dedicated Data Structures & Algorithms (DSA) engine for T&J AutoHub.

Each structure solves a concrete operational bottleneck:
1. PlateAutocompleteTrie: O(L) vehicle plate prefix lookup without hitting the DB per keystroke.
2. BaySchedulerMinHeap: O(log N) earliest-available bay dispatch matching equipment requirements.
3. DetailingStageDAG: Directed Acyclic Graph enforcing strict detailing stage ordering.
4. SlidingWindowRateLimiter: O(1) amortized sliding-window rate limiter for WhatsApp broadcasts.
"""

from __future__ import annotations

import heapq
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Set, Tuple


class _TrieNode:
    __slots__ = ("children", "payload")

    def __init__(self) -> None:
        self.children: Dict[str, _TrieNode] = {}
        self.payload: Optional[dict] = None


class PlateAutocompleteTrie:
    """Thread-safe prefix tree for instant vehicle registration autocomplete."""

    def __init__(self) -> None:
        self._root = _TrieNode()
        self._lock = threading.RLock()
        self._loaded = False

    @staticmethod
    def normalize_plate(plate: str) -> str:
        return plate.upper().replace(" ", "").replace("-", "").strip()

    def clear(self) -> None:
        with self._lock:
            self._root = _TrieNode()
            self._loaded = False

    def insert(self, plate: str, payload: dict) -> None:
        normalized = self.normalize_plate(plate)
        if not normalized:
            return
        with self._lock:
            node = self._root
            for ch in normalized:
                if ch not in node.children:
                    node.children[ch] = _TrieNode()
                node = node.children[ch]
            node.payload = payload

    def load_bulk(self, items: Iterable[Tuple[str, dict]]) -> None:
        with self._lock:
            self._root = _TrieNode()
            for plate, payload in items:
                self.insert(plate, payload)
            self._loaded = True

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def search_prefix(self, prefix: str, limit: int = 10) -> List[dict]:
        normalized = self.normalize_plate(prefix)
        if not normalized:
            return []
        with self._lock:
            node = self._root
            for ch in normalized:
                if ch not in node.children:
                    return []
                node = node.children[ch]

            results: List[dict] = []
            self._collect_dfs(node, results, limit)
            return results

    def _collect_dfs(self, node: _TrieNode, results: List[dict], limit: int) -> None:
        if len(results) >= limit:
            return
        if node.payload is not None:
            results.append(node.payload)
        for ch in sorted(node.children.keys()):
            if len(results) >= limit:
                break
            self._collect_dfs(node.children[ch], results, limit)


# Global in-memory singleton synced on startup/mutations
plate_trie = PlateAutocompleteTrie()


@dataclass(frozen=True)
class BayCandidate:
    bay_id: int
    name: str
    bay_type: str
    has_hydraulic_lift: bool
    has_ir_curing_lamp: bool
    busy_until: Optional[datetime]


class BaySchedulerMinHeap:
    """
    Min-Heap scheduler selecting the earliest-available bay matching job requirements.
    Heap entries: (free_at_timestamp, bay_id, BayCandidate).
    """

    @staticmethod
    def select_best_bay(
        bays: Iterable[BayCandidate],
        now: datetime,
        preferred_bay_type: Optional[str] = None,
        requires_lift: bool = False,
        requires_ir_lamp: bool = False,
    ) -> Optional[BayCandidate]:
        heap: List[Tuple[float, int, BayCandidate]] = []
        now_ts = now.timestamp()

        for bay in bays:
            if requires_lift and not bay.has_hydraulic_lift:
                continue
            if requires_ir_lamp and not bay.has_ir_curing_lamp:
                continue
            if preferred_bay_type and bay.bay_type != preferred_bay_type:
                continue

            free_ts = max(now_ts, bay.busy_until.timestamp()) if bay.busy_until else now_ts
            heapq.heappush(heap, (free_ts, bay.bay_id, bay))

        if not heap and preferred_bay_type:
            # Fallback: relax bay_type preference if all matching type bays are unavailable,
            # while still enforcing hard equipment constraints (lift / IR lamp).
            return BaySchedulerMinHeap.select_best_bay(
                bays=bays,
                now=now,
                preferred_bay_type=None,
                requires_lift=requires_lift,
                requires_ir_lamp=requires_ir_lamp,
            )

        return heap[0][2] if heap else None


class DetailingStageDAG:
    """
    Directed Acyclic Graph enforcing multi-stage detailing progression so
    high-precision steps (e.g., clay bar before polishing, polishing before coating)
    cannot be skipped out of order.
    """

    STAGES: Dict[str, List[str]] = {
        "WASH_DECON": ["CLAY_PREP"],
        "CLAY_PREP": ["PAINT_CORRECTION"],
        "PAINT_CORRECTION": ["COATING_APPLICATION", "FINAL_QC"],
        "COATING_APPLICATION": ["IR_CURING", "FINAL_QC"],
        "IR_CURING": ["FINAL_QC"],
        "FINAL_QC": [],
    }

    LABELS: Dict[str, str] = {
        "WASH_DECON": "Wash & Iron Decon",
        "CLAY_PREP": "Clay Bar & Masking",
        "PAINT_CORRECTION": "Multi-Stage Polishing",
        "COATING_APPLICATION": "Ceramic / PPF Application",
        "IR_CURING": "IR Curing Booth",
        "FINAL_QC": "Final QC Inspection",
    }

    @classmethod
    def valid_next_stages(cls, current_stage: str) -> List[str]:
        if not current_stage:
            return ["WASH_DECON"]
        return list(cls.STAGES.get(current_stage, []))

    @classmethod
    def can_transition(cls, current_stage: str, target_stage: str) -> bool:
        return target_stage in cls.valid_next_stages(current_stage)

    @classmethod
    def topological_order(cls) -> List[str]:
        in_degree: Dict[str, int] = {stage: 0 for stage in cls.STAGES}
        for neighbors in cls.STAGES.values():
            for nxt in neighbors:
                in_degree[nxt] += 1

        queue: deque[str] = deque(
            stage for stage, deg in in_degree.items() if deg == 0
        )
        order: List[str] = []
        while queue:
            node = queue.popleft()
            order.append(node)
            for nxt in cls.STAGES[node]:
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    queue.append(nxt)
        return order


class SlidingWindowRateLimiter:
    """
    FIFO deque sliding-window rate limiter for WhatsApp broadcast throttling.
    Ensures at most `max_requests` dispatches occur within any `window_seconds` span.
    """

    def __init__(self, max_requests: int = 30, window_seconds: float = 60.0) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = float(window_seconds)
        self._timestamps: deque[float] = deque()
        self._lock = threading.Lock()

    def _evict_expired(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._timestamps and self._timestamps[0] <= cutoff:
            self._timestamps.popleft()

    def allow(self, now: Optional[float] = None) -> bool:
        ts = time.monotonic() if now is None else now
        with self._lock:
            self._evict_expired(ts)
            if len(self._timestamps) >= self.max_requests:
                return False
            self._timestamps.append(ts)
            return True

    def remaining_quota(self, now: Optional[float] = None) -> int:
        ts = time.monotonic() if now is None else now
        with self._lock:
            self._evict_expired(ts)
            return max(0, self.max_requests - len(self._timestamps))

