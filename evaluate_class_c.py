"""Compare GVC1D QP 4 with HM and VTM Low-Delay B."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import math
import os
from pathlib import Path
import shlex
import shutil
import subprocess


# HEVC QP, optional HM QPIncrementFrame, VVC QP.
SETTINGS = {
    "TestSeq1": (40, 74, 39),
    "TestSeq2": (50, None, 48),
    "TestSeq3": (38, 77, 37),
}


def run_logged(command, log):
    with log.open("w") as stream:
        print(shlex.join(map(str, command)), file=stream, flush=True)
        subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=True)


def reference_codec(row, source, output, name, tools, qp, switch):
    seq = row["sequence"]
    encoder, decoder, cfg = tools
    folder = output / seq / name
    folder.mkdir(parents=True)
    stream, decoded = folder / "video.bin", folder / "decoded.yuv"
    command = [encoder, "-c", cfg, "-c", cfg.parent / f"{seq}.cfg",
               "-i", source / row["file"], "-b", stream, "-o", os.devnull, "-q", str(qp)]
    if switch is not None:
        command.append(f"--QPIncrementFrame={switch}")
    run_logged(command, folder / "encode.log")
    run_logged([decoder, "-b", stream, "-o", decoded, "-d", "8"], folder / "decode.log")
    fps = int(row["fps_num"]) / int(row["fps_den"])
    return decoded, stream.stat().st_size * 8 * fps / int(row["frames"]) / 1000


def rgb_command(path, row, kind):
    fps = f'{row["fps_num"]}/{row["fps_den"]}'
    if kind == "png":
        return ["-framerate", fps, "-i", str(path)]
    size = f'{row["width"]}x{row["height"]}'
    return ["-f", "rawvideo", "-pixel_format", "yuv420p", "-video_size", size,
            "-framerate", fps, "-i", str(path)]


def saved_reference(root, seq, name, qp, switch):
    with (root / "summary.csv").open() as stream:
        rows = [r for r in csv.DictReader(stream) if r["sequence"] == seq]
    if not any(r["codec"] == "GVC1D" and r["qp"] == "4" for r in rows):
        raise ValueError(f"Expected a QP 4 comparison for {seq} in {root}")
    increment = "" if switch is None else str(switch)
    for row in rows:
        if (row["codec"], row["qp"], row["qp_increment_frame"]) == (name, str(qp), increment):
            tag = f"qp{qp}" if switch is None else f"qp{qp}_increment_{switch:03d}"
            return root / seq / name / f"{tag}_decoded.yuv", float(row["bitrate_kbps"])
    raise ValueError(f"Missing {seq} {name} QP {qp} in {root}")


def demo(output, row, recon_pattern, baseline, ffmpeg):
    matrix = "scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24"
    filtergraph = (
        "[0:v]format=rgb24,drawtext=text=GVC1D:x=24:y=24:fontsize=32:"
        "fontcolor=white:box=1:boxcolor=black@0.75[left];"
        f"[1:v]{matrix},drawtext=text={baseline['codec']}:x=24:y=24:fontsize=32:"
        "fontcolor=white:box=1:boxcolor=black@0.75[right];"
        "[left][right]hstack=inputs=2,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
    )
    path = output / f"{row['sequence']}_GVC1D_vs_{baseline['codec']}.mp4"
    run_logged([
        ffmpeg, "-v", "error", "-y", *rgb_command(recon_pattern, row, "png"),
        *rgb_command(baseline["decoded"], row, "yuv"), "-filter_complex_threads", "1",
        "-filter_complex", filtergraph,
        "-frames:v", row["frames"], "-c:v", "libx264", "-preset", "fast", "-crf", "15",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart", path,
    ], path.with_suffix(".log"))


def score(lpips_model, source, row, candidate, kind, ffmpeg, per_frame=None):
    # Read the same full-range BT.709 RGB reference for every codec.
    from contextlib import ExitStack

    import numpy as np
    import torch
    from pytorch_msssim import ms_ssim

    frame_bytes = int(row["width"]) * int(row["height"]) * 3
    shape = (int(row["height"]), int(row["width"]), 3)
    stats = {"msssim": [], "lpips": []}
    with ExitStack() as stack, torch.no_grad():
        processes = []
        for path, fmt, limit in ((source / row["file"], "yuv", ["-frames:v", row["frames"]]),
                                 (candidate, kind, [])):
            args = [ffmpeg, "-v", "error", "-threads", "1", "-filter_threads", "1",
                    *rgb_command(path, row, fmt)]
            if fmt == "yuv":
                args += ["-vf", "scale=in_color_matrix=bt709:in_range=tv:out_range=pc"]
            # Score a leading clip of the source; the candidate must match it exactly.
            args += [*limit, "-pix_fmt", "rgb24", "-threads", "1", "-f", "rawvideo", "pipe:1"]
            proc = stack.enter_context(subprocess.Popen(args, stdout=subprocess.PIPE))
            # Stop producers if evaluation raises before the pipes are consumed.
            stack.callback(lambda p: p.kill() if p.poll() is None else None, proc)
            processes.append(proc)
        for _ in range(int(row["frames"])):
            frames = []
            for proc in processes:
                data = proc.stdout.read(frame_bytes)
                if len(data) != frame_bytes:
                    raise ValueError(f"Incomplete RGB stream for {candidate}")
                rgb = np.frombuffer(data, dtype=np.uint8).reshape(shape).copy()
                frames.append(torch.from_numpy(rgb).permute(2, 0, 1).unsqueeze(0).float() / 255)
            values = {
                "msssim": ms_ssim(*frames, data_range=1., size_average=False),
                "lpips": lpips_model(*frames, normalize=True),
            }
            for key in stats:
                value = values[key].item()
                if not math.isfinite(value):
                    raise ValueError(f"Non-finite {key} for {candidate}")
                stats[key].append(value)
        for proc in processes:
            if proc.stdout.read(1) or proc.wait() != 0:
                raise ValueError(f"Incorrect RGB stream length for {candidate}")
    if per_frame is not None:
        per_frame.update(stats)
    return {key: sum(values) / len(values) for key, values in stats.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hm", nargs=3, type=Path, required=True, metavar=("ENC", "DEC", "CFG"))
    parser.add_argument("--vtm", nargs=3, type=Path, required=True, metavar=("ENC", "DEC", "CFG"))
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--recon-dir", type=Path, required=True)
    parser.add_argument("--reference-dir", type=Path, help="Existing QP 4 refined results")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--workers", type=int, default=6,
                        help="HM/VTM encodes to run at once (each uses one CPU core)")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    source, gvc, output = args.input_dir, args.recon_dir, args.output_dir
    with (source / "metadata.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    if sorted(row["sequence"] for row in rows) != sorted(SETTINGS):
        parser.error("metadata.csv must describe TestSeq1, TestSeq2 and TestSeq3")
    with (gvc / "summary.csv").open() as stream:
        recons = {r["sequence"]: r for r in csv.DictReader(stream) if int(r["qp"]) == 4}
    for row in rows:
        seq = row["sequence"]
        if seq not in recons or int(recons[seq]["frames"]) != int(row["frames"]):
            parser.error(f"Incomplete QP 4 reconstruction for {seq} in {gvc}")
    os.environ.setdefault("TORCH_HOME", str(Path(__file__).resolve().parent / "ckpts/torch"))
    import lpips
    import torch

    output.mkdir(parents=True, exist_ok=False)
    (output / "demo").mkdir()
    (output / "reconstructions").mkdir()
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    model = lpips.LPIPS(net="alex").cpu().eval()
    records = []
    coded, pool = {}, None
    if not args.reference_dir:
        # HM and VTM are single-threaded CPU programs: encode in parallel, score in order afterwards.
        pool = ThreadPoolExecutor(max_workers=args.workers)
        for row in rows:
            hm_qp, increment, vtm_qp = SETTINGS[row["sequence"]]
            for name, paths, qp, switch in (("HEVC", args.hm, hm_qp, increment), ("VVC", args.vtm, vtm_qp, None)):
                coded[row["sequence"], name] = pool.submit(
                    reference_codec, row, source, output, name, paths, qp, switch)
        print(f"Encoding {len(coded)} HM/VTM runs with {args.workers} workers", flush=True)
    try:
        _score_all(args, rows, gvc, recons, source, output, model, records, coded)
    finally:
        if pool:
            pool.shutdown(cancel_futures=True)
    with (output / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def _score_all(args, rows, gvc, recons, source, output, model, records, coded):
    for row in rows:
        seq = row["sequence"]
        folder = gvc / f"{seq}_GVC1D_qp4_fp16/recon"
        recon = folder / "0000_recon_%03d.png"
        shutil.copyfile(folder / "0000_recon_video_0.mp4", output / "reconstructions" / f"{seq}_GVC1D_QP4.mp4")
        fps = int(row["fps_num"]) / int(row["fps_den"])
        kbps = float(recons[seq]["bpp"]) * int(row["width"]) * int(row["height"]) * fps / 1000
        records.append(dict(sequence=seq, codec="GVC1D", qp=4, bitrate_kbps=kbps,
                            **score(model, source, row, recon, "png", args.ffmpeg)))
        hm_qp, increment, vtm_qp = SETTINGS[seq]
        for name, paths, qp, switch in (("HEVC", args.hm, hm_qp, increment),
                                        ("VVC", args.vtm, vtm_qp, None)):
            print(f"{seq} {name} QP {qp}", flush=True)
            if args.reference_dir:
                decoded, kbps = saved_reference(args.reference_dir, seq, name, qp, switch)
            else:
                decoded, kbps = coded[(seq, name)].result()
            records.append(dict(sequence=seq, codec=name, qp=qp, bitrate_kbps=kbps,
                                **score(model, source, row, decoded, "yuv", args.ffmpeg)))
            if name == "VVC":
                demo(output / "demo", row, recon, dict(codec=name, decoded=decoded), args.ffmpeg)


if __name__ == "__main__":
    main()
