"""A tiny Prometheus text registry with no runtime dependency.

The cheap tier does not need a metrics vendor. These counters are enough to draw
the launch dashboard: request rate/errors/latency, local WebSocket connections,
and queue depth. Labels are deliberately low-cardinality; session ids and paths
with user input never become metric labels.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Iterable

DEFAULT_BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


@dataclass
class _Histogram:
    buckets: tuple[float, ...]
    counts: list[int] = field(default_factory=list)
    total: float = 0.0
    count: int = 0

    def __post_init__(self) -> None:
        if not self.counts:
            self.counts = [0] * len(self.buckets)

    def observe(self, value: float) -> None:
        self.total += value
        self.count += 1
        for index, boundary in enumerate(self.buckets):
            if value <= boundary:
                self.counts[index] += 1


def _label_text(labels: tuple[tuple[str, str], ...]) -> str:
    if not labels:
        return ""
    body = ",".join(
        f'{key}="{value.replace("\\", "\\\\").replace(chr(34), chr(92) + chr(34))}"'
        for key, value in labels
    )
    return "{" + body + "}"


def _normalize(labels: dict[str, str] | None) -> tuple[tuple[str, str], ...]:
    if not labels:
        return ()
    return tuple(sorted((str(key), str(value)) for key, value in labels.items()))


class MetricsRegistry:
    def __init__(self) -> None:
        self.started_at = time.time()
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = {}
        self._gauges: dict[tuple[str, tuple[tuple[str, str], ...]], float] = {}
        self._histograms: dict[
            tuple[str, tuple[tuple[str, str], ...]], _Histogram
        ] = {}
        self._kinds: dict[str, str] = {}
        self._help: dict[str, str] = {}

    def describe(self, name: str, help_text: str) -> None:
        self._help.setdefault(name, help_text)

    def inc(
        self,
        name: str,
        *,
        value: float = 1.0,
        labels: dict[str, str] | None = None,
    ) -> None:
        key = (name, _normalize(labels))
        with self._lock:
            self._counters[key] = self._counters.get(key, 0.0) + value
            self._kinds.setdefault(name, "counter")

    def set_gauge(
        self, name: str, value: float, *, labels: dict[str, str] | None = None
    ) -> None:
        key = (name, _normalize(labels))
        with self._lock:
            self._gauges[key] = value
            self._kinds.setdefault(name, "gauge")

    def observe(
        self,
        name: str,
        value: float,
        *,
        labels: dict[str, str] | None = None,
        buckets: Iterable[float] = DEFAULT_BUCKETS,
    ) -> None:
        key = (name, _normalize(labels))
        with self._lock:
            histogram = self._histograms.get(key)
            if histogram is None:
                histogram = _Histogram(tuple(buckets))
                self._histograms[key] = histogram
            histogram.observe(value)
            self._kinds.setdefault(name, "histogram")

    def render(self) -> str:
        lines: list[str] = []
        with self._lock:
            counters = dict(self._counters)
            gauges = dict(self._gauges)
            histograms = dict(self._histograms)
            kinds = dict(self._kinds)
            help_text = dict(self._help)

        emitted: set[str] = set()
        for (name, labels), value in sorted(counters.items()):
            self._emit_help(lines, emitted, name, kinds, help_text)
            lines.append(f"{name}{_label_text(labels)} {value:g}")
        for (name, labels), value in sorted(gauges.items()):
            self._emit_help(lines, emitted, name, kinds, help_text)
            lines.append(f"{name}{_label_text(labels)} {value:g}")
        for (name, labels), histogram in sorted(histograms.items()):
            self._emit_help(lines, emitted, name, kinds, help_text)
            for boundary, count in zip(
                histogram.buckets, histogram.counts, strict=True
            ):
                bucket_labels = labels + (("le", f"{boundary:g}"),)
                lines.append(f"{name}_bucket{_label_text(bucket_labels)} {count}")
            lines.append(
                f"{name}_bucket{_label_text(labels + (('le', '+Inf'),))} "
                f"{histogram.count}"
            )
            lines.append(f"{name}_sum{_label_text(labels)} {histogram.total:g}")
            lines.append(f"{name}_count{_label_text(labels)} {histogram.count}")
        return "\n".join(lines) + ("\n" if lines else "")

    def _emit_help(
        self,
        lines: list[str],
        emitted: set[str],
        name: str,
        kinds: dict[str, str],
        help_text: dict[str, str],
    ) -> None:
        if name in emitted:
            return
        emitted.add(name)
        description = help_text.get(name)
        if description:
            lines.append(f"# HELP {name} {description}")
        kind = kinds.get(name, "counter")
        lines.append(f"# TYPE {name} {kind}")


metrics = MetricsRegistry()
metrics.describe("chatter_http_requests_total", "HTTP requests by method, path and status.")
metrics.describe("chatter_http_request_seconds", "HTTP request latency.")
metrics.describe("chatter_http_errors_total", "HTTP 5xx responses.")
metrics.describe("chatter_ws_connections_local", "Sockets held by this API process.")
metrics.describe("chatter_queue_depth", "Sessions currently waiting in the queue.")
metrics.describe("chatter_process_uptime_seconds", "Seconds since this process started.")
