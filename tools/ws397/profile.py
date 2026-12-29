"""Generate an ignored profile. Pass a public key only. Requires cryptography."""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_public_key


def render(origin, username, pem):
    url = urlsplit(origin)
    if not re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]+)?", origin) or not url.hostname or url.port == 0:
        raise ValueError("Expected an HTTPS origin without path or credentials")
    if not re.fullmatch(r"[\w.-]+", username) or len(username.encode()) > 20:
        raise ValueError("Expected a username fitting the 20-byte display field")
    key = load_pem_public_key(pem)
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        raise ValueError("Expected P-256 public key")
    public = key.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode()
    return (
        "#pragma once\n"
        f"#define WS397_ORIGIN {json.dumps(origin)}\n"
        f"#define WS397_USER {json.dumps(username, ensure_ascii=False)}\n"
        f'constexpr char updatePublicKey[] = R"PEM({public})PEM";\n'
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("origin")
    cli.add_argument("username")
    cli.add_argument("public_key", type=Path)
    args = cli.parse_args()
    contents = render(args.origin, args.username, args.public_key.read_bytes())
    output = Path(__file__).resolve().parents[2] / "src/network/Ws397Local.h"
    with output.open("x") as f:
        f.write(contents)
