#!/usr/bin/env python3
"""Minimal self-contained SNMPv2c responder simulating edge-rtr1.

Supports SNMPv2c GET, GETNEXT, and GETBULK (plus SNMPv1 GET/GETNEXT) with full
ASN.1 BER encoding including Counter64, Gauge32, Counter32, TimeTicks,
IpAddress, Integer32, OctetString, OID, and SNMPv2 exception values.

Reloads /state/router-state.json live whenever its mtime/size changes (falling
back to /state/router-state.baseline.json if router-state.json does not exist).
"""

from __future__ import annotations

import bisect
import json
import os
import signal
import socket
import sys
import time
from dataclasses import dataclass
from typing import Any

# ASN.1 / SNMP BER tags
TAG_INTEGER = 0x02
TAG_OCTET_STRING = 0x04
TAG_NULL = 0x05
TAG_OID = 0x06
TAG_SEQUENCE = 0x30

TAG_IPADDRESS = 0x40
TAG_COUNTER32 = 0x41
TAG_GAUGE32 = 0x42
TAG_TIMETICKS = 0x43
TAG_COUNTER64 = 0x46

TAG_NO_SUCH_OBJECT = 0x80
TAG_NO_SUCH_INSTANCE = 0x81
TAG_END_OF_MIB_VIEW = 0x82

PDU_GET = 0xA0
PDU_GETNEXT = 0xA1
PDU_RESPONSE = 0xA2
PDU_GETBULK = 0xA5

ERR_NO_ERROR = 0
ERR_TOO_BIG = 1
ERR_NO_SUCH_NAME = 2
ERR_GEN_ERR = 5

MAX_RESPONSE_BYTES = 32768


@dataclass(frozen=True)
class SnmpVal:
    tag: int
    value: Any


def parse_oid(oid_str: str) -> tuple[int, ...]:
    return tuple(int(p) for p in oid_str.strip().lstrip(".").split(".") if p)


def format_oid(oid: tuple[int, ...]) -> str:
    return "." + ".".join(str(x) for x in oid)


# ---------------------------------------------------------------------------
# ASN.1 BER Decoding
# ---------------------------------------------------------------------------


def _decode_length(data: bytes, offset: int) -> tuple[int, int]:
    if offset >= len(data):
        raise ValueError("Truncated BER length")
    first = data[offset]
    offset += 1
    if first < 0x80:
        return first, offset
    num_bytes = first & 0x7F
    if num_bytes == 0 or offset + num_bytes > len(data):
        raise ValueError("Invalid BER long length")
    length = int.from_bytes(data[offset : offset + num_bytes], "big")
    return length, offset + num_bytes


def decode_tlv(data: bytes, offset: int = 0) -> tuple[int, bytes, int]:
    if offset >= len(data):
        raise ValueError("Truncated BER TLV")
    tag = data[offset]
    length, val_start = _decode_length(data, offset + 1)
    val_end = val_start + length
    if val_end > len(data):
        raise ValueError("Truncated BER value")
    return tag, data[val_start:val_end], val_end


def decode_int(val: bytes) -> int:
    if not val:
        return 0
    return int.from_bytes(val, "big", signed=True)


def decode_oid(val: bytes) -> tuple[int, ...]:
    if not val:
        return ()
    first = val[0]
    arcs = [first // 40, first % 40]
    acc = 0
    for b in val[1:]:
        acc = (acc << 7) | (b & 0x7F)
        if not (b & 0x80):
            arcs.append(acc)
            acc = 0
    return tuple(arcs)


# ---------------------------------------------------------------------------
# ASN.1 BER Encoding
# ---------------------------------------------------------------------------


def encode_length(length: int) -> bytes:
    if length < 0x80:
        return bytes([length])
    raw = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def encode_tlv(tag: int, payload: bytes) -> bytes:
    return bytes([tag]) + encode_length(len(payload)) + payload


def encode_signed_int(tag: int, value: int) -> bytes:
    if value == 0:
        raw = b"\x00"
    elif value > 0:
        nbytes = (value.bit_length() + 8) // 8
        raw = value.to_bytes(nbytes, "big", signed=False)
    else:
        nbytes = (value.bit_length() + 8) // 8
        raw = value.to_bytes(nbytes, "big", signed=True)
        # Strip redundant leading 0xFF if next byte still has sign bit set
        while len(raw) > 1 and raw[0] == 0xFF and (raw[1] & 0x80):
            raw = raw[1:]
    return encode_tlv(tag, raw)


def encode_unsigned_int(tag: int, value: int, max_bits: int) -> bytes:
    value = int(value) & ((1 << max_bits) - 1)
    if value == 0:
        return encode_tlv(tag, b"\x00")
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big", signed=False)
    if raw[0] & 0x80:
        raw = b"\x00" + raw
    return encode_tlv(tag, raw)


def encode_oid(oid: tuple[int, ...]) -> bytes:
    if len(oid) < 2:
        raise ValueError(f"OID too short: {oid}")
    out = bytearray([40 * oid[0] + oid[1]])
    for arc in oid[2:]:
        if arc < 0x80:
            out.append(arc)
        else:
            chunks = []
            v = arc
            while v > 0:
                chunks.append(v & 0x7F)
                v >>= 7
            chunks.reverse()
            for i, c in enumerate(chunks):
                if i < len(chunks) - 1:
                    out.append(c | 0x80)
                else:
                    out.append(c)
    return encode_tlv(TAG_OID, bytes(out))


def encode_snmp_val(sv: SnmpVal) -> bytes:
    t = sv.tag
    v = sv.value
    if t == TAG_INTEGER:
        return encode_signed_int(TAG_INTEGER, int(v))
    if t == TAG_OCTET_STRING:
        raw = v if isinstance(v, bytes) else str(v).encode("utf-8")
        return encode_tlv(TAG_OCTET_STRING, raw)
    if t == TAG_NULL:
        return b"\x05\x00"
    if t == TAG_OID:
        oid_tuple = v if isinstance(v, tuple) else parse_oid(str(v))
        return encode_oid(oid_tuple)
    if t == TAG_IPADDRESS:
        return encode_tlv(TAG_IPADDRESS, socket.inet_aton(str(v)))
    if t in (TAG_COUNTER32, TAG_GAUGE32, TAG_TIMETICKS):
        return encode_unsigned_int(t, int(v), 32)
    if t == TAG_COUNTER64:
        return encode_unsigned_int(TAG_COUNTER64, int(v), 64)
    if t in (TAG_NO_SUCH_OBJECT, TAG_NO_SUCH_INSTANCE, TAG_END_OF_MIB_VIEW):
        return bytes([t, 0x00])
    raise ValueError(f"Unsupported SNMP tag: 0x{t:02x}")


def encode_varbind(oid: tuple[int, ...], sv: SnmpVal) -> bytes:
    return encode_tlv(TAG_SEQUENCE, encode_oid(oid) + encode_snmp_val(sv))


def encode_response(
    version: int,
    community: bytes,
    request_id: int,
    error_status: int,
    error_index: int,
    varbinds: list[tuple[tuple[int, ...], SnmpVal]],
) -> bytes:
    vb_bytes = b"".join(encode_varbind(oid, sv) for oid, sv in varbinds)
    vb_seq = encode_tlv(TAG_SEQUENCE, vb_bytes)
    pdu_body = (
        encode_signed_int(TAG_INTEGER, request_id)
        + encode_signed_int(TAG_INTEGER, error_status)
        + encode_signed_int(TAG_INTEGER, error_index)
        + vb_seq
    )
    pdu = encode_tlv(PDU_RESPONSE, pdu_body)
    msg_body = (
        encode_signed_int(TAG_INTEGER, version)
        + encode_tlv(TAG_OCTET_STRING, community)
        + pdu
    )
    return encode_tlv(TAG_SEQUENCE, msg_body)


# ---------------------------------------------------------------------------
# Router State & MIB Builder
# ---------------------------------------------------------------------------


class RouterSimulator:
    def __init__(self, state_file: str, baseline_file: str) -> None:
        self.state_file = state_file
        self.baseline_file = baseline_file
        self.start_mono = time.monotonic()
        self.base_uptime_cs = 8640000  # 1 day in centiseconds

        self._loaded_source: str | None = None
        self._loaded_sig: tuple[int, int] | None = None
        self.state: dict[str, Any] = {}

        # Monotonic 64-bit octet accumulators keyed by ifIndex
        self._in_octets: dict[int, float] = {}
        self._out_octets: dict[int, float] = {}
        self._last_tick: float = time.monotonic()

        # Dynamic BGP FSM established timers keyed by peer IP
        self._bgp_est_time: dict[str, float] = {}
        self._bgp_last_state: dict[str, int] = {}
        self._bgp_last_cfg_est: dict[str, int] = {}

        self._reload_if_needed()

    def _active_path(self) -> str:
        if os.path.exists(self.state_file):
            return self.state_file
        return self.baseline_file

    def _reload_if_needed(self) -> None:
        path = self._active_path()
        try:
            st = os.stat(path)
        except OSError:
            return
        sig = (st.st_mtime_ns, st.st_size)
        if path == self._loaded_source and sig == self._loaded_sig:
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                new_state = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[sim] warning: failed reading {path}: {exc}", flush=True)
            return

        # Advance counters using the previous state right up to reload time
        if self.state:
            self._advance_counters()

        self.state = new_state
        self._loaded_source = path
        self._loaded_sig = sig

        # Seed any newly seen interfaces with realistic >2^32 64-bit counters
        for iface in self.state.get("interfaces", []):
            idx = int(iface["index"])
            if idx not in self._in_octets:
                self._in_octets[idx] = float(10_000_000_000 + idx * 1_000_000_000)
                self._out_octets[idx] = float(8_000_000_000 + idx * 1_000_000_000)

        # Synchronize BGP peer timer seeds when config state/established_time changes
        for peer in self.state.get("bgp_peers", []):
            addr = str(peer["remote_addr"])
            st_val = int(peer["state"])
            cfg_est = int(peer.get("established_time", 0))
            if addr not in self._bgp_est_time:
                self._bgp_est_time[addr] = float(cfg_est) if st_val == 6 else 0.0
            else:
                prev_st = self._bgp_last_state.get(addr, st_val)
                prev_cfg_est = self._bgp_last_cfg_est.get(addr, cfg_est)
                if st_val != 6:
                    self._bgp_est_time[addr] = 0.0
                elif prev_st != 6 or cfg_est != prev_cfg_est:
                    self._bgp_est_time[addr] = float(cfg_est)
            self._bgp_last_state[addr] = st_val
            self._bgp_last_cfg_est[addr] = cfg_est

        print(
            f"[sim] loaded state from {os.path.basename(path)} "
            f"(host={self.state.get('hostname')}, "
            f"ifaces={len(self.state.get('interfaces', []))}, "
            f"bgp_peers={len(self.state.get('bgp_peers', []))})",
            flush=True,
        )

    def _advance_counters(self) -> None:
        now = time.monotonic()
        dt = now - self._last_tick
        if dt <= 0:
            return
        self._last_tick = now

        for iface in self.state.get("interfaces", []):
            idx = int(iface["index"])
            if int(iface.get("oper_status", 2)) == 1:
                in_mbps = max(0.0, float(iface.get("in_mbps", 0)))
                out_mbps = max(0.0, float(iface.get("out_mbps", 0)))
                # 1 Mbps = 1,000,000 bits/s = 125,000 bytes/s
                self._in_octets[idx] = self._in_octets.get(idx, 0.0) + dt * in_mbps * 125_000.0
                self._out_octets[idx] = self._out_octets.get(idx, 0.0) + dt * out_mbps * 125_000.0

        for peer in self.state.get("bgp_peers", []):
            addr = str(peer["remote_addr"])
            if int(peer.get("state", 1)) == 6:
                self._bgp_est_time[addr] = self._bgp_est_time.get(addr, 0.0) + dt
            else:
                self._bgp_est_time[addr] = 0.0

    def build_mib(self) -> tuple[list[tuple[int, ...]], dict[tuple[int, ...], SnmpVal]]:
        self._reload_if_needed()
        self._advance_counters()

        mib: dict[tuple[int, ...], SnmpVal] = {}

        hostname = str(self.state.get("hostname", "edge-rtr1"))
        fqdn = str(self.state.get("fqdn", f"{hostname}.lab.example"))
        mgmt_ip = str(self.state.get("mgmt_ip", "192.0.2.1"))
        sys_descr = str(self.state.get("sys_descr", f"LabOS 1.0 Edge Router ({fqdn})"))
        sys_obj_id = str(self.state.get("sys_object_id", "1.3.6.1.4.1.8072.3.2.10"))
        uptime_cs = (self.base_uptime_cs + int((time.monotonic() - self.start_mono) * 100)) & 0xFFFFFFFF

        # SNMPv2-MIB system scalars (.1.3.6.1.2.1.1.*)
        mib[(1, 3, 6, 1, 2, 1, 1, 1, 0)] = SnmpVal(TAG_OCTET_STRING, sys_descr)
        mib[(1, 3, 6, 1, 2, 1, 1, 2, 0)] = SnmpVal(TAG_OID, parse_oid(sys_obj_id))
        mib[(1, 3, 6, 1, 2, 1, 1, 3, 0)] = SnmpVal(TAG_TIMETICKS, uptime_cs)
        mib[(1, 3, 6, 1, 2, 1, 1, 4, 0)] = SnmpVal(TAG_OCTET_STRING, "netops@lab.example")
        mib[(1, 3, 6, 1, 2, 1, 1, 5, 0)] = SnmpVal(TAG_OCTET_STRING, hostname)
        mib[(1, 3, 6, 1, 2, 1, 1, 6, 0)] = SnmpVal(TAG_OCTET_STRING, "Lab-Rack-A")
        mib[(1, 3, 6, 1, 2, 1, 1, 7, 0)] = SnmpVal(TAG_INTEGER, 6)

        # IF-MIB ifNumber (.1.3.6.1.2.1.2.1.0) & ifTable (.1.3.6.1.2.1.2.2.1.*)
        interfaces = sorted(self.state.get("interfaces", []), key=lambda x: int(x["index"]))
        mib[(1, 3, 6, 1, 2, 1, 2, 1, 0)] = SnmpVal(TAG_INTEGER, len(interfaces))

        for iface in interfaces:
            idx = int(iface["index"])
            name = str(iface["name"])
            descr = str(iface.get("descr", name))
            alias = str(iface.get("alias", ""))
            admin_st = int(iface.get("admin_status", 1))
            oper_st = int(iface.get("oper_status", 1))
            high_speed = int(iface.get("high_speed", 1000))
            if_speed_32 = min(high_speed * 1_000_000, 4_294_967_295)
            in_oct = int(self._in_octets.get(idx, 0)) & 0xFFFFFFFFFFFFFFFF
            out_oct = int(self._out_octets.get(idx, 0)) & 0xFFFFFFFFFFFFFFFF

            # ifTable
            mib[(1, 3, 6, 1, 2, 1, 2, 2, 1, 1, idx)] = SnmpVal(TAG_INTEGER, idx)
            mib[(1, 3, 6, 1, 2, 1, 2, 2, 1, 2, idx)] = SnmpVal(TAG_OCTET_STRING, descr)
            mib[(1, 3, 6, 1, 2, 1, 2, 2, 1, 3, idx)] = SnmpVal(TAG_INTEGER, 6)
            mib[(1, 3, 6, 1, 2, 1, 2, 2, 1, 4, idx)] = SnmpVal(TAG_INTEGER, 1500)
            mib[(1, 3, 6, 1, 2, 1, 2, 2, 1, 5, idx)] = SnmpVal(TAG_GAUGE32, if_speed_32)
            mib[(1, 3, 6, 1, 2, 1, 2, 2, 1, 7, idx)] = SnmpVal(TAG_INTEGER, admin_st)
            mib[(1, 3, 6, 1, 2, 1, 2, 2, 1, 8, idx)] = SnmpVal(TAG_INTEGER, oper_st)
            mib[(1, 3, 6, 1, 2, 1, 2, 2, 1, 10, idx)] = SnmpVal(TAG_COUNTER32, in_oct & 0xFFFFFFFF)
            mib[(1, 3, 6, 1, 2, 1, 2, 2, 1, 16, idx)] = SnmpVal(TAG_COUNTER32, out_oct & 0xFFFFFFFF)

            # ifXTable (.1.3.6.1.2.1.31.1.1.1.*)
            mib[(1, 3, 6, 1, 2, 1, 31, 1, 1, 1, 1, idx)] = SnmpVal(TAG_OCTET_STRING, name)
            mib[(1, 3, 6, 1, 2, 1, 31, 1, 1, 1, 6, idx)] = SnmpVal(TAG_COUNTER64, in_oct)
            mib[(1, 3, 6, 1, 2, 1, 31, 1, 1, 1, 10, idx)] = SnmpVal(TAG_COUNTER64, out_oct)
            mib[(1, 3, 6, 1, 2, 1, 31, 1, 1, 1, 15, idx)] = SnmpVal(TAG_GAUGE32, high_speed)
            mib[(1, 3, 6, 1, 2, 1, 31, 1, 1, 1, 18, idx)] = SnmpVal(TAG_OCTET_STRING, alias)

        # BGP4-MIB (.1.3.6.1.2.1.15.*)
        mib[(1, 3, 6, 1, 2, 1, 15, 2, 0)] = SnmpVal(TAG_INTEGER, 64500)
        mib[(1, 3, 6, 1, 2, 1, 15, 4, 0)] = SnmpVal(TAG_IPADDRESS, mgmt_ip)

        for peer in self.state.get("bgp_peers", []):
            addr = str(peer["remote_addr"])
            octets = tuple(int(o) for o in addr.split("."))
            st_val = int(peer.get("state", 1))
            adm_val = int(peer.get("admin_status", 2))
            remote_as = int(peer.get("remote_as", 64512))
            est_sec = int(self._bgp_est_time.get(addr, 0.0)) & 0xFFFFFFFF

            mib[(1, 3, 6, 1, 2, 1, 15, 3, 1, 1) + octets] = SnmpVal(TAG_IPADDRESS, addr)
            mib[(1, 3, 6, 1, 2, 1, 15, 3, 1, 2) + octets] = SnmpVal(TAG_INTEGER, st_val)
            mib[(1, 3, 6, 1, 2, 1, 15, 3, 1, 3) + octets] = SnmpVal(TAG_INTEGER, adm_val)
            mib[(1, 3, 6, 1, 2, 1, 15, 3, 1, 7) + octets] = SnmpVal(TAG_IPADDRESS, addr)
            mib[(1, 3, 6, 1, 2, 1, 15, 3, 1, 9) + octets] = SnmpVal(TAG_INTEGER, remote_as)
            mib[(1, 3, 6, 1, 2, 1, 15, 3, 1, 16) + octets] = SnmpVal(TAG_GAUGE32, est_sec)

        sorted_oids = sorted(mib.keys())
        return sorted_oids, mib


# ---------------------------------------------------------------------------
# SNMP Packet Handler
# ---------------------------------------------------------------------------


def parse_snmp_request(packet: bytes) -> tuple[int, bytes, int, int, int, int, list[tuple[int, ...]]]:
    tag, msg_body, _ = decode_tlv(packet, 0)
    if tag != TAG_SEQUENCE:
        raise ValueError("Top-level SNMP message is not SEQUENCE")

    off = 0
    v_tag, v_val, off = decode_tlv(msg_body, off)
    if v_tag != TAG_INTEGER:
        raise ValueError("Invalid SNMP version tag")
    version = decode_int(v_val)

    c_tag, community, off = decode_tlv(msg_body, off)
    if c_tag != TAG_OCTET_STRING:
        raise ValueError("Invalid SNMP community tag")

    pdu_tag, pdu_body, _ = decode_tlv(msg_body, off)
    if pdu_tag not in (PDU_GET, PDU_GETNEXT, PDU_GETBULK):
        raise ValueError(f"Unsupported PDU type 0x{pdu_tag:02x}")

    poff = 0
    _, req_id_b, poff = decode_tlv(pdu_body, poff)
    request_id = decode_int(req_id_b)
    _, err_or_nonrep_b, poff = decode_tlv(pdu_body, poff)
    err_or_nonrep = decode_int(err_or_nonrep_b)
    _, idx_or_maxrep_b, poff = decode_tlv(pdu_body, poff)
    idx_or_maxrep = decode_int(idx_or_maxrep_b)

    vb_tag, vb_list_body, _ = decode_tlv(pdu_body, poff)
    if vb_tag != TAG_SEQUENCE:
        raise ValueError("Invalid VarBindList tag")

    req_oids: list[tuple[int, ...]] = []
    voff = 0
    while voff < len(vb_list_body):
        item_tag, item_body, voff = decode_tlv(vb_list_body, voff)
        if item_tag != TAG_SEQUENCE:
            raise ValueError("Invalid VarBind tag")
        oid_tag, oid_bytes, _ = decode_tlv(item_body, 0)
        if oid_tag != TAG_OID:
            raise ValueError("Invalid VarBind OID tag")
        req_oids.append(decode_oid(oid_bytes))

    return version, community, pdu_tag, request_id, err_or_nonrep, idx_or_maxrep, req_oids


def handle_packet(packet: bytes, sim: RouterSimulator, expected_community: bytes) -> bytes | None:
    try:
        version, community, pdu_tag, req_id, p1, p2, req_oids = parse_snmp_request(packet)
    except Exception as exc:
        print(f"[sim] dropping malformed packet: {exc}", flush=True)
        return None

    if version not in (0, 1):  # 0=SNMPv1, 1=SNMPv2c
        return None
    if community != expected_community:
        return None

    sorted_oids, mib = sim.build_mib()
    # Precompute column/scalar prefixes for accurate NoSuchInstance vs NoSuchObject
    known_prefixes = {oid[:-1] for oid in sorted_oids if len(oid) > 1}

    resp_vbs: list[tuple[tuple[int, ...], SnmpVal]] = []
    err_status = ERR_NO_ERROR
    err_index = 0

    if pdu_tag == PDU_GET:
        for i, oid in enumerate(req_oids):
            if oid in mib:
                resp_vbs.append((oid, mib[oid]))
            elif version == 0:
                err_status = ERR_NO_SUCH_NAME
                err_index = i + 1
                resp_vbs.append((oid, SnmpVal(TAG_NULL, None)))
            else:
                if len(oid) > 1 and oid[:-1] in known_prefixes:
                    resp_vbs.append((oid, SnmpVal(TAG_NO_SUCH_INSTANCE, None)))
                else:
                    resp_vbs.append((oid, SnmpVal(TAG_NO_SUCH_OBJECT, None)))

    elif pdu_tag == PDU_GETNEXT:
        for i, oid in enumerate(req_oids):
            pos = bisect.bisect_right(sorted_oids, oid)
            if pos < len(sorted_oids):
                next_oid = sorted_oids[pos]
                resp_vbs.append((next_oid, mib[next_oid]))
            elif version == 0:
                err_status = ERR_NO_SUCH_NAME
                err_index = i + 1
                resp_vbs.append((oid, SnmpVal(TAG_NULL, None)))
            else:
                resp_vbs.append((oid, SnmpVal(TAG_END_OF_MIB_VIEW, None)))

    elif pdu_tag == PDU_GETBULK:
        non_repeaters = max(0, min(p1, len(req_oids)))
        max_repetitions = max(0, p2)

        for oid in req_oids[:non_repeaters]:
            pos = bisect.bisect_right(sorted_oids, oid)
            if pos < len(sorted_oids):
                next_oid = sorted_oids[pos]
                resp_vbs.append((next_oid, mib[next_oid]))
            else:
                resp_vbs.append((oid, SnmpVal(TAG_END_OF_MIB_VIEW, None)))

        repeaters = list(req_oids[non_repeaters:])
        done_flags = [False] * len(repeaters)
        approx_size = 64

        if repeaters and max_repetitions > 0:
            for _ in range(max_repetitions):
                row: list[tuple[tuple[int, ...], SnmpVal]] = []
                all_done = True
                for j, cur_oid in enumerate(repeaters):
                    if done_flags[j]:
                        row.append((cur_oid, SnmpVal(TAG_END_OF_MIB_VIEW, None)))
                        continue
                    pos = bisect.bisect_right(sorted_oids, cur_oid)
                    if pos < len(sorted_oids):
                        next_oid = sorted_oids[pos]
                        row.append((next_oid, mib[next_oid]))
                        repeaters[j] = next_oid
                        all_done = False
                    else:
                        done_flags[j] = True
                        row.append((cur_oid, SnmpVal(TAG_END_OF_MIB_VIEW, None)))

                row_bytes = sum(len(encode_varbind(o, v)) for o, v in row)
                if approx_size + row_bytes > MAX_RESPONSE_BYTES and resp_vbs:
                    break
                resp_vbs.extend(row)
                approx_size += row_bytes
                if all_done:
                    break

    return encode_response(version, community, req_id, err_status, err_index, resp_vbs)


def main() -> int:
    host = os.environ.get("SNMP_HOST", "0.0.0.0")
    port = int(os.environ.get("SNMP_PORT", "1161"))
    community = os.environ.get("SNMP_COMMUNITY", "public").encode("utf-8")
    state_file = os.environ.get("STATE_FILE", "/state/router-state.json")
    baseline_file = os.environ.get("BASELINE_FILE", "/state/router-state.baseline.json")

    sim = RouterSimulator(state_file=state_file, baseline_file=baseline_file)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.settimeout(1.0)

    running = True

    def _stop(_signum: int, _frame: Any) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    print(f"[sim] SNMPv2c simulator listening on {host}:{port} (state={state_file})", flush=True)

    while running:
        try:
            data, addr = sock.recvfrom(65535)
        except socket.timeout:
            continue
        except OSError:
            break
        reply = handle_packet(data, sim, community)
        if reply is not None:
            sock.sendto(reply, addr)

    sock.close()
    print("[sim] shutdown complete", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
