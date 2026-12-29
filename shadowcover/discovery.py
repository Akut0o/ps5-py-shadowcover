"""LAN discovery of ShadowMountPlus (port 10101)."""
from __future__ import annotations

import concurrent.futures
import ipaddress
import socket
from typing import Iterable


def local_ipv4_networks() -> list[ipaddress.IPv4Network]:
    nets = []
    hostname = socket.gethostname()
    addrs = set()
    try:
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            addrs.add(info[4][0])
    except socket.gaierror:
        pass
    # Also try the address used for outbound LAN traffic.
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        addrs.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    for addr in addrs:
        try:
            ip = ipaddress.IPv4Address(addr)
        except ipaddress.AddressValueError:
            continue
        if ip.is_loopback or ip.is_link_local:
            continue
        nets.append(ipaddress.IPv4Network(f"{ip}/24", strict=False))
    # Unique
    uniq = []
    seen = set()
    for n in nets:
        if str(n) not in seen:
            seen.add(str(n))
            uniq.append(n)
    return uniq


def _probe(ip: str, port: int, timeout: float) -> str | None:
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return ip
    except OSError:
        return None


def scan_lan(port: int = 10101, timeout: float = 0.15, workers: int = 64) -> list[str]:
    hosts: list[str] = []
    targets: list[str] = []
    for net in local_ipv4_networks():
        for host in net.hosts():
            targets.append(str(host))
    found = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_probe, ip, port, timeout) for ip in targets]
        for fut in concurrent.futures.as_completed(futs):
            ip = fut.result()
            if ip:
                found.append(ip)
    found.sort(key=lambda s: tuple(int(p) for p in s.split(".")))
    return found


def scan_hosts(hosts: Iterable[str], port: int = 10101, timeout: float = 0.3) -> list[str]:
    found = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
        futs = {pool.submit(_probe, h, port, timeout): h for h in hosts}
        for fut in concurrent.futures.as_completed(futs):
            ip = fut.result()
            if ip:
                found.append(ip)
    return found
