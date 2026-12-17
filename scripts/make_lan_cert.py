"""为用户端开发服务器生成自签名 HTTPS 证书（手机真机演示摄像头/定位/指南针用）。

用法（项目根目录）：
    .venv\\Scripts\\python.exe scripts/make_lan_cert.py
    # 或指定本机局域网 IP
    .venv\\Scripts\\python.exe scripts/make_lan_cert.py --ip 192.168.1.20

输出默认在项目 certs/ 目录（已加入 .gitignore，不提交私钥）：
    certs/lan-cert.pem、certs/lan-key.pem
之后用环境变量启动用户端开发服务器：
    $env:HTTPS_KEY='certs\\lan-key.pem'; $env:HTTPS_CERT='certs\\lan-cert.pem'; npm run dev:client
手机访问 https://<本机局域网IP>:5174，浏览器提示证书不受信任时选择继续访问。
"""

from __future__ import annotations

import argparse
import datetime
import ipaddress
import socket
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT_DIR / "certs"


def detect_lan_ip() -> str | None:
    """取本机默认出口网卡的局域网 IP；离线时返回 None。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()


def local_ips() -> list[str]:
    """收集本机所有可用的非回环 IPv4（含多网卡 / WSL / 以太网）。"""
    found: list[str] = []
    try:
        _host, _aliases, addresses = socket.gethostbyname_ex(socket.gethostname())
        found.extend(addresses)
    except OSError:
        pass
    detected = detect_lan_ip()
    if detected:
        found.append(detected)
    result: list[str] = []
    for value in found:
        if value in result:
            continue
        if value.startswith(("127.", "169.254.")):
            continue
        result.append(value)
    return result


def build_cert(ips: list[str], out_dir: Path) -> tuple[Path, Path]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "CN"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Citong Xunbao Demo"),
            x509.NameAttribute(NameOID.COMMON_NAME, "localhost"),
        ]
    )
    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
        x509.IPAddress(ipaddress.ip_address("::1")),
    ]
    for value in ips:
        try:
            san_entries.append(x509.IPAddress(ipaddress.ip_address(value)))
        except ValueError:
            san_entries.append(x509.DNSName(value))
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    cert_path = out_dir / "lan-cert.pem"
    key_path = out_dir / "lan-key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    return cert_path, key_path


def main() -> None:
    parser = argparse.ArgumentParser(description="生成局域网自签名 HTTPS 证书")
    parser.add_argument("--ip", action="append", default=[], help="附加的 IP 或域名，可重复")
    parser.add_argument("--out", default=str(DEFAULT_DIR), help="输出目录")
    args = parser.parse_args()
    ips = list(dict.fromkeys([*args.ip, *local_ips()]))
    cert_path, key_path = build_cert(ips, Path(args.out))
    print(f"证书：{cert_path}")
    print(f"私钥：{key_path}")
    print(f"已包含地址：localhost / 127.0.0.1 / ::1{' / ' + ' / '.join(ips) if ips else ''}")
    print("启动用户端：")
    print(f"  $env:HTTPS_KEY='{key_path}'; $env:HTTPS_CERT='{cert_path}'; npm run dev:client")


if __name__ == "__main__":
    main()
