"""Encode and verify full-frame luminance detail as a separate H.264 stream."""

import argparse
import csv
import math
import subprocess
from contextlib import contextmanager, nullcontext
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


COLOR = "scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24"
FRAME_WIDTH = 1280
FRAME_HEIGHT = 720
TILE_SIZE = 64


@contextmanager
def reader(ffmpeg, inputs, filters=None, pixel_format="rgb24"):
    command = [ffmpeg, "-v", "error", "-nostdin", "-threads", "2", *inputs]
    if filters:
        command += ["-vf", filters]
    command += ["-threads", "2", "-pix_fmt", pixel_format, "-f", "rawvideo", "pipe:1"]
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        try:
            yield process.stdout
            if process.stdout.read(1) or process.wait():
                raise ValueError("Unexpected frame count or FFmpeg decode failure")
        finally:
            if process.poll() is None:
                process.kill()


@contextmanager
def writer(ffmpeg, dimensions, fps, codec_options, path, pixel_format):
    temporary = path.with_name(f"{path.stem}.pending{path.suffix}")
    command = [
        ffmpeg, "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pixel_format",
        pixel_format, "-video_size", dimensions, "-framerate", str(fps), "-i",
        "pipe:0", "-an", "-threads", "2", *codec_options, str(temporary),
    ]
    try:
        with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
            try:
                yield process.stdin
                process.stdin.close()
                if process.wait():
                    raise ValueError(f"FFmpeg encode failed for {path.name}")
            finally:
                if process.poll() is None:
                    process.kill()
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def get_frame(stream, channels):
    size = FRAME_WIDTH * FRAME_HEIGHT * channels
    data = stream.read(size)
    if len(data) != size:
        raise ValueError(f"Incomplete frame: expected {size} bytes, read {len(data)}")
    frame = np.frombuffer(data, dtype=np.uint8)
    if channels == 1:
        return frame.reshape(FRAME_HEIGHT, FRAME_WIDTH)
    return frame.reshape(FRAME_HEIGHT, FRAME_WIDTH, channels)


def luma(frame):
    rgb = frame.astype(np.int32)
    return ((54 * rgb[..., 0] + 183 * rgb[..., 1] + 19 * rgb[..., 2] + 128) >> 8).astype(np.int16)


def highpass(frame):
    """Subtract a separable 3×3 binomial blur using edge replication."""
    padded = np.pad(frame, ((0, 0), (1, 1)), mode="edge")
    horizontal = padded[:, :-2] + 2 * padded[:, 1:-1] + padded[:, 2:]
    padded = np.pad(horizontal, ((1, 1), (0, 0)), mode="edge")
    low = (padded[:-2] + 2 * padded[1:-1] + padded[2:] + 8) >> 4
    return frame - low


def source_readers(args):
    reference = [
        "-f", "rawvideo", "-pixel_format", "yuv420p", "-video_size", "1280x720",
        "-framerate", str(args.fps), "-i", str(args.reference),
    ]
    if args.baseline_kind == "demo":
        base = ["-i", str(args.baseline)]
        base_filters = f"crop=1280:720:0:0,{COLOR}"
    else:
        base = ["-framerate", str(args.fps), "-start_number", "0", "-i", str(args.baseline)]
        base_filters = None
    return reader(args.ffmpeg, reference, COLOR), reader(args.ffmpeg, base, base_filters)


def encode(args, crf, path, valid):
    reference, base = source_readers(args)
    options = ["-c:v", "libx264", "-preset", "fast", "-tune", "zerolatency",
               "-crf", str(crf), "-pix_fmt", "gray", "-f", "h264"]
    with reference as original, base as baseline, writer(
        args.ffmpeg, "1280x720", args.fps, options, path, "gray",
    ) as output:
        for _ in range(args.frames):
            target = highpass(luma(get_frame(original, 3)))
            estimate = highpass(luma(get_frame(baseline, 3)))
            delta = np.clip(target - estimate, -127, 127)
            delta[(np.abs(delta) <= 2) | ~valid] = 0
            output.write((delta + 128).astype(np.uint8).tobytes())


def compose(base, payload, valid):
    correction = payload.astype(np.int16) - 128
    correction[~valid] = 0
    return np.clip(base.astype(np.int16) + correction[..., None], 0, 255).astype(np.uint8)


def square(diff):
    return np.square(diff, dtype=np.int32)


def psnr(sse, count):
    return math.inf if not sse else 10 * math.log10(255 ** 2 * count / sse)


def preview(left, right):
    canvas = Image.new("RGB", (FRAME_WIDTH * 2, FRAME_HEIGHT))
    canvas.paste(Image.fromarray(left), (0, 0))
    canvas.paste(Image.fromarray(right), (FRAME_WIDTH, 0))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=30)
    for x, label in [(24, "GVC1D"), (FRAME_WIDTH + 24, "GVC1D + Texture")]:
        bounds = draw.textbbox((x, 24), label, font=font)
        draw.rectangle((x - 4, 22, bounds[2] + 5, bounds[3] + 4), fill="black")
        draw.text((x, 24), label, font=font, fill="white")
    return canvas.tobytes()


REGION_METRICS = (
    "selected_baseline_error_pct",
    "full_selected_reduction_pct",
    "adaptive_selected_reduction_pct",
    "full_elsewhere_reduction_pct",
    "adaptive_elsewhere_reduction_pct",
)


def verify(args, stream, valid, preview_path=None, frame_masks=None, comparison_stream=None):
    reference, base = source_readers(args)
    totals = np.zeros(4, dtype=np.float64)
    strong_totals = np.zeros(2, dtype=np.float64)
    strong_pixels = 0
    tiles = np.zeros((2, math.ceil(FRAME_HEIGHT / TILE_SIZE), math.ceil(FRAME_WIDTH / TILE_SIZE)))
    first_rows = np.arange(0, FRAME_HEIGHT, TILE_SIZE)
    first_cols = np.arange(0, FRAME_WIDTH, TILE_SIZE)
    options = ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
               "-c:v", "libx264", "-preset", "fast", "-crf", "15", "-colorspace",
               "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
               "-movflags", "+faststart"]
    video = writer(args.ffmpeg, "2560x720", args.fps, options, preview_path, "rgb24") if preview_path else nullcontext()
    comparison = (
        reader(args.ffmpeg, ["-i", str(comparison_stream)], pixel_format="gray")
        if comparison_stream else nullcontext()
    )
    region_error = np.zeros((3, 2), dtype=np.float64)
    with reference as original, base as baseline, reader(
        args.ffmpeg, ["-i", str(stream)], pixel_format="gray",
    ) as payload, video as display, comparison as compared:
        for index_frame in range(args.frames):
            target = get_frame(original, 3)
            before = get_frame(baseline, 3)
            active = valid if frame_masks is None else valid & frame_masks[index_frame]
            after = compose(before, get_frame(payload, 1), active)
            target_high = highpass(luma(target))
            strong = (np.abs(target_high) >= 8) & valid
            strong_pixels += np.count_nonzero(strong)
            region_masks = (active, valid & ~active)
            for index, image in enumerate((before, after)):
                rgb_error = square(image.astype(np.int16) - target)
                detail_error = square(highpass(luma(image)) - target_high)
                totals[index] += rgb_error[valid].sum()
                totals[2 + index] += detail_error[valid].sum()
                strong_totals[index] += detail_error[strong].sum()
                if compared:
                    for region, mask in enumerate(region_masks):
                        region_error[index, region] += detail_error[mask].sum()
                by_row = np.add.reduceat(np.where(valid, detail_error, 0), first_rows, axis=0)
                tiles[index] += np.add.reduceat(by_row, first_cols, axis=1)
            if compared:
                full_image = compose(before, get_frame(compared, 1), valid)
                full_error = square(highpass(luma(full_image)) - target_high)
                for region, mask in enumerate(region_masks):
                    region_error[2, region] += full_error[mask].sum()
            if display:
                display.write(preview(before, after))
    if not strong_pixels:
        raise ValueError("The reference contains no pixels above the detail threshold")
    pixels = np.count_nonzero(valid) * args.frames
    improved_tiles = np.count_nonzero(tiles[1] < tiles[0])
    worse_tiles = np.count_nonzero(tiles[1] > tiles[0])
    metrics = {
        "rgb_psnr_before": psnr(totals[0], 3 * pixels),
        "rgb_psnr_after": psnr(totals[1], 3 * pixels),
        "detail_psnr_before": psnr(totals[2], pixels),
        "detail_psnr_after": psnr(totals[3], pixels),
        "strong_detail_psnr_before": psnr(strong_totals[0], strong_pixels),
        "strong_detail_psnr_after": psnr(strong_totals[1], strong_pixels),
        "tiles_improved": improved_tiles,
        "tiles_worse": worse_tiles,
        "tiles_tied": tiles[0].size - improved_tiles - worse_tiles,
        "strong_detail_pixels": strong_pixels,
    }
    baseline_error, adaptive_error, full_error = region_error

    def reduction(actual, original):
        return 100 * (1 - actual / original) if original else ""

    if comparison_stream:
        values = (
            100 * baseline_error[0] / baseline_error.sum() if baseline_error.sum() else "",
            reduction(full_error[0], baseline_error[0]),
            reduction(adaptive_error[0], baseline_error[0]),
            reduction(full_error[1], baseline_error[1]),
            reduction(adaptive_error[1], baseline_error[1]),
        )
    else:
        values = ("",) * len(REGION_METRICS)
    return {**metrics, **dict(zip(REGION_METRICS, values))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, choices=["Mobcal", "ParkRun", "FourPeople"])
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--baseline", required=True, help="Numbered PNG pattern or original side-by-side MP4")
    parser.add_argument("--baseline-kind", choices=["png", "demo"], default="png")
    parser.add_argument("--fps", type=int, choices=[50, 60], required=True)
    parser.add_argument("--frames", type=int, default=120)
    parser.add_argument("--crf", type=int, nargs="+", default=[30, 38])
    parser.add_argument("--preview-crf", type=int)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    if args.frames <= 0 or any(not 0 <= value <= 51 for value in args.crf):
        parser.error("frames must be positive and CRF must be in 0..51")
    if args.preview_crf is not None and args.preview_crf not in args.crf:
        parser.error("preview CRF must be in the list of encoded CRF values")
    expected_size = FRAME_WIDTH * FRAME_HEIGHT * 3 // 2 * args.frames
    if args.reference.stat().st_size != expected_size:
        parser.error(f"reference must be 1280×720 I420 with exactly {args.frames} frames")
    args.output.mkdir(parents=True, exist_ok=True)
    valid = np.ones((FRAME_HEIGHT, FRAME_WIDTH), dtype=bool)
    if args.baseline_kind == "demo":
        valid[:72, :176] = False  # Remove the demo watermark and adjacent blur support.
    rows = []
    for crf in args.crf:
        stream = args.output / f"{args.name}_texture_crf{crf}.h264"
        encode(args, crf, stream, valid)
        playback = args.output / f"{args.name}_GVC1D_vs_Texture.mp4" if args.preview_crf == crf else None
        stats = verify(args, stream, valid, playback)
        size = stream.stat().st_size
        row = {"sequence": args.name, "baseline": args.baseline_kind, "crf": crf,
               "frames": args.frames, "fps": args.fps, "bytes": size,
               "extra_kbps": size * 8 * args.fps / args.frames / 1000,
               **stats}
        rows.append(row)
        print(row, flush=True)
    with (args.output / f"{args.name}.csv").open("w", newline="", encoding="utf-8") as file:
        csv_writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        csv_writer.writeheader()
        csv_writer.writerows(rows)


if __name__ == "__main__":
    main()
