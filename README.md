# GVC1D、HEVC 與 VVC 實驗重現

本專案用三支 720p 影片各 120 幀測試 GVC1D。QP 7 的實際碼率由完整位元流計算，三支按片長加權為 **447.06 kbps**，同次推論的熵估計為 **442.79 kbps**。以下指令從 clone 下來的 repo 根目錄執行。

## 助教重現與繳交入口

| 項目 | 檔案與執行方式 |
|---|---|
| 正式 C 類三編碼器比較 | [QP 4 九組結果](experiment/class_c_qp4_summary.csv)包含三支影片各自的碼率、MS-SSIM 與 LPIPS。先依下方設定好環境及資料，再執行 `bash scripts/run_class_c.sh 4`。HM/VTM 對齊 GVC1D QP 4 的估計碼率，比較表及程式生成的並排影片會寫到 `results/class_c_refined_qp4/`。 |
| 簡報使用的三支重建對照影片 | [Mobcal：GVC1D vs HEVC](demo/TestSeq1_GVC1D_vs_HEVC.mp4)、[ParkRun：GVC1D vs VVC](demo/TestSeq2_GVC1D_vs_VVC.mp4)、[FourPeople：GVC1D vs VVC](demo/TestSeq3_GVC1D_vs_VVC.mp4)。三支都是左邊 GVC1D、右邊參考編碼器。 |
| GVC1D 實際位元流驗證 | [QP 7 完整位元流的實測紀錄](experiment/summary.csv)與下方的位元流說明。此處比較同次 GVC1D 編碼的估計碼率與實際檔案大小。 |
| 延伸實驗 | [Potential improvement](potential_improvement/README.md)包含 FourPeople 固定海報補丁、三片全畫面紋理側流、三片自動選區和全畫面等預算對照，以及程式、重跑指令與數據。這些補強實驗使用自己的 QP 7 基準，表中的側流碼率為額外開銷。 |

QP 4 比較表與展示影片取自[團隊簡報資料的版本 7e872a1](https://github.com/harry0816web/NYCU-VC-FinalProject-Slides/tree/7e872a1c504445910dbed6b231f47e71e10024ce/sources)。助教提供的原始測試 YUV、HM/VTM 執行檔與設定依下方目錄配置取得，模型權重依下方指令下載。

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

載入器讀取 `ckpts/32x16/config.yaml`、`ckpts/32x16/pytorch_model.bin` 及 `ckpts/I_frame/DLF.ckpt`。第一次計算畫質指標時，torchvision 等套件也會下載評估模型。建置腳本從 DCVC-RT 編譯後續幀的 rANS，從 DCVC-FM 編譯首幀的 rANS 和 CDF 轉換函式，產物放在 `ckpts/bitstream_extensions/`。FM 的 C++ 型別在編譯時改名，讓兩套 Python 擴充能在同一程序載入。[原作者權重](https://huggingface.co/jacob-zzh/GVC1D/tree/main/ckpts)

## 助教的 Provided Codec 和測試影片怎麼放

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

建立 `../test/`，將三個 8-bit planar I420 檔案放進去，再複製規格表。每檔 165,888,000 bytes。如果從原始 Y4M 準備資料，來源 URL 在規格表的 source_url 欄，請擷取第 10 到 129 幀（從 0 起算）。例如對第一支下載好的來源執行：

```bash
mkdir -p ../test
cp experiment/metadata.csv ../test/
# 已有上述三個 YUV 時，跳過這條轉檔指令
ffmpeg -i 720p50_mobcal_ter.y4m -vf 'trim=start_frame=10:end_frame=130' -frames:v 120 -pix_fmt yuv420p -f rawvideo ../test/TestSeq1.yuv
```

## 執行

資料、權重、執行檔都就位後，從 repo 根目錄執行完整實驗：

```bash
bash scripts/run_class_c.sh
```

腳本先用 SHA-256 驗證 YUV，跑 GVC1D 的 QP 0、2、4、7 畫質和估計 bpp，再寫出 QP 7 的三支位元流，最後在 CPU 跑 HM/VTM 的整數 QP 搜尋及第二輪微調。它重用已有的兩個 GVC1D 結果目錄；若前次中斷，請將未完成的結果目錄改名後再執行。HM/VTM 依歷次報告的做法匹配 **GVC1D QP 7 的估計碼率**。在 `results/class_c_refined/summary.csv` 可查 MS-SSIM、LPIPS 與實際 HM/VTM 碼率。HM/VTM 的執行時間依 CPU 而異。 傳入 `4` 可改用正式展示的 QP 4 估計碼率作為 HM/VTM 目標；GVC1D 實際位元流驗證固定在 QP 7。兩種設定的 HM/VTM 結果寫進各自的目錄。

若只要驗證 GVC1D 實際 bitrate，可直接執行以下指令，只需權重、三個熵編碼擴充與 test 資料夾。每次指定新的輸出目錄。

```bash
python evaluate_bitstream.py --sequence TestSeq1 --frames 3 --output-dir results/smoke_qp7
python evaluate_bitstream.py --output-dir results/qp7_actual
```

## 相對上游 efdff79 的實驗腳本修改

| 檔案 | 修改及用途 |
|---|---|
| test.py | 抽出可共用的模型與權重載入流程。位元流測試可跳過畫質模型，影片輸出接受來源 fps。 |
| evaluate_yuv.py | 讀 metadata 與 YUV，按 BT.709 limited-range 轉 RGB，以邊界像素將高度 720 補至 768。沿用原測試迴圈裁回原尺寸評估並匯出逐幀重建與摘要。 |
| modeling/GVC1D.py | 抽出記憶狀態與重建更新，新增從後續幀 payload 重建的入口，編碼端和解碼端都由先前的重建更新參考狀態。 |
| modeling/entropy/video_model.py | 保留估計 bpp，在指定寫檔時將各 patch 的量化 hyperprior 和按 token 順序排列的 latent 殘差交給 rANS；解碼時依序還原。 |
| modeling/entropy/entropy_models.py、modeling/dlf/src/entropy/entropy_models.py | 支援載入配合執行環境編譯的後續幀及 DLF 熵編碼擴充。 |
| evaluate_bitstream.py | 首幀每兩個 12-bit codebook 索引打包成 3 bytes，另存 DLF 特徵尺寸與熵編碼資料。寫入整支影片後重新從檔案解碼，逐幀比對重建張量 SHA-256。 |
| evaluate_class_c.py | 根據助教的參考 RD 資料選初始 QP，呼叫 HM/VTM 編解碼，按完整檔案大小匹配碼率，計算畫質並輸出並排展示影片。 |
| scripts/build_experiment_coders.sh、scripts/run_class_c.sh | 依目前 Python 建置三個擴充，並按上方資料夾配置串起兩輪比較。 |

## 位元流與結果

實測與 HM 的 `.bin` 採相同算法：讀取寫完的 `.gvc` 檔案大小一次，**kbps = 檔案 bytes × 8 ÷ 片長（秒）÷ 1000**。模型估計的 bits 只用來比較。權重和碼本由兩端共用，參考幀由解碼器重建，三者都不占檔案空間。

以 Mobcal 為例，逐段讀回得到 **21 + 480 + 1,942 + 116,049 = 118,492 bytes**。依序為檔頭、120 個幀長度欄位（每個 4 bytes）、首幀資料（特徵尺寸、12-bit 碼本索引、壓縮特徵），以及後續 119 幀的 rANS 資料（含 hyperprior `z_hat` 和 latent 殘差 `y_q`）。片長為 120 ÷ 50 = 2.4 秒，因此實測為 **394.97 kbps**。

三支影片逐段加總都等於檔案大小，沒有重複計數。每支的固定封裝共 **505 bytes**（21-byte 檔頭、480-byte 幀長度、已含在首幀內的 4-byte 特徵尺寸）。以 Mobcal 而言，實測比估計高 4.15 kbps，其中 1.68 kbps 來自固定封裝，其餘 2.47 kbps 是實際編碼資料長度與模型估計的差額。

| 影片（各 120 幀） | 完整 bytes | 同次估計 kbps | 實測 kbps | 差異 |
|---|---:|---:|---:|---:|
| Mobcal | 118,492 | 390.82 | 394.97 | +1.06% |
| ParkRun | 148,653 | 491.34 | 495.51 | +0.85% |
| FourPeople | 112,857 | 446.88 | 451.43 | +1.02% |

360 幀從位元流解碼的結果均與同次編碼端重建逐位元一致。從碼本索引還原的首幀與舊 DLF 直接推論存在數值差異，三支影片在 0–1 RGB 的最大絕對差依序為 0.0074、0.0144、0.0071。各欄位的完整精度與驗證幀數見[實測 CSV](experiment/summary.csv)。
