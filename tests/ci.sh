#!/bin/sh
# ci.sh amd64|arm64: what CI runs inside the FreeBSD VM.  Everything that has to come back to the runner is put in ./out.
set -e
TARGET=$1; OUT="$PWD/out"; mkdir -p "$OUT"
. ./freebsd.conf
TARGET=$TARGET OUT="$OUT" sh build.sh
[ "$TARGET" = amd64 ] || exit 0
for s in base kernel; do
	fetch -q -o /var/tmp/official-$s.txz "https://download.freebsd.org/releases/amd64/$FREEBSD_RELEASE/$s.txz"
	python3 tests/check-contents.py /var/tmp/official-$s.txz "$OUT/$s-amd64.txz" "$OUT/contents-$s.txt"
done
# patches/0006: FreeBSD's libpam reads its stacks beside the Mac's /etc/pam.d (behaviour: tests/pam-stacks.sh, run by hand on a throwaway VM)
tar -xOf "$OUT/base-amd64.txz" ./usr/lib/libpam.so.6 | grep -qa /usr/libexec/pearos/bsd/etc/pam.d/ || { echo "libpam does not read pearOS's folder"; exit 1; }
# the kernel modules the image adds are built against our src.txz, as iso/build.sh does it
M=/var/tmp/modules; rm -rf $M; mkdir -p $M/sys $M/drm
tar -xf "$OUT/src-amd64.txz" -C $M/sys
fetch -q -o - https://github.com/freebsd/drm-kmod/archive/refs/heads/6.1-lts.tar.gz | tar -xzf - -C $M/drm --strip-components=1
git clone -q --depth 1 https://github.com/pearOS-bsd/darwinator $M/darwinator
git clone -q --depth 1 https://github.com/pearOS-bsd/clevo_wmi $M/clevo_dchu
git clone -q --depth 1 https://github.com/pearOS-bsd/virtio $M/drm/virtio_gpu
for d in $M/darwinator $M/clevo_dchu $M/drm/virtio_gpu; do
	(cd $d && make SYSDIR=$M/sys/usr/src/sys > build.log 2>&1) || { tail -30 $d/build.log; exit 1; }
	echo "module built: ${d##*/}"
done
python3 $M/darwinator/tools/mkmacho.py --arch x86_64 --entry main -o $M/macho
MACHO=$M/macho sh tests/mkimage.sh "$OUT" "$OUT/boot-test.img" $M/clevo_dchu/clevo_dchu.ko $M/drm/virtio_gpu/virtio_gpu.ko
xz -T0 -2 "$OUT/boot-test.img"
# the image for the test of the boot screen (tests/bootscreen.py)
sh tests/mkbootimg.sh "$OUT" "$OUT/screen-test.img"
xz -T0 -2 "$OUT/screen-test.img"
