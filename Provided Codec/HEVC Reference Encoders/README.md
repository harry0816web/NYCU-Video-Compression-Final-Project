# HEVC (HM) Reference Encoder, Low-Delay B

## Files

| File | Description |
|---|---|
| `build_hm.sh` | Downloads and builds HM-18.0 (Linux / macOS / WSL) |
| `cfg/encoder_lowdelay_main10.cfg` | Official HM-18.0 Low-Delay B configuration file, **not modified** |
| `cfg/TestSeq1~3.cfg` | Per-sequence settings: 1280×720, 8-bit YUV 4:2:0, 120 frames, frame rate 50 / 50 / 60 fps |
| `hm_commands.sh` | Sample encoding commands (ready to run). It writes bitstreams and logs. |
| `HM_VERSION.txt` | HM version, git commit, and compiler |

## Encoder version and settings

| Item | Setting |
|---|---|
| Encoder | HM-18.0 (official tag `HM-18.0`, https://vcgit.hhi.fraunhofer.de/jvet/HM) |
| Configuration | `encoder_lowdelay_main10.cfg`: Low-Delay B, GOP size 8, IntraPeriod -1 (only the first frame is an I frame), 10-bit internal bit depth |
| Changes | The LDB configuration file is not changed. We only add a per-sequence cfg file and set the QP with `-q`. |
| Build | CMake, Release mode. `build_hm.sh` turns off "warnings as errors", because newer compilers (GCC 12 or later) give false warnings. The codec source code is not changed. |

## How to use

All paths in the scripts are relative to this folder, so you do not need to edit the scripts. In the commands below, replace `/path/to/` with the folder where you saved the TA test sequences.

```bash
./build_hm.sh                        # build -> bin/TAppEncoder, bin/TAppDecoder
mkdir -p seq && cp /path/to/TestSeq{1,2,3}.yuv seq/
(cd seq && sha256sum -c /path/to/SHA256SUMS)   # check that your files are the same as the TA release

bash hm_commands.sh                  # QP 22 / 27 / 32 (TA reference data)
QPS=37 bash hm_commands.sh           # students: encode QP 37 to complete the 4-point RD curve
```

- **Sequences:** Put the sequences in `seq/`. If they are in another folder, you can link them instead of copying: `ln -s /path/to/TestSeq1.yuv seq/`.
- **Encoder:** If your encoder is somewhere else (for example, a Windows build), set it with `ENC=/path/to/TAppEncoder bash hm_commands.sh`.
- **Results:** The script prints the bitrate (kbps) and Y/U/V-PSNR of each encode. They are also saved in `logs/TestSeqN_HM_LDB_QPxx.log`, in the summary line (the line whose second column is `a`).
- **Bitrate:** bitstream size (bytes) × 8 × fps / number of frames / 1000. This is the same as the value in the HM summary. Note: TestSeq3 is 60 fps.
- **Run time:** The encodes run one after another. One encode takes about 10–35 minutes on our machine (lower QP takes longer). All 9 encodes take about 2–3 hours.

## Notes

- `Level : 4` in `TestSeqN.cfg` is only a label in the bitstream header. HM does not use it to limit encoding, so it does not change the bitrate or PSNR. The bitrate of TestSeq2 at QP 22 and 27 is higher than the Level 4 Main tier limit (12 Mbit/s), so strictly speaking, these two bitstreams do not meet the level shown in the header.
- The LDB reference data is mainly for Fully Learned Video Coding (Category B). For AI-Assisted Video Coding (Category A), use the configuration from your paper (AI / RA / LDB / LDP) and make your own anchor.