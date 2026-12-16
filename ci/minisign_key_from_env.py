#!/usr/bin/env python3
"""Write the minisign secret key from $SIGNING_KEY to argv[1], whatever way it was pasted.

GitHub secrets are often pasted with Windows line endings, without the
"untrusted comment:" line, as one line, or with stray spaces. minisign then
fails with "base64 conversion failed". This finds the 158-byte secret key in
the text and writes a clean two-line key file.
"""
import base64
import binascii
import os
import re
import sys

text = os.environ.get("SIGNING_KEY", "")
found = None
kinds = []
for tok in re.findall(r"[A-Za-z0-9+/=]{40,}", text.replace("untrusted comment:", " ")):
    try:
        raw = base64.b64decode(tok, validate=True)
    except (binascii.Error, ValueError):
        continue
    kinds.append(len(raw))
    if len(raw) == 158 and raw[:2] == b"Ed":
        found = tok
if not found:
    hint = "that is the PUBLIC key (.pub); paste madz-update-SECRET.key instead" if 42 in kinds \
        else "paste the whole madz-update-SECRET.key file"
    print(f"::error::MADZ_UPDATE_SIGNING_KEY is not a minisign secret key: {hint}.", file=sys.stderr)
    sys.exit(1)
with open(sys.argv[1], "w") as f:
    f.write("untrusted comment: Madz OS update signing key\n" + found + "\n")
