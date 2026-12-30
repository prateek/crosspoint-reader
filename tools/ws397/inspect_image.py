"""Check the public WS397 application before packaging."""

import hashlib
import re
import sys
from pathlib import Path


def verification_key():
    header = (Path(__file__).resolve().parents[2] / "src/network/Ws397ReleaseKey.h").read_text()
    return header.split('R"PEM(')[1].split(')PEM"')[0].encode()


def check(image: bytes, version: str):
    if not 1024 <= len(image) <= 0x640000:
        raise ValueError("Application does not fit a WS397 OTA slot")
    if image[0] != 0xE9 or image[12:14] != b"\x09\x00":
        raise ValueError("Expected ESP32-S3 application")
    if image[23] != 1 or hashlib.sha256(image[:-32]).digest() != image[-32:]:
        raise ValueError("Invalid ESP-IDF image digest")
    for marker in (
        b"CROSSPOINT-BOARD-V1:ws397;",
        b"CrossInk " + version.encode() + b"\0",
        b"boot-check",
        verification_key(),
        b"https://raw.githubusercontent.com/prateek/crosspoint-reader/ws397-ota/stable.json",
        b"https://github.com/prateek/crosspoint-reader/releases/download/ws397-v",
    ):
        if marker not in image:
            raise ValueError(f"Missing marker {marker}")
    # wolfSSL carries PEM delimiter strings as part of its parser.
    if re.search(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----\s+[A-Za-z0-9+/=]{16,}", image):
        raise ValueError("Private key material in application")
    for marker in (b"CMD:QKEY", b"CMD:QOTA", b"BENCH_RESULT:"):
        if marker in image:
            raise ValueError("Private or instrumented build")


if __name__ == "__main__":
    check(Path(sys.argv[1]).read_bytes(), Path(__file__).with_name("VERSION").read_text().strip())
