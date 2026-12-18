#!/bin/sh
# Install local verified r5 IPK from r2/r3/r4, preserving files an older postrm
# may remove. No automatic start after install; user validates config first.
set -eu
[ "$#" -eq 1 ] && [ -f "$1" ] || { echo "Usage: sh install-v04.sh /tmp/luci-app-ssclash_4.7.1-r5_all.ipk"; exit 2; }
IPK="$1"
version=$(opkg status luci-app-ssclash | awk '/^Version:/{print $2;exit}')
case "$version" in 4.7.1-r2|4.7.1-r3|4.7.1-r4) ;; *) echo "Unexpected installed version: $version; stop"; exit 1;; esac
umask 077
B=$(mktemp -d /tmp/ssclash-v04-backup.XXXXXX)
echo "PRIVATE backup: $B — keep a copy on your PC"
echo "Stopping SSClash. Internet may be direct without proxy."
/etc/init.d/clash stop
mkdir -p "$B/opt" "$B/tmp"
# Save the config/selected data, not installed scripts or locks.
for n in config.yaml settings lst ui cache.db ruleset proxy_providers; do
    src="/opt/clash/$n"
    if [ -e "$src" ] && [ ! -L "$src" ]; then cp -a "$src" "$B/opt/$n"; fi
done
for n in ruleset proxy_providers; do
    src="/tmp/clash/$n"
    if [ -d "$src" ] && [ ! -L "$src" ]; then cp -a "$src" "$B/tmp/$n"; fi
done
cp -p /etc/config/dhcp "$B/dhcp"
[ -f "$B/opt/config.yaml" ] && [ -f "$B/opt/settings" ] || { echo "Config/settings missing, abort. Backup: $B"; exit 1; }
sha256sum "$B/opt/config.yaml" "$B/opt/settings"
if ! opkg install "$IPK"; then
    echo "Install failed. Do NOT start. Backup: $B"; exit 1
fi
/etc/init.d/clash stop
if [ "$(opkg status luci-app-ssclash | awk '/^Version:/{print $2;exit}')" != 4.7.1-r5 ]; then
    echo "Wrong installed version. Backup: $B"; exit 1
fi
cp -p "$B/opt/config.yaml" /opt/clash/config.yaml
cp -p "$B/opt/settings" /opt/clash/settings
for n in lst ui ruleset proxy_providers; do
    src="$B/opt/$n"; dst="/opt/clash/$n"
    if [ -d "$src" ]; then
        if [ -L "$dst" ]; then echo "Unexpected symlink $dst; restore manually from $B"; exit 1; fi
        mkdir -p "$dst"; cp -a "$src/." "$dst/"
    fi
done
mkdir -p /tmp/clash
for n in ruleset proxy_providers; do
    src="$B/tmp/$n"; dst="/tmp/clash/$n"
    if [ -d "$src" ]; then
        if [ -L "$dst" ]; then echo "Unexpected symlink $dst; restore manually from $B"; exit 1; fi
        mkdir -p "$dst"; cp -a "$src/." "$dst/"
    fi
done
# Keep cache.db if preserved by the package manager; never overwrite a new
# runtime database automatically. The backup remains available.
if [ -f "$B/opt/cache.db" ] && [ ! -e /opt/clash/cache.db ]; then cp -p "$B/opt/cache.db" /opt/clash/cache.db; fi
cmp "$B/opt/config.yaml" /opt/clash/config.yaml
cmp "$B/opt/settings" /opt/clash/settings
echo "Install finished, service remains stopped. Private backup: $B"
echo "Test config: /opt/clash/bin/clash -d /opt/clash -t"
