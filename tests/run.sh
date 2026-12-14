#!/bin/bash
# Static checks + unit tests that run anywhere (no ISO build needed).
set -euo pipefail
cd "$(dirname "$0")/.."
R=config/includes.chroot
echo "== python syntax"
python3 -m py_compile $R/usr/lib/madz/*.py $R/usr/local/bin/madz $R/usr/local/bin/jarvis
echo "== shellcheck"
shellcheck -S warning auto/* build.sh tests/run.sh cloud/start.sh cloud/deploy.sh config/hooks/live/*.hook.chroot config/hooks/live/*.hook.binary \
  $R/usr/local/bin/madz-update $R/usr/local/bin/madz-firstboot $R/usr/local/bin/madz-warm $R/usr/local/bin/madz-persist $R/etc/profile.d/madz.sh
echo "== unit tests"
python3 tests/test_madz.py
echo "ALL GOOD"
