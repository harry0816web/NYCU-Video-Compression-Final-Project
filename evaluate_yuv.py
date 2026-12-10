"""Evaluate the I420 sequences listed in metadata.csv using GVC1D's test loop."""
import argparse
import csv
import os
from pathlib import Path
import subprocess

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F

from test import init_func, load_test_models, round_up_to_256, test


def read_clip(source, row, frames, ffmpeg="ffmpeg"):
    width, height = int(row["width"]), int(row["height"])
    path = source / row["file"]
    if row["pix_fmt"] != "yuv420p" or int(row["bit_depth"]) != 8:
        raise ValueError(f"Expected 8-bit I420 input for {path}")
    if path.stat().st_size != width * height * 3 // 2 * int(row["frames"]):
        raise ValueError(f"Unexpected raw video length for {path}")
    raw = subprocess.check_output([
        ffmpeg, "-v", "error", "-f", "rawvideo", "-pixel_format", "yuv420p",
        "-video_size", f"{width}x{height}", "-i", str(path), "-frames:v", str(frames),
        "-vf", "scale=in_color_matrix=bt709:in_range=tv:out_range=pc",
        "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
    ])
    rgb = np.frombuffer(raw, dtype=np.uint8).reshape(frames, height, width, 3).copy()
    clip = torch.from_numpy(rgb).permute(0, 3, 1, 2)
    padded = F.pad(clip, (0, round_up_to_256(width) - width,
                          0, round_up_to_256(height) - height), mode="replicate")
    return padded.float().div_(255).unsqueeze(0)


def main():
    repo = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=repo.parent / "test")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--output-dir", type=Path, required=True, help="New run directory")
    parser.add_argument("--sequence", help="Select a single sequence from metadata.csv")
    parser.add_argument("--frames", type=int, help="Limit frames for a smoke test")
    parser.add_argument("--qps", type=int, nargs="+", default=[0, 2, 4, 7])
    args = parser.parse_args()
    source, output = args.input_dir.resolve(), args.output_dir.resolve()
    os.chdir(repo)  # The official test resolves DLF's configuration from the repo root.
    with (source / "metadata.csv").open() as stream:
        rows = [row for row in csv.DictReader(stream)
                if args.sequence is None or row["sequence"] == args.sequence]
    if not rows:
        parser.error("No matching sequences in metadata.csv")
    if args.frames is not None and any(not 1 <= args.frames <= int(r["frames"]) for r in rows):
        parser.error("--frames must be within the length of every selected sequence")
    if len(set(args.qps)) != len(args.qps) or any(qp not in range(8) for qp in args.qps):
        parser.error("--qps must contain distinct values from 0 through 7")
    output.mkdir(parents=True, exist_ok=False)
    init_func()
    os.environ.setdefault("TORCH_HOME", str(repo / "ckpts/torch"))
    model_options = {
        "base": "ckpts/32x16/config.yaml", "ckpt": "ckpts/32x16/pytorch_model.bin",
        "iframe_ckpt": "ckpts/I_frame/DLF.ckpt", "gpu": 0, "use_fp16": True,
    }
    models = load_test_models(model_options)
    results = []
    for row in rows:
        name = row["sequence"]
        width, height = int(row["width"]), int(row["height"])
        fps = int(row["fps_num"]) / int(row["fps_den"])
        frames = args.frames or int(row["frames"])
        print(f"{name}: {frames} frames, {width}x{height}, {fps:g} fps", flush=True)
        clip = read_clip(source, row, frames, args.ffmpeg)
        test({
            **model_options,
            "dataset_loader": [clip], "dataset_name": name,
            "dataset_info": {"patch_size_h": height, "patch_size_w": width,
                             "scale_area": clip.shape[-2] * clip.shape[-1] / (width * height)},
            "fps": fps, "qps": args.qps, "reset_interval": 32,
            "rate_gop_size": 8, "outdir": output, "name_overwrite": "GVC1D",
        }, models=models)
        del clip
        for qp in args.qps:
            metric_path = output / f"{name}_GVC1D_qp{qp}_fp16/recon/0000_metrics.npz"
            record = dict(sequence=name, qp=qp, frames=frames, fps=fps)
            with np.load(metric_path) as metrics:
                for key in ("bpp", "psnr", "msssim", "lpips", "dists"):
                    values = metrics[key]
                    if values.shape != (frames,) or not np.isfinite(values).all():
                        raise ValueError(f"Invalid {key} in {metric_path}")
                    record[key] = values.mean(dtype=np.float64)
            results.append(record)
        pd.DataFrame(results).to_csv(output / "summary.csv", index=False)


if __name__ == "__main__":
    main()
