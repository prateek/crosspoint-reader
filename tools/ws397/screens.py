"""Capture the reader theme with a disposable simulator SD card."""

import argparse
import json
import os
import pathlib
import subprocess
import tempfile
import struct
from PIL import Image, ImageChops


def capture(program, out):
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as d:
        base = pathlib.Path(d)
        sd = base / "fs_" / ".crosspoint"
        sd.mkdir(parents=True)
        settings = {
            "uiTheme": 8,
            "fontFamily": 1,
            "lineHeightPercent": 110,
            "deviceName": "Reader",
            "pluginsEnabled": 0,
            "bookOrbitShortcutIds": 3,
        }
        (sd / "crossink-settings.json").write_text(json.dumps(settings))
        (sd / "bookorbit.json").write_text(
            json.dumps(
                {
                    "username": "Simulator",
                    "password_obf": "nf3o3pxskP/KinN1",
                    "serverUrl": "http://127.0.0.1:3999",
                }
            )
        )
        # An empty v4 BookOrbitHomeSnapshot enables the Library page after first sync.
        (sd / "bookorbit_home.bin").write_bytes(
            struct.pack("<IHH", 0x484F4242, 4, 2260) + bytes(2260)
        )
        env = dict(
            os.environ,
            SDL_VIDEODRIVER="dummy",
            CROSSPOINT_SIM_INPUT_SCRIPT="3800:RIGHT:100;6000:RIGHT:100;8400:QUIT",
            CROSSPOINT_SIM_SCREENSHOTS="3200:home.bmp;5400:library.bmp;7700:stats.bmp",
        )
        subprocess.run([program.resolve()], cwd=d, env=env, timeout=24, check=True)
        for page in ("home", "library", "stats"):
            im = Image.open(base / (page + ".bmp")).convert("L")
            if im.getextrema()[1] - im.getextrema()[0] < 100:
                raise RuntimeError("Empty screenshot")
            im.save(out / (page + ".png"))


def compare(out, reference):
    for page in ("home", "library", "stats"):
        a, b = [Image.open(d / (page + ".png")).convert("L") for d in (out, reference)]
        if a.size != b.size:
            raise RuntimeError("Screen geometry changed")
        # Wall-clock greeting, weekday and calendar cells vary between runs.
        diff = ImageChops.difference(a, b)
        masks = {
            "home": [(0, 24, 390, 62), (244, 352, 465, 407)],
            "stats": [(10, 118, 463, 203), (243, 443, 463, 516)],
        }
        for box in masks.get(page, []):
            diff.paste(0, box)
        fraction = sum(diff.histogram()[32:]) / (a.width * a.height)
        if fraction > 0.005:
            diff.save(out / (page + "-diff.png"))
            raise RuntimeError(f"{page} changed by {fraction:.2%}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("program", type=pathlib.Path)
    cli.add_argument("output", type=pathlib.Path)
    cli.add_argument("--reference", type=pathlib.Path)
    args = cli.parse_args()
    capture(args.program, args.output)
    if args.reference:
        compare(args.output, args.reference)
