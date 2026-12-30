"""Drive the WS397 setup screen, decode both QR codes and submit to the real simulator portal."""

import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image
import zxingcpp


def request(url, status, payload=None, token=""):
    body = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json", "X-Reader-Setup": token}
    try:
        response = urlopen(Request(url, data=body, headers=headers), timeout=2)
    except HTTPError as error:
        response = error
    with response:
        assert response.status == status, (response.status, status)
        return response.read()


def decode(path, process):
    deadline = time.monotonic() + 22
    # SDL creates the BMP before the final pixels have reached the filesystem.
    while process.poll() is None and time.monotonic() < deadline:
        if path.is_file():
            with path.open("rb") as stream:
                header = stream.read(6)
                size = int.from_bytes(header[2:], "little")
                if len(header) == 6 and header[:2] == b"BM" and path.stat().st_size == size:
                    stream.seek(0)
                    with Image.open(stream) as image:
                        code = zxingcpp.read_barcode(image)
                        assert code is not None, f"No QR code in {path.name}"
                        return code.text
        time.sleep(0.05)
    raise AssertionError(f"Incomplete simulator screenshot: {path.name}")


def setup(program, folder, mode, fail=False, cancel=False):
    card = folder / "fs_" / ".crosspoint"
    card.mkdir(parents=True, exist_ok=True)
    settings = dict(uiTheme=8, pluginsEnabled=0, bookOrbitShortcutIds=3)
    (card / "crossink-settings.json").write_text(json.dumps(settings))
    wifi = card / "wifi.json"
    before = wifi.read_bytes() if wifi.exists() else None
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    # BookOrbit Home > Menu > Settings > System > Wi-Fi via phone.
    buttons = ["BACK", "UP", "CONFIRM", "LEFT"] + ["DOWN"] * 5 + ["CONFIRM"]
    steps = [f"{2300 + 450 * i}:{name}:120" for i, name in enumerate(buttons)]
    steps += ["8100:CONFIRM:120", "13500:BACK:120" if cancel else "13500:CONFIRM:120", "15900:QUIT"]
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", CROSSPOINT_SIM_HTTP_PORT=str(port),
               CROSSPOINT_SIM_INPUT_SCRIPT=";".join(steps), CROSSPOINT_SIM_SCREENSHOTS="7500:join.bmp;9100:page.bmp",
               CROSSPOINT_SIM_WIFI_NETWORKS="Test & Home:-50;Test & Home:-73;Cafe:-69:open",
               CROSSPOINT_SIM_WIFI_CONNECT="fail" if fail else "ok")
    for name in ("join.bmp", "page.bmp"):
        (folder / name).unlink(missing_ok=True)
    with (folder / "run.log").open("w") as log, subprocess.Popen(
        [program], cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT
    ) as process:
        try:
            code = decode(folder / "join.bmp", process)
            assert re.fullmatch(r"WIFI:T:WPA;S:Reader-[A-Z2-9]{6};P:[A-Z2-9]{20};;", code)
            url = decode(folder / "page.bmp", process)
            assert url == f"http://127.0.0.1:{port}"
            assert b"Connect your reader" in request(url, 200)
            data = json.loads(request(url + "/networks", 200))
            assert data["networks"] == ["Test & Home"] and set(data) == {"networks", "token"}
            token = data["token"]
            payload = dict(ssid="Test & Home", password="sample network" if not fail else "wrong input", role=mode)
            request(url + "/join", 403, payload)
            for bad in (dict(password="short"), dict(ssid="a" * 33), dict(ssid="A\0B"), dict(role="invalid")):
                request(url + "/join", 400, {**payload, **bad}, token)
            request(url + "/join", 202, payload, token)
            request(url + "/join", 409, payload, token)
            time.sleep(2)
            try:
                request(url, 200)
            except URLError:
                pass
            else:
                raise AssertionError("Setup network still serving after submission")
            assert process.wait(timeout=12) == 0
        finally:
            if process.poll() is None:
                process.terminate()

    assert payload["password"] not in (folder / "run.log").read_text()
    if fail or cancel:
        assert wifi.read_bytes() == before
    else:
        saved = json.loads(wifi.read_text())
        assert saved["lastConnectedSsid"] == payload["ssid"]
        assert len(saved["credentials"]) == 1
        entry = saved["credentials"][0]
        assert entry["ssid"] == payload["ssid"]
        assert entry["role"] == {"regular": 0, "home": 2, "hotspot": 1}[mode]
        assert entry["password_obf"] and payload["password"] not in str(saved)
    print(f"PASS {mode} failure={fail} cancel={cancel}")
    return code, token


if __name__ == "__main__":
    app = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        sessions = [setup(app, root, "home"), setup(app, root, "hotspot", fail=True),
                    setup(app, root, "regular", cancel=True), setup(app, root, "hotspot")]
        assert all(len(set(column)) == len(sessions) for column in zip(*sessions))
