"""Exercise release gates with disposable keys and a synthetic application."""

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import inspect_image
import publish as p


class Publication(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = subprocess.check_output(
            ["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256"]
        )
        cls.public = subprocess.check_output(["openssl", "pkey", "-pubout"], input=cls.key)
        cls.version = "1.2.3"
        cls.commit = "c" * 40
        cls.sdk = "a" * 40
        data = bytearray(2048)
        data[0], data[12], data[23] = 0xE9, 9, 1
        data += (
            b"CROSSPOINT-BOARD-V1:ws397;boot-check CrossInk 1.2.3\x00"
            + cls.public
            + b"https://raw.githubusercontent.com/prateek/crosspoint-reader/ws397-ota/stable.json "
            + b"https://github.com/prateek/crosspoint-reader/releases/download/ws397-v"
        )
        cls.image = bytes(data) + hashlib.sha256(data).digest()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.files = {
            p.filename(self.version): self.image,
            "FIRMWARE_COMMIT": (self.commit + "\n").encode(),
            "SDK_COMMIT": (self.sdk + "\n").encode(),
        }
        self.files["SHA256SUMS"] = "".join(
            f"{p.sha(data)}  {name}\n" for name, data in self.files.items()
        ).encode()
        for name, data in self.files.items():
            (self.folder / name).write_bytes(data)
        for module in (p, inspect_image):
            stub = patch.object(module, "verification_key", return_value=self.public)
            stub.start()
            self.addCleanup(stub.stop)
        self.metadata = self.inspect()[1]

    def inspect(self):
        return p.inspect(self.folder, self.version, self.commit, self.sdk)

    def test_exact_files_and_commits(self):
        self.assertEqual(self.metadata["sha256"], p.sha(self.image))
        with self.assertRaises(ValueError):
            p.inspect(self.folder, self.version, "0" * 40, self.sdk)
        extra = self.folder / "unreviewed"
        extra.write_bytes(b"extra")
        with self.assertRaises(ValueError):
            self.inspect()
        extra.unlink()
        (self.folder / p.filename(self.version)).write_bytes(self.image[:-1])
        with self.assertRaises(ValueError):
            self.inspect()

    def test_channel_is_bound_to_signature(self):
        for channel in ("stable", "candidate"):
            doc = p.sign(self.metadata, channel, self.key)
            self.assertLess(len(json.dumps(doc)), 768)
            other = "candidate" if channel == "stable" else "stable"
            with self.assertRaises(subprocess.CalledProcessError):
                p.verify(dict(doc, channel=other), self.metadata, other)

    def test_approval_and_version(self):
        digest = self.metadata["sha256"]
        p.authorize("verify", "false", digest, self.metadata, {})
        p.authorize("promote", "true", digest, self.metadata, {"version": "1.2.2"})
        for args in [
            ("promote", "false", digest, {}),
            ("promote", "true", "0" * 64, {}),
            ("promote", "true", digest, {"version": "1.2.3"}),
            ("promote", "true", digest, {"version": "1.10.0"}),
            ("publish", "true", digest, {}),
        ]:
            with self.assertRaises(ValueError):
                p.authorize(*args[:3], self.metadata, args[3])

    def test_dry_run_never_publishes_and_promotion_reuses_image(self):
        tag = "ws397-v1.2.3-rc.1"
        stable = "ws397-v1.2.3"

        def download(*args):
            if args[:2] == ("release", "download"):
                for name, data in self.files.items():
                    (Path(args[-1]) / name).write_bytes(data)
            elif args[:2] == ("release", "create"):
                self.assertEqual(args[2], stable)
                self.assertEqual((Path(args[-1]).parent / p.filename(self.version)).read_bytes(), self.image)
            else:
                self.fail("unexpected command")

        feed = {"content": "e30K", "sha": "original"}

        def api(path, body=None, method="GET"):
            if method == "PUT":
                self.assertEqual(body["sha"], "original")
                self.assertEqual(body["branch"], "ws397-ota")
                feed.update(body)
            if path.startswith(p.FEED):
                return feed.copy()
            self.assertEqual(path, "releases?per_page=100")
            return []

        with (
            patch.object(p, "identify", return_value=(self.version, self.commit, self.sdk)),
            patch.object(p, "check_run"),
            patch.object(p, "api", side_effect=api),
            patch.object(p, "gh", side_effect=download) as gh,
            patch.object(p, "release_assets"),
            patch.object(p, "ensure_tag") as ensure,
            patch.dict(os.environ, GITHUB_REF="refs/heads/ws397"),
        ):
            for mode in ("verify", "promote"):
                os.environ["WS397_SIGNING_KEY"] = self.key.decode()
                p.promote(tag, mode, self.metadata["sha256"], "true" if mode == "promote" else "false")
                if mode == "verify":
                    ensure.assert_not_called()
                    self.assertEqual(gh.call_count, 1)
                    self.assertEqual(feed["content"], "e30K")
            ensure.assert_called_once()
            p.verify(json.loads(p.base64.b64decode(feed["content"])), self.metadata, "stable")


if __name__ == "__main__":
    unittest.main()
