# GVC1D 視訊壓縮實驗

本專案使用 GVC1D 壓縮 Mobcal、ParkRun 與 FourPeople 三支 720p 影片，比較 GVC1D QP 4、HEVC 與 VVC 的畫質，並以 GVC1D QP 7 評估紋理補強。每支影片各取 120 幀。每支 demo 左側為 GVC1D QP 4，右側為 VVC。[三支展示影片](demo/) · [GVC1D 重建影片](reconstructions/)

**模型**　GVC1D 32×16（32 個 token，每個 16 維），搭配 DLF 首幀編碼器。

**論文與程式版本**　*Generative Video Compression with One-Dimensional Latent Representation*，CVPR 2026。[論文專案](https://gvc1d.github.io/) · [官方程式碼，版本 efdff79](https://github.com/GVC1D/GVC1D/tree/efdff79)

## 安裝

以下指令從本專案根目錄執行。實驗環境為 Linux x86-64、RTX 5090、Python 3.11.14 與 CUDA 13.0 版 PyTorch。請準備支援 CUDA 13 的 NVIDIA 驅動、Conda 與 Git。第四節重現 HEVC／VVC 時另需 C++ 編譯器，CMake 已包含在 Python 套件中。

在 Ubuntu 或 Debian 上，請手動安裝 FFmpeg。實驗會用到 `drawtext`、`libx264` 和 `libx264rgb`。

```bash
sudo apt install ffmpeg
```

首次安裝時，建立並手動啟用 `gvc1d` 環境，再安裝 Python 套件。

```bash
conda create -n gvc1d python=3.11.14 pip -y
conda activate gvc1d
python -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu130
python -m pip install -r experiment/requirements.txt
```

環境已安裝時，每次開啟新的終端機，執行 `conda activate gvc1d` 即可開始使用。實驗腳本預設從 `PATH` 尋找 `ffmpeg`，也可以用 `FFMPEG` 指定執行檔。套件版本見 [實驗環境](experiment/requirements.txt)，原論文的套件清單見 [requirements.txt](requirements.txt)。

## 權重

| 用途 | 檔案 |
|---|---|
| GVC1D 後續幀 | `ckpts/32x16/config.yaml`、`ckpts/32x16/pytorch_model.bin` |
| DLF 首幀 | `ckpts/I_frame/DLF.ckpt`，設定檔隨附於 `modeling/dlf/codec_sq_fixbpp_for_test.yaml` |
| LPIPS | Torch Hub 的 `alexnet-owt-7be5be79.pth`，搭配 lpips 套件內的 `weights/v0.1/alex.pth` |
| DISTS | Torch Hub 的 `vgg16-397923af.pth`，搭配 DISTS_pytorch 安裝於 `$CONDA_PREFIX/weights.pt` 的權重 |

GVC1D 與 DLF 權重合計約 17.2 GB，兩個評估網路另需約 0.8 GB。下列指令將評估網路存入 `ckpts/torch/hub/checkpoints/`。[作者提供的模型權重](https://huggingface.co/jacob-zzh/GVC1D/tree/e3423d0780d43aa444ab0b0815aec8fcfd1831b1/ckpts)

```bash
hf download jacob-zzh/GVC1D --revision e3423d0780d43aa444ab0b0815aec8fcfd1831b1 \
  --include 'ckpts/32x16/config.yaml' 'ckpts/32x16/pytorch_model.bin' 'ckpts/I_frame/DLF.ckpt' --local-dir .
export TORCH_HOME="$PWD/ckpts/torch"
python -c 'from torchvision.models import AlexNet_Weights, VGG16_Weights; AlexNet_Weights.IMAGENET1K_V1.get_state_dict(check_hash=True); VGG16_Weights.IMAGENET1K_V1.get_state_dict(check_hash=True)'
```

## 測試影片

將三個課程 YUV 放在專案旁的 `../test/`，並執行 `cp experiment/metadata.csv ../test/`。三片均為 1280×720、8-bit I420，每檔 165,888,000 bytes。若從原始 Y4M 製作，請取從 0 起算的第 10 至 129 幀。[來源與影格規格](experiment/metadata.csv)

`run_testseq.sh`、`run_improvement.sh` 與 `run_exp.sh` 皆接受 `INPUT_DIR`、`OUTPUT_DIR` 和 `FFMPEG`，後兩者另接受 `RECON_DIR`。輸出目錄必須尚未存在，重跑時請將 `OUTPUT_DIR` 指向新的目錄。

## 一、三部 TestSeq 測試

```bash
bash scripts/run_testseq.sh
```

以 GVC1D QP 4 壓縮三部 TestSeq，不執行 HEVC／VVC。輸出位於 `results/testseq-qp4/`。可用 `QPS` 指定其他或多個 QP，例如 `QPS="4 7"`。

| 輸出 | 內容 |
|---|---|
| `summary.csv` | 每片每個 QP 的 bitrate（kbps）、bpp、PSNR、MS-SSIM、LPIPS、DISTS |
| `reconstructions/<序列>_GVC1D_QP<QP>.mp4` | 重建影片 |
| `work/` | 逐幀指標、重建影格及中間檔 |

Bitrate 的換算方式與第四節相同：bpp × 寬 × 高 × fps ÷ 1000。

## 二、單部影片 QP 7 測試

以 GVC1D QP 7 壓縮任一支 8-bit I420（yuv420p）YUV 影片，並計算 bitrate、MS-SSIM 和 LPIPS。YUV 沒有檔頭，因此須自行提供寬、高與 fps；總幀數由檔案大小推算。

```bash
bash scripts/run_single_inference.sh VIDEO.yuv WIDTH HEIGHT FPS [OUTPUT_DIR]
bash scripts/run_single_inference.sh ~/my_video.yuv 1280 720 30
```

`FPS` 可寫成 `30` 或 `30000/1001`。省略 `OUTPUT_DIR` 時，輸出至 `results/single-<檔名>-qp7/`。輸出目錄必須尚未存在。可選環境變數：`FRAMES` 只壓縮前 N 幀，可用於試跑；`GPU` 指定顯示卡，預設 0；`FFMPEG` 指定須支援 `libx264` 的 ffmpeg。

| 輸出 | 內容 |
|---|---|
| `<檔名>_GVC1D_QP7.mp4` | 重建影片，H.264 CRF 15，BT.709 |
| `result.csv` | 整片平均 bpp、bitrate（kbps）、MS-SSIM、LPIPS |
| `per_frame.csv` | 逐幀 bpp、bitrate、MS-SSIM、LPIPS |
| `work/` | 重建與原始 PNG 影格及中間檔 |

推論設定與第一節相同：第一幀使用 DLF，後續幀使用 GVC1D FP16，每 32 幀重置一次時序記憶。MS-SSIM 與 LPIPS（AlexNet）以 8-bit 重建影格對照原片計算，算法與第一節的 `summary.csv` 相同。Bitrate 由模型 entropy model 估算的 bpp 換算：bpp × 寬 × 高 × fps ÷ 1000，並未實際寫出 bitstream。整段影片會一次載入 GPU，若影片很長或解析度很高，請以 `FRAMES` 限制幀數。寬與高均須為大於 160 的偶數。

## 三、QP 7 紋理補強

```bash
bash scripts/run_improvement.sh
```

以 QP 7 重建為基準，先對三支影片比較全畫面與自動選區補強，再測試 FourPeople 海報的固定區域補丁。腳本優先使用 `results/test_yuv_120frames/` 的 QP 7 影格，首次產生的影格存入本輪輸出目錄的 `reconstruction/`。已有 QP 7 PNG 時，補強只需要 CPU、NumPy、Pillow 與 FFmpeg。[方法與結果](potential_improvement/README.md)

`results/improvement-qp7/adaptive_nano4.csv` 收錄三片的 24 組比較。`poster/sidecar.csv` 和 `poster/sidecar-poster.png` 分別列出海報區 PSNR 與同幀裁切對照。

## 四、重現 GVC1D、HEVC 與 VVC 實驗結果

此節重現提交的對照實驗，需要助教提供的 HM／VTM 參考編碼器，使用 `Provided Codec/` 內的 Low-Delay B 設定。HM 18.0 可使用隨附的建置腳本。VTM 24.0 在 Linux 以 Release 模式建置後，將 encoder 與 decoder 的路徑傳給主腳本。以下以 Bash 執行。

```bash
bash "Provided Codec/HEVC Reference Encoders/build_hm.sh"
git clone --depth 1 --branch VTM-24.0 https://vcgit.hhi.fraunhofer.de/jvet/VVCSoftware_VTM.git ../VTM-24.0
cmake -S ../VTM-24.0 -B ../VTM-24.0/build -DCMAKE_BUILD_TYPE=Release
cmake --build ../VTM-24.0/build --config Release --target EncoderApp DecoderApp -j4
export VTM_ENCODER="$(find "$PWD/../VTM-24.0/bin" -type f \( -name EncoderApp -o -name EncoderAppStatic \) -executable -print -quit)"
export VTM_DECODER="$(find "$PWD/../VTM-24.0/bin" -type f \( -name DecoderApp -o -name DecoderAppStatic \) -executable -print -quit)"
```

若已有編譯好的執行檔，可直接設定 `HM_ENCODER`、`HM_DECODER`、`VTM_ENCODER`、`VTM_DECODER`。預設路徑為 `Provided Codec/HEVC Reference Encoders/bin/{TAppEncoder,TAppDecoder}` 與 `Provided Codec/VVC Reference Encoders/bin/{EncoderAppStatic,DecoderAppStatic}`。

```bash
bash scripts/run_exp.sh
```

| 序列 | fps | GVC1D QP | HEVC QP | VVC QP | Demo |
|---|---:|---:|---|---:|---|
| TestSeq1 · Mobcal | 50 | 4 | 40，QPIncrementFrame=74 | 39 | [重建](reconstructions/TestSeq1_GVC1D_QP4.mp4) · [對照 VVC](demo/TestSeq1_GVC1D_vs_VVC.mp4) |
| TestSeq2 · ParkRun | 50 | 4 | 50 | 48 | [重建](reconstructions/TestSeq2_GVC1D_QP4.mp4) · [對照 VVC](demo/TestSeq2_GVC1D_vs_VVC.mp4) |
| TestSeq3 · FourPeople | 60 | 4 | 38，QPIncrementFrame=77 | 37 | [重建](reconstructions/TestSeq3_GVC1D_QP4.mp4) · [對照 VVC](demo/TestSeq3_GVC1D_vs_VVC.mp4) |

腳本依上表設定逐片編解碼，計算 bitrate（kbps）、MS-SSIM 和 LPIPS。輸出位於 `results/exp-qp4/`，包括 `summary.csv`、三支重建影片與三支並排影片。MS-SSIM 越高、LPIPS 越低，代表該指標下的重建越接近原片。[本次提交的實驗數據](experiment/summary.csv)

預設從 `results/test_yuv_120frames/` 讀取 QP 4 重建，首次執行時會建立此目錄並產生重建。若已有本次實驗的 HM／VTM 解碼結果，可用下列指令跳過編碼，直接重算畫質與產生影片。

```bash
REFERENCE_DIR=results/class_c_qp4/refined OUTPUT_DIR=results/qp4-rescore bash scripts/run_exp.sh
```

六次 HM／VTM 編碼預設同時執行，每次佔用一個 CPU 核心。可用 `WORKERS` 調整同時執行的數量，例如 `WORKERS=3 bash scripts/run_exp.sh`。
