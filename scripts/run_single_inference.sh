#!/usr/bin/env bash
# Run GVC1D QP 7 on one 8-bit I420 YUV file.
# Usage: bash scripts/run_single_inference.sh VIDEO.yuv WIDTH HEIGHT FPS [OUTPUT_DIR]
# Optional environment: FRAMES (first N frames only), GPU (default 0), FFMPEG (default ffmpeg).
set -euo pipefail
if [[ $# -lt 4 || $# -gt 5 ]]; then
    echo "Usage: bash $0 VIDEO.yuv WIDTH HEIGHT FPS [OUTPUT_DIR]" >&2
    echo "Example: bash $0 ~/my_video.yuv 1280 720 30 results/single-my_video" >&2
    exit 2
fi
input=$(realpath "$1")
[[ $# -eq 5 ]] && output=$(realpath -m "$5")
cd "$(dirname "$0")/.."
output=${output:-results/single-$(basename "${input%.*}")-qp7}
ffmpeg=${FFMPEG:-ffmpeg}
command -v "$ffmpeg" >/dev/null || { echo "ffmpeg not found: $ffmpeg" >&2; exit 1; }
[[ $("$ffmpeg" -hide_banner -encoders 2>/dev/null) =~ [[:space:]]libx264[[:space:]] ]] ||
    { echo "$ffmpeg lacks libx264; set FFMPEG to one that has it, e.g. FFMPEG=/usr/bin/ffmpeg" >&2; exit 1; }
opts=()
[[ -n "${FRAMES:-}" ]] && opts=(--frames "$FRAMES")
python evaluate_single.py --input "$input" --width "$2" --height "$3" --fps "$4" \
    --output-dir "$output" --gpu "${GPU:-0}" --ffmpeg "$ffmpeg" "${opts[@]}"
