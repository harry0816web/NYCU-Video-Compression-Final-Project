# VVC (VTM) Reference Encoder — Low-Delay B

## Version
VTM-24.0 (official tag `VTM-24.0`, commit `ca331de230f27e0489df9d2fa6c006e2dcd2ed89`).
The reference data (QP 22/27/32) was produced with this version. Use the same version so your results line up with the reference RD curves.

## Download and build
    git clone --branch VTM-24.0 --depth 1 https://vcgit.hhi.fraunhofer.de/jvet/VVCSoftware_VTM.git
Build with CMake in **Release** mode (see the VTM repository for platform-specific details).
On Linux the encoder is `bin/EncoderAppStatic`.

## Configuration
- `cfg/encoder_lowdelay_vtm.cfg`: official VTM-24.0 LDB config, **unmodified — do not change it**.
- `cfg/TestSeq1.cfg` ~ `TestSeq3.cfg`: sequence settings (1280×720, 8-bit 4:2:0, 120 frames, 50/50/60 fps). Only edit `InputFile`.

## Example (QP 37)
    EncoderApp -c cfg/encoder_lowdelay_vtm.cfg -c cfg/TestSeq1.cfg -q 37 \
               -b TestSeq1_QP37.bin -o TestSeq1_QP37_rec.yuv > TestSeq1_QP37.log
`encode_vtm.sh` wraps this command: `bash encode_vtm.sh TestSeq1 37` (set `ENC` at the top first).
It is only a convenience wrapper for the command above; you may run EncoderApp directly or write your own script.
What matters is using VTM-24.0 and the provided config files — the encoder version and settings determine whether your results match the reference curves.

## Results
Use the line starting with `a` at the end of the log (VTM does not print "SUMMARY" by default):

    Total Frames |  Bitrate      Y-PSNR   U-PSNR   V-PSNR   YUV-PSNR
    120          a  5773.1800    37.9792  38.6988  43.7419  38.6123

Bitrate (kbps) = X axis, Y-PSNR (dB) = Y axis. Use these values directly; PSNR recomputed from an 8-bit output will be slightly lower.

Note: VTM encoding is slow (up to several hours per run). Start early.