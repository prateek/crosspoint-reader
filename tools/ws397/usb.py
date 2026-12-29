"""Check WS397 over one USB data connection. Keep raw logs and credentials off stdout."""

import argparse
from pathlib import Path
import re
import time

from PIL import Image
import serial
from serial.tools.list_ports import comports


def drain(port, seconds):
    until = time.monotonic() + seconds
    data = bytearray()
    while time.monotonic() < until:
        data.extend(port.read(8192))
    return data


def request(port, command, pattern, timeout):
    port.write(b"CMD:" + command + b"\n")
    port.flush()
    until = time.monotonic() + timeout
    buf = bytearray()
    while time.monotonic() < until and len(buf) < 256 * 1024:
        buf.extend(port.read(8192))
        match = re.search(pattern, buf, re.DOTALL)
        if match:
            return match
    raise RuntimeError(f"No valid response to {command.split()[0].decode()}")


def capture(port, path):
    frame = request(
        port, b"SCREENSHOT", rb"SCREENSHOT_START:48000\r?\n(.{48000})SCREENSHOT_END", 6
    )
    img = Image.frombytes("1", (800, 480), frame[1])
    img.transpose(Image.Transpose.ROTATE_270).save(path)
    print("Captured", path, flush=True)


def test(args):
    boards = [
        p
        for p in comports()
        if p.device == args.port and (p.vid, p.pid) == (0x303A, 0x1001)
    ]
    if len(boards) != 1:
        raise RuntimeError("Expected a connected Espressif USB Serial/JTAG port")
    # Opening a native port can reboot the S3. Wait for first boot acceptance
    # before starting this utility.
    port = serial.Serial(
        None, baudrate=115200, timeout=0.1, write_timeout=3, exclusive=True
    )
    port.dtr = port.rts = False
    port.port = args.port
    with port:
        drain(port, 8)
        if args.wake:
            port.write(b"CMD:WAKE\n")
            port.flush()
            drain(port, 8)
        if args.check:
            result = request(
                port,
                b"CHECK",
                rb"CHECK:version=([0-9.]+) wifi=(\d+) login=(-?\d+) feed=(-?\d+) battery=(\d+) pending=(\d+)\r?\n",
                90,
            )
            print(result[0].strip().decode(), flush=True)
            expected_feed = b"-1" if args.unmanaged else b"0"
            if result.groups()[1:4] != (b"1", b"0", expected_feed) or result[6] != b"0":
                raise RuntimeError(
                    "Network, BookOrbit, update feed or boot validation failed"
                )
        if args.sleep_cycle:
            port.write(b"CMD:SLEEP\n")
            port.flush()
            before = drain(port, 10)
            if (
                b"Wait complete: refresh" not in before
                or b"Entering deep sleep" in before
            ):
                raise RuntimeError("Expected sleep screen with USB still attached")
            request(port, b"WAKE", rb"ESP-ROM:esp32s3.*?SDMMC card mounted", 15)
            print("USB wake rebooted the S3 and remounted the card", flush=True)
            drain(port, 7)
        if args.screen:
            capture(port, args.screen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port")
    parser.add_argument("--screen", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--unmanaged", action="store_true", help="Expect no configured OTA service")
    parser.add_argument("--wake", action="store_true")
    parser.add_argument("--sleep-cycle", action="store_true")
    test(parser.parse_args())
