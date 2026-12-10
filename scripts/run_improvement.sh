#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source_dir=${INPUT_DIR:-../test}
output=${OUTPUT_DIR:-results/improvement-qp7}
ffmpeg=${FFMPEG:-ffmpeg}
recon=${RECON_DIR:-results/test_yuv_120frames}
opts=()
if [[ -d "$recon/TestSeq1_GVC1D_qp7_fp16/recon" || -n "${RECON_DIR:-}" ]]; then
    opts=(--recon-dir "$recon")
else
    recon="$output/reconstruction"
fi
python potential_improvement/run_adaptive_suite.py --gvc1d . --input-dir "$source_dir" \
    --output "$output" --ffmpeg "$ffmpeg" "${opts[@]}"
originals=$(mktemp -d)
trap 'rm -rf -- "$originals"' EXIT
"$ffmpeg" -v error -nostdin -f rawvideo -pixel_format yuv420p -video_size 1280x720 \
    -framerate 60 -i "$source_dir/TestSeq3.yuv" -frames:v 120 \
    -vf 'scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24' "$originals/im%05d.png"
python potential_improvement/roi_sidecar.py --original "$originals" \
    --baseline "$recon/TestSeq3_GVC1D_qp7_fp16/recon" --ffmpeg "$ffmpeg" --output "$output/poster"
