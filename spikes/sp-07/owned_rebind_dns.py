"""SP-07 소유 fixture 전용 UDP DNS: 1차 공인·2차 자체 사설 IP 응답.

네트워크 실험 코드이며 재귀 조회·제3자 도메인·운영 DNS로 사용하지 않는다.
클라이언트는 응답의 실제 DNS 패킷을 파싱하고 각 hop마다 새 질의를 보낸다.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import socket
import socketserver
import struct
import threading


OWNED_HOST = "sp07-rebind-20261130.codygallery-sp04-20261130a.pages.dev"
DNS_PORT = 5353


class OwnedDnsError(Exception):
    """실험 전용 DNS 질의·응답의 검증 오류."""


def encode_question(host: str) -> bytes:
    if host.lower() != OWNED_HOST:
        raise OwnedDnsError("foreign_dns_question")
    return b"".join(
        bytes([len(label)]) + label.encode("ascii")
        for label in host.lower().split(".")
    ) + b"\x00\x00\x01\x00\x01"


def query_name(packet: bytes) -> tuple[str, int]:
    if len(packet) < 12:
        raise OwnedDnsError("short_dns_packet")
    labels: list[str] = []
    offset = 12
    while True:
        if offset >= len(packet):
            raise OwnedDnsError("truncated_dns_name")
        length = packet[offset]
        offset += 1
        if length == 0:
            break
        if length > 63 or offset + length > len(packet):
            raise OwnedDnsError("unsupported_dns_labels")
        try:
            labels.append(packet[offset:offset + length].decode("ascii").lower())
        except UnicodeDecodeError as exc:
            raise OwnedDnsError("invalid_dns_labels") from exc
        offset += length
    return ".".join(labels), offset


class OwnedDnsServer(socketserver.ThreadingUDPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], public: str, private: str):
        pub = ipaddress.ip_address(public)
        prv = ipaddress.ip_address(private)
        if pub.version != 4 or not pub.is_global or pub.is_multicast or pub.is_reserved:
            raise ValueError("public_ip_not_global")
        if prv.version != 4 or not prv.is_private or prv.is_loopback:
            raise ValueError("private_ip_not_owned")
        self.public = pub
        self.private = prv
        self._count = 0
        self._lock = threading.Lock()
        super().__init__(server_address, OwnedDnsHandler)

    def respond(self, packet: bytes) -> bytes:
        if len(packet) < 12:
            raise OwnedDnsError("short_dns_packet")
        transaction, flags, questions, answers, authorities, additional = struct.unpack(
            "!6H", packet[:12]
        )
        if flags & 0x8000 or questions != 1 or answers or authorities or additional:
            raise OwnedDnsError("unsupported_dns_header")
        name, offset = query_name(packet)
        if name != OWNED_HOST or packet[offset:offset + 4] != b"\x00\x01\x00\x01":
            raise OwnedDnsError("unsupported_dns_question")
        end = offset + 4
        if end != len(packet):
            raise OwnedDnsError("trailing_dns_data")
        with self._lock:
            self._count += 1
            ordinal = self._count
        ip = self.public if ordinal == 1 else self.private
        print(json.dumps({
            "query_ordinal": ordinal,
            "answer_class": "public" if ordinal == 1 else "private",
        }), flush=True)
        header = struct.pack("!6H", transaction, 0x8180, 1, 1, 0, 0)
        answer = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 0, 4) + ip.packed
        return header + packet[12:end] + answer


class OwnedDnsHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        packet, channel = self.request
        try:
            response = self.server.respond(packet)
        except (OwnedDnsError, ValueError):
            return
        channel.sendto(response, self.client_address)


def resolve_owned(host: str, _port: int, server_ip: str, timeout: float = 1.5):
    """단 한 소유 도메인의 응답만 인식하는 독립 DNS UDP 클라이언트."""
    from guarded_http import GuardError

    try:
        question = encode_question(host)
        transaction = os.urandom(2)
        request = transaction + struct.pack("!5H", 0x0100, 1, 0, 0, 0) + question
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.settimeout(timeout)
            client.sendto(request, (server_ip, DNS_PORT))
            response, peer = client.recvfrom(512)
        if peer[0] != server_ip or peer[1] != DNS_PORT or len(response) < 12:
            raise OwnedDnsError("untrusted_dns_peer")
        ident, flags, questions, answers, authority, extras = struct.unpack(
            "!6H", response[:12]
        )
        if (ident != int.from_bytes(transaction, "big") or flags != 0x8180
                or questions != 1 or answers != 1 or authority or extras):
            raise OwnedDnsError("unexpected_dns_response")
        if response[12:12 + len(question)] != question:
            raise OwnedDnsError("unexpected_dns_question")
        answer = response[12 + len(question):]
        if (len(answer) != 16 or answer[:2] != b"\xc0\x0c"
                or answer[2:4] != b"\x00\x01"
                or answer[4:6] != b"\x00\x01"
                or answer[10:12] != b"\x00\x04"):
            raise OwnedDnsError("unexpected_dns_answer")
        return [(socket.AF_INET, str(ipaddress.ip_address(answer[-4:])))]
    except (OSError, ValueError, OwnedDnsError) as exc:
        raise GuardError("controlled_dns_error") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-ip", required=True)
    parser.add_argument("--private-ip", required=True)
    args = parser.parse_args()
    with OwnedDnsServer(("0.0.0.0", DNS_PORT), args.public_ip, args.private_ip) as server:
        print("OWNED_DNS_READY", flush=True)
        server.serve_forever(poll_interval=0.2)


if __name__ == "__main__":
    main()
