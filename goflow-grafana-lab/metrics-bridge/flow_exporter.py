#!/usr/bin/env python3
"""Prometheus metrics exporter for GoFlow2 newline-delimited JSON flow logs."""

from __future__ import annotations

import json
import os
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse


PROTO_MAP: Dict[int, str] = {
    1: "ICMP",
    2: "IGMP",
    4: "IPIP",
    6: "TCP",
    17: "UDP",
    41: "IPV6",
    47: "GRE",
    50: "ESP",
    51: "AH",
    58: "ICMPV6",
    89: "OSPF",
    132: "SCTP",
}

FlowKey = Tuple[str, str, str, str, str]


def escape_label_value(value: str) -> str:
    """Escape a Prometheus label value per the text exposition format spec."""
    return (
        value.replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace("\r", "")
        .replace('"', '\\"')
    )


def format_labels(labels: Tuple[Tuple[str, str], ...]) -> str:
    """Format a tuple of (name, value) label pairs for Prometheus output."""
    inner = ",".join(f'{k}="{escape_label_value(v)}"' for k, v in labels)
    return "{" + inner + "}"


def get_field(record: Dict[str, Any], *keys: str, default: Any = None) -> Any:
    """Return the first present non-None value among candidate field names."""
    for key in keys:
        if key in record and record[key] is not None:
            return record[key]
    return default


def normalize_proto(raw: Any) -> str:
    """Normalize numeric or string IP protocol representation to uppercase name."""
    if raw is None or raw == "":
        return "UNKNOWN"
    if isinstance(raw, bool):
        return "UNKNOWN"
    if isinstance(raw, int):
        return PROTO_MAP.get(raw, str(raw))
    text = str(raw).strip()
    if not text:
        return "UNKNOWN"
    if text.isdigit():
        num = int(text)
        return PROTO_MAP.get(num, text)
    return text.upper()


def normalize_port(raw: Any) -> str:
    """Normalize port numbers (int or string) to a clean string."""
    if raw is None or raw == "":
        return "0"
    if isinstance(raw, bool):
        return "0"
    if isinstance(raw, int):
        return str(raw)
    text = str(raw).strip()
    if not text:
        return "0"
    try:
        return str(int(text))
    except ValueError:
        return text


def normalize_addr(raw: Any) -> str:
    """Normalize IP/sampler address strings."""
    if raw is None:
        return "unknown"
    text = str(raw).strip()
    return text if text else "unknown"


def parse_nonneg_int(raw: Any, default: int = 0) -> int:
    """Parse an integer counter value (int or numeric string)."""
    if raw is None or raw == "":
        return default
    if isinstance(raw, bool):
        raise ValueError("boolean is not a valid integer counter")
    value = int(raw)
    return value if value >= 0 else 0


def parse_timestamp_seconds(record: Dict[str, Any]) -> float:
    """Extract flow timestamp in Unix epoch seconds (handles ns/us/ms/s)."""
    raw = get_field(
        record,
        "time_received_ns",
        "timeReceivedNs",
        "TimeReceivedNs",
        "time_received",
        "timeReceived",
        "TimeReceived",
        "time_flow_end_ns",
        "timeFlowEndNs",
        "TimeFlowEndNs",
        "time_flow_start_ns",
        "timeFlowStartNs",
        "TimeFlowStartNs",
    )
    if raw is None or raw == "" or isinstance(raw, bool):
        return time.time()
    try:
        ts = float(raw)
    except (TypeError, ValueError):
        return time.time()
    if ts <= 0:
        return time.time()
    if ts >= 1e17:
        return ts / 1e9
    if ts >= 1e14:
        return ts / 1e6
    if ts >= 1e11:
        return ts / 1e3
    return ts


class FlowMetricsStore:
    """Incrementally tails a GoFlow2 JSONL file and aggregates Prometheus counters."""

    def __init__(self, flows_file: str) -> None:
        self.flows_file = flows_file
        self._lock = threading.Lock()
        self._file_id: Optional[Tuple[int, int]] = None
        self._offset: int = 0
        self._bytes: Dict[FlowKey, int] = {}
        self._packets: Dict[FlowKey, int] = {}
        self._records: Dict[FlowKey, int] = {}
        self._records_parsed: int = 0
        self._parse_errors: int = 0
        self._last_flow_ts: float = 0.0

    def _reset_state(self) -> None:
        self._offset = 0
        self._bytes.clear()
        self._packets.clear()
        self._records.clear()
        self._records_parsed = 0
        self._parse_errors = 0
        self._last_flow_ts = 0.0

    def _process_line(self, line: str) -> None:
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            self._parse_errors += 1
            return

        if not isinstance(record, dict):
            self._parse_errors += 1
            return

        try:
            flow_bytes = parse_nonneg_int(get_field(record, "bytes", "Bytes", default=0))
            flow_packets = parse_nonneg_int(get_field(record, "packets", "Packets", default=0))
        except (TypeError, ValueError):
            self._parse_errors += 1
            return

        src_addr = normalize_addr(get_field(record, "src_addr", "srcAddr", "SrcAddr"))
        dst_addr = normalize_addr(get_field(record, "dst_addr", "dstAddr", "DstAddr"))
        proto = normalize_proto(get_field(record, "proto", "Proto"))
        dst_port = normalize_port(get_field(record, "dst_port", "dstPort", "DstPort"))
        sampler_address = normalize_addr(
            get_field(record, "sampler_address", "samplerAddress", "SamplerAddress")
        )

        key: FlowKey = (src_addr, dst_addr, proto, dst_port, sampler_address)
        self._bytes[key] = self._bytes.get(key, 0) + flow_bytes
        self._packets[key] = self._packets.get(key, 0) + flow_packets
        self._records[key] = self._records.get(key, 0) + 1
        self._records_parsed += 1

        ts = parse_timestamp_seconds(record)
        if ts > self._last_flow_ts:
            self._last_flow_ts = ts

    def sync(self) -> None:
        """Read any complete new JSONL lines appended since the last sync."""
        with self._lock:
            try:
                st = os.stat(self.flows_file)
            except FileNotFoundError:
                if self._file_id is not None:
                    print(
                        f"[flow-metrics] {self.flows_file} disappeared; resetting state",
                        file=sys.stderr,
                        flush=True,
                    )
                    self._file_id = None
                    self._reset_state()
                return
            except OSError as exc:
                print(
                    f"[flow-metrics] failed to stat {self.flows_file}: {exc}",
                    file=sys.stderr,
                    flush=True,
                )
                return

            file_id = (st.st_dev, st.st_ino)
            if self._file_id is not None and (
                file_id != self._file_id or st.st_size < self._offset
            ):
                print(
                    f"[flow-metrics] detected truncation/rotation on {self.flows_file}; resetting state",
                    file=sys.stderr,
                    flush=True,
                )
                self._reset_state()
                self._file_id = file_id
            elif self._file_id is None:
                self._file_id = file_id
                self._offset = 0

            if st.st_size == self._offset:
                return

            try:
                with open(self.flows_file, "rb") as fh:
                    fst = os.fstat(fh.fileno())
                    open_id = (fst.st_dev, fst.st_ino)
                    if open_id != self._file_id or fst.st_size < self._offset:
                        self._reset_state()
                        self._file_id = open_id
                    fh.seek(self._offset)
                    while True:
                        raw_line = fh.readline()
                        if not raw_line:
                            break
                        if not raw_line.endswith(b"\n"):
                            # Incomplete trailing write; wait for newline on next poll.
                            break
                        self._offset += len(raw_line)
                        text = raw_line.decode("utf-8", errors="replace").strip()
                        if not text:
                            continue
                        self._process_line(text)
            except FileNotFoundError:
                return
            except OSError as exc:
                print(
                    f"[flow-metrics] error reading {self.flows_file}: {exc}",
                    file=sys.stderr,
                    flush=True,
                )

    def render_prometheus(self) -> str:
        """Sync from disk and render metrics in Prometheus text exposition format."""
        self.sync()
        with self._lock:
            keys = sorted(self._records.keys())
            lines = [
                "# HELP goflow_flow_bytes_total Total bytes observed in GoFlow2 flow records.",
                "# TYPE goflow_flow_bytes_total counter",
            ]
            for key in keys:
                labels = format_labels(
                    (
                        ("src_addr", key[0]),
                        ("dst_addr", key[1]),
                        ("proto", key[2]),
                        ("dst_port", key[3]),
                        ("sampler_address", key[4]),
                    )
                )
                lines.append(f"goflow_flow_bytes_total{labels} {self._bytes[key]}")

            lines.extend(
                [
                    "# HELP goflow_flow_packets_total Total packets observed in GoFlow2 flow records.",
                    "# TYPE goflow_flow_packets_total counter",
                ]
            )
            for key in keys:
                labels = format_labels(
                    (
                        ("src_addr", key[0]),
                        ("dst_addr", key[1]),
                        ("proto", key[2]),
                        ("dst_port", key[3]),
                        ("sampler_address", key[4]),
                    )
                )
                lines.append(f"goflow_flow_packets_total{labels} {self._packets[key]}")

            lines.extend(
                [
                    "# HELP goflow_flow_records_total Total GoFlow2 flow records observed.",
                    "# TYPE goflow_flow_records_total counter",
                ]
            )
            for key in keys:
                labels = format_labels(
                    (
                        ("src_addr", key[0]),
                        ("dst_addr", key[1]),
                        ("proto", key[2]),
                        ("dst_port", key[3]),
                        ("sampler_address", key[4]),
                    )
                )
                lines.append(f"goflow_flow_records_total{labels} {self._records[key]}")

            ts_value = f"{self._last_flow_ts:.6f}" if self._last_flow_ts > 0 else "0"
            lines.extend(
                [
                    "# HELP goflow_collector_records_parsed_total Total flow JSON lines successfully parsed.",
                    "# TYPE goflow_collector_records_parsed_total counter",
                    f"goflow_collector_records_parsed_total {self._records_parsed}",
                    "# HELP goflow_collector_parse_errors_total Total flow JSON lines that failed parsing.",
                    "# TYPE goflow_collector_parse_errors_total counter",
                    f"goflow_collector_parse_errors_total {self._parse_errors}",
                    "# HELP goflow_collector_last_flow_timestamp_seconds Unix timestamp of the most recent flow record.",
                    "# TYPE goflow_collector_last_flow_timestamp_seconds gauge",
                    f"goflow_collector_last_flow_timestamp_seconds {ts_value}",
                ]
            )
            return "\n".join(lines) + "\n"


def make_handler(store: FlowMetricsStore) -> type[BaseHTTPRequestHandler]:
    class MetricsHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path == "/metrics":
                body = store.render_prometheus().encode("utf-8")
                self.send_response(200)
                self.send_header(
                    "Content-Type", "text/plain; version=0.0.4; charset=utf-8"
                )
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif path == "/healthz":
                body = b"ok\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                body = b"not found\n"
                self.send_response(404)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    return MetricsHandler


def main() -> None:
    flows_file = os.environ.get("FLOWS_FILE", "/var/lib/goflow/flows.jsonl")
    listen_host = os.environ.get("LISTEN_HOST", "0.0.0.0")
    listen_port = int(os.environ.get("LISTEN_PORT", "9105"))
    poll_interval = float(os.environ.get("POLL_INTERVAL", "0.5"))

    store = FlowMetricsStore(flows_file)
    store.sync()

    stop_event = threading.Event()

    def poller() -> None:
        while not stop_event.wait(poll_interval):
            store.sync()

    poll_thread = threading.Thread(target=poller, name="flow-poller", daemon=True)
    poll_thread.start()

    server = ThreadingHTTPServer((listen_host, listen_port), make_handler(store))
    server.daemon_threads = True

    def handle_signal(signum: int, _frame: Any) -> None:
        print(
            f"[flow-metrics] received signal {signum}; shutting down",
            file=sys.stderr,
            flush=True,
        )
        stop_event.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    print(
        f"[flow-metrics] listening on {listen_host}:{listen_port}, watching {flows_file}",
        file=sys.stderr,
        flush=True,
    )
    try:
        server.serve_forever()
    finally:
        stop_event.set()
        server.server_close()


if __name__ == "__main__":
    main()
