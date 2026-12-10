#!/usr/bin/env bash
# Run GVC1D on TestSeq1-3 and report bitrate, PSNR, MS-SSIM, LPIPS and DISTS (no HEVC/VVC).
# Optional environment: INPUT_DIR (default ../test), OUTPUT_DIR (default results/testseq-qp4),
# QPS (default "4"; e.g. "4 7"), FFMPEG (default ffmpeg).
set -euo pipefail
cd "$(dirname "$0")/.."
source_dir=${INPUT_DIR:-../test}
qps=${QPS:-4}
output=${OUTPUT_DIR:-results/testseq-qp${qps// /-}}
ffmpeg=${FFMPEG:-ffmpeg}
[[ ! -e "$output" ]] || { echo "Output directory already exists: $output" >&2; exit 1; }
manifest="$PWD/experiment/SHA256SUMS"
(cd "$source_dir" && sha256sum -c "$manifest")
read -ra qp_list <<< "$qps"
python evaluate_yuv.py --ffmpeg "$ffmpeg" --input-dir "$source_dir" --output-dir "$output/work" --qps "${qp_list[@]}"
mkdir "$output/reconstructions"
python - "$source_dir" "$output" <<'EOF'
import csv, shutil, sys
from pathlib import Path

source, output = Path(sys.argv[1]), Path(sys.argv[2])
with (source / "metadata.csv").open() as stream:
    meta = {row["sequence"]: row for row in csv.DictReader(stream)}
with (output / "work/summary.csv").open() as stream:
    rows = list(csv.DictReader(stream))
records = []
for row in rows:
    seq, qp, info = row["sequence"], row["qp"], meta[row["sequence"]]
    kbps = float(row["bpp"]) * int(info["width"]) * int(info["height"]) * float(row["fps"]) / 1000
    records.append(dict(sequence=seq, qp=qp, frames=row["frames"], bitrate_kbps=kbps, bpp=row["bpp"],
                        psnr=row["psnr"], msssim=row["msssim"], lpips=row["lpips"], dists=row["dists"]))
    shutil.copyfile(output / f"work/{seq}_GVC1D_qp{qp}_fp16/recon/0000_recon_video_0.mp4",
                    output / f"reconstructions/{seq}_GVC1D_QP{qp}.mp4")
with (output / "summary.csv").open("w", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(records[0]))
    writer.writeheader()
    writer.writerows(records)
print(f"Wrote {output / 'summary.csv'} and {len(records)} videos in {output / 'reconstructions'}")
EOF
