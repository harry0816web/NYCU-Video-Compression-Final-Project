#!/usr/bin/env bash
# HEVC (HM-18.0) Low-Delay B encoding of TestSeq1~3.
#
#   bash hm_commands.sh                 # reference data: QP 22 27 32 (what the TAs ran)
#   QPS=37 bash hm_commands.sh          # students: QP 37 to complete the 4-point RD curve
#   SEQ_DIR="../Test Sequences" bash hm_commands.sh   # YUVs in another folder
#                                       (a relative SEQ_DIR is relative to this folder)
#   EXTRA_ARGS="-f 4" bash hm_commands.sh   # quick test with 4 frames only (not for RD data)
#
# Folder layout (paths are relative to this script):
#   bin/TAppEncoder        built by: bash build_hm.sh
#   cfg/                   encoder_lowdelay_main10.cfg (unmodified HM-18.0 LDB) + TestSeq1~3.cfg
#   seq/TestSeq1~3.yuv     the TA test sequences (or set SEQ_DIR; check them with SHA256SUMS first)
# Output:
#   out/TestSeqN_HM_LDB_QPxx.bin    bitstreams
#   logs/TestSeqN_HM_LDB_QPxx.log   full encoder logs; the summary line "a" gives
#                                   bitrate (kbps) and Y/U/V/YUV-PSNR (dB)
# -o "" : no reconstructed YUV is written (the bitstream is identical either way).
set -euo pipefail
cd "$(dirname "$0")"

QPS=${QPS:-"22 27 32"}
ENC=${ENC:-bin/TAppEncoder}
SEQ_DIR=${SEQ_DIR:-seq}
[ -x "$ENC" ] || { echo "ERROR: $ENC not found -> run: bash build_hm.sh" >&2; exit 1; }
for seq in TestSeq1 TestSeq2 TestSeq3; do       # check all inputs before starting
  [ -f "$SEQ_DIR/$seq.yuv" ] || { echo "ERROR: $SEQ_DIR/$seq.yuv not found (set SEQ_DIR)" >&2; exit 1; }
done
mkdir -p out logs

printf '%-24s %8s %12s %9s %9s %9s\n' "encode" "frames" "kbps" "Y-PSNR" "U-PSNR" "V-PSNR"
for seq in TestSeq1 TestSeq2 TestSeq3; do
  for qp in $QPS; do
    tag=${seq}_HM_LDB_QP${qp}
    # shellcheck disable=SC2086  # EXTRA_ARGS is split on purpose
    "$ENC" -c cfg/encoder_lowdelay_main10.cfg -c "cfg/$seq.cfg" -i "$SEQ_DIR/$seq.yuv" -q "$qp" \
           -b "out/$tag.bin" -o "" ${EXTRA_ARGS:-} > "logs/$tag.log" 2>&1 \
      || { echo "ERROR: $tag failed, see logs/$tag.log" >&2; exit 1; }
    # summary line: <frames> a <bitrate> <Y-PSNR> <U-PSNR> <V-PSNR> <YUV-PSNR>
    awk -v t="$tag" '$2 == "a" && $1 ~ /^[0-9]+$/ {printf "%-24s %8s %12s %9s %9s %9s\n", t, $1, $3, $4, $5, $6; exit}' "logs/$tag.log"
  done
done
