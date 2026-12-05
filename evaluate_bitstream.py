"""Measure the complete GVC1D 32x16 FP16 stream and verify every decoded frame."""
import argparse
import csv
import hashlib
import os
from pathlib import Path
import struct
import sys

import numpy as np
import torch
import torch.nn.functional as F

from evaluate_yuv import init_func, load_test_models, read_clip, round_up_to_256


REPO = Path(__file__).resolve().parent
HEADER = struct.Struct(">4sHHIIIB")  # magic/profile, width, height, fps N/D, frames, QP
LENGTH = struct.Struct(">I")
FEATURE_HW = struct.Struct(">HH")
PROFILE = b"G1D1"  # DLF, GVC1D 32x16 FP16, 256px patches, reset 32, GOP 8
ADAPTER = [0, 1, 0, 2, 0, 2, 0, 2]


def codebook_latent(codec, ids, grid):
    quant = codec.hybrid_codec.quantize
    z = quant.get_codebook_entry(ids)
    if quant.use_l2_norm:
        z = F.normalize(z, dim=-1)
    return z.reshape(grid[0] * grid[1], 1, -1, z.shape[-1]).permute(0, 3, 1, 2).contiguous()


def image_from_latents(codec, z, h, grid):
    tokens, features = codec.hybrid_codec.decode(z, h, grid)
    latent, _ = codec.decode_to_latent(tokens, features)
    return (codec.decode_to_image(latent).clamp_(-1, 1) + 1) / 2


def encode_first(codec, frame):
    hybrid = codec.hybrid_codec
    z, h, grid = hybrid.encoder(frame, hybrid.latent_tokens)
    z_forward, info = hybrid.quantize(z)
    ids = info["min_encoding_indices"].reshape(-1)
    if hybrid.quantize.embedding.num_embeddings != 4096 or ids.numel() % 2:
        raise ValueError("Expected pairs of 12-bit codebook indices")
    pairs = ids.cpu().numpy().reshape(-1, 2)
    a, b = pairs.T
    packed = np.stack((a >> 4, (a << 4) | (b >> 8), b), axis=1).astype("u1").tobytes()
    features = hybrid.quantize_feat.compress(h, 0)
    h_forward, stats = hybrid.quantize_feat(h, frame.shape[-2:], 0)
    h_dec = hybrid.quantize_feat.decompress(features, h.shape, 0)
    if not torch.equal(h_forward, h_dec):
        raise ValueError("DLF feature stream does not reproduce the quantized features")
    z_dec = codebook_latent(codec, ids, grid)
    image = image_from_latents(codec, z_dec, h_dec, grid)
    reference = image_from_latents(codec, z_forward, h_forward, grid)
    error = (reference - image).abs().max().item()
    payload = FEATURE_HW.pack(*h.shape[-2:]) + packed + features
    bits = ids.numel() * 12 + stats["bpp"].item() * frame.shape[-2] * frame.shape[-1]
    return image, payload, bits, error


def decode_first(codec, payload, grid):
    hybrid = codec.hybrid_codec
    height, width = FEATURE_HW.unpack_from(payload)
    count = grid[0] * grid[1] * hybrid.num_latent_tokens
    end = FEATURE_HW.size + count * 3 // 2
    packed = np.frombuffer(payload[FEATURE_HW.size:end], np.uint8).reshape(-1, 3).astype(np.int64)
    a, mid, b = packed.T
    ids = np.stack((a * 16 + (mid >> 4), (mid & 15) * 256 + b), axis=1).reshape(-1)
    z = codebook_latent(codec, torch.from_numpy(ids).to(hybrid.latent_tokens.device), grid)
    shape = (1, hybrid.quantize_feat.enc_q.shape[1], height, width)
    h = hybrid.quantize_feat.decompress(payload[end:], shape, 0)
    return image_from_latents(codec, z, h, grid)


def initial_state(frame):
    return dict(ref_frame=frame.half(), ref_feature=None, long_term_mem=None)


def adapter(state, index):
    if index % 32 == 1:
        state.update(ref_feature=None, long_term_mem=None)
    return ADAPTER[index % len(ADAPTER)]


def digest(frame):
    return hashlib.sha256(frame.contiguous().cpu().numpy().tobytes()).digest()


def encode(path, clip, row, qp, model, codec):
    width, height, fps_n, fps_d = (int(row[k]) for k in ("width", "height", "fps_num", "fps_den"))
    expected = []
    bits = 0.
    area = clip.shape[-1] * clip.shape[-2]
    with path.open("xb") as out:
        out.write(HEADER.pack(PROFILE, width, height, fps_n, fps_d, clip.shape[1], qp))
        for index in range(clip.shape[1]):
            frame = clip[:, index].to("cuda", dtype=torch.float16)
            if index == 0:
                image, payload, bits, error = encode_first(codec, frame.float())
                state = initial_state(image)
            else:
                result = model.forward_one_frame(frame, state, [qp], adapter(state, index),
                                                 write_bitstream=True)
                state = result["dpb"]
                image = state["ref_frame"]
                payload = result["bitstream"]
                bits += result["bpp"].item() * area
            expected.append(digest(image))
            out.write(LENGTH.pack(len(payload)))
            out.write(payload)
    return expected, bits, error


def decoded_frames(path, model, codec):
    with path.open("rb") as stream:
        magic, width, height, fps_n, fps_d, frames, qp = HEADER.unpack(stream.read(HEADER.size))
        if magic != PROFILE or min(width, height, fps_n, fps_d, frames) < 1 or qp >= 8:
            raise ValueError("Invalid stream header")
        grid = (round_up_to_256(height) // 256, round_up_to_256(width) // 256)
        for index in range(frames):
            length, = LENGTH.unpack(stream.read(LENGTH.size))
            payload = stream.read(length)
            if len(payload) != length or not payload:
                raise ValueError(f"Incomplete payload at frame {index}")
            if index == 0:
                image = decode_first(codec, payload, grid)
                state = initial_state(image)
            else:
                state = model.decompress_frame(payload, state, qp, adapter(state, index), grid)
                image = state["ref_frame"]
            yield image
        if stream.read(1):
            raise ValueError("Unexpected trailing bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--frames", type=int)
    parser.add_argument("--sequence")
    args = parser.parse_args()
    output = args.output_dir.resolve()
    os.chdir(REPO)
    sys.path.insert(0, str(REPO / "ckpts/bitstream_extensions"))
    os.environ.setdefault("TORCH_HOME", str(REPO / "ckpts/torch"))
    source = REPO.parent / "test"
    with (source / "metadata.csv").open() as f:
        rows = [r for r in csv.DictReader(f) if args.sequence in (None, r["sequence"])]
    if not rows or any(args.frames is not None and not 1 <= args.frames <= int(r["frames"]) for r in rows):
        parser.error("Invalid selection")
    init_func()
    model, codec, _ = load_test_models(dict(base="ckpts/32x16/config.yaml",
        ckpt="ckpts/32x16/pytorch_model.bin", iframe_ckpt="ckpts/I_frame/DLF.ckpt", gpu=0),
        with_metrics=False)
    codec.hybrid_codec.quantize_feat.update(force=True)
    model.codec_model.update(force=True)
    output.mkdir(exist_ok=False, parents=True)
    with (output / "summary.csv").open("x", newline="") as f:
        for row in rows:
            frames = args.frames or int(row["frames"])
            name = row["sequence"]
            path = output / f"{name}_qp7.gvc"
            partial = path.with_suffix(".partial")
            clip = read_clip(source, row, frames)
            expected, bits, error = encode(partial, clip, row, 7, model, codec)
            del clip
            for i, (frame, ref) in enumerate(zip(decoded_frames(partial, model, codec), expected, strict=True)):
                if digest(frame) != ref:
                    raise ValueError(f"{name} frame {i} differs from encoder reconstruction")
            partial.rename(path)
            seconds = frames * int(row["fps_den"]) / int(row["fps_num"])
            size = path.stat().st_size
            actual, estimate = size * 8 / seconds / 1000, bits / seconds / 1000
            record = dict(sequence=name, qp=7, frames=frames, seconds=seconds, stream_bytes=size,
                          actual_kbps=actual, estimated_kbps=estimate, delta_kbps=actual-estimate,
                          delta_pct=100*(actual/estimate-1), verified_frames=len(expected),
                          iframe_forward_max_abs_error=error)
            if f.tell() == 0:
                writer = csv.DictWriter(f, fieldnames=list(record))
                writer.writeheader()
            writer.writerow(record)
            f.flush()
            print(record, flush=True)


if __name__ == "__main__":
    main()
