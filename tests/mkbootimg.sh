#!/bin/sh
# mkbootimg.sh OUTDIR IMAGE [LOADER [KERNELFILE]]: a UEFI + BIOS disk image with our base and kernel for tests of the boot screen
# (tests/bootscreen.py).  It boots as the ISO of pearOS does (muted, no menu), logs in root on the serial line and stays up.
# Run as root on FreeBSD (amd64).
set -e
OUT=$1; IMG=$2; LOADER=$3; KERNEL=$4
W="$(mktemp -d /var/tmp/pearos-boot.XXXXXX)"; R="$W/root"; mkdir -p "$R" "$W/esp/EFI/BOOT"
for s in base kernel; do tar -xpf "$OUT/$s-amd64.txz" --no-fflags -C "$R"; done
[ -z "$LOADER" ] || { install -m 555 "$LOADER" "$R/boot/loader.efi"; }
[ -z "$KERNEL" ] || { install -m 555 "$KERNEL" "$R/boot/kernel/kernel"; }
cat > "$R/boot/loader.conf" <<'CONF'
autoboot_delay="-1"
beastie_disable="YES"
loader_logo="none"
boot_mute="YES"
boot_serial="YES"
console="efi,comconsole"
comconsole_speed="115200"
vfs.root.mountfrom="ufs:/dev/ufs/PEARBASE"
nullfs_load="YES"
tmpfs_load="YES"
zfs_load="YES"
CONF
echo '/dev/ufs/PEARBASE / ufs rw 1 1' > "$R/etc/fstab"
cat > "$R/etc/rc.conf" <<'CONF'
root_rw_mount="YES"
sendmail_enable="NONE"
cron_enable="NO"
sshd_enable="NO"
CONF
# the serial line has a shell, for the test
sed -i '' 's|^ttyu0.*|ttyu0	"/usr/libexec/getty al.3wire"	vt100	onifconsole secure|' "$R/etc/ttys"
printf 'al.3wire:al=root:tc=3wire:\n' >> "$R/etc/gettytab"
# no login on the screen: as in pearOS, where the window server takes it over, the boot screen stays
sed -i '' 's|^\(ttyv[0-9].*\)onifexists|\1off|; s|^\(ttyv[0-9].*\)on |\1off |' "$R/etc/ttys"
cat > "$R/etc/rc.local" <<'CONF'
echo "PEAR-BOOT ident=$(uname -i) mute=$(kenv -q boot_mute) verbose=$(kenv -q boot_verbose) single=$(kenv -q boot_single) safe=$(kenv -q kern.safeboot) rescue=$(kenv -q wsbsd.rescue) args=$(kenv -q boot-args) debugtest=$(kenv -q pear.argtest) start=$(kenv -q kern.vt.pear.start)" > /var/run/pear-boot
CONF
makefs -B little -o version=2 -o label=PEARBASE -b 10% -f 10% "$W/root.ufs" "$R" >/dev/null
cp "$R/boot/loader.efi" "$W/esp/EFI/BOOT/BOOTX64.EFI"
makefs -t msdos -o fat_type=16 -o sectors_per_cluster=1 -s 33m "$W/esp.fat" "$W/esp" >/dev/null
# BIOS boot too: FreeBSD's gptboot, unchanged by pearOS
mkimg -s gpt -b "$R/boot/pmbr" -p freebsd-boot:="$R/boot/gptboot" -p efi:="$W/esp.fat" -p freebsd-ufs:="$W/root.ufs" -o "$IMG"
chflags -R noschg "$W" 2>/dev/null || true; rm -rf "$W"; ls -l "$IMG"
