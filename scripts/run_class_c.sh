#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
gvc_qp=${1:-7}
case "$gvc_qp" in
    4) suffix=_qp4 ;;
    7) suffix= ;;
    *) echo "Usage: bash scripts/run_class_c.sh [4|7]" >&2; exit 2 ;;
esac
provided="results/class_c_provided${suffix}"
refined="results/class_c_refined${suffix}"
hm="../Provided Codec/HEVC Reference Encoders"
vtm="../Provided Codec/VVC Reference Encoders"
for app in "$hm/bin/TAppEncoderStatic" "$hm/bin/TAppDecoderStatic" "$vtm/bin/EncoderAppStatic" "$vtm/bin/DecoderAppStatic"; do
    [[ -x "$app" ]] || { echo "Missing executable: $app" >&2; exit 1; }
done
for cfg in "$hm/cfg/encoder_lowdelay_main10.cfg" "$vtm/cfg/encoder_lowdelay_vtm.cfg" \
    "$hm"/cfg/TestSeq{1,2,3}.cfg "$vtm"/cfg/TestSeq{1,2,3}.cfg \
    "../Provided Codec/Reference RD Data/reference_rd_data.csv"; do
    [[ -r "$cfg" ]] || { echo "Missing input: $cfg" >&2; exit 1; }
done
manifest="$PWD/experiment/SHA256SUMS"
(cd ../test && sha256sum -c "$manifest")
opts=(--hm "$hm/bin/TAppEncoderStatic" "$hm/bin/TAppDecoderStatic" "$hm/cfg/encoder_lowdelay_main10.cfg"
      --vtm "$vtm/bin/EncoderAppStatic" "$vtm/bin/DecoderAppStatic" "$vtm/cfg/encoder_lowdelay_vtm.cfg")
if [[ ! -d results/test_yuv_120frames ]]; then
    python evaluate_yuv.py --qps 0 2 4 7 --output-dir results/test_yuv_120frames
fi
if [[ ! -d results/qp7_actual ]]; then
    python evaluate_bitstream.py --output-dir results/qp7_actual
fi
python - <<'PY'
import csv
from pathlib import Path
root = Path("results/qp7_actual")
with (root / "summary.csv").open() as stream:
    rows = list(csv.DictReader(stream))
if {r["sequence"] for r in rows} != {"TestSeq1", "TestSeq2", "TestSeq3"} or any(
    int(r["verified_frames"]) != 120 or (root / (r["sequence"] + "_qp7.gvc")).stat().st_size != int(r["stream_bytes"])
    for r in rows
):
    raise SystemExit("Incomplete results/qp7_actual. Move it aside and rerun.")
PY
python evaluate_class_c.py "${opts[@]}" --gvc-qp "$gvc_qp" --output-dir "$provided"
python evaluate_class_c.py "${opts[@]}" --gvc-qp "$gvc_qp" --refine-from "$provided" --output-dir "$refined"
