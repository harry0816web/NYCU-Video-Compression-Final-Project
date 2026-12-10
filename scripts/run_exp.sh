#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source_dir=${INPUT_DIR:-../test}
recon=${RECON_DIR:-results/test_yuv_120frames}
output=${OUTPUT_DIR:-results/exp-qp4}
ffmpeg=${FFMPEG:-ffmpeg}
hm="Provided Codec/HEVC Reference Encoders"
vtm="Provided Codec/VVC Reference Encoders"
hm_enc=${HM_ENCODER:-"$hm/bin/TAppEncoder"}
hm_dec=${HM_DECODER:-"$hm/bin/TAppDecoder"}
vtm_enc=${VTM_ENCODER:-"$vtm/bin/EncoderAppStatic"}
vtm_dec=${VTM_DECODER:-"$vtm/bin/DecoderAppStatic"}
opts=()
if [[ -n "${REFERENCE_DIR:-}" ]]; then
    opts=(--reference-dir "$REFERENCE_DIR")
else
    for app in "$hm_enc" "$hm_dec" "$vtm_enc" "$vtm_dec"; do
        [[ -x "$app" ]] || { echo "Missing executable: $app" >&2; exit 1; }
    done
fi
manifest="$PWD/experiment/SHA256SUMS"
(cd "$source_dir" && sha256sum -c "$manifest")
if [[ ! -e "$recon" ]]; then
    python evaluate_yuv.py --ffmpeg "$ffmpeg" --input-dir "$source_dir" --output-dir "$recon" --qps 4
fi
python evaluate_class_c.py --input-dir "$source_dir" --recon-dir "$recon" --output-dir "$output" \
    --hm "$hm_enc" "$hm_dec" "$hm/cfg/encoder_lowdelay_main10.cfg" \
    --vtm "$vtm_enc" "$vtm_dec" "$vtm/cfg/encoder_lowdelay_vtm.cfg" --ffmpeg "$ffmpeg" --workers "${WORKERS:-6}" "${opts[@]}"
