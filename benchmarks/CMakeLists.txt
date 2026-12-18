enable_language(CXX)
find_package(Threads REQUIRED)
set(MRING_BENCH_CAPACITY 1024 CACHE STRING "Benchmark ring capacity")
set(MRING_BENCH_PAYLOAD_BYTES 8 CACHE STRING "Benchmark element size in bytes")
set(MRING_BENCH_BATCH_SIZE 8 CACHE STRING "Benchmark bulk operation size")
set(MRING_BENCH_CONFIG_DEFINES
    MRING_BENCH_CAPACITY=${MRING_BENCH_CAPACITY}
    MRING_BENCH_PAYLOAD_BYTES=${MRING_BENCH_PAYLOAD_BYTES}
    MRING_BENCH_BATCH_SIZE=${MRING_BENCH_BATCH_SIZE})
add_executable(micoring_bench_current bench.cpp)
target_compile_features(micoring_bench_current PRIVATE cxx_std_11)
target_link_libraries(micoring_bench_current PRIVATE micoring Threads::Threads)
target_compile_definitions(micoring_bench_current PRIVATE ${MRING_BENCH_CONFIG_DEFINES} MRING_BENCH_LABEL="current-${MRING_CONCURRENCY_MODE}")

add_executable(micoring_bench_zero_copy bench_zero_copy.cpp)
target_compile_features(micoring_bench_zero_copy PRIVATE cxx_std_11)
target_link_libraries(micoring_bench_zero_copy PRIVATE micoring::micoring)

add_executable(micoring_bench_references reference_bench.cpp)
target_compile_features(micoring_bench_references PRIVATE cxx_std_11)
target_link_libraries(micoring_bench_references PRIVATE Threads::Threads)
find_package(Boost QUIET)
if(Boost_FOUND)
    target_include_directories(micoring_bench_references PRIVATE ${Boost_INCLUDE_DIRS})
    target_compile_definitions(micoring_bench_references PRIVATE MRING_HAVE_BOOST=1)
endif()

# Per-item latency workloads use a separate executable so their sample stream
# and occupancy instrumentation do not perturb the existing throughput runs.
add_executable(micoring_bench_workloads bench_workloads.cpp)
# This harness allocates Ring/ZRing objects whose embedded control structures
# can be cache-line over-aligned. C++17 aligned new/delete is required so new
# and delete use matching alignment-aware allocation functions on MSVC.
target_compile_features(micoring_bench_workloads PRIVATE cxx_std_17)
target_link_libraries(micoring_bench_workloads PRIVATE micoring Threads::Threads)
if(Boost_FOUND)
    target_include_directories(micoring_bench_workloads PRIVATE ${Boost_INCLUDE_DIRS})
    target_compile_definitions(micoring_bench_workloads PRIVATE MRING_HAVE_BOOST=1)
endif()
if(MRING_CONCURRENCY_MODE STREQUAL "spsc-atomic")
    add_executable(micoring_bench_workloads_corrected bench_workloads.cpp corrected_baseline_mring.c ../src/mring_zc.c)
    target_compile_features(micoring_bench_workloads_corrected PRIVATE cxx_std_14 c_std_99)
    target_include_directories(micoring_bench_workloads_corrected PRIVATE ${PROJECT_BINARY_DIR}/generated/include ${PROJECT_SOURCE_DIR}/include)
    target_link_libraries(micoring_bench_workloads_corrected PRIVATE Threads::Threads)
endif()

# The baseline file is the repository's own source at revision a6f91ee.
if(MRING_CONCURRENCY_MODE STREQUAL "spsc-atomic")
    add_executable(micoring_bench_baseline bench.cpp baseline_mring.c)
    target_compile_features(micoring_bench_baseline PRIVATE cxx_std_11)
    target_include_directories(micoring_bench_baseline PRIVATE ${PROJECT_BINARY_DIR}/generated/include ${PROJECT_SOURCE_DIR}/include)
    target_link_libraries(micoring_bench_baseline PRIVATE Threads::Threads)
    target_compile_definitions(micoring_bench_baseline PRIVATE ${MRING_BENCH_CONFIG_DEFINES} MRING_BENCH_LABEL="a6f91ee")

    add_executable(micoring_bench_corrected_baseline bench.cpp corrected_baseline_mring.c)
    target_compile_features(micoring_bench_corrected_baseline PRIVATE cxx_std_11)
    target_include_directories(micoring_bench_corrected_baseline PRIVATE ${PROJECT_BINARY_DIR}/generated/include ${PROJECT_SOURCE_DIR}/include)
    target_link_libraries(micoring_bench_corrected_baseline PRIVATE Threads::Threads)
    target_compile_definitions(micoring_bench_corrected_baseline PRIVATE ${MRING_BENCH_CONFIG_DEFINES} MRING_BENCH_LABEL="a6f91ee-corrected-atomic-accesses")
endif()

# Experimental only: padded layout already has owner-local cache fields. Enable
# their shadow-index use in a separate executable without adding a public mode.
if(MRING_CONCURRENCY_MODE STREQUAL "spsc-padded")
    add_executable(micoring_bench_padded_shadow bench.cpp ../src/mring.c)
    target_compile_features(micoring_bench_padded_shadow PRIVATE c_std_99 cxx_std_11)
    target_include_directories(micoring_bench_padded_shadow PRIVATE ${PROJECT_BINARY_DIR}/generated/include ${PROJECT_SOURCE_DIR}/include)
    target_link_libraries(micoring_bench_padded_shadow PRIVATE Threads::Threads)
    target_compile_definitions(micoring_bench_padded_shadow PRIVATE ${MRING_BENCH_CONFIG_DEFINES} MRING_EXPERIMENT_PADDED_SHADOW=1 MRING_BENCH_LABEL="experimental-padded-shadow")
endif()

if(BUILD_TESTING)
    add_test(NAME micoring_benchmark_current_smoke COMMAND micoring_bench_current 10000 1)
    add_test(NAME micoring_benchmark_zero_copy_smoke COMMAND micoring_bench_zero_copy 10000 32 8 1)
    add_test(NAME micoring_benchmark_references_smoke COMMAND micoring_bench_references 10000 1 16 8 4)
    if(NOT MRING_CONCURRENCY_MODE STREQUAL "single-context")
        add_test(NAME micoring_benchmark_pingpong_smoke COMMAND micoring_bench_workloads ring pingpong 16 8 1 1000)
        add_test(NAME micoring_benchmark_saturated_latency_smoke COMMAND micoring_bench_workloads ring saturated 16 8 1 1000)
    endif()
    if(TARGET micoring_bench_workloads_corrected)
        add_test(NAME micoring_benchmark_corrected_pingpong_smoke COMMAND micoring_bench_workloads_corrected corrected pingpong 16 8 1 1000)
    endif()
    if(TARGET micoring_bench_baseline)
        add_test(NAME micoring_benchmark_baseline_smoke COMMAND micoring_bench_baseline 10000 1)
        add_test(NAME micoring_benchmark_corrected_baseline_smoke COMMAND micoring_bench_corrected_baseline 10000 1)
    endif()
    if(TARGET micoring_bench_padded_shadow)
        add_test(NAME micoring_benchmark_padded_shadow_smoke COMMAND micoring_bench_padded_shadow 10000 1)
    endif()
endif()
