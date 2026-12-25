#!/usr/bin/env bash
set -euo pipefail

if [[ $(uname -s) != Linux ]] || (( EUID == 0 )); then
    echo "Run the Codex qualification as an ordinary user on a disposable Linux runner." >&2
    exit 1
fi
for tool in sudo unshare bwrap node python3; do
    if ! command -v "$tool" >/dev/null; then
        echo "Codex qualification requires $tool on the disposable Linux runner." >&2
        exit 1
    fi
done
if ! python3 -c 'import tomllib, yaml'; then
    echo "Codex qualification requires Python 3.11 or newer with PyYAML." >&2
    exit 1
fi

fixture=$(mktemp -d /var/tmp/relay-cli-XXXXXXXX)
trap 'rm -rf -- "$fixture"' EXIT
mkdir -p "$fixture/etc/codex" "$fixture/etc/ssl" "$fixture/tmp" "$fixture/home"
chmod 1777 "$fixture/tmp"
for name in passwd group nsswitch.conf hosts resolv.conf ld.so.cache; do
    if [[ -f /etc/$name ]]; then
        cp -L -- "/etc/$name" "$fixture/etc/$name"
    fi
done
cp -a -- /etc/ssl/certs "$fixture/etc/ssl/"
# Debian and Ubuntu route tools such as awk through these symlinks.
cp -a -- /etc/alternatives "$fixture/etc/"

# Keep the runner's user namespace and AppArmor context. An outer bwrap on
# Ubuntu can confine its payload in a profile that denies the capabilities
# needed by Codex's own bwrap when it loads project instructions.
# The private PID namespace reaps any lingering fixture descendants before
# the outer shell removes the scratch directory.
sudo -n -- /usr/bin/unshare --mount --pid --fork --kill-child --mount-proc --propagation private /bin/sh -eu -c '
    fixture=$1
    uid=$2
    gid=$3
    path=$4
    shift 4
    /usr/bin/mount --bind "$fixture/tmp" /tmp
    /usr/bin/mount --bind "$fixture/etc" /etc
    /usr/bin/mount -o remount,bind,ro /etc
    exec /usr/bin/setpriv --reuid "$uid" --regid "$gid" --clear-groups -- \
        /usr/bin/env -i PATH="$path" HOME="$fixture/home" LANG=C LC_ALL=C \
        "$@" --managed-etc "$fixture/etc"
' relay-cli-mounts "$fixture" "$EUID" "$(id -g)" "$PATH" \
    "$(command -v python3)" "$(dirname -- "$0")/qualify_codex_cli.py"

result=$(<"$fixture/result")
rm -rf -- "$fixture"
trap - EXIT
printf '%s\n' "$result"
