#!/usr/bin/env bash
#   ./build_hm.sh                 # HM-18.0
#   HM_TAG=HM-16.20 ./build_hm.sh # another version (e.g. the one a paper uses)
#   CLEAN=1 ./build_hm.sh         # wipe the previous build directory first
set -uo pipefail
cd "$(dirname "$0")"

HM_TAG=${HM_TAG:-HM-18.0}
JOBS=${JOBS:-$( (nproc || sysctl -n hw.ncpu) 2>/dev/null || echo 4)}
OFFICIAL=https://vcgit.hhi.fraunhofer.de/jvet/HM.git
MIRROR=https://github.com/KanaLab/HM.git      # GitHub mirror, master = HM-18.0 (no tags)
BUILD=src/HM/build

die()      { echo "[build_hm] ERROR: $*" >&2; exit 1; }
show_log() { echo "----- last 30 lines of $1 -----" >&2; tail -n 30 "$1" >&2; echo "-----" >&2; }
ver_ge()   { [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -n 1)" = "$2" ]; }   # $1 >= $2

# ---------------------------------------------------------------- 0. check tools
command -v git >/dev/null || die "git not found.  sudo apt install git"
if ! command -v cmake >/dev/null; then
  die "cmake not found. Install one of:
      pip install cmake                      (no sudo needed)
      conda install -c conda-forge cmake     (no sudo needed)
      sudo apt install cmake"
fi
CMAKE_VER=$(cmake --version | head -n 1 | grep -oE '[0-9]+\.[0-9]+(\.[0-9]+)?' | head -n 1)
ver_ge "$CMAKE_VER" 3.10 || die "cmake $CMAKE_VER is too old (HM needs >= 3.10).  pip install -U cmake"
CXX_BIN=${CXX:-$(command -v g++ || command -v c++ || command -v clang++ || true)}
[ -n "$CXX_BIN" ] || die "no C++ compiler found.  sudo apt install build-essential
      (no sudo: conda install -c conda-forge cxx-compiler)"
command -v make >/dev/null || command -v ninja >/dev/null || die "neither make nor ninja found.  sudo apt install build-essential"
echo "[build_hm] cmake $CMAKE_VER, C++ compiler $CXX_BIN ($("$CXX_BIN" --version | head -n 1))"

# ---------------------------------------------------------------- 1. get source
mkdir -p src bin cfg
if [ ! -d src/HM/.git ]; then
  echo "[build_hm] cloning $HM_TAG from $OFFICIAL"
  if ! git -c advice.detachedHead=false clone -q --depth 1 --branch "$HM_TAG" "$OFFICIAL" src/HM; then
    rm -rf src/HM
    [ "$HM_TAG" = "HM-18.0" ] || die "official server unreachable and the GitHub mirror only has HM-18.0"
    echo "[build_hm] official server unreachable -> GitHub mirror"
    git clone -q --depth 1 "$MIRROR" src/HM || die "git clone failed (network?)"
  fi
fi
[ -f src/HM/CMakeLists.txt ] || die "src/HM looks incomplete; delete src/HM and run again"

# Newer compilers (GCC >= 12) emit false-positive warnings on the HM-18.0 tag, e.g.
#   TComLoopFilter.cpp:214 "array subscript [0, 1] is outside array bounds [-Werror=array-bounds]"
# and HM's CMakeLists turns every warning into an error. Keep the warnings, drop -Werror.
# Build plumbing only -- no codec source is touched, so encoding results are unchanged.
if grep -qE '^[^#]*bb_enable_warnings\( *(gcc|clang) warnings-as-errors' src/HM/CMakeLists.txt; then
  sed -E -i.bak 's/bb_enable_warnings\( *(gcc|clang) warnings-as-errors/bb_enable_warnings( \1/' src/HM/CMakeLists.txt \
    && rm -f src/HM/CMakeLists.txt.bak
  echo "[build_hm] disabled warnings-as-errors in src/HM/CMakeLists.txt (GCC >= 12 false positives)"
  rm -rf "$BUILD"                  # CMakeLists changed -> configure again from scratch
fi

# ---------------------------------------------------------------- 2. configure + build
# a failed earlier configure leaves a broken cache behind -> start that directory fresh
if [ "${CLEAN:-0}" = "1" ] || [ ! -f "$BUILD/.configure_ok" ]; then rm -rf "$BUILD"; fi
mkdir -p "$BUILD"
if [ ! -f "$BUILD/.configure_ok" ]; then
  echo "[build_hm] configuring (log: src/HM_cmake.log)"
  ( cd "$BUILD" && cmake .. -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER="$CXX_BIN" ) > src/HM_cmake.log 2>&1 \
    || { show_log src/HM_cmake.log; die "cmake configure failed (full log: src/HM_cmake.log)"; }
  touch "$BUILD/.configure_ok"
fi

: > src/HM_build.log
for target in TAppEncoder TAppDecoder; do
  echo "[build_hm] building $target with $JOBS jobs (log: src/HM_build.log)"
  cmake --build "$BUILD" --target "$target" -- -j "$JOBS" >> src/HM_build.log 2>&1 \
    || { show_log src/HM_build.log; die "building $target failed (full log: src/HM_build.log)"; }
done

# ---------------------------------------------------------------- 3. collect binaries + cfg
for exe in TAppEncoder TAppDecoder; do
  path=$(find src/HM/bin -type f -name "$exe" -perm -u+x 2>/dev/null | head -n 1)
  [ -n "$path" ] || die "$exe was built but not found under src/HM/bin"
  cp "$path" bin/ || die "cannot copy $path to bin/"
done
# the LDB configuration file shipped with THIS HM version (unmodified)
cp src/HM/cfg/encoder_lowdelay_main10.cfg cfg/ || die "src/HM/cfg/encoder_lowdelay_main10.cfg missing"

./bin/TAppEncoder --help 2>/dev/null | sed -n 2p || true
echo "[build_hm] done: bin/TAppEncoder, bin/TAppDecoder, cfg/encoder_lowdelay_main10.cfg"
