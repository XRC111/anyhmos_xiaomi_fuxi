#!/bin/sh
# fuxi loop-root data staging: HarmonyOS /data lives on the separate 32 GiB "unixnu" ext4
# partition (/dev/block/sda33), never on Android's userdata partition.
# hmos-probe already mounted /dev/block/by-name/unixnu at /hmos-store as ext4 (refusing any other fs).
set -eu
B=/busybox
R=/hmos-root
STORE=/hmos-store
U=/dev/block/by-name/unixnu
fail() { echo "HMOS_DATA_FUXI_ERROR: $*" >&2; exit 61; }
$B test -b "$U"
real=$($B readlink -f "$U")
name=${real##*/}
$B grep -qx PARTNAME=unixnu "/sys/class/block/$name/uevent" || fail 'partition is not named unixnu'
identity=$($B blkid "$U") || fail 'unixnu has no filesystem; format unixnu as ext4 once (never format userdata)'
echo "$identity" | $B grep -Eq '(^|[[:space:]])TYPE="ext4"([[:space:]]|$)' || fail 'unixnu must be ext4'
$B mountpoint -q "$STORE" || fail '/hmos-store is not mounted'
$B mkdir -p "$STORE/data"
$B umount "$R/data"
$B mount --bind "$STORE/data" "$R/data" || fail 'bind of unixnu data dir to /hmos-root/data failed'
nums=$($B cat "/sys/class/block/$name/dev")
$B mknod "$R/dev/block/userdata" b "${nums%:*}" "${nums#*:}" 2>/dev/null || true
$B chmod 0600 "$R/dev/block/userdata"
$B ln -sf /dev/block/userdata "$R/dev/block/by-name/userdata"
# In the outer probe namespace (RAM tmpfs /dev only) let userdata_is_mounted() see the same backing device.
$B ln -sf /dev/block/by-name/unixnu /dev/block/by-name/userdata
$B chown 0:0 "$R/data"
$B chmod 0771 "$R/data"
$B mkdir -p "$R/data/app/el2/0/base/com.ohos.settingsdata/cache"
$B chmod 0711 "$R/data/app/el2/0" "$R/data/app/el2/0/base"
$B chown 20001:20001 "$R/data/app/el2/0/base/com.ohos.settingsdata" "$R/data/app/el2/0/base/com.ohos.settingsdata/cache"
$B chmod 0700 "$R/data/app/el2/0/base/com.ohos.settingsdata" "$R/data/app/el2/0/base/com.ohos.settingsdata/cache"
echo "HMOS_FUXI_STORE_DATA_READY device=$real dir=$STORE/data"
$B df -k "$R/data"
