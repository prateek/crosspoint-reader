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
- From Home, run `python3 tools/ws397/usb.py "$PORT" --check --unmanaged --screen home.png` with pyserial and Pillow to verify the saved login and capture the framebuffer on a public build. Confirm the serial identity before opening a port. Opening it can reset the reader, including during first-boot validation.

## Set up Wi-Fi from a phone

1. On the reader open **Menu → Settings → System → Wi-Fi via phone**. Scan the code with the phone camera and join the temporary reader network. Stay connected if the phone warns that it has no internet.
2. If the page does not open, press the rocker center once and scan the second code. The reader also shows the local address. The page runs on the reader and needs no app or existing connection.
3. Choose **Everyday reading**, **Home + automatic updates** or **Phone hotspot backup**. Pick a protected 2.4 GHz network or type its name and password. Use **Home** only for a trusted network. Tap **Send to reader**.
4. The setup network closes. For a phone hotspot, turn it on now and leave its settings open. Check the name on the reader and press the center to connect. **Connected and saved** confirms that the reader joined and saved the settings to the card.

Tap BOOT to cancel. The code is private, changes on each attempt and expires after five minutes. A failed join leaves the previous entry intact. For an open network, a full list or manual entry, use **WiFi Networks**. Hold Up on a saved row to forget it. The reader stores up to eight networks.

## Managed builds

Public builds have no update endpoint, owner identity or update key. Use USB for these builds. The built-in HTTPS trust anchor is ISRG Root X1. Check your certificate chain and device clock. Use the public build only with a server that supports this chain.

For a private deployment, install Python `cryptography` and run `python3 tools/ws397/profile.py "$HTTPS_ORIGIN" "$LOGIN" "$PUBLIC_KEY_PEM"` in an isolated clone. This generates the ignored header `src/network/Ws397Local.h`. It takes a public P-256 key. Keep signing keys and credentials outside the source tree. A matching saved KOReader account can seed BookOrbit on first setup. Use `CROSSINK_RELEASE_VERSION="$(cat tools/ws397/VERSION)" pio run -e ws397` and keep the resulting application private.

A managed server authenticates the BookOrbit account for `/reader/ws397/stable.json`, digest-named binary downloads and opt-in hardware reports. An empty JSON object indicates no update. Sign the LF-terminated fields `board`, `channel`, `version`, `size` and `sha256` in that order with ECDSA/SHA-256. Encode the DER signature as lowercase hex in `signature`. The device checks the stable channel, WS397 target, newer numeric version, signature, size and digest before switching slots.

Automatic installation runs during sleep sync at most once a day, on a Home network with external power and at least 30% charge. The bootloader retains the previous slot until the new application validates startup. Manually check offline reading, power, Wi-Fi recovery and interrupted updates on real hardware for each new release.

## Upstream review

[Track WS397 upstreams](.github/workflows/ws397-upstream.yml) checks the latest CrossInk-Bookorbit release and compares FreeInk main with the pinned SDK daily. It proposes an application review PR when a new release appears. A manual run is read-only unless **propose** is selected. Review conflicts and changes to board settings, trust roots, OTA and CI. SDK updates require a reviewed SDK tag and a separate pin change. Build the merged tree before tagging. GitHub may suppress PR workflows created by its workflow token. Run the WS397 workflow manually on the proposed merge when needed.

## Tag policy

1. Bump the numeric version in [VERSION](tools/ws397/VERSION). Record upstream and SDK revisions. Run the public checks and verify the built image.
2. Publish an annotated, immutable SDK tag `ws397-sdk-vX.Y.Z-rc.N` first. Pin that commit here. Tag the tested application commit `ws397-vX.Y.Z-rc.N`. Push only the intended tag. The tag workflow runs the integration suite. Mark any GitHub candidate release as a prerelease.
3. Record hardware results against the SHA-256 of the exact deployed application. Check the panel and rocker, battery sleep and wake, card, offline reading, BookOrbit download and two-way sync, network switching, interrupted transfer and first-boot rollback.
4. Stable tags `ws397-sdk-vX.Y.Z` and `ws397-vX.Y.Z` require completed qualification and explicit approval. Never retarget a published tag or rebuild an approved private image. A GitHub tag does not publish an OTA update. The private operator signs and promotes the tested digest separately.

Use the WS397 workflow for this branch. The inherited upstream release workflows target different devices and distribution channels.
