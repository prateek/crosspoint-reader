#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export CROSSINK_RELEASE_VERSION="$(cat tools/ws397/VERSION)"
if [[ -e src/network/Ws397Local.h ]]; then
  echo 'Public builds require a clean checkout without a local profile.' >&2
  exit 1
fi
case "${1-}" in
  firmware)
    pio run -e ws397
    mkdir -p dist
    name="crossink-ws397-v${CROSSINK_RELEASE_VERSION}.bin"
    cp .pio/build/ws397/firmware.bin "dist/$name"
    python3 tools/ws397/inspect_image.py "dist/$name"
    git rev-parse HEAD > dist/FIRMWARE_COMMIT
    git -C freeink-sdk rev-parse HEAD > dist/SDK_COMMIT
    cd dist
    sha256sum "$name" FIRMWARE_COMMIT SDK_COMMIT > SHA256SUMS
    ;;
  host)
    python3 tools/ws397/test_publish.py
    c++ -std=c++20 -Wall -Werror -Isrc/network tools/ws397/channel.cpp -o /tmp/ws397-channel
    /tmp/ws397-channel
    c++ -std=c++17 -Wall -Werror -Ifreeink-sdk/libs/hardware/InputManager/include -Ilib/hal tools/ws397/keys.cpp -o /tmp/ws397-keys
    /tmp/ws397-keys
    bash freeink-sdk/scripts/test-ws397.sh
    cmake -S test -B build/host
    cmake --build build/host --parallel 4 --target BookOrbitHomePagesTest OtaStagingGuardTest FirmwareBoardTagTest BookOrbitDevicePathTest FirmwareVersionTest BookOrbitSidecarStateTest OtaBootSwitchTest BookOrbitDownloadIndexTest BookOrbitSmartSyncTest
    ctest --test-dir build/host --output-on-failure -R '^(Ota|Firmware|BookOrbit)'
    ;;
  simulator)
    if [[ -e platformio.local.ini ]]; then
      echo 'Use a clean checkout for simulator CI.' >&2
      exit 1
    fi
    trap 'rm platformio.local.ini' EXIT
    awk '{print} $0 == "  ${simulator-base.build_flags}" {print "  -DCROSSINK_WS397=1"}' platformio.local.example.ini >platformio.local.ini
    grep -q -- '-DCROSSINK_WS397=1' platformio.local.ini
    pio pkg install -e simulator
    python3 test/integration/ci/patch_simulator_package.py
    if [[ $(uname) == Linux ]]; then export PLATFORMIO_BUILD_FLAGS="-lcrypto -Wl,--allow-multiple-definition"; fi
    pio run -e simulator
    python3 tools/ws397/screens.py .pio/build/simulator/program build/screens --reference tools/ws397/reference
    python3 scripts/run_simulator_smoke_test.py --no-build --opds-catalog
    python3 scripts/run_stats_upload_smoke_test.py
    python3 tools/ws397/phone_wifi.py .pio/build/simulator/program
    ;;
  integration)
    export COMPOSE_PROJECT_NAME="ws397-ci-$$"
    mkdir -p test/integration/library-dock
    chmod a+rwx test/integration/library-dock
    compose() { docker compose -f test/integration/docker-compose.yml "$@"; }
    trap 'compose down -v' EXIT
    compose up -d --wait
    python3 test/integration/seed/make_library.py
    python3 test/integration/seed/seed.py
    python3 -u tools/ws397/integration.py
    ;;
  *) echo "Usage: bash $0 {firmware|host|simulator|integration}" >&2; exit 2 ;;
esac
