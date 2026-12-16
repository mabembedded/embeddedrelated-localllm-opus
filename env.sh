# Source this file before any west command:  source env.sh
#
# Expected layout (everything self-contained in the west workspace):
#   <workspace>/
#     .venv/            Python venv (west, Zephyr requirements, tools/requirements.txt)
#     .west/            west workspace state
#     zephyr/ modules/  fetched by `west update`
#     zephyr-sdk/       Zephyr SDK (installed by `west sdk install -d ...`)
#     ble-led-switch/   this repository
_REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_WS="$(dirname "$_REPO")"

if [ ! -f "$_WS/.venv/bin/activate" ]; then
	echo "env.sh: no venv at $_WS/.venv (see README: Setting up a workspace)" >&2
else
	source "$_WS/.venv/bin/activate"
fi

export ZEPHYR_BASE="$_WS/zephyr"
export ZEPHYR_TOOLCHAIN_VARIANT=zephyr
export ZEPHYR_SDK_INSTALL_DIR="$_WS/zephyr-sdk"

[ -d "$ZEPHYR_BASE" ] || echo "env.sh: $ZEPHYR_BASE missing (run west update)" >&2
[ -d "$ZEPHYR_SDK_INSTALL_DIR" ] || echo "env.sh: $ZEPHYR_SDK_INSTALL_DIR missing (run west sdk install)" >&2

unset _REPO _WS
