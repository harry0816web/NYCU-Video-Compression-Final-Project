# GVC1D 局部細節補強實驗

這是 C 類主實驗以外的延伸。固定使用 GVC1D 重建，再用 H.264 側流補上局部細節。這裡的額外碼率與細節 PSNR 供補強方案比較。正式展示的三編碼器 QP 4 比較及其 MS-SSIM、LPIPS 見[主 README](../README.md)。

程式與已跑完的數據取自[補強實驗 repo 的固定版本](https://github.com/yianchen0630/gvc1d-texture-enhancement/tree/d6b51b7aeb6458e601957512432b77fbae7f094f)。以下指令從團隊 repo 根目錄執行。需先依[主 README](../README.md)設定資料和環境，另準備有 libx264 及 libx264rgb 的 FFmpeg。

```bash
python -m pip install -r potential_improvement/requirements.txt
```

## nano4 三支影片自動選區實驗

以 Mobcal、ParkRun 和 FourPeople 的 GVC1D QP 7 重建 PNG 為共同基準。每支原片固定 120 幀，依課程 SHA-256 確認來源。這一輪使用原始解析度的 120 幀 RGB 重建，評分涵蓋整張畫面。

每 8 幀為一組，把畫面分成 240 格。選區分數是原片明顯紋理位置的高頻亮度重建誤差平方和。每組分別測 24、60 和 120 格。解碼端讀取選區圖和 H.264 側流，只在記錄的格子加回亮度修正。120 幀的選區圖共 457 bytes，已納入自動選區的碼率。

以全畫面 CRF 38 和 CRF 30 的實測側流大小各訂一個預算。自動選區以不同 CRF 搜尋預算內最接近的測點。表中的 kbps 指補強側流與選區圖的額外碼率。四個方法在同一支影片共用同一份 GVC1D 重建，因此主碼流對相對比較的影響相同。改善區塊仍按 120 幀加總後的細節誤差判斷。

### 實測結果與分析

| 影片 | 全畫面 CRF | 全畫面額外 kbps | 全畫面細節 PSNR | 自動選區格數 | 自動選區額外 kbps | 自動選區細節 PSNR | 差距 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mobcal | 38 | 243.72 | 27.694 dB | 60 | 237.25 | 27.724 dB | +0.030 dB |
| Mobcal | 30 | 1465.26 | 28.881 dB | 120 | 1440.66 | 28.868 dB | -0.013 dB |
| ParkRun | 38 | 272.66 | 24.359 dB | 24 | 271.29 | 24.454 dB | +0.095 dB |
| ParkRun | 30 | 2930.99 | 25.595 dB | 120 | 2852.45 | 25.660 dB | +0.065 dB |
| FourPeople | 38 | 79.73 | 36.037 dB | 24 | 78.36 | 36.307 dB | +0.271 dB |
| FourPeople | 30 | 373.08 | 37.298 dB | 60 | 368.20 | 37.504 dB | +0.206 dB |

各列顯示實測額外碼率不超過全畫面側流、細節 PSNR 最高的自動選區設定。六列所選設定實際少用約 0.50%～2.68% 側流資料，畫質差僅代表這些實測點。改善格數統計的是 120 幀累積結果，每 8 幀的選區會改變，因此改善格數可以超過單組選區格數。

- **Mobcal** 的低碼率最佳選 60 格。選中的區域集中了 54.3% 的原始細節誤差，區內誤差降低 12.3%，全畫面版本在同一區降低 8.1%。高碼率時，全畫面版本在 120 格選區之外仍減少 17.0% 的誤差，平均細節比最佳自動選區高 0.013 dB，改善格數是 238 比 182。兩組平均分數很接近，且自動選區少用了約 1.68% 的額外碼率。
- **ParkRun** 的低碼率最佳選 24 格。這些格子涵蓋 35.0% 的原始細節誤差，區內誤差降低 8.2%，全畫面版本在同一區降低 1.0%。高碼率最佳選 120 格，涵蓋 88.1% 的原始誤差，平均分數比全畫面高 0.065 dB。高碼率若仍只選 24 格，平均分數會低 0.329 dB，因為選區外仍有 65.0% 的原始誤差可補。
- **FourPeople** 的低碼率只選 24 格就涵蓋 51.2% 的原始細節誤差，在這些區域的誤差降低 41.7%，高於全畫面版本的 25.5%。高碼率改選 60 格，涵蓋的原始誤差增至 78.0%，平均細節 PSNR 比全畫面高 0.206 dB。全畫面仍讓更多格進步，高碼率下是 169 比 89。

三支影片在低碼率都從集中補強得到較高的平均細節 PSNR。提高預算時，三支影片的最佳自動選區都需要更多格。平均細節分數反映總誤差，改善格數反映覆蓋範圍，兩者一起看才能解釋集中補強的取捨。這次評估量測的是像素與高頻誤差，文字可讀性需要單獨評估。

執行紀錄為 nano4 Slurm 工作 988410，狀態 COMPLETED，結束碼 0:0。Python 3.10.22，FFmpeg n9.0.2-17-g2a571b6068。共核對 360 張無損重建與 24 筆評分。

完整的 24 組結果含 RGB PSNR、細節 PSNR、強紋理 PSNR、區塊進退和選區誤差分析。 [nano4 實測 CSV](results/adaptive_nano4.csv)

### 重跑

在有 CUDA 的運算節點執行。`--gvc1d` 指向團隊版 GVC1D checkout，裡面須有 `evaluate_yuv.py` 和預訓練權重。`--input-dir` 包含 `metadata.csv` 和三支課程 YUV。傳入 `--recon-dir` 可重用對應的 QP 7 無損重建資料夾。

```bash
python potential_improvement/run_adaptive_suite.py --gvc1d . \
  --input-dir ../test --output results/adaptive-nano4 \
  --recon-dir results/test_yuv_120frames
```


如手上還沒有主實驗的 QP 7 PNG，移除 `--recon-dir results/test_yuv_120frames`，程式會先跑 QP 7 推論。每次請使用新的輸出目錄。

## 三支影片的全畫面紋理補強

這組實驗把固定海報座標擴大到 Mobcal、ParkRun 和 FourPeople 的每張影格。在編碼端，先把原片與 GVC1D 重建轉成亮度，再用 3×3 模糊取出各自的高頻細節。將兩者的高頻差做成單通道 H.264 側流。解碼時讀回側流，把還原的亮度修正量加到同一張 GVC1D 重建的三個 RGB 通道，並限制在 0–255。這樣每一區都可以使用補充資料，也能同時量出全片的畫質和額外碼率。

### 測試材料與指標

- 三支原片各 120 幀、1280×720，來自第 10–129 幀（從 0 起算）。讀入課程的 I420 YUV，按 BT.709 limited-range 轉 RGB，三支 YUV 的 SHA-256 均符合課程序列規格。
- 三片同一來源的比較使用 Drive 展示 MP4 的 GVC1D 左半邊。該 MP4 已為展示重新編碼，因此評分排除左上角 176×72 的標籤範圍。FourPeople 另外使用 nano4 的 QP 7 重建 PNG 在整張畫面複驗。
- RGB PSNR 衡量還原像素的接近程度。細節 PSNR 以原片與重建的有符號亮度高頻分量為輸入，固定以 255 當峰值。強紋理 PSNR 只在原片高頻絕對值至少為 8 的像素計算。所有 PSNR 均先把 120 幀的誤差平方加總，再換算成 dB。
- 以 64×64 網格切分畫面，包含底端不足 64 像素的區塊。每格加總 120 幀的細節誤差，分別統計誤差下降、上升或持平的區塊。側流碼率按 H.264 檔案 bytes × 8 ÷ 片長計算，表中的數字為額外 kbps。

### 實測結果

| 影片與基準 | CRF | 額外 kbps | RGB PSNR 變化 | 細節 PSNR 變化 | 強紋理 PSNR 變化 | 改善／退步／持平區塊 |
|---|---:|---:|---:|---:|---:|---:|
| Mobcal（展示 MP4） | 38 | 252.35 | +0.22 dB | +0.30 dB | +0.49 dB | 204／32／4 |
| Mobcal（展示 MP4） | 30 | 1437.10 | +1.01 dB | +1.49 dB | +1.96 dB | 234／4／2 |
| ParkRun（展示 MP4） | 38 | 261.39 | +0.02 dB | +0.03 dB | +0.08 dB | 118／120／2 |
| ParkRun（展示 MP4） | 30 | 2825.24 | +0.89 dB | +1.29 dB | +1.60 dB | 227／11／2 |
| FourPeople（展示 MP4） | 38 | 78.36 | +0.41 dB | +0.84 dB | +1.48 dB | 115／77／48 |
| FourPeople（展示 MP4） | 30 | 373.08 | +1.00 dB | +2.07 dB | +3.30 dB | 169／45／26 |
| FourPeople（nano4 PNG） | 38 | 79.79 | +0.39 dB | +0.77 dB | +1.37 dB | 117／68／55 |
| FourPeople（nano4 PNG） | 30 | 373.14 | +1.01 dB | +2.03 dB | +3.29 dB | 169／51／20 |

兩個 CRF 在三支素材上都提高平均細節 PSNR。CRF 38 的 ParkRun 有 118 格改善、120 格退步、2 格持平，整體改善幅度很小。CRF 30 的 ParkRun 明顯改善更多區塊，但側流超過 2.8 Mbps。這組實驗量的是加入側流後的畫質取捨。若要判斷同碼率的壓縮效率，仍須比較使用相同總資料量的整幅編碼。

完整數據在 [三片與 nano4 複驗 CSV](results/full_frame_texture.csv)。輸出 MP4 是 2560×720 的全畫面並排展示，左邊是 GVC1D，右邊是加入側流後的畫面。所有分數都在並排 MP4 重新編碼前計算。

### 重跑全畫面實驗

準備 FFmpeg（含 libx264）、Python、NumPy 以及 Pillow 10.1 或更新版本。原片格式、起訖影格與 SHA-256 見[團隊序列規格](../experiment/metadata.csv)。展示輸入使用較早的 **QP 7** 版並排 MP4，三支右側都是 HEVC。請下載[團隊 Drive 的對應影片](https://drive.google.com/drive/folders/15lbYxa5WNxk9lNPjNcRqOMB9ttvrzQ1C)並放到 repo 根目錄。

```bash
python potential_improvement/texture_sidecar.py --name Mobcal --reference ../test/TestSeq1.yuv \
  --baseline TestSeq1_GVC1D_vs_HEVC.mp4 --baseline-kind demo --fps 50 \
  --crf 38 30 --preview-crf 30 --output outputs/full-frame
```

ParkRun 使用 `--name ParkRun`、`TestSeq2` 和 `--fps 50`。FourPeople 使用 `--name FourPeople`、`TestSeq3` 和 `--fps 60`。要用無損重建複驗，可傳入 PNG 路徑樣式 `recon/0000_recon_%03d.png` 並使用 `--baseline-kind png`。程式會寫出 H.264 側流、量測 CSV 和指定 CRF 的並排展示。

## 原版 FourPeople 海報補丁


**在 nano4 的 FourPeople 實測中，只為海報小字加一段 H.264 側流，就讓該區域的 RGB PSNR 從 17.920 dB 提升到 31.284 dB。** 這組設定多用 36.892 kbps，約等於 GVC1D QP 7 主碼率的 8.2%。

## 想解決的問題

FourPeople 的 GVC1D 重建仍看得出畫面後方有一張海報，但小字的筆畫可能偏離原圖。對文字而言，少一筆就可能改變可讀性，整張影格的畫質分數也可能掩蓋這麼小的區域。因此實驗先確認 GVC1D 各 QP 的碼率與全圖畫質，再固定 QP 7，只對海報區域增加資料，量出局部改善及對應的額外成本。

## 先用一幀看懂做法

想像第 48 幀裡，四個人和桌子都重建得出來，但背景海報的一行字被畫歪了。我們另外從原始影片第 48 幀剪下海報小字那一塊。播放時，把這塊小圖蓋在重建影片第 48 幀的相同位置，就像用一張貼紙蓋住那行字。這個實驗選的是 292 像素寬、54 像素高的一小塊畫面。

影片有 120 幀，所以編碼時會剪出 120 張小圖，再把它們依原本順序壓成一部只有海報小字的小影片。解碼時，第 1 張貼回第 1 幀，第 2 張貼回第 2 幀，依序對齊。其餘畫面仍然使用 GVC1D 的重建。

主碼流是儲存整張畫面的 GVC1D `.gvc` 檔。側流是額外儲存海報小影片的 H.264 檔。ROI（Region of Interest） 就是這次想優先保留的區域，在這裡指海報小字。

「直接編碼原始裁切影像」表示小影片的內容來自壓縮前的原片。原型傳送的是完整的小區塊，解碼後直接替換相同位置的像素。假如手上只剩文字已經變形的 GVC1D 影片，這個做法就缺少用來製作補丁的原始畫面。

## 實驗怎麼做

1. **固定輸入。** 使用課程提供的 FourPeople（TestSeq3），共 120 幀，1280 × 720，60 fps，片長 2 秒。nano4 上先以 SHA-256 核對 YUV；量測原圖時，依 BT.709 limited-range 轉成 RGB。
2. **建立 GVC1D 基準。** 用相同的 32×16 模型權重跑 QP 0、2、4、7，記錄直接推論的逐幀畫質。隊員原先的寫檔腳本固定 QP 7；本 repo 的 `enable_qp.py` 在工作副本加入 `--qp`，讓同一條編碼流程可為四組設定分別生成 .gvc。寫完後重新解碼，逐幀驗證解碼重建與同次編碼端重建一致。
3. **裁切並壓縮海報。** 每一幀都從原始 RGB 影格裁出同一個矩形，左上角為 `(112, 36)`，大小 `292 × 54`，約占全圖 1.71%。把連續 120 塊裁圖當成一部 60 fps 小影片，使用 FFmpeg 的 `libx264rgb` 以 CRF 34、28、22 分別編碼。側流傳的是原始裁切影像的壓縮版本。
4. **解碼、回貼、比較。** 把 H.264 側流解碼成同尺寸的 RGB 裁圖，檢查幀數與原片相符。計算每一幀同位置的像素誤差，再輸出幀索引 24、48、72、96 的原圖、基準和各組補丁並排圖。另把 CRF 34 的裁圖貼回對應的 QP 7 重建，輸出四張全畫面 PNG，供檢查文字和填補邊界。

### 指標與計算方式

- **QP** 是這裡用來選 GVC1D 壓縮設定的參數。我們實際量了 0、2、4、7，發現這個模型在測試中 **QP 7 用的資料最多**。判斷哪組碼率較高時，直接看實測 kbps。
- **CRF** 是 H.264 編碼海報小影片時使用的品質設定。在這次三組測試中，CRF 數值越低，補丁檔越大，局部 PSNR 也越高。QP 7 和 CRF 34 分別控制整張影片和小影片。
- **kbps** 是每秒使用多少千位元。以 CRF 34 為例，補丁長 2 秒、大小 9,223 bytes，所以是 `9,223 × 8 ÷ 2 ÷ 1000 = 36.892 kbps`。
- **PSNR** 可以先讀成「像素跟原圖有多接近」。這次只在海報小字的範圍算 PSNR，因此可以看到局部修補的效果。**MS-SSIM** 和 **LPIPS** 則用來看整張影格的結構和感知差異；幾個字母的變形只占畫面一小部分，適合另外裁出來看。

| 指標 | 計算範圍 | 怎麼解讀 |
|---|---|---|
| 實際碼率 | 完整 .gvc 或 H.264 檔案 | 檔案 bytes × 8 ÷ 2 秒 ÷ 1000。合計碼率為兩個檔案的碼率相加。 |
| MS-SSIM ↑ | GVC1D 直接推論的整張重建影格 | 觀察全圖結構相似度，越高越好。 |
| LPIPS ↓ | GVC1D 直接推論的整張重建影格 | 觀察重建與原圖的感知特徵距離，越低越好。 |
| 海報 RGB PSNR ↑ | 120 幀固定裁切區域 | 將全部 RGB 像素的平方誤差一起平均成 MSE，再算 `10 × log10(255² / MSE)`。越高表示該區像素越接近原圖。 |

海報 PSNR 的基準是既有的 QP 7 直接推論重建；主碼率來自獨立的 .gvc 編解碼測試。逐幀一致性驗證的是同一次編碼與解碼的重建，無法用來判定重建與原始影格相差多少。

## nano4 結果

| 設定 | 完整主碼流（kbps） | MS-SSIM ↑ | LPIPS ↓ |
|---|---:|---:|---:|
| QP 0 | 54.816 | 0.837233 | 0.139694 |
| QP 2 | 104.944 | 0.874469 | 0.104960 |
| QP 4 | 198.076 | 0.900163 | 0.085686 |
| QP 7 | 450.728 | 0.919584 | 0.070786 |

| 海報補丁 | 額外碼率（kbps） | 合計碼率（kbps） | 海報 PSNR（dB）↑ |
|---|---:|---:|---:|
| 無，QP 7 | 0 | 450.728 | 17.920 |
| CRF 34 | 36.892 | 487.620 | 31.284 |
| CRF 28 | 114.460 | 565.188 | 34.448 |
| CRF 22 | 464.292 | 915.020 | 37.117 |

### 只調整 GVC1D 的 QP

在這支影片和這組權重上，QP 0、2、4、7 的實測碼率依序上升，MS-SSIM 也上升、LPIPS 下降。以 QP 4 到 QP 7 為例，碼率從 **198.076 增至 450.728 kbps**，約是原來的 2.28 倍；MS-SSIM 從 0.900163 升至 0.919584，LPIPS 從 0.085686 降至 0.070786。這說明較高碼率的設定有改善全圖畫質。QP 7 已是這四組中碼率最高的一組，而它的海報區域仍有重建誤差，因此接下來保持 QP 7，單獨測局部補丁。

### 局部補丁的碼率取捨

| 設定變化 | 這一步多用的碼率 | 這一步增加的海報 PSNR |
|---|---:|---:|
| QP 7 → 加 CRF 34 | +36.892 kbps | +13.364 dB |
| CRF 34 → CRF 28 | +77.568 kbps | +3.164 dB |
| CRF 28 → CRF 22 | +349.832 kbps | +2.669 dB |

最小的 CRF 34 側流只有 **9,223 bytes**。加入後，海報的 RGB 均方誤差約降到基準的 **1/22**，合計碼率從 450.728 增到 487.620 kbps。CRF 22 取得表中最高的局部 PSNR，但它光是補丁就用了 464.292 kbps，比主碼流還大。就這三個測點而言，最大的局部畫質增幅出現在第一次加入側流，後續增加碼率換到的 PSNR 增幅較小。

### 可以下的結論

這個實驗支持在固定區域額外分配少量碼率，可以讓該區的重建更接近原圖。**PSNR 的改善代表像素誤差下降；文字是否逐字正確，仍要看局部圖或另做辨識評分。** 這次固定了單支影片與單塊海報，主碼流加側流使用了更多總碼率。若要評估相同總碼率下的編碼效率，需要在同一預算下比較整幅編碼與局部補丁，也要量合成後的全圖畫質。

原型以固定座標回貼，合計碼率未計入封裝、區域座標或同步訊號。全圖 MS-SSIM 與 LPIPS 表僅涵蓋 GVC1D 基準，本次未重算補丁後的全影片指標。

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

要重做表中的 QP 0、2、4、7 實際主碼流，先在 team repo 的**另一份工作副本**執行 `python potential_improvement/enable_qp.py .`，再跑以下指令。該工具會修改副本裡的 `evaluate_bitstream.py`，因此請在已設定好資料、權重與熵編碼擴充的副本使用。

```bash
python evaluate_yuv.py --sequence TestSeq3 --qps 0 2 4 7 --output-dir results/roi-quality
for qp in 0 2 4 7; do
  python evaluate_bitstream.py --sequence TestSeq3 --qp "$qp" --output-dir "results/roi-actual-qp$qp"
done
```

[四組主碼流及畫質](results/gvc1d.csv) · [固定海報補丁結果](results/sidecar.csv)
