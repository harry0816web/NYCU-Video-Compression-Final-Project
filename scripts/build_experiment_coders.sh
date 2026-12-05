#!/usr/bin/env bash
set -euo pipefail

# Build against the active Python interpreter. Pass a pinned DCVC checkout.
src=$(cd "${1:?usage: bash scripts/build_experiment_coders.sh DCVC_CHECKOUT [OUTPUT_DIR]}" && pwd)
repo=$(cd "$(dirname "$0")/.." && pwd)
out=${2:-"$repo/ckpts/bitstream_extensions"}
mkdir -p "$out"
fm="$src/DCVC-family/DCVC-FM/src/cpp"
rt="$src/DCVC-family/DCVC-RT/src/cpp/py_rans"
read -ra includes <<< "$(python -m pybind11 --includes)"
flags=(-O2 -std=c++17 -shared -fPIC -fvisibility=hidden -pthread "${includes[@]}")
cxx=${CXX:-g++}
"$cxx" "${flags[@]}" "$rt/py_rans.cpp" "$rt/rans.cpp" -o "$out/MLCodec_extensions_cpp.so"
"$cxx" "${flags[@]}" -DRansEncoder=DLFRansEncoder -DRansDecoder=DLFRansDecoder -I"$fm/rans" \
    "$fm/py_rans/py_rans.cpp" "$fm/rans/rans.cpp" -o "$out/MLCodec_rans.so"
"$cxx" "${flags[@]}" "$fm/ops/ops.cpp" -o "$out/MLCodec_CXX.so"
PYTHONPATH="$out" python -c 'import MLCodec_rans, MLCodec_CXX, MLCodec_extensions_cpp'
