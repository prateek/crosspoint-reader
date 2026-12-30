"""Publish a tested WS397 build or promote its exact bytes. No compiler runs here."""

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from inspect_image import check, verification_key

REPO = "prateek/crosspoint-reader"
SDK = "prateek/freeink-sdk"
VERSION = Path(__file__).with_name("VERSION")
NUMBER = r"(?:0|[1-9][0-9]{0,4})"
TAG = re.compile(rf"ws397-v({NUMBER}\.{NUMBER}\.{NUMBER})-rc\.([1-9][0-9]*)")
FEED = "contents/stable.json"
BRANCH = "ws397-ota"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def gh(*args, data=None):
    # The signing credential belongs only to the signer, never Git or the GitHub CLI.
    env = {k: v for k, v in os.environ.items() if k != "WS397_SIGNING_KEY"}
    return subprocess.check_output(["gh", *args], input=data, env=env)


def api(path, body=None, repo=REPO, method="POST"):
    args = ["api", f"repos/{repo}/{path}"]
    if body is None:
        return json.loads(gh(*args))
    return json.loads(gh(*args, "--method", method, "--input", "-", data=json.dumps(body).encode()))


def ref(tag, repo=REPO):
    obj = api(f"git/ref/tags/{tag}", repo=repo)["object"]
    require(obj["type"] == "tag", "An annotated tag is required")
    target = api("git/tags/" + obj["sha"], repo=repo)
    require(target["tag"] == tag and target["object"]["type"] == "commit", "Unexpected tag target")
    return target["object"]["sha"]


def ensure_tag(tag, commit, message):
    refs = api("git/matching-refs/tags/" + tag)
    if not any(r["ref"] == "refs/tags/" + tag for r in refs):
        obj = api("git/tags", {"tag": tag, "message": message, "object": commit, "type": "commit"})
        api("git/refs", {"ref": "refs/tags/" + tag, "sha": obj["sha"]})
    require(ref(tag) == commit, "Tag already points elsewhere")


def identify(tag, create=False):
    match = TAG.fullmatch(tag)
    require(match, "Expected ws397-vX.Y.Z-rc.N")
    version = match[1]
    commit = os.environ["GITHUB_SHA"] if create else ref(tag)
    require(api(f"compare/{commit}...ws397")["merge_base_commit"]["sha"] == commit, "Candidate outside ws397")
    sdk = api(f"contents/freeink-sdk?ref={commit}")["sha"]
    pin = api(f"contents/tools/ws397/SDK_TAG?ref={commit}")
    sdk_tag = base64.b64decode(pin["content"]).decode().strip()
    require(re.fullmatch(r"ws397-sdk-v[0-9.]+(?:-rc\.[0-9]+)?", sdk_tag), "Invalid SDK tag")
    require(sdk == ref(sdk_tag, SDK), "SDK tag mismatch")
    return version, commit, sdk


def sha(data):
    return hashlib.sha256(data).hexdigest()


def filename(version):
    return f"crossink-ws397-v{version}.bin"


def inspect(folder, version, commit, sdk):
    names = [filename(version), "FIRMWARE_COMMIT", "SDK_COMMIT"]
    require({p.name for p in folder.iterdir()} == set(names + ["SHA256SUMS"]), "Unexpected artifact set")
    files = {}
    for name in names + ["SHA256SUMS"]:
        path = folder / name
        require(path.is_file() and not path.is_symlink(), "Regular files only")
        files[name] = path.read_bytes()
    require(files["FIRMWARE_COMMIT"] == (commit + "\n").encode(), "Firmware commit mismatch")
    require(files["SDK_COMMIT"] == (sdk + "\n").encode(), "SDK commit mismatch")
    sums = "".join(f"{sha(files[n])}  {n}\n" for n in names).encode()
    require(files["SHA256SUMS"] == sums, "Checksum file mismatch")
    image = files[names[0]]
    check(image, version)
    return files, {"board": "ws397", "version": version, "size": len(image), "sha256": sha(image)}


def release_assets(tag, files, prerelease):
    doc = api("releases/tags/" + tag)
    require(
        doc["tag_name"] == tag and doc["prerelease"] == prerelease and not doc["draft"], "Wrong release channel"
    )
    expected = {n: ("sha256:" + sha(b), len(b)) for n, b in files.items()}
    actual = {a["name"]: (a["digest"], a["size"]) for a in doc["assets"] if a["state"] == "uploaded"}
    require(actual == expected and len(doc["assets"]) == len(files), "Release files differ from tested bytes")


def publish(tag, folder):
    create = os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch"
    version, commit, sdk = identify(tag, create)
    require(
        version == VERSION.read_text().strip() and commit == os.environ["GITHUB_SHA"], "Wrong workflow revision"
    )
    files, metadata = inspect(folder, version, commit, sdk)
    if create:
        require(os.environ["GITHUB_REF"] == "refs/heads/ws397", "Only ws397 can create new tags")
        ensure_tag(tag, commit, "WS397 public candidate " + metadata["sha256"])
    notes = (
        f"Public application image for the Waveshare ESP32-S3-ePaper-3.97. "
        f"[Changes and setup](https://github.com/{REPO}/blob/{tag}/FORK.md) · "
        f"[Changelog](https://github.com/{REPO}/blob/{tag}/CHANGELOG.md)\n\n"
        "This candidate needs physical qualification. It does not enter the automatic update feed. "
        "Keep your configured microSD. Use a compatible rollback-enabled bootloader and partition map. "
        "**Never flash an application image at offset zero.**\n\n"
        f"[Release workflow](https://github.com/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']})\n\n"
        f"Application SHA-256 `{metadata['sha256']}`"
    )
    gh(
        "release",
        "create",
        tag,
        "-R",
        REPO,
        "--verify-tag",
        "--prerelease",
        "--title",
        "WS397 " + tag[7:],
        "--notes",
        notes,
        *[folder / name for name in files],
    )
    release_assets(tag, files, True)
    print(f"Published {tag} {metadata['sha256']}")


def signed_bytes(doc):
    return "".join(f"{doc[k]}\n" for k in ("board", "channel", "version", "size", "sha256")).encode("ascii")


def verify(doc, metadata, channel):
    require(
        channel in ("candidate", "stable")
        and doc == dict(metadata, channel=channel, signature=doc["signature"]),
        "Wrong manifest or channel",
    )
    with tempfile.TemporaryDirectory() as tmp:
        key, sig = Path(tmp) / "key.pem", Path(tmp) / "signature"
        key.write_bytes(verification_key())
        sig.write_bytes(bytes.fromhex(doc["signature"]))
        subprocess.run(
            ["openssl", "dgst", "-sha256", "-verify", key, "-signature", sig],
            input=signed_bytes(doc),
            check=True,
            env={"PATH": os.environ["PATH"]},
        )


def sign(metadata, channel, key):
    doc = dict(metadata, channel=channel)
    with tempfile.TemporaryDirectory() as tmp:
        message = Path(tmp) / "message"
        message.write_bytes(signed_bytes(doc))
        signature = subprocess.check_output(
            ["openssl", "dgst", "-sha256", "-sign", "/dev/stdin", message],
            input=key,
            env={"PATH": os.environ["PATH"]},
        )
    doc["signature"] = signature.hex()
    verify(doc, metadata, channel)
    return doc


def check_run(tag, commit):
    notes = api("releases/tags/" + tag)["body"]
    match = re.search(rf"\(https://github.com/{REPO}/actions/runs/([0-9]+)\)", notes)
    require(match, "Missing release workflow")
    run = api("actions/runs/" + match[1])
    require(
        run["path"] == ".github/workflows/ws397.yml"
        and run["head_sha"] == commit
        and run["conclusion"] == "success"
        and (run["event"], run["head_branch"]) in (("push", tag), ("workflow_dispatch", "ws397")),
        "Wrong or failed workflow",
    )
    jobs = api(f"actions/runs/{run['id']}/jobs")["jobs"]
    expected = {f"check ({s})" for s in ("host", "simulator", "firmware")}
    expected.update(f"integration ({i})" for i in range(6))
    expected.add("publish")
    require(
        {j["name"] for j in jobs if j["conclusion"] == "success"} >= expected, "Missing required CI results"
    )


def authorize(mode, qualified, approved, metadata, current):
    require(mode in ("verify", "promote"), "Unknown operation")
    require(approved == metadata["sha256"], "Approval must match the downloaded binary")
    if mode == "promote":
        require(qualified == "true", "Confirm physical qualification for this digest")
    if current != {}:
        previous = current["version"]
        require(
            tuple(map(int, previous.split("."))) < tuple(map(int, metadata["version"].split("."))),
            "Stable versions must increase",
        )


def promote(tag, mode, digest, qualified):
    key = os.environ.pop("WS397_SIGNING_KEY").encode()
    require(os.environ["GITHUB_REF"] == "refs/heads/ws397", "Run from ws397")
    version, commit, sdk = identify(tag)
    check_run(tag, commit)
    feed = api(f"{FEED}?ref={BRANCH}")
    current = json.loads(base64.b64decode(feed["content"]))
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        gh("release", "download", tag, "-R", REPO, "-D", folder)
        files, metadata = inspect(folder, version, commit, sdk)
        release_assets(tag, files, True)
        authorize(mode, qualified, digest, metadata, current)
        if mode == "verify":
            proof = sign(metadata, "candidate", key)
            print("Candidate signature verified. No stable signature or publication.")
            print(json.dumps(proof, sort_keys=True))
            return

        stable = "ws397-v" + version
        ensure_tag(stable, commit, f"Qualified {tag} SHA-256 {digest}")
        # A retry after a successful release but failed feed write reuses the original signature.
        if any(r["tag_name"] == stable for r in api("releases?per_page=100")):
            gh("release", "download", stable, "-R", REPO, "-p", "stable.json", "-D", folder)
            manifest = (folder / "stable.json").read_bytes()
            verify(json.loads(manifest), metadata, "stable")
        else:
            manifest = (json.dumps(sign(metadata, "stable", key), separators=(",", ":")) + "\n").encode()
            (folder / "stable.json").write_bytes(manifest)
            gh(
                "release",
                "create",
                stable,
                "-R",
                REPO,
                "--verify-tag",
                "--title",
                "WS397 " + version,
                "--notes",
                f"Qualified from {tag}. Application SHA-256 `{digest}`.",
                *sorted(folder.iterdir()),
            )
        release_assets(stable, dict(files, **{"stable.json": manifest}), False)
        api(
            FEED,
            {
                "message": "Promote " + stable,
                "branch": BRANCH,
                "sha": feed["sha"],
                "content": base64.b64encode(manifest).decode(),
            },
            method="PUT",
        )
        require(base64.b64decode(api(f"{FEED}?ref={BRANCH}")["content"]) == manifest, "Live feed mismatch")
        print(f"Promoted {stable} {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["publish", "promote"])
    args = parser.parse_args()
    if os.environ["GITHUB_REPOSITORY"] != REPO:
        raise SystemExit("Wrong repository")
    if args.action == "publish":
        publish(os.environ.get("CANDIDATE") or os.environ["GITHUB_REF_NAME"], Path("dist"))
    else:
        promote(
            os.environ["CANDIDATE"],
            os.environ["OPERATION"],
            os.environ["APPROVED_SHA256"],
            os.environ["QUALIFIED"],
        )
