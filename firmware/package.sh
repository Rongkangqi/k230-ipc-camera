#!/usr/bin/env bash
# Package a completed, pinned AIMaix SDK build. Work on copies, never a block device.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
sdk=$(realpath "${1:?SDK directory required}")
out=$sdk/output/k230_canmv_dongshanpi_lpddr4_defconfig
[[ $(git -C "$sdk" rev-parse HEAD) == 7db6f7aa91dc922550f43fc3063317b25f10714e ]]
dest=$(realpath -m "${2:-$repo/dist}")
mkdir -p "$dest"
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cd "$temp"
cam="$sdk/buildroot-overlay/package/smart_ipc/src"
"$out/host/bin/riscv64-unknown-linux-gnu-gcc" -O2 -Wall -Wextra -Werror -Wl,-z,relro,-z,now \
    -I"$cam" -I"$sdk/buildroot-overlay/package/libvcodec/src/include" \
    "$repo/edge/main.c" "$cam/cam_capture.c" -lvcodec -o ipc-main
cp "$out/images/rootfs.ext4" root.ext4
cp "$out/images/sysimage-sdcard.img" ipc.img
[[ $(stat -c %s root.ext4) == 419430400 && $(stat -c %s ipc.img) == 553648128 ]]
sfdisk --json ipc.img | python3 -c 'import sys,json;assert json.load(sys.stdin)["partitiontable"]["partitions"][1]["start"]==262144'
install -m755 "$repo/firmware/S95ipc" S95ipc
install -m755 "$repo/firmware/S41ipc-usb" S41ipc-usb
install -m755 "$repo/firmware/ipc-usb" ipc-usb
debugfs -R 'dump /etc/init.d/S41adb_mtp ipc-setup' root.ext4
test -s ipc-setup
chmod 644 ipc-setup
cp "$sdk/LICENSE" KENDRYTE-LICENSE
{
  echo "mkdir /opt/ipc"
  echo "mkdir /opt/ipc/edge"
  for f in "$repo"/edge/*.py; do
      cp "$f" ./
      echo "write ${f##*/} /opt/ipc/edge/${f##*/}"
  done
  echo "write S95ipc /etc/init.d/S95ipc"
  echo "write KENDRYTE-LICENSE /opt/ipc/KENDRYTE-LICENSE"
  echo "rm /etc/init.d/S41adb_mtp"
  echo "write ipc-setup /usr/lib/ipc-setup"
  echo "write S41ipc-usb /etc/init.d/S41ipc-usb"
  echo "write ipc-usb /usr/bin/ipc-usb"
  echo "write ipc-main /usr/bin/ipc-main"
  echo "rm /etc/init.d/S50telnet"
  echo "rm /etc/init.d/S50sshd"
} > overlay
debugfs -w -f overlay root.ext4 >apply.log 2>&1
if grep -vE '^(debugfs |debugfs: |Allocated inode:)' apply.log | grep .; then exit 1; fi
debugfs -R 'dump /usr/bin/ipc-main verify-main' root.ext4
cmp verify-main ipc-main
debugfs -R 'dump /root/app/object_detect_yolov8n/yolov8n_320.kmodel yolo.kmodel' root.ext4
echo "8fb29bd2cf7c063e0a3be5399340cd4327406bd493a7be9c986658f354eb444a  yolo.kmodel" | sha256sum -c
debugfs -R 'dump /usr/lib/libvcodec.so.1.0.0 codec.so' root.ext4
test -s codec.so
for pair in S41ipc-usb:/etc/init.d/S41ipc-usb S95ipc:/etc/init.d/S95ipc ipc-usb:/usr/bin/ipc-usb; do
    debugfs -R "dump ${pair#*:} read-${pair%:*}" root.ext4
    cmp "${pair%:*}" "read-${pair%:*}"
done
debugfs -R 'stat /etc/init.d/S95ipc' root.ext4 | grep '0755'
debugfs -R 'stat /usr/bin/ipc-main' root.ext4 | grep '0755'
debugfs -R 'stat /usr/bin/ipc-usb' root.ext4 | grep '0755'
for f in "$repo"/edge/*.py; do
    debugfs -R "dump /opt/ipc/edge/${f##*/} verify.py" root.ext4
    cmp "$f" verify.py
done
e2fsck -fn root.ext4
dd if=root.ext4 of=ipc.img bs=1M seek=128 conv=notrunc status=none
name=k230-ipc-aimaix-emmc.img
gzip -n -c -6 ipc.img >"$dest/$name.gz"
cp ipc.img "$dest/$name"
cd "$dest"
sha256sum "$name" "$name.gz" | tee SHA256SUMS
