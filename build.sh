#!/bin/sh
# Builds base.txz, kernel.txz and src.txz (sys only) of pearOS from FreeBSD source.  Run as root on FreeBSD of the same branch (freebsd.conf).
#   sh build.sh                      amd64
#   TARGET=arm64 sh build.sh         arm64 (cross-built)
#   WORK=dir  (default /var/tmp/pearos-base)   source, objects and staging; about 10 GB
#   OUT=dir   (default $WORK/out)
#   JOBS=n    (default: number of CPUs)
# Nothing is installed on the build machine.
# As in FreeBSD's release/Makefile, the distribution is staged with an absolute DISTDIR and no DESTDIR (a DESTDIR is joined to it and ends up relative).
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/freebsd.conf"
TARGET="${TARGET:-amd64}"
case "$TARGET" in amd64) TARGET_ARCH=amd64 ;; arm64) TARGET_ARCH=aarch64 ;; *) echo "TARGET must be amd64 or arm64"; exit 1 ;; esac
WORK="${WORK:-/var/tmp/pearos-base}"; OUT="${OUT:-$WORK/out}"; JOBS="${JOBS:-$(sysctl -n hw.ncpu)}"
SRC="$WORK/src"; OBJ="$WORK/obj-$TARGET"; STAGE="$WORK/stage-$TARGET"
mkdir -p "$WORK" "$OUT"
INFO="$OUT/buildinfo-$TARGET.txt"

if [ "$(cat "$SRC/.pearos-commit" 2>/dev/null)" != "$FREEBSD_COMMIT" ]; then
	rm -rf "$SRC"; mkdir -p "$SRC"
	git -C "$SRC" init -q
	git -C "$SRC" fetch -q --depth 1 "$FREEBSD_GIT" "$FREEBSD_COMMIT"
	git -C "$SRC" -c advice.detachedHead=false checkout -q FETCH_HEAD
	[ "$(git -C "$SRC" rev-parse HEAD)" = "$FREEBSD_COMMIT" ] || { echo "the source is not the pinned commit"; exit 1; }
	rm -rf "$SRC/.git"	# else newvers.sh marks the patched tree "dirty"
	for p in "$HERE"/patches/*.patch; do echo "patch: ${p##*/}"; patch -d "$SRC" -p1 -E -t -F 0 < "$p"; done
	find "$SRC" -name '*.orig' -delete
	echo "$FREEBSD_COMMIT" > "$SRC/.pearos-commit"
fi
cp "$HERE/conf/PEAROS" "$SRC/sys/$TARGET/conf/PEAROS"

export MAKEOBJDIRPREFIX="$OBJ"
MK="make -C $SRC SRCCONF=$HERE/src.conf __MAKE_CONF=/dev/null SRC_ENV_CONF=/dev/null TARGET=$TARGET TARGET_ARCH=$TARGET_ARCH"
{ echo "release: $FREEBSD_RELEASE-p$FREEBSD_PATCHLEVEL"; echo "freebsd-src: $FREEBSD_COMMIT"; echo "target: $TARGET"; echo "builder: $(uname -r), $(sysctl -n hw.ncpu) CPUs, -j$JOBS"; } > "$INFO"
step() {	# name, command...: run, log, record the time
	name=$1; shift; t0=$(date +%s); echo "== $name"
	"$@" > "$WORK/$name-$TARGET.log" 2>&1 || { tail -80 "$WORK/$name-$TARGET.log"; grep -nE '^\*\*\*|error:' "$WORK/$name-$TARGET.log" | head -20; exit 1; }
	echo "$name: $(($(date +%s) - t0)) s" | tee -a "$INFO"
}
step buildworld $MK -j"$JOBS" buildworld
step buildkernel $MK -j"$JOBS" buildkernel KERNCONF=PEAROS
chflags -R noschg "$STAGE" 2>/dev/null || true; rm -rf "$STAGE"; mkdir -p "$STAGE" "$STAGE.pkg"
step distributeworld $MK distributeworld DISTDIR="$STAGE" DB_FROM_SRC=yes
# as release/Makefile does for base.txz: the database of mergemaster(8) and the reference copy of /etc for etcupdate(8)
step mergemaster sh "$SRC/release/scripts/mm-mtree.sh" -m "$SRC" -F "TARGET=$TARGET TARGET_ARCH=$TARGET_ARCH SRCCONF=$HERE/src.conf __MAKE_CONF=/dev/null SRC_ENV_CONF=/dev/null" -D "$STAGE/base"
step etcupdate sh "$SRC/usr.sbin/etcupdate/etcupdate.sh" extract -B -m make -M "TARGET=$TARGET TARGET_ARCH=$TARGET_ARCH SRCCONF=$HERE/src.conf __MAKE_CONF=/dev/null SRC_ENV_CONF=/dev/null" -s "$SRC" -d "$STAGE/base/var/db/etcupdate" -L /dev/stdout
step distributekernel $MK distributekernel KERNCONF=PEAROS DISTDIR="$STAGE" DB_FROM_SRC=yes
rm -f "$STAGE.pkg"/*
step packageworld $MK packageworld DISTDIR="$STAGE" PACKAGEDIR="$STAGE.pkg"
step packagekernel $MK packagekernel KERNCONF=PEAROS DISTDIR="$STAGE" PACKAGEDIR="$STAGE.pkg"
cp "$STAGE.pkg/base.txz" "$OUT/base-$TARGET.txz"; cp "$STAGE.pkg/kernel.txz" "$OUT/kernel-$TARGET.txz"
# the kernel sources of exactly this kernel, for the modules built outside of it (darwinator, virtio_gpu, ...): the layout of FreeBSD's src.txz
rm -rf "$WORK/srcpkg"; mkdir -p "$WORK/srcpkg/usr/src"; cp -Rp "$SRC/sys" "$WORK/srcpkg/usr/src/sys"
step packagesrc tar -C "$WORK/srcpkg" -cJf "$OUT/src-$TARGET.txz" --uid 0 --gid 0 usr
(cd "$OUT" && for f in base-$TARGET.txz kernel-$TARGET.txz src-$TARGET.txz; do sha256 -r "$f" | awk '{print $1 "  " $2}'; done > "SHA256SUMS-$TARGET"; cat "SHA256SUMS-$TARGET"; ls -l)
echo "size: $(ls -l "$OUT" | awk '/txz/ {printf "%s=%s ", $9, $5}')" >> "$INFO"
