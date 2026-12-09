"""Compare grouped texture-tile selection against an existing full-frame side stream."""

import argparse
import csv
import math
import struct
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from texture_sidecar import (
    FRAME_HEIGHT, FRAME_WIDTH, TILE_SIZE, get_frame, highpass, luma,
    source_readers, square, verify, writer,
)


GROUP = 8
GRID_ROWS = math.ceil(FRAME_HEIGHT / TILE_SIZE)
GRID_COLS = math.ceil(FRAME_WIDTH / TILE_SIZE)
HEADER = struct.Struct("<4sHB")


def measure_residuals(args, valid):
    differences = np.empty((args.frames, FRAME_HEIGHT, FRAME_WIDTH), dtype=np.int8)
    scores = np.zeros((math.ceil(args.frames / GROUP), GRID_ROWS * GRID_COLS), dtype=np.int64)
    rows = np.arange(0, FRAME_HEIGHT, TILE_SIZE)
    cols = np.arange(0, FRAME_WIDTH, TILE_SIZE)
    reference, base = source_readers(args)
    with reference as original, base as baseline:
        for i, residual in enumerate(differences):
            target = highpass(luma(get_frame(original, 3)))
            delta = target - highpass(luma(get_frame(baseline, 3)))
            delta[(np.abs(delta) <= 2) | ~valid] = 0
            residual[:] = np.clip(delta, -127, 127)
            error = np.where(np.abs(target) >= 8, square(delta), 0)
            by_row = np.add.reduceat(error, rows, axis=0)
            scores[i // GROUP] += np.add.reduceat(by_row, cols, axis=1).ravel()
    return differences, scores


def write_selection(path, scores, frame_count, keep):
    order = np.argsort(-scores, axis=1, kind="stable")[:, :keep]
    selected = np.zeros_like(scores, dtype=bool)
    np.put_along_axis(selected, order, True, axis=1)
    data = np.packbits(selected, axis=1)
    path.write_bytes(HEADER.pack(b"TX01", frame_count, GROUP) + data.tobytes())


def read_selection(path, expected_frames):
    data = path.read_bytes()
    magic, frames, group_size = HEADER.unpack_from(data)
    if magic != b"TX01" or frames != expected_frames or group_size != GROUP:
        raise ValueError("Unexpected tile map header")
    groups = math.ceil(frames / group_size)
    packed = np.frombuffer(data[HEADER.size:], dtype=np.uint8).reshape(groups, -1)
    if packed.shape[1] != math.ceil(GRID_ROWS * GRID_COLS / 8):
        raise ValueError("Unexpected tile map length")
    tiles = np.unpackbits(packed, axis=1, count=GRID_ROWS * GRID_COLS)
    tiles = tiles.reshape(groups, GRID_ROWS, GRID_COLS)
    masks = tiles.repeat(TILE_SIZE, axis=1).repeat(TILE_SIZE, axis=2)
    return masks[:, :FRAME_HEIGHT, :FRAME_WIDTH].astype(bool)


def encode_candidate(args, residuals, masks, keep, crf):
    stream = args.output / f"tiles-{keep}-crf-{crf}.h264"
    options = ["-c:v", "libx264", "-preset", "fast", "-tune", "zerolatency",
               "-crf", str(crf), "-pix_fmt", "gray", "-f", "h264"]
    with writer(args.ffmpeg, "1280x720", args.fps, options, stream, "gray") as output:
        for i, delta in enumerate(residuals):
            pixels = np.where(masks[i // GROUP], delta, 0).astype(np.uint8)
            output.write((pixels + np.uint8(128)).tobytes())
    return stream


def tune(args, residuals, scores, keep, target):
    selection = args.output / f"tiles-{keep}.bin"
    write_selection(selection, scores, args.frames, keep)
    masks = read_selection(selection, args.frames)
    overhead = selection.stat().st_size
    candidates = {}
    low, high = 24, 45
    while low <= high:
        crf = (low + high) // 2
        stream = encode_candidate(args, residuals, masks, keep, crf)
        size = stream.stat().st_size + overhead
        candidates[crf] = stream, size
        if size > target:
            low = crf + 1
        else:
            high = crf - 1
        if abs(size - target) / target <= 0.015:
            break
    passed = [crf for crf, (_, size) in candidates.items() if size <= target]
    exceeded = [crf for crf, (_, size) in candidates.items() if size > target]
    if passed and exceeded:
        upper = min(passed, key=lambda crf: target - candidates[crf][1])
        lower = min(exceeded, key=lambda crf: candidates[crf][1] - target)
        for _ in range(4):
            if lower >= upper or target - candidates[upper][1] <= target * 0.01:
                break
            crf = round((lower + upper) / 2, 3)
            stream = encode_candidate(args, residuals, masks, keep, crf)
            size = stream.stat().st_size + overhead
            candidates[crf] = stream, size
            if size > target:
                lower = crf
            else:
                upper = crf
    # Compare a tested stream within budget when one exists.
    under = [crf for crf, (_, size) in candidates.items() if size <= target]
    pool = under or list(candidates)
    chosen = min(pool, key=lambda crf: abs(candidates[crf][1] - target))
    stream, size = candidates[chosen]
    print(f"{keep} tiles: CRF {chosen}, {size} bytes including map", flush=True)
    return keep, chosen, stream, selection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--sequence", choices=["Mobcal", "ParkRun", "FourPeople"], default="ParkRun")
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--baseline-kind", choices=["demo", "png"], default="demo")
    parser.add_argument("--full-stream", type=Path, required=True)
    parser.add_argument("--full-crf", type=float, default=38)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--fps", type=int, default=50)
    parser.add_argument("--frames", type=int, default=120)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    valid = np.ones((FRAME_HEIGHT, FRAME_WIDTH), dtype=bool)
    if args.baseline_kind == "demo":
        valid[:72, :176] = False
    target = args.full_stream.stat().st_size
    residuals, scores = measure_residuals(args, valid)
    with ThreadPoolExecutor(max_workers=3) as workers:
        tasks = [workers.submit(tune, args, residuals, scores, count, target) for count in (24, 60, 120)]
        variants = [task.result() for task in tasks]
    variants.insert(0, (GRID_ROWS * GRID_COLS, args.full_crf, args.full_stream, None))
    rows = []
    for keep, crf, stream, selection in variants:
        masks = None
        if selection:
            group_masks = read_selection(selection, args.frames)
            masks = np.broadcast_to(
                group_masks[:, None], (len(group_masks), GROUP, FRAME_HEIGHT, FRAME_WIDTH),
            ).reshape(-1, FRAME_HEIGHT, FRAME_WIDTH)[:args.frames]
        scores = verify(args, stream, valid, frame_masks=masks,
                        comparison_stream=args.full_stream if selection else None)
        overhead = selection.stat().st_size if selection else 0
        size = stream.stat().st_size + overhead
        row = {"sequence": args.sequence, "full_crf": args.full_crf, "baseline": args.baseline_kind,
               "frames": args.frames, "fps": args.fps, "tiles_per_group": keep, "crf": crf,
               "video_bytes": stream.stat().st_size,
               "map_bytes": overhead, "total_bytes": size,
               "extra_kbps": size * 8 * args.fps / args.frames / 1000, **scores}
        rows.append(row)
        print(row, flush=True)
    with (args.output / "adaptive.csv").open("w", newline="", encoding="utf-8") as file:
        table = csv.DictWriter(file, fieldnames=list(rows[0]))
        table.writeheader()
        table.writerows(rows)


if __name__ == "__main__":
    main()
