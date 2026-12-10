"""Match HM/VTM bitrates to existing GVC1D reconstructions using the CPU."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from functools import partial
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import time


def run_logged(command, log):
    with log.open("w") as stream:
        print(shlex.join(map(str, command)), file=stream, flush=True)
        subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=True)


MAX_QP = {"HEVC": 51, "VVC": 63}


def closest_qp(rates, target, max_qp):
    best = min(rates, key=lambda qp: abs(rates[qp] - target))
    if abs(rates[best] / target - 1) <= 0.05:
        return None
    above = [qp for qp, rate in rates.items() if rate > target]
    below = [qp for qp, rate in rates.items() if rate < target]
    if above and below:
        low, high = max(above), min(below)
        if high - low <= 1:
            return None
        slope = math.log(rates[high] / rates[low]) / (high - low)
        predicted = low + math.log(target / rates[low]) / slope
        return min(high - 1, max(low + 1, round(predicted)))
    direction = 1 if above else -1
    extreme = max(rates) if above else min(rates)
    step = max(1, round(abs(math.log(rates[extreme] / target)) * 6 / math.log(2)))
    candidate = max(0, min(max_qp, extreme + direction * step))
    return candidate if candidate not in rates else None


def match(job, *, source, output):
    row, name, encoder, decoder, cfg, target, reference = job
    seq = row["sequence"]
    width, height, frames = (int(row[key]) for key in ("width", "height", "frames"))
    fps = int(row["fps_num"]) // int(row["fps_den"])
    folder = output / seq / name
    folder.mkdir(parents=True, exist_ok=True)
    rates = {
        int(stream.stem[2:]): stream.stat().st_size * 8 * fps / frames / 1000
        for stream in folder.glob("qp[0-9]*.bin")
        if stream.stem[2:].isdigit() and stream.is_file()
    }
    first, second = sorted(reference, key=lambda r: abs(math.log(float(r["bitrate_kbps"]) / target)))[:2]
    first_qp, second_qp = int(first["qp"]), int(second["qp"])
    first_rate, second_rate = float(first["bitrate_kbps"]), float(second["bitrate_kbps"])
    slope = math.log(second_rate / first_rate) / (second_qp - first_qp)
    max_qp = MAX_QP[name]
    qp = (closest_qp(rates, target, max_qp) if rates else
          max(0, min(max_qp, round(first_qp + math.log(target / first_rate) / slope))))
    while qp is not None:
        stream = folder / f"qp{qp}.bin"
        temporary = stream.with_suffix(".partial")
        if not stream.is_file():
            print(f"{seq} {name} QP {qp} encoding; target {target:.2f} kbps", flush=True)
            run_logged([
                encoder, "-c", cfg, "-c", cfg.parent / f"{seq}.cfg",
                "-i", source / row["file"], "-b", temporary, "-q", str(qp),
            ], folder / f"qp{qp}_encode.log")
            temporary.replace(stream)
        rates[qp] = stream.stat().st_size * 8 * fps / frames / 1000
        print(f"{seq} {name} QP {qp}: {rates[qp]:.2f} kbps", flush=True)
        qp = closest_qp(rates, target, max_qp)
    best = min(rates, key=lambda qp: abs(rates[qp] - target))
    decoded = folder / f"qp{best}_decoded.yuv"
    temporary = decoded.with_suffix(".partial")
    if not decoded.is_file():
        run_logged([
            decoder, "-b", folder / f"qp{best}.bin", "-o", temporary, "-d", "8",
        ], folder / f"qp{best}_decode.log")
        if temporary.stat().st_size != width * height * 3 // 2 * frames:
            raise ValueError(f"Unexpected decoded YUV size for {seq} {name}")
        temporary.replace(decoded)
    return dict(sequence=seq, codec=name, qp=best, bitrate_kbps=rates[best],
                bitrate_delta_pct=(rates[best] / target - 1) * 100, decoded=decoded,
                qp_increment_frame=None, trials=rates)


def refine(job, *, source, output, previous):
    row, name, encoder, decoder, cfg, target, _ = job
    seq = row["sequence"]
    frames = int(row["frames"])
    fps = int(row["fps_num"]) / int(row["fps_den"])
    prior = previous / seq / name
    folder = output / seq / name
    folder.mkdir(parents=True, exist_ok=True)
    # The original ParkRun VVC job is still working through its integer QPs.
    if (seq, name) == ("TestSeq2", "VVC"):
        deadline = time.monotonic() + 4 * 3600
        while not (previous / "matches.json").exists():
            if time.monotonic() >= deadline:
                raise TimeoutError("Waiting for the original ParkRun VVC result")
            time.sleep(15)

    candidates = {}

    def rate(path):
        return path.stat().st_size * 8 * fps / frames / 1000

    for path in prior.glob("qp*.bin"):
        candidates[(int(path.stem[2:]), None)] = (rate(path), path)

    def encode(qp, switch=None):
        key = qp, switch
        if key in candidates:
            return candidates[key][0]
        tag = f"qp{qp}" if switch is None else f"qp{qp}_increment_{switch:03d}"
        stream = folder / f"{tag}.bin"
        options = [] if switch is None else [f"--QPIncrementFrame={switch}"]
        if not stream.exists():
            tmp = stream.with_suffix(".partial")
            print(f"{seq} {name} testing {tag}; target {target:.2f} kbps", flush=True)
            run_logged([
                encoder, "-c", cfg, "-c", cfg.parent / f"{seq}.cfg",
                "-i", source / row["file"], "-b", tmp, "-q", str(qp), *options,
            ], folder / f"{tag}_encode.log")
            tmp.replace(stream)
        candidates[key] = (rate(stream), stream)
        print(f"{seq} {name} {tag}: {rate(stream):.2f} kbps", flush=True)
        return candidates[key][0]

    def closest():
        return min(candidates, key=lambda key: abs(candidates[key][0] - target))

    best_qp, _ = closest()
    best_rate = candidates[closest()][0]
    if abs(best_rate / target - 1) > 0.01:
        neighbor = best_qp + (1 if best_rate > target else -1)
        if 0 <= neighbor <= MAX_QP[name]:
            encode(neighbor)
            low_qp = min(best_qp, neighbor)
            lower = encode(low_qp + 1)
            upper = encode(low_qp)
            if lower < target < upper:
                # Use the integer-QP logs to weight the estimate by frame cost.
                frame_bits = []
                for qp in (low_qp, low_qp + 1):
                    path = candidates[(qp, None)][1]
                    log = path.with_name(path.stem + "_encode.log").read_text()
                    bits = dict((int(poc), int(bits)) for poc, bits in
                                re.findall(r"POC\s+(\d+).*?\s(\d+) bits", log))
                    frame_bits.append(bits)
                predicted = {
                    cut: (sum(frame_bits[0].get(i, 0) for i in range(cut)) +
                          sum(frame_bits[1].get(i, 0) for i in range(cut, frames))) * fps / frames / 1000
                    for cut in range(1, frames)
                }
                points = {0: lower, frames: upper}
                for _ in range(3):
                    first = max(p for p, value in points.items() if value < target)
                    last = min(p for p, value in points.items() if value > target)
                    choices = [p for p in range(first + 1, last) if p not in points]
                    if not choices or abs(candidates[closest()][0] / target - 1) <= 0.01:
                        break
                    if len(points) == 2 and all(len(bits) == frames for bits in frame_bits):
                        cut = min(choices, key=lambda p: abs(predicted[p] - target))
                    else:
                        guess = first + (last - first) * (target - points[first]) / (points[last] - points[first])
                        cut = min(choices, key=lambda p: abs(p - guess))
                    points[cut] = encode(low_qp, cut)

    qp, switch = closest()
    bitrate, stream = candidates[(qp, switch)]
    decoded = folder / f"{stream.stem}_decoded.yuv"
    expected_bytes = int(row["width"]) * int(row["height"]) * 3 // 2 * frames
    if not decoded.exists():
        tmp = decoded.with_suffix(".partial")
        run_logged([decoder, "-b", stream, "-o", tmp, "-d", "8"],
                   folder / f"{stream.stem}_decode.log")
        if tmp.stat().st_size != expected_bytes:
            raise ValueError(f"Unexpected decoded YUV size for {seq} {name}")
        tmp.replace(decoded)
    return dict(sequence=seq, codec=name, qp=qp, bitrate_kbps=bitrate,
                bitrate_delta_pct=(bitrate / target - 1) * 100,
                qp_increment_frame=switch, decoded=decoded,
                trials={path.stem: value for value, path in candidates.values()})


def rgb_command(path, row, kind):
    fps = f'{row["fps_num"]}/{row["fps_den"]}'
    if kind == "png":
        return ["-framerate", fps, "-i", str(path)]
    size = f'{row["width"]}x{row["height"]}'
    return ["-f", "rawvideo", "-pixel_format", "yuv420p", "-video_size", size,
            "-framerate", fps, "-i", str(path)]


def demo(output, row, recon_pattern, baseline):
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
        "ffmpeg", "-v", "error", "-y", *rgb_command(recon_pattern, row, "png"),
        *rgb_command(baseline["decoded"], row, "yuv"), "-filter_complex_threads", "1",
        "-filter_complex", filtergraph,
        "-frames:v", row["frames"], "-c:v", "libx264", "-preset", "fast", "-crf", "15",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart", path,
    ], path.with_suffix(".log"))


def score(lpips_model, source, row, candidate, kind):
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
        for path, fmt in ((source / row["file"], "yuv"), (candidate, kind)):
            args = ["ffmpeg", "-v", "error", "-threads", "1", "-filter_threads", "1",
                    *rgb_command(path, row, fmt)]
            if fmt == "yuv":
                args += ["-vf", "scale=in_color_matrix=bt709:in_range=tv:out_range=pc"]
            args += ["-pix_fmt", "rgb24", "-threads", "1", "-f", "rawvideo", "pipe:1"]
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
    return {key: sum(values) / len(values) for key, values in stats.items()}


def main():
    repo = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hm", nargs=3, type=Path, required=True, metavar=("ENC", "DEC", "CFG"))
    parser.add_argument("--vtm", nargs=3, type=Path, required=True, metavar=("ENC", "DEC", "CFG"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--gvc-qp", type=int, default=7)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--refine-from", type=Path, help="Reuse an earlier integer-QP run")
    parser.add_argument("--match-only", action="store_true", help="Stop after writing matches.json")
    args = parser.parse_args()
    source = repo.parent / "test"
    gvc = repo / "results/test_yuv_120frames"
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with (source / "metadata.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    with (gvc / "summary.csv").open() as stream:
        bpp = {r["sequence"]: float(r["bpp"]) for r in csv.DictReader(stream)
               if int(r["qp"]) == args.gvc_qp}
    targets = {r["sequence"]: bpp[r["sequence"]] * int(r["width"]) * int(r["height"])
               * int(r["fps_num"]) / int(r["fps_den"]) / 1000 for r in rows}
    reference_path = repo.parent / "Provided Codec/Reference RD Data/reference_rd_data.csv"
    with reference_path.open() as stream:
        references = list(csv.DictReader(stream))
    jobs = [(r, codec, *(p.resolve() for p in paths), targets[r["sequence"]],
             [ref for ref in references if ref["sequence"] == r["sequence"] and ref["codec"] == codec])
            for r in rows for codec, paths in (("HEVC", args.hm), ("VVC", args.vtm))]
    task = partial(match, source=source, output=output)
    if args.refine_from:
        task = partial(refine, source=source, output=output, previous=args.refine_from.resolve())
    with ThreadPoolExecutor(args.workers) as pool:
        matches = list(pool.map(task, jobs))
    (output / "matches.json").write_text(json.dumps(matches, default=str, indent=2))
    if args.match_only:
        return

    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ.setdefault("TORCH_HOME", str(repo / "ckpts/torch"))
    import lpips
    import torch

    torch.set_num_threads(min(4, os.cpu_count() or 1))
    lpips_model = lpips.LPIPS(net="alex").cpu().eval()
    records = []
    for row in rows:
        seq = row["sequence"]
        options = [m for m in matches if m["sequence"] == seq]
        recon = gvc / f"{seq}_GVC1D_qp{args.gvc_qp}_fp16/recon/0000_recon_%03d.png"
        demo(output, row, recon, min(options, key=lambda m: abs(m["bitrate_delta_pct"])))
        for item in [dict(sequence=seq, codec="GVC1D", qp=args.gvc_qp,
                          bitrate_kbps=targets[seq], bitrate_delta_pct=0,
                          qp_increment_frame=None, decoded=recon),
                     *options]:
            print(f"Scoring {seq} {item['codec']} on CPU", flush=True)
            record = {k: v for k, v in item.items() if k not in ("trials", "decoded")}
            record["bitrate_type"] = "estimated" if item["codec"] == "GVC1D" else "bitstream"
            record.update(score(lpips_model, source, row, item["decoded"],
                                "png" if item["codec"] == "GVC1D" else "yuv"))
            records.append(record)
        with (output / "summary.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)


if __name__ == "__main__":
    main()
