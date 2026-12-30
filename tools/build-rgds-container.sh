#!/usr/bin/env bash
set -euo pipefail
mkdir -p /work/sources /work/output/rgds /work/downloads
for repo in BananaLinux ARMSX2; do
    mkdir -p "/work/sources/$repo"
    rsync -a --delete --exclude=.git --exclude=.buildroot --exclude=output \
        "/source/$repo/" "/work/sources/$repo/"
done
BANANA=/work/sources/BananaLinux
OUT=/work/output/rgds
printf '%s\n' 'LIBRETRO_ARMSX2_OVERRIDE_SRCDIR = /work/sources/ARMSX2' > "$OUT/local.mk"
make -C "$BANANA" BUILDROOT_DIR=/work/buildroot OUT=/work/output "$OUT/.config"
grep -qx 'BR2_PACKAGE_LIBRETRO_ARMSX2=y' "$OUT/.config" || {
    echo 'ARMSX2 was removed by Kconfig: check toolchain/EGL/GLES dependencies.' >&2; exit 1;
}
if [ "$RGDS_TARGET" = configure ]; then exit 0; fi
if [ "$RGDS_TARGET" = rgds ]; then
    # Korean 0.7.13 needs external Pocket Native binaries and an RPG runtime.
    ota=/export/bananos-install/banana-rgds-0.7.13.update.tar
    donor=/work/rgds-donor-713
    echo "8507c19d650bebf8ebd8e262de3148414b1f3f8efb6749a6a1a532c8d0e4a2a7  $ota" | sha256sum -c -
    if [ ! -x "$OUT/host/bin/unsquashfs" ]; then
        make -C "$OUT" BR2_DL_DIR=/work/downloads host-squashfs
    fi
    mkdir -p "$donor" "$OUT/images"
    tar -xf "$ota" -C "$donor" --strip-components=1 banana-rgds-0.7.13.update/{rootfs,banana-rpg-runtime}.squashfs
    "$OUT/host/bin/unsquashfs" -no-progress -f -d "$donor/root" "$donor/rootfs.squashfs" \
        usr/lib/banana/3ds-native/pocket-native usr/lib/banana/3ds-native-066 \
        usr/share/pocket-native-banana-menu/pocket-native usr/share/banana/rpg/runtime.json
    export BANANA_NATIVE3DS_BX_BIN="$donor/root/usr/lib/banana/3ds-native/pocket-native"
    export POCKET_NATIVE_BANANA_MENU_BIN="$donor/root/usr/share/pocket-native-banana-menu/pocket-native"
    export POCKET_NATIVE_BANANA_REFRESH_DIR="$donor/root/usr/lib/banana/3ds-native-066"
    install -Dm644 "$donor/root/usr/share/banana/rpg/runtime.json" "$OUT/target/usr/share/banana/rpg/runtime.json"
    cp "$donor/banana-rpg-runtime.squashfs" "$OUT/images/"
fi
make -C "$BANANA" BUILDROOT_DIR=/work/buildroot OUT=/work/output \
    BR2_DL_DIR=/work/downloads BR2_JLEVEL="$RGDS_JOBS" "$RGDS_TARGET"
if [ "$RGDS_TARGET" = rgds ]; then
    # The full OS: SD card image and update package with the PS2 menu, launcher and core.
    IMG="$OUT/images"
    VERSION=$(cat "$BANANA/VERSION")
    U="banana-rgds-$VERSION.update.tar"
    test -s "$IMG/banana-rgds.img.gz"
    test -s "$IMG/$U"
    test -s "$OUT/target/usr/lib/libretro/armsx2_libretro.so"
    test -x "$OUT/target/usr/libexec/banana/run-ps2"
    grep -q '^\[ps2\]' "$OUT/target/etc/banana/systems.conf"
    mkdir -p /export/bananaos-ps2
    cp "$IMG/banana-rgds.img.gz" "$IMG/$U" /export/bananaos-ps2/
    (cd /export/bananaos-ps2 && sha256sum banana-rgds.img.gz "$U" > SHA256SUMS)
    cp "$OUT/.config" /export/bananaos-ps2/buildroot.config
    echo "BananaOS $VERSION with PS2 built: artifacts/bananaos-ps2/"
    exit 0
fi
CORE="$OUT/target/usr/lib/libretro/armsx2_libretro.so"
if [ "$RGDS_TARGET" = libretro-armsx2-dirclean-rgds ]; then exit 0; fi
test -s "$CORE"
READELF="$OUT/host/bin/aarch64-linux-readelf"
"$READELF" -h "$CORE" | tee /export/armsx2-elf.txt
grep -q 'AArch64' /export/armsx2-elf.txt
"$READELF" -d "$CORE" | tee /export/armsx2-needed.txt
if grep -E 'NEEDED.*(vulkan|libGL\.so|Qt[56])' /export/armsx2-needed.txt; then
    echo 'Unexpected desktop/Vulkan dependency in RGDS core' >&2; exit 1
fi
STAGE=/work/export-stage
rm -rf "$STAGE"
mkdir -p "$STAGE/usr/lib/libretro" "$STAGE/usr/share"
cp "$CORE" "$STAGE/usr/lib/libretro/"
cp -a "$OUT/target/usr/share/armsx2" "$STAGE/usr/share/"
cp "$BANANA/system/rootfs/usr/share/armsx2/ARMSX2.opt" "$STAGE/usr/share/armsx2/"
mkdir -p "$STAGE/usr/share/libretro/info"
cp "$OUT/target/usr/share/libretro/info/armsx2_libretro.info" "$STAGE/usr/share/libretro/info/"
# This is a core/resources bundle; launcher integration belongs in the OS image.
tar -C "$STAGE" -czf /export/armsx2-rgds-core.tar.gz usr
(cd /export && sha256sum armsx2-rgds-core.tar.gz > SHA256SUMS)
cp "$OUT/.config" /export/buildroot.config
echo 'Core built. Bundle and ELF inspection are in artifacts/.'
