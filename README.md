# base: the base system and the kernel of pearOS

pearOS builds its own `base.txz` and `kernel.txz` from FreeBSD source instead of downloading FreeBSD's and editing them while the image is made.

| file | what |
|---|---|
| `freebsd.conf` | the FreeBSD release and the exact commit of the source; the release tag |
| `src.conf` | what is not built (only what the image deleted anyway) |
| `conf/PEAROS` | the kernel configuration; `darwinator` is built in (commit in `freebsd.conf`), `/boot/kernel.old` is `GENERIC` |
| `patches/` | every change to FreeBSD's source: the pearOS boot screen (a vt driver that cannot draw the splash, as drm-kmod's, gets the built-in logo); disks also named `diskN`, `diskNsM`, `rdiskN` as on a Mac; FreeBSD's libpam reads its stacks in `/usr/libexec/pearos/bsd/etc/pam.d` (then `/usr/local/etc`), because `/etc/pam.d` is the Mac's (iso moves FreeBSD's files there) |
| `build.sh` | builds `base-<arch>.txz`, `kernel-<arch>.txz`, `src-<arch>.txz` (kernel sources) and `SHA256SUMS-<arch>` |
| `tests/` | comparison with FreeBSD's release tarballs, test image, boot test |

## Build

On FreeBSD 14.5, as root, about 10 GB of disk. Nothing is installed on the machine.

    sh build.sh                 # amd64
    TARGET=arm64 sh build.sh    # arm64, cross-built

## Test

    sh tests/mkimage.sh OUT boot-test.img [module.ko ...]                                   # on FreeBSD
    python3 tests/boot.py boot-test.img patches/0001-vt-pear-boot-logo.patch shots          # anywhere with QEMU and OVMF

## Release

CI (`.github/workflows/build.yml`) builds and boots every push. To publish: set `BASE_TAG` in `freebsd.conf`, push the tag with the same name,
then copy the new `SHA256SUMS` to `data/base.sha256` of `pearOS-bsd/iso`.

## The boot screen

`loader.efi` and vt(4) boot as an Intel Mac does (black, logo, progress bar, Shift / Cmd-V / Cmd-S / Cmd-R, NVRAM boot-args):
patches 0002 and 0003, [development/BOOT.md](https://github.com/pearOS-bsd/docs/blob/main/development/BOOT.md).

    sh tests/mkbootimg.sh OUT boot.img            # on FreeBSD
    python3 tests/bootscreen.py boot.img shots    # QEMU + OVMF, every key; screen shots in shots/

Details: [development/BASE.md](https://github.com/pearOS-bsd/docs/blob/main/development/BASE.md).
