#!/usr/bin/env bash
# VTM (VVC) example: encode one sequence at one QP (Linux / macOS / WSL)
# Usage: bash encode_vtm.sh <sequence> <QP> [config]
#   bash encode_vtm.sh TestSeq1 37                                  # default: LDB
#   bash encode_vtm.sh TestSeq1 32 cfg/encoder_randomaccess_vtm.cfg # AI-Assisted: use your paper's config
set -euo pipefail
ENC=./EncoderApp                       # set to the encoder you built, found in VVCSoftware_VTM/bin/ 

SEQ=${1:?Please give a sequence name, e.g. TestSeq1}
QP=${2:?Please give a QP, e.g. 37}
BASE_CFG=${3:-./cfg/encoder_lowdelay_vtm.cfg}
TAG=$(basename "$BASE_CFG" .cfg | sed 's/^encoder_//; s/_vtm$//')   # e.g. lowdelay, randomaccess
OUT="${SEQ}_VTM_${TAG}_QP${QP}"

echo "Encoding ${SEQ} QP${QP} (${TAG}) ..."
if ! "$ENC" -c "$BASE_CFG" -c "cfg/${SEQ}.cfg" -q "$QP" \
       -b "${OUT}.bin" -o "${OUT}_rec.yuv" > "${OUT}.log" 2>&1; then
  echo "ERROR: encoding failed, see ${OUT}.log" >&2
  exit 1
fi
if ! grep -E "^[[:space:]]*[0-9]+[[:space:]]+a[[:space:]]" "${OUT}.log"; then   # print bitrate / Y-PSNR
  echo "ERROR: no result line starting with \"a\" found in ${OUT}.log, please check the log" >&2
  exit 1
fi
