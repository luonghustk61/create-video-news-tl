from __future__ import annotations

import ipaddress
import socket
from pathlib import Path
from urllib.parse import urlparse


class UnsafeUrlError(ValueError):
    pass


def validate_public_url(url: str, resolve_dns: bool = True) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise UnsafeUrlError("URL phải bắt đầu bằng http:// hoặc https://")
    if parsed.username or parsed.password:
        raise UnsafeUrlError("URL không được chứa thông tin đăng nhập")
    hostname = parsed.hostname.rstrip(".").lower()
    if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith(".local"):
        raise UnsafeUrlError("Không cho phép URL localhost hoặc mạng nội bộ")
    addresses: set[str] = set()
    try:
        addresses.add(str(ipaddress.ip_address(hostname)))
    except ValueError:
        if resolve_dns:
            try:
                addresses.update(item[4][0] for item in socket.getaddrinfo(hostname, parsed.port or 443))
            except socket.gaierror as exc:
                raise UnsafeUrlError(f"Không phân giải được tên miền: {hostname}") from exc
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise UnsafeUrlError("URL trỏ tới địa chỉ riêng hoặc địa chỉ hệ thống")
    return url.strip()


def validate_storage_path(path: Path, storage_root: Path) -> Path:
    resolved = path.resolve()
    root = storage_root.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError("Đường dẫn nằm ngoài vùng lưu trữ của ứng dụng")
    return resolved
