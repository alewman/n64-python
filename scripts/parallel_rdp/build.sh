#!/bin/sh
# SPDX-License-Identifier: MIT
# Builds the parallel-rdp detector (validation/detect_parallel_rdp.py) OUTSIDE this
# repository: clones parallel-rdp-standalone (Themaister, MIT; the same commit of
# parallel-rdp as reference/src/parallel-rdp, 1cecd04, with its Granite parts and
# precompiled shaders) into DIR/src and builds DIR/build/prdp_run from it and this
# directory's prdp_run.cpp. Needs g++, a Vulkan loader and a Vulkan driver (lavapipe will
# do: VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.json). Installs nothing.
#
#   sh scripts/parallel_rdp/build.sh "$SCRATCH/prdp"
#   export PARALLEL_RDP_RUN="$SCRATCH/prdp/build/prdp_run"
set -e
DIR="$1"
[ -n "$DIR" ] || { echo "usage: build.sh DIR (outside the repository)"; exit 2; }
HERE="$(cd "$(dirname "$0")" && pwd)"
COMMIT=388d70f5835b352d841d9d9e5a08c5de01470f41
mkdir -p "$DIR"
if [ ! -d "$DIR/src" ]; then
    git clone -q https://github.com/Themaister/parallel-rdp-standalone "$DIR/src"
fi
git -C "$DIR/src" checkout -q "$COMMIT"
P="$DIR/src"; OUT="$DIR/build"; mkdir -p "$OUT"
SRCS="$(ls "$P"/parallel-rdp/*.cpp) $(for f in buffer buffer_pool command_buffer command_pool \
    context cookie descriptor_set device event_manager fence fence_manager image \
    indirect_layout memory_allocator pipeline_event query_pool render_pass sampler semaphore \
    semaphore_manager shader texture/texture_format; do echo "$P/vulkan/$f.cpp"; done) \
    $(for f in arena_allocator logging thread_id aligned_alloc timer timeline_trace_file \
    environment thread_name; do echo "$P/util/$f.cpp"; done) $HERE/prdp_run.cpp"
INC="-I$P/parallel-rdp -I$P/volk -I$P/vulkan -I$P/vulkan-headers/include -I$P/util"
objs=""
: > "$OUT/jobs.txt"
for s in $SRCS; do
    o="$OUT/$(echo "$s" | tr / _).o"
    objs="$objs $o"
    echo "g++ -std=c++17 -O2 -c $INC $s -o $o" >> "$OUT/jobs.txt"
done
echo "gcc -O2 -c $INC $P/volk/volk.c -o $OUT/volk.o" >> "$OUT/jobs.txt"
nice taskset -c 0-19,21-31 xargs -P 4 -I{} sh -c '{}' < "$OUT/jobs.txt"
g++ -o "$OUT/prdp_run" $objs "$OUT/volk.o" -pthread -ldl
echo "built $OUT/prdp_run"
