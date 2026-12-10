"""Run the three-sequence QP 7 adaptive texture experiment on a compute node."""

import argparse
import csv
import hashlib
import os
import platform
import subprocess
import sys
from pathlib import Path


SEQUENCES = (
    ("TestSeq1", "Mobcal", 50, "1cb059e6c252f09d3762ff674d99025239cdc181fd207b29557c267ad2d993b7"),
    ("TestSeq2", "ParkRun", 50, "39627c76a54b482b2895ecc309e66d87a5c8798f588f9dbcc12df09cd27ba885"),
    ("TestSeq3", "FourPeople", 60, "d05d147a37a0a81f6bb1d33b233d0a320cf534f4ab866428abbdee3acf2553bd"),
)
FRAMES = 120


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gvc1d", type=Path, required=True, help="Team evaluation checkout with ckpts/")
    parser.add_argument("--input-dir", type=Path, required=True, help="Course YUVs and metadata.csv")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--recon-dir", type=Path, help="Reuse QP 7 output produced by evaluate_yuv.py")
    args = parser.parse_args()
    gvc = args.gvc1d.resolve()
    inputs = args.input_dir.resolve()
    output = args.output.resolve()
    project = Path(__file__).resolve().parent
    recon = (args.recon_dir or output / "reconstruction").resolve()
    output.mkdir(parents=True, exist_ok=False)

    for stem, _, _, checksum in SEQUENCES:
        with (inputs / f"{stem}.yuv").open("rb") as source:
            digest = hashlib.sha256()
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
            if digest.hexdigest() != checksum:
                raise ValueError(f"SHA-256 mismatch for {stem}")
    version = subprocess.check_output([args.ffmpeg, "-version"], text=True).splitlines()[0]
    provenance = {
        "host": platform.node(), "slurm_job": os.environ.get("SLURM_JOB_ID", ""),
        "python": platform.python_version(), "ffmpeg": version,
        "model_qp": "7", "frames_per_sequence": str(FRAMES),
    }
    (output / "environment.txt").write_text(
        "".join(f"{key}={value}\n" for key, value in provenance.items()), encoding="utf-8",
    )
    if args.recon_dir is None:
        subprocess.run(
            [sys.executable, str(gvc / "evaluate_yuv.py"), "--input-dir", str(inputs),
             "--output-dir", str(recon), "--frames", str(FRAMES), "--qps", "7", "--ffmpeg", args.ffmpeg],
            cwd=gvc, check=True,
        )
    rows = []
    for stem, name, fps, _ in SEQUENCES:
        recons = recon / f"{stem}_GVC1D_qp7_fp16" / "recon"
        frames = sorted(recons.glob("0000_recon_*.png"))
        expected = [f"0000_recon_{i:03d}.png" for i in range(FRAMES)]
        if [frame.name for frame in frames] != expected:
            raise ValueError(f"Expected {FRAMES} consecutive PNGs for {stem}")
        target = inputs / f"{stem}.yuv"
        baseline = recons / "0000_recon_%03d.png"
        clip_dir = output / name
        common = ["--reference", str(target), "--baseline", str(baseline),
                  "--baseline-kind", "png", "--fps", str(fps), "--frames", str(FRAMES),
                  "--ffmpeg", args.ffmpeg]
        full_dir = clip_dir / "full-frame"
        subprocess.run(
            [sys.executable, str(project / "texture_sidecar.py"), *common, "--name", name,
             "--output", str(full_dir), "--crf", "38", "30"], check=True,
        )
        for full_crf in (38, 30):
            result_dir = clip_dir / f"budget-crf{full_crf}"
            subprocess.run(
                [sys.executable, str(project / "adaptive_texture.py"), *common,
                 "--sequence", name, "--full-crf", str(full_crf), "--output", str(result_dir),
                 "--full-stream", str(full_dir / f"{name}_texture_crf{full_crf}.h264")],
                check=True,
            )
            with (result_dir / "adaptive.csv").open(newline="", encoding="utf-8") as stream:
                group = list(csv.DictReader(stream))
            if len(group) != 4 or {int(row["tiles_per_group"]) for row in group} != {24, 60, 120, 240}:
                raise ValueError(f"Incomplete results for {name} CRF {full_crf}")
            rows.extend(group)
    with (output / "adaptive_nano4.csv").open("w", newline="", encoding="utf-8") as stream:
        result = csv.DictWriter(stream, fieldnames=list(rows[0]))
        result.writeheader()
        result.writerows(rows)


if __name__ == "__main__":
    main()
