#!/bin/sh
# Join the Madz OS ISO parts back into one file and verify it.
# Usage: put this script next to the downloaded parts and run:  sh join-iso.sh
set -e
cd "$(dirname "$0")"
first=$(ls madz-os-*-amd64.iso.part-* 2>/dev/null | head -1)
[ -n "$first" ] || { echo "No madz-os-*-amd64.iso.part-* files here."; exit 1; }
iso=${first%.part-*}
echo "Joining parts into $iso ..."
cat "$iso".part-* > "$iso"
if [ -f SHA256SUMS ]; then
  echo "Verifying checksum ..."
  if command -v sha256sum >/dev/null; then
    grep " $iso\$" SHA256SUMS | sha256sum -c -
  else
    want=$(grep " $iso\$" SHA256SUMS | cut -d' ' -f1)
    got=$(shasum -a 256 "$iso" | cut -d' ' -f1)
    if [ "$want" = "$got" ]; then echo "$iso: OK"; else echo "$iso: CHECKSUM MISMATCH"; exit 1; fi
  fi
fi
echo "Done: $iso"
