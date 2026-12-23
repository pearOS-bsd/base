#!/bin/sh
# mkimage.sh OUTDIR IMAGE [MODULE.ko ...]: a UEFI disk image with nothing but our base and kernel, for the boot test.  Run as root on FreeBSD (amd64).
# It boots muted (the screen shows the boot logo), writes what it finds to the serial console and powers off.
set -e
OUT=$1; IMG=$2; shift 2
W="$(mktemp -d /var/tmp/pearos-img.XXXXXX)"; R="$W/root"; mkdir -p "$R" "$W/esp/EFI/BOOT"
for s in base kernel; do tar -xpf "$OUT/$s-amd64.txz" --no-fflags -C "$R"; done
if [ -n "$MACHO" ]; then install -m 755 "$MACHO" "$R/root/macho"; fi
mkdir -p "$R/boot/modules"; for m in "$@"; do install -m 555 "$m" "$R/boot/modules/"; done
kldxref "$R/boot/modules"
cat > "$R/boot/loader.conf" <<'CONF'
autoboot_delay="-1"
beastie_disable="YES"
boot_mute="YES"
boot_multicons="YES"
boot_serial="YES"
console="comconsole,efi"
CONF
echo '/dev/ufs/PEARBASE / ufs rw 1 1' > "$R/etc/fstab"
cat > "$R/etc/rc.conf" <<'CONF'
root_rw_mount="YES"
sendmail_enable="NONE"
cron_enable="NO"
syslogd_enable="YES"
sshd_enable="NO"
CONF
cat > "$R/etc/rc.local" <<'CONF'
exec > /dev/console 2>&1
echo "PEAR-TEST uname: $(uname -a)"
echo "PEAR-TEST ident: $(uname -i)"
echo "PEAR-TEST version: $(freebsd-version -ku | tr '\n' ' ')"
for m in /boot/modules/*.ko; do
	[ -e "$m" ] || continue
	n=$(basename "$m" .ko); [ "$n" = virtio_gpu ] && continue	# needs drm.ko of the drm-kmod package
	if kldload "$m"; then echo "PEAR-TEST module $n: ok"; else echo "PEAR-TEST module $n: FAILED"; dmesg | tail -5; fi
done
failed=""; for s in devd syslogd; do pgrep -q -x $s || failed="$failed $s"; done
echo "PEAR-TEST ssh-keygen: $(ssh-keygen -q -t ed25519 -N '' -f /tmp/k && echo ok)"
echo "PEAR-TEST services not running:${failed:- none}"
if [ -x /root/macho ]; then out=$(/root/macho); st=$?; echo "PEAR-TEST macho: $out $st"; fi
echo "PEAR-TEST fallback: $([ -f /boot/kernel.old/kernel ] && echo present)"
echo "PEAR-TEST DONE"
(sleep 20; shutdown -p now) >/dev/null 2>&1 &
CONF
makefs -B little -o version=2 -o label=PEARBASE -b 10% -f 10% "$W/root.ufs" "$R" >/dev/null
cp "$R/boot/loader.efi" "$W/esp/EFI/BOOT/BOOTX64.EFI"
makefs -t msdos -o fat_type=16 -o sectors_per_cluster=1 -s 33m "$W/esp.fat" "$W/esp" >/dev/null
mkimg -s gpt -p efi:="$W/esp.fat" -p freebsd-ufs:="$W/root.ufs" -o "$IMG"
chflags -R noschg "$W" 2>/dev/null || true; rm -rf "$W"; ls -l "$IMG"
