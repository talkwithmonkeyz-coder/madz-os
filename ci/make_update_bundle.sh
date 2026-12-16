#!/bin/bash
# Build and sign the Madz Update bundle that installed PCs download.
#   ci/make_update_bundle.sh <stable|rolling> <ref> <secret-key-file> [outdir]
# Writes <outdir>/madz-update.tar.gz and madz-update.tar.gz.minisig.
# The signed trusted comment pins repo, channel, ref, commit and version, so
# updater.py can refuse a bundle that is passed off as something it isn't.
set -euo pipefail
CHANNEL=$1 REF=$2 KEY=$3 OUT=${4:-dist}
REPO=${GITHUB_REPOSITORY:-talkwithmonkeyz-coder/madz-os}
COMMIT=$(git rev-parse HEAD)
case "$CHANNEL" in
  stable)  VERSION=${REF#[vV]} ;;
  rolling) VERSION=$(sed -n 's/.*VERSION_ID="\?\([^"]*\)"\?.*/\1/p' config/hooks/live/0100-madz-branding.hook.chroot | head -1) ;;
  *) echo "channel must be stable or rolling" >&2; exit 2 ;;
esac
mkdir -p "$OUT"
git archive --format=tar.gz --prefix=madz-os/ -o "$OUT/madz-update.tar.gz" HEAD config/includes.chroot config/package-lists
minisign -S -s "$KEY" -m "$OUT/madz-update.tar.gz" \
  -c "Madz OS update $REF" \
  -t "madz-update repo=$REPO channel=$CHANNEL ref=$REF commit=$COMMIT version=$VERSION"
# Never publish something the shipped public key can't verify.
minisign -V -q -p config/includes.chroot/usr/share/madz/keys/madz-update.pub -m "$OUT/madz-update.tar.gz"
ls -l "$OUT"/madz-update.tar.gz*
tail -2 "$OUT/madz-update.tar.gz.minisig" | head -1
