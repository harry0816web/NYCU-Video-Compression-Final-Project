"""Measure a fixed poster ROI sidecar on the 120-frame FourPeople clip."""
import argparse
import csv
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

BOX = (112, 36, 404, 90)
WIDTH = BOX[2] - BOX[0]
HEIGHT = BOX[3] - BOX[1]
FRAMES = 120
FPS = 60
SAMPLES = (24, 48, 72, 96)


def read_roi(directory, pattern, offset):
    pixels = []
    for index in range(FRAMES):
        with Image.open(directory / pattern.format(index + offset)) as frame:
            if frame.size != (1280, 720):
                raise ValueError(f"Unexpected frame dimensions: {frame.size}")
            pixels.append(np.asarray(frame.convert("RGB").crop(BOX)))
    return np.stack(pixels)


def measure_psnr(decoded, original):
    mse = np.mean((decoded.astype(np.float32) - original) ** 2)
    return float(-10 * np.log10(mse / 255**2)) if mse else float("inf")


def encode_patch(ffmpeg, original, file, crf):
    subprocess.run([
        ffmpeg, "-v", "error", "-f", "rawvideo", "-pixel_format", "rgb24",
        "-video_size", f"{WIDTH}x{HEIGHT}", "-framerate", str(FPS),
        "-i", "pipe:0", "-an", "-c:v", "libx264rgb", "-threads", "2",
        "-preset", "medium", "-tune", "zerolatency", "-crf", str(crf),
        "-f", "h264", str(file),
    ], input=original.tobytes(), check=True)
    decoded = subprocess.check_output([
        ffmpeg, "-v", "error", "-i", str(file), "-f", "rawvideo",
        "-pix_fmt", "rgb24", "pipe:1",
    ])
    return np.frombuffer(decoded, dtype=np.uint8).reshape(original.shape)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", required=True, type=Path)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    original = read_roi(args.original, "im{:05d}.png", 1)
    baseline = read_roi(args.baseline, "0000_recon_{:03d}.png", 0)
    args.output.mkdir(parents=True, exist_ok=False)

    variants = {"Original": original, "QP 7": baseline}
    rows = [("baseline", 0, 0, measure_psnr(baseline, original))]
    for crf in (34, 28, 22):
        file = args.output / f"poster-crf{crf}.h264"
        patch = encode_patch(args.ffmpeg, original, file, crf)
        size = file.stat().st_size
        rows.append((f"crf{crf}", size, size * 8 * FPS / FRAMES / 1000,
                     measure_psnr(patch, original)))
        variants[f"ROI CRF {crf}"] = patch

    with (args.output / "sidecar.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("variant", "sidecar_bytes", "added_kbps", "poster_psnr_db"))
        writer.writerows(rows)

    row_height = HEIGHT + 20
    sheet = Image.new("RGB", (WIDTH * len(variants), row_height * len(SAMPLES)), "white")
    draw = ImageDraw.Draw(sheet)
    for col, (name, frames) in enumerate(variants.items()):
        for row, index in enumerate(SAMPLES):
            x, y = col * WIDTH, row * row_height
            draw.text((x + 3, y + 2), f"{name} | frame {index}", fill="black")
            sheet.paste(Image.fromarray(frames[index]), (x, y + 20))
    sheet.save(args.output / "sidecar-poster.png")

    for index in SAMPLES:
        with Image.open(args.baseline / f"0000_recon_{index:03d}.png") as frame:
            repaired = frame.convert("RGB")
        repaired.paste(Image.fromarray(variants["ROI CRF 34"][index]), BOX[:2])
        repaired.save(args.output / f"fourpeople-repaired-{index:03d}.png")


if __name__ == "__main__":
    main()
