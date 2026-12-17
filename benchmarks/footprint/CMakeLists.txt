cmake_minimum_required(VERSION 3.21)
project(micoring_footprint_consumer LANGUAGES C)

if(NOT DEFINED MRING_SOURCE_DIR)
    message(FATAL_ERROR "Set MRING_SOURCE_DIR to the micoring source tree")
endif()

set(MRING_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(MRING_BUILD_BENCHMARKS OFF CACHE BOOL "" FORCE)
set(MRING_STRICT_WARNINGS ON CACHE BOOL "" FORCE)
add_subdirectory("${MRING_SOURCE_DIR}" micoring)

add_executable(footprint_consumer consumer.c)
target_link_libraries(footprint_consumer PRIVATE micoring::micoring)
target_compile_features(footprint_consumer PRIVATE c_std_99)
if(MRING_USE_ZERO_COPY)
    target_compile_definitions(footprint_consumer PRIVATE MRING_FOOTPRINT_ZERO_COPY=1)
endif()
