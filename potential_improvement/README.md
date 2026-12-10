# 紋理補強實驗

三個方法都從 GVC1D QP 7 的重建影格出發，用 H.264 側流傳送補充資料。全畫面補強傳亮度細節的差值，自動選區把差值限制在每 8 幀中誤差最高的 24、60 或 120 格。FourPeople 海報實驗則把固定區域的原始裁圖編成小影片，解碼後逐幀貼回。

程式與數據取自[原始補強實驗 d6b51b7](https://github.com/yianchen0630/gvc1d-texture-enhancement/tree/d6b51b7aeb6458e601957512432b77fbae7f094f)，該版本有完整的測量方法與分析。

## 補強前後對照影片

四支 MP4 放在 [Google Drive 影片資料夾](https://drive.google.com/drive/folders/14GMilaWUh86i8LLrFKFDxzaKJnP94Cr3)。左側是 GVC1D 重建，右側是加入側流後的畫面。

| 檔名 | 畫面內容 |
|---|---|
| `01_FourPeople_Poster_ROI_CRF34.mp4` | FourPeople 固定海報補丁（CRF 34），下方附文字放大。 |
| `02_Mobcal_Full_Frame_Texture.mp4` | Mobcal 全畫面紋理補強。 |
| `03_ParkRun_Full_Frame_Texture.mp4` | ParkRun 全畫面紋理補強。 |
| `04_FourPeople_Full_Frame_Texture.mp4` | FourPeople 全畫面紋理補強，使用 nano4 的重建影格。 |

## 三支影片的全畫面與自動選區比較

依[主實驗 README](../README.md)準備環境及三支課程 YUV，確認 FFmpeg 有 `libx264` 和 `libx264rgb`。以下從 repo 根目錄執行。

```bash
python -m pip install -r potential_improvement/requirements.txt
python potential_improvement/run_adaptive_suite.py --gvc1d . \
  --input-dir ../test --recon-dir results/test_yuv_120frames \
  --output results/adaptive-nano4
```

`--recon-dir` 指向主實驗的 QP 7 PNG。若尚未產生 PNG，移除該選項，程式會先跑 GVC1D。每次指定新的輸出目錄。三個 YUV 的 SHA-256 須符合課程序列規格。結果在 `results/adaptive-nano4/adaptive_nano4.csv`。

### nano4 結果

以全畫面 CRF 38 和 CRF 30 的側流大小為預算。下表的自動選區設定以未超過對應預算、細節 PSNR 最高為準。額外碼率已計入選區圖。

| 影片 | 全畫面 CRF | 全畫面額外 kbps | 全畫面細節 PSNR | 自動選區格數 | 自動選區額外 kbps | 自動選區細節 PSNR | 差距 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mobcal | 38 | 243.72 | 27.694 dB | 60 | 237.25 | 27.724 dB | +0.030 dB |
| Mobcal | 30 | 1465.26 | 28.881 dB | 120 | 1440.66 | 28.868 dB | -0.013 dB |
| ParkRun | 38 | 272.66 | 24.359 dB | 24 | 271.29 | 24.454 dB | +0.095 dB |
| ParkRun | 30 | 2930.99 | 25.595 dB | 120 | 2852.45 | 25.660 dB | +0.065 dB |
| FourPeople | 38 | 79.73 | 36.037 dB | 24 | 78.36 | 36.307 dB | +0.271 dB |
| FourPeople | 30 | 373.08 | 37.298 dB | 60 | 368.20 | 37.504 dB | +0.206 dB |

自動選區在六組裡有五組的細節 PSNR 較高。FourPeople 的誤差較集中，低預算選 24 格就有 +0.271 dB。Mobcal 的高預算下，全畫面補到選區外的細節，平均高 0.013 dB。[完整 24 組結果](results/adaptive_nano4.csv)

## 較早的全畫面測試（展示 MP4）

這輪使用較早的 QP 7 展示影片左半邊，評分避開左上角標籤。從[團隊 Drive](https://drive.google.com/drive/folders/15lbYxa5WNxk9lNPjNcRqOMB9ttvrzQ1C)取得三支右側為 HEVC 的並排影片，放在 repo 根目錄。

```bash
python potential_improvement/texture_sidecar.py --name Mobcal --reference ../test/TestSeq1.yuv \
  --baseline TestSeq1_GVC1D_vs_HEVC.mp4 --baseline-kind demo --fps 50 \
  --crf 38 30 --preview-crf 30 --output results/full-frame
```

ParkRun 改用 TestSeq2、50 fps。FourPeople 改用 TestSeq3、60 fps。若使用重建 PNG，將 `--baseline` 指向 `recon/0000_recon_%03d.png`，並設 `--baseline-kind png`。[全畫面測試結果](results/full_frame_texture.csv)

## 重跑 FourPeople 固定海報補丁

從原片產生 RGB PNG，再讀取主實驗的 FourPeople QP 7 重建。最後一條指令會輸出 H.264 側流、PSNR CSV、同幀裁切對照與四張全畫面修補樣本。

```bash
mkdir -p results/roi-source
ffmpeg -v error -f rawvideo -pixel_format yuv420p -video_size 1280x720 \
  -framerate 60 -i ../test/TestSeq3.yuv -frames:v 120 \
  -vf 'scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24' \
  results/roi-source/im%05d.png

python potential_improvement/roi_sidecar.py --original results/roi-source \
  --baseline results/test_yuv_120frames/TestSeq3_GVC1D_qp7_fp16/recon \
  --output results/roi-sidecar
```

如果還沒執行主實驗，先用 `python evaluate_yuv.py --sequence TestSeq3 --qps 7 --output-dir results/roi-baseline` 產生重建，並把上方 `--baseline` 裡的 `results/test_yuv_120frames` 換成 `results/roi-baseline`。

要重做 CSV 中的 QP 0、2、4、7 實際主碼流，先在 團隊 repo 的**另一份工作副本**執行 `python potential_improvement/enable_qp.py .`，再跑以下指令。該工具會修改副本裡的 `evaluate_bitstream.py`，因此請在已設定好資料、權重與熵編碼擴充的副本使用。

```bash
python evaluate_yuv.py --sequence TestSeq3 --qps 0 2 4 7 --output-dir results/roi-quality
for qp in 0 2 4 7; do
  python evaluate_bitstream.py --sequence TestSeq3 --qp "$qp" --output-dir "results/roi-actual-qp$qp"
done
```

[四組主碼流及畫質](results/gvc1d.csv) · [固定海報補丁結果](results/sidecar.csv)
