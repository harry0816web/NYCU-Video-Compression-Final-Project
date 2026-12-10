"""Run GVC1D QP 7 on one 8-bit I420 YUV file and report bitrate, MS-SSIM and LPIPS."""
import argparse
import csv
from fractions import Fraction
import os
from pathlib import Path
import subprocess

QP = 7


def main():
    repo = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="8-bit I420 (yuv420p) raw file")
    parser.add_argument("--width", type=int, required=True)
    parser.add_argument("--height", type=int, required=True)
    parser.add_argument("--fps", required=True, help="Frame rate, e.g. 30 or 30000/1001")
    parser.add_argument("--output-dir", type=Path, required=True, help="New directory for results")
    parser.add_argument("--frames", type=int, help="Encode only the first N frames")
    parser.add_argument("--gpu", type=int, default=0)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()

    source = args.input.resolve()
    output = args.output_dir.resolve()
    width, height = args.width, args.height
    try:
        fps = Fraction(args.fps)
    except (ValueError, ZeroDivisionError):
        parser.error(f"Invalid --fps: {args.fps}")
    if fps <= 0:
        parser.error("--fps must be positive")
    if not source.is_file():
        parser.error(f"Input not found: {source}")
    if width % 2 or height % 2:
        parser.error("I420 input needs an even width and height")
    if min(width, height) <= 160:
        parser.error("MS-SSIM needs both width and height above 160 pixels")
    frame_size = width * height * 3 // 2
    size = source.stat().st_size
    if size == 0 or size % frame_size:
        parser.error(f"File size {size} is not a multiple of one {width}x{height} I420 frame "
                     f"({frame_size} bytes): check --width/--height and that the file is 8-bit yuv420p")
    total = size // frame_size
    frames = args.frames or total
    if not 1 <= frames <= total:
        parser.error(f"--frames must be between 1 and {total}")
    if output.exists():
        parser.error(f"Output directory already exists: {output}")

    os.chdir(repo)  # The official test resolves DLF's configuration from the repo root.
    os.environ.setdefault("TORCH_HOME", str(repo / "ckpts/torch"))
    import lpips
    import numpy as np
    import torch

    from evaluate_class_c import score
    from evaluate_yuv import read_clip
    from test import init_func, load_test_models, test

    name = source.stem
    # The row layout shared by read_clip and score; frames is the clip length scored.
    row = dict(sequence=name, file=source.name, width=str(width), height=str(height),
               fps_num=str(fps.numerator), fps_den=str(fps.denominator),
               pix_fmt="yuv420p", bit_depth="8", frames=str(total))
    output.mkdir(parents=True)
    print(f"{name}: {frames}/{total} frames, {width}x{height}, {float(fps):g} fps, QP {QP}", flush=True)

    init_func()
    model_options = {
        "base": "ckpts/32x16/config.yaml", "ckpt": "ckpts/32x16/pytorch_model.bin",
        "iframe_ckpt": "ckpts/I_frame/DLF.ckpt", "gpu": args.gpu, "use_fp16": True,
    }
    models = load_test_models(model_options)
    clip = read_clip(source.parent, row, frames, args.ffmpeg)
    test({
        **model_options,
        "dataset_loader": [clip], "dataset_name": name,
        "dataset_info": {"patch_size_h": height, "patch_size_w": width,
                         "scale_area": clip.shape[-2] * clip.shape[-1] / (width * height)},
        "fps": float(fps), "qps": [QP], "reset_interval": 32,
        "rate_gop_size": 8, "outdir": output / "work", "name_overwrite": "GVC1D",
    }, models=models)
    del clip, models
    torch.cuda.empty_cache()

    recon_dir = output / f"work/{name}_GVC1D_qp{QP}_fp16/recon"
    with np.load(recon_dir / "0000_metrics.npz") as metrics:
        bpp = metrics["bpp"].astype(np.float64)
    if bpp.shape != (frames,) or not np.isfinite(bpp).all():
        raise ValueError(f"Invalid bpp in {recon_dir}")

    # Score the saved 8-bit reconstruction against the source, as in the reported experiments.
    row["frames"] = str(frames)
    recon = recon_dir / "0000_recon_%03d.png"
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    lpips_model = lpips.LPIPS(net="alex").cpu().eval()
    per_frame = {}
    quality = score(lpips_model, source.parent, row, recon, "png", args.ffmpeg, per_frame)

    video = output / f"{name}_GVC1D_QP{QP}.mp4"
    subprocess.run([
        args.ffmpeg, "-v", "error", "-framerate", f"{fps.numerator}/{fps.denominator}",
        "-i", str(recon), "-frames:v", str(frames),
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-c:v", "libx264", "-preset", "fast", "-crf", "15",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart", str(video),
    ], check=True)

    kbps_per_bpp = width * height * float(fps) / 1000
    result = dict(sequence=name, width=width, height=height, fps=float(fps), frames=frames, qp=QP,
                  bpp=bpp.mean(), bitrate_kbps=bpp.mean() * kbps_per_bpp, **quality)
    with (output / "result.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(result))
        writer.writeheader()
        writer.writerow(result)
    with (output / "per_frame.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["frame", "type", "bpp", "bitrate_kbps", "msssim", "lpips"])
        for i in range(frames):
            writer.writerow([i, "I" if i == 0 else "P", bpp[i], bpp[i] * kbps_per_bpp,
                             per_frame["msssim"][i], per_frame["lpips"][i]])

    print(f"\nBitrate {result['bitrate_kbps']:.2f} kbps ({result['bpp']:.6f} bpp)")
    print(f"MS-SSIM {result['msssim']:.4f}   LPIPS {result['lpips']:.4f}")
    print(f"Video   {video}\nResults {output / 'result.csv'}")


if __name__ == "__main__":
    main()
