#!/usr/bin/env bash
set -euo pipefail
umask 077
ROOT=/opt/lukmi-ai/data
TMP=$(mktemp -d "$ROOT/face-assets.XXXXXX")
trap 'rm -rf "$TMP"' EXIT
BASE=https://cdn.jsdelivr.net/gh/justadudewhohacks/face-api.js@0.22.2
curl -fLsS --connect-timeout 10 --max-time 90 "$BASE/dist/face-api.min.js" -o "$TMP/face-api.min.js"
for f in tiny_face_detector_model-weights_manifest.json tiny_face_detector_model-shard1 face_landmark_68_tiny_model-weights_manifest.json face_landmark_68_tiny_model-shard1 face_recognition_model-weights_manifest.json face_recognition_model-shard1 face_recognition_model-shard2; do
  curl -fLsS --connect-timeout 10 --max-time 90 "$BASE/weights/$f" -o "$TMP/$f"
done
python3 - "$TMP" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
for f in p.iterdir():
    assert f.stat().st_size>100
    if f.suffix==".json":
        for group in json.loads(f.read_text()):
            for shard in group["paths"]:
                assert (p/shard).is_file()
assert (p/"face-api.min.js").stat().st_size>100000
PY
mkdir -p "$ROOT/face-assets"
cp "$TMP"/* "$ROOT/face-assets/"
echo "MODELOS FACIALES INSTALADOS"
