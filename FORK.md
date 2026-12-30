# WS397 fork and releases

The `ws397` branch maintains a port of [agosez/CrossInk-Bookorbit](https://github.com/agosez/CrossInk-Bookorbit) for the Waveshare ESP32-S3-ePaper-3.97. GitHub lists CrossPoint as the fork parent. The application history starts from [CrossInk-Bookorbit 762246f9](https://github.com/agosez/CrossInk-Bookorbit/commit/762246f904789b9ae8d70fa9691be85cc74e25d8). Earlier branches retain other hardware projects.

## Build

Use Python 3.12 and a fresh clone of `ws397`. The submodule commit identifies the exact matching [FreeInk SDK](https://github.com/prateek/freeink-sdk/blob/ws397/FORK.md). Use the Linux packages and pioarduino version in [WS397 reader](.github/workflows/ws397.yml).

```sh
git submodule update --init --recursive
python3 -m pip install -r requirements.txt 'zxing-cpp>=2.3,<4'
bash tools/ws397/ci.sh host
bash tools/ws397/ci.sh firmware
bash tools/ws397/ci.sh simulator
bash tools/ws397/ci.sh integration
```

The simulator checks screen images, statistics uploads, backups and Wi-Fi onboarding. It decodes both setup codes and submits to the local HTTP server. Simulated Wi-Fi cannot verify radio association or phone behavior. Run the integration step with Docker after the simulator. It uses a disposable server on loopback port 3999. The firmware step produces an **application image only** with checksums and the exact app and SDK commits in `dist/`. A blank device also needs a compatible rollback-enabled bootloader and partition map. Never put an application image at flash offset zero. Preserve the original flash and card before installing.

## Controls and storage

- Tap the rocker for Up and Down. Hold it about half a second for Left and Right. Press the center to select. Tap BOOT to go back and hold it to sleep. The USB host can wake the sleep screen. True deep sleep requires the physical wake button.
- The reader uses a microSD card for books and settings. SDMMC runs at 20 MHz. Protect the card as you would a saved login. On first use of this port, the reader selects the BookOrbit dashboard, 14-point Bitter, cover sleep and the WS397 key mapping. It disables plugins. Configure BookOrbit in Settings. When a cover is missing the sleep screen uses the device name.
- With smart sync on sleep enabled, read a downloaded BookOrbit book and put the reader to sleep with the book open. The first connected sleep saves your place. If you read offline, sleep again in that book on Wi-Fi. If both devices have moved, open **BookOrbit Sync** from the reading menu to compare positions.
- On a saved Wi-Fi row, hold Down to change its type. Regular networks have priority over hotspot backups. Mark only trusted password-protected networks as Home.
- From Home, run `python3 tools/ws397/usb.py "$PORT" --check --screen home.png` with pyserial and Pillow to verify the saved login and public update feed and capture the framebuffer on a public build. Confirm the serial identity before opening a port. Opening it can reset the reader, including during first-boot validation.

## Set up Wi-Fi from a phone

1. On the reader open **Menu → Settings → System → Wi-Fi via phone**. Scan the code with the phone camera and join the temporary reader network. Stay connected if the phone warns that it has no internet.
2. If the page does not open, press the rocker center once and scan the second code. The reader also shows the local address. The page runs on the reader and needs no app or existing connection.
3. Choose **Everyday reading**, **Home + automatic updates** or **Phone hotspot backup**. Pick a protected 2.4 GHz network or type its name and password. Use **Home** only for a trusted network. Tap **Send to reader**.
4. The setup network closes. For a phone hotspot, turn it on now and leave its settings open. Check the name on the reader and press the center to connect. **Connected and saved** confirms that the reader joined and saved the settings to the card.

Tap BOOT to cancel. The code is private, changes on each attempt and expires after five minutes. A failed join leaves the previous entry intact. For an open network, a full list or manual entry, use **WiFi Networks**. Hold Up on a saved row to forget it. The reader stores up to eight networks.

## Signed GitHub updates

Starting with 0.2.2, every reader uses the same public application. Keep the configured card when upgrading. A new card needs its own BookOrbit setup in Settings. The firmware never imports credentials from a different service. Device reports go only to the configured HTTPS BookOrbit server when explicitly confirmed. That server must implement `/reader/ws397/support`. BookOrbit TLS uses ISRG Root X1.

The updater uses the ESP certificate bundle for [the public feed](https://raw.githubusercontent.com/prateek/crosspoint-reader/ws397-ota/stable.json) and versioned GitHub release assets. No account headers travel with those requests. An empty object means there is no stable update. The app verifies the board, stable channel, numeric version, P-256 signature, size and SHA-256 before switching slots. The bootloader retains the previous slot until startup validation succeeds.

Automatic installation runs during BookOrbit sleep sync at most daily, on a Home network with external power and at least 30% charge. Manual **Check for Updates** uses the same feed. Older firmware with a different feed needs a one-time installation of the public app using USB or an update signed by the old operator.

## Upstream review

[Track WS397 upstreams](.github/workflows/ws397-upstream.yml) checks the latest CrossInk-Bookorbit release and compares FreeInk main with the pinned SDK daily. It proposes an application review PR when a new release appears. A manual run is read-only unless **propose** is selected. Review conflicts and changes to board settings, trust roots, OTA and CI. SDK updates require a reviewed SDK tag and a separate pin change. Build the merged tree before tagging. GitHub may suppress PR workflows created by its workflow token. Run the WS397 workflow manually on the proposed merge when needed.

## Tag policy

1. Update [VERSION](tools/ws397/VERSION) and [CHANGELOG.md](CHANGELOG.md) on `ws397`. When the SDK changes, publish its annotated tag first and update both the submodule and [SDK_TAG](tools/ws397/SDK_TAG). Reuse the tag while its source stays pinned.
2. Open [WS397 reader](https://github.com/prateek/crosspoint-reader/actions/workflows/ws397.yml), select **Run workflow** on `ws397` and enter a fresh candidate tag such as `ws397-v0.2.2-rc.1`. Leaving the field empty runs checks only. An annotated candidate tag pushed directly also starts a release. GitHub builds once, tests the simulator, host and six isolated BookOrbit groups, then publishes the application, source revisions and checksums as a prerelease. Never move a published tag.
3. Download all four assets. Verify with `sha256sum -c SHA256SUMS`. Test that exact application on hardware. Check the panel, rocker, USB, card, battery sleep and wake, offline reading, phone pairing, network fallback, BookOrbit download, two-way progress and sleep sync, interrupted download and update, and rollback. Keep account-specific evidence private.
4. Open [WS397 stable release](https://github.com/prateek/crosspoint-reader/actions/workflows/ws397-stable.yml) on `ws397`. Enter the candidate tag and full application SHA-256. **verify** signs a candidate proof and leaves the feed unchanged. Only after explicit approval of this qualified digest, select **promote** and confirm the hardware checklist. The workflow rechecks the source, SDK tag, release job, asset hashes and version. It publishes those same bytes under `ws397-vX.Y.Z`, verifies the release, then updates `stable.json` on `ws397-ota`. Check the public feed after cache expiry.

The `ws397-signing` GitHub environment accepts only the `ws397` branch. Its `WS397_SIGNING_KEY` secret is a P-256 PEM key matching the [public verification key](src/network/Ws397ReleaseKey.h). Restrict writes to this branch and review changes to signing and workflows. Candidate builds never receive the key. Changing the verification key requires a migration signed with the previous key or a USB installation.

Inherited upstream release workflows target other boards.
