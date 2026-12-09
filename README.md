# GVC1D、HEVC 與 VVC 實驗重現

課程 C 類專題。使用 Mobcal、ParkRun、FourPeople，每支 720p、120 幀。模型來自[原作者 GVC1D repo](https://github.com/GVC1D/GVC1D/tree/efdff79)，使用 [32×16 模型和 DLF 首幀權重](https://huggingface.co/jacob-zzh/GVC1D/tree/main/ckpts)。

- **QP 4** 對應簡報的三編碼器比較。[正式結果 CSV](experiment/class_c_qp4_summary.csv)
- **QP 7** 用於 GVC1D 實際位元流驗證及紋理補強。[位元流結果 CSV](experiment/summary.csv) · [補強重跑說明](potential_improvement/README.md)
- **簡報影片** [Mobcal／HEVC](demo/TestSeq1_GVC1D_vs_HEVC.mp4) · [ParkRun／VVC](demo/TestSeq2_GVC1D_vs_VVC.mp4) · [FourPeople／VVC](demo/TestSeq3_GVC1D_vs_VVC.mp4)

正式結果與展示影片取自[簡報資料 7e872a1](https://github.com/harry0816web/NYCU-VC-FinalProject-Slides/tree/7e872a1c504445910dbed6b231f47e71e10024ce/sources)。

## 環境與權重

硬體為 Linux x86-64、RTX 5090，使用 final_4 的 Python 3.11、PyTorch 2.11.0 和 CUDA 13.0 wheel。準備支援 CUDA 13 的 NVIDIA 驅動、Git、FFmpeg、g++ 和 conda。下列套件清單用於推論與評估。

```bash
git clone https://github.com/harry0816web/NYCU-Video-Compression-Final-Project.git GVC1D
cd GVC1D
conda create -n final_4 python=3.11 -y
conda activate final_4
python -m pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu130
python -m pip install -r experiment/requirements.txt
export LD_LIBRARY_PATH="$CONDA_PREFIX/lib/python3.11/site-packages/nvidia/cu13/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

hf download jacob-zzh/GVC1D --include 'ckpts/32x16/*' 'ckpts/I_frame/DLF.ckpt' --local-dir .
git clone https://github.com/microsoft/DCVC.git ../DCVC
git -C ../DCVC checkout cbdae87a5445114cdc7f48816da63ea80bdeac40
bash scripts/build_experiment_coders.sh ../DCVC
```

權重放在 `ckpts/`。第一次執行畫質評估會下載評估模型。熵編碼擴充會建置到 `ckpts/bitstream_extensions/`。

## 測試資料與 HM/VTM

將助教提供的資料夾解壓在 repo **旁邊**。Linux 上請保留大小寫及空格。依助教套件的說明編譯 HM 18.0 與 VTM 24.0 Release，把四支 Linux 執行檔複製或軟連結到圖中的 bin 名稱，並保留執行權限。助教提供的 cfg 和參考 RD CSV 放在原相對位置。

```text
工作目錄/
├── GVC1D/                          ← clone 的 repo，從這裡執行
│   ├── Exp.md
│   ├── ckpts/
│   └── experiment/metadata.csv
├── test/
│   ├── metadata.csv
│   ├── TestSeq1.yuv                ← Mobcal，50 fps
│   ├── TestSeq2.yuv                ← ParkRun，50 fps
│   └── TestSeq3.yuv                ← FourPeople，60 fps
└── Provided Codec/
    ├── HEVC Reference Encoders/
    │   ├── bin/{TAppEncoderStatic,TAppDecoderStatic}
    │   └── cfg/{encoder_lowdelay_main10.cfg,TestSeq1.cfg,TestSeq2.cfg,TestSeq3.cfg}
    ├── VVC Reference Encoders/
    │   ├── bin/{EncoderAppStatic,DecoderAppStatic}
    │   └── cfg/{encoder_lowdelay_vtm.cfg,TestSeq1.cfg,TestSeq2.cfg,TestSeq3.cfg}
    └── Reference RD Data/reference_rd_data.csv
```

建立 `../test/`，將三個 8-bit planar I420 檔案放進去，再複製規格表。每檔 165,888,000 bytes。需要從原始 Y4M 建立 YUV 時，從規格表的 `source_url` 取得檔案，擷取索引 10 到 129 的影格。下例為 Mobcal。

```bash
mkdir -p ../test
cp experiment/metadata.csv ../test/
# 已有上述三個 YUV 時，跳過這條轉檔指令
ffmpeg -i 720p50_mobcal_ter.y4m -vf 'trim=start_frame=10:end_frame=130' -frames:v 120 -pix_fmt yuv420p -f rawvideo ../test/TestSeq1.yuv
```

## 重跑簡報結果

從 repo 根目錄執行。

```bash
bash scripts/run_class_c.sh 4
```

腳本驗證三支課程 YUV，產生 GVC1D 重建及 QP 7 位元流，再用 QP 4 的估計碼率作為 HM/VTM 的比較目標。結果表和並排影片位於 `results/class_c_refined_qp4/`。程式會重用已完成的 GVC1D 輸出。若上次中斷，先將未完成的輸出目錄移開再執行。

## QP 7 短測與延伸實驗

先測三幀，檢查 GVC1D 的實際位元流能否寫出和解碼。這條指令使用權重、熵編碼擴充及 TestSeq1，輸出目錄須是新的。

```bash
python evaluate_bitstream.py --sequence TestSeq1 --frames 3 --output-dir results/smoke_qp7
```

要重跑完整的 QP 7 三編碼器比較，執行 `bash scripts/run_class_c.sh 7`，結果在 `results/class_c_refined/`。要重跑紋理補強，使用 [補強 README](potential_improvement/README.md) 的指令。補強可沿用主實驗產生的 QP 7 PNG。

[程式修改紀錄與位元流計算細節](Exp.md)
