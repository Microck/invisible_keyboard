#!/usr/bin/env bash
set -eu
# Freestanding wasm32 needs only clang's built-in headers and a wasm linker.
# Rust ships the same LLVM linker in its toolchain on machines without LLD.
if command -v wasm-ld >/dev/null; then
  linker=$(command -v wasm-ld)
else
  linker=$(rustc --print sysroot)/lib/rustlib/$(rustc -vV | sed -n 's/^host: //p')/bin/gcc-ld/wasm-ld
fi
exec clang --target=wasm32 -fuse-ld="$linker" -nostdlib -ffreestanding -O2 \
  -I. -Itwin/freestanding -Wl,--no-entry,--allow-undefined \
  -Wl,--export=boot_registers,--export=identity_buffer,--export=start,--export=sensor_clock,--export=aggregate_period_us \
  -Wl,--export=next_frame,--export=conversion_count,--export=collision_count,--export=decimation_count,--export=status_poll_count \
  -Wl,--export-memory -o "$1" twin/firmware.c firmware/acquisition.c \
  firmware/frame-protocol.c firmware/zephyr/controller.c firmware/zephyr/glue-policy.c firmware/zephyr/identity.c
