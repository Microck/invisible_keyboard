#!/usr/bin/env bash
# Build in a Crabbox. The output is scratch, outside the repository.
set -eu
cd "$(dirname "$0")/../.."
exec "${CC:-cc}" -std=c11 -O3 -fno-builtin -I. \
  training/hardware-sweep/controller.c twin/firmware.c firmware/acquisition.c \
  firmware/frame-protocol.c firmware/zephyr/controller.c firmware/zephyr/glue-policy.c \
  firmware/zephyr/identity.c -lm -o "${1:?supply an absolute private executable path}"
