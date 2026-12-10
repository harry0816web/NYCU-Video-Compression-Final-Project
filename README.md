# GVC1D Video Compression Experiments

We compress three 720p test sequences (Mobcal, ParkRun, FourPeople; 120 frames each) with GVC1D, compare GVC1D QP 4 against HEVC and VVC, and evaluate a texture enhancement on top of GVC1D QP 7. [Demo videos (GVC1D left, VVC right)](demo/) · [GVC1D reconstructions](reconstructions/)

- **Model:** GVC1D 32×16 with the DLF I-frame codec
- **Paper:** *Generative Video Compression with One-Dimensional Latent Representation*, CVPR 2026 ([project page](https://gvc1d.github.io/), [official code](https://github.com/GVC1D/GVC1D/tree/efdff79))

## Setup

Tested on Linux x86-64 with an RTX 5090, Python 3.11.14 and PyTorch for CUDA 13.0. Run all commands from the repository root.

```bash
sudo apt install ffmpeg            # needs libx264 and drawtext

conda create -n gvc1d python=3.11.14 pip -y
conda activate gvc1d
python -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu130
python -m pip install -r experiment/requirements.txt
```

Download the model weights (about 17 GB) and the LPIPS/DISTS backbones:

```bash
hf download jacob-zzh/GVC1D --revision e3423d0780d43aa444ab0b0815aec8fcfd1831b1 \
  --include 'ckpts/32x16/config.yaml' 'ckpts/32x16/pytorch_model.bin' 'ckpts/I_frame/DLF.ckpt' --local-dir .
export TORCH_HOME="$PWD/ckpts/torch"
python -c 'from torchvision.models import AlexNet_Weights, VGG16_Weights; AlexNet_Weights.IMAGENET1K_V1.get_state_dict(check_hash=True); VGG16_Weights.IMAGENET1K_V1.get_state_dict(check_hash=True)'
```

Put the three course YUV files (1280×720, 8-bit I420) in `../test/`, then copy the metadata:

```bash
cp experiment/metadata.csv ../test/
```

Every script writes to a new output directory and refuses to overwrite one. Set `OUTPUT_DIR` to rerun.

## 1. GVC1D on the three test sequences

```bash
bash scripts/run_testseq.sh
```

This runs GVC1D QP 4 only, without HEVC/VVC. Output goes to `results/testseq-qp4/`: `summary.csv` (bitrate, PSNR, MS-SSIM, LPIPS, DISTS) and `reconstructions/*.mp4`. Use `QPS="4 7"` to run other QPs.

## 2. GVC1D QP 7 on any video

```bash
bash scripts/run_single_inference.sh VIDEO.yuv WIDTH HEIGHT FPS [OUTPUT_DIR]
# e.g. bash scripts/run_single_inference.sh ~/my_video.yuv 1280 720 30
```

The input must be 8-bit I420. Output goes to `results/single-<name>-qp7/`: the reconstructed video, `result.csv` and `per_frame.csv`. Use `FRAMES=N` to encode only the first N frames.

## 3. QP 7 texture enhancement

```bash
bash scripts/run_improvement.sh
```

Output goes to `results/improvement-qp7/`. See [potential_improvement/README.md](potential_improvement/README.md) for the method and results.

## 4. Reproduce GVC1D vs. HEVC vs. VVC

This needs the provided HM/VTM reference encoders and a C++ compiler. Build them first:

```bash
bash "Provided Codec/HEVC Reference Encoders/build_hm.sh"
git clone --depth 1 --branch VTM-24.0 https://vcgit.hhi.fraunhofer.de/jvet/VVCSoftware_VTM.git ../VTM-24.0
cmake -S ../VTM-24.0 -B ../VTM-24.0/build -DCMAKE_BUILD_TYPE=Release
cmake --build ../VTM-24.0/build --target EncoderApp DecoderApp -j
export VTM_ENCODER="$(find "$PWD/../VTM-24.0/bin" -type f -name 'EncoderApp*' -executable -print -quit)"
export VTM_DECODER="$(find "$PWD/../VTM-24.0/bin" -type f -name 'DecoderApp*' -executable -print -quit)"
```

Then run:

```bash
bash scripts/run_exp.sh
```

| Sequence | fps | GVC1D QP | HEVC QP | VVC QP |
|---|---:|---:|---|---:|
| TestSeq1 · Mobcal | 50 | 4 | 40, QPIncrementFrame=74 | 39 |
| TestSeq2 · ParkRun | 50 | 4 | 50 | 48 |
| TestSeq3 · FourPeople | 60 | 4 | 38, QPIncrementFrame=77 | 37 |

The QPs above are chosen so that HEVC and VVC match GVC1D's bitrate. Output goes to `results/exp-qp4/`: `summary.csv`, reconstructions and side-by-side demos. The six HM/VTM encodes run in parallel; set `WORKERS` to change how many run at once. Our submitted numbers are in [experiment/summary.csv](experiment/summary.csv).
