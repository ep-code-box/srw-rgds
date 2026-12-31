#!/bin/sh
# The 64-bit half of the bridge, started by the 32-bit half. Only this side gets the 64-bit lease shim.
LD_PRELOAD=/usr/lib/banana/banana-leaseshim.so exec "$(dirname "$0")/dcgl-server" "$@"
