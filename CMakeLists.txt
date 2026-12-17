cmake_minimum_required(VERSION 3.21)

project(micoring VERSION 1.0.1 LANGUAGES C)

include(CMakePackageConfigHelpers)
include(CTest)

set(MRING_CONCURRENCY_SINGLE_CONTEXT 1)
set(MRING_CONCURRENCY_SPSC_ATOMIC 2)
set(MRING_CONCURRENCY_SPSC_PADDED 3)
set(MRING_CONCURRENCY_SPSC_SHADOW 4)
set(MRING_CONCURRENCY_SPSC_PADDED_SHADOW 5)

set(MRING_CONCURRENCY_MODE "single-context" CACHE STRING "micoring concurrency mode")
set_property(CACHE MRING_CONCURRENCY_MODE PROPERTY STRINGS "single-context" "spsc-atomic" "spsc-padded" "spsc-shadow" "spsc-padded-shadow")

option(MRING_BUILD_TESTS "Build micoring tests." ON)
option(MRING_STRICT_WARNINGS "Enable strict warnings for micoring-owned targets." ON)
option(MRING_BUILD_BENCHMARKS "Build standalone benchmark executables." OFF)
set(MRING_CACHE_LINE_SIZE 64 CACHE STRING "Cache line size used by spsc-padded (bytes)")

if(MRING_CONCURRENCY_MODE STREQUAL "single-context")
    set(MRING_CONFIG_CONCURRENCY_MODE ${MRING_CONCURRENCY_SINGLE_CONTEXT})
elseif(MRING_CONCURRENCY_MODE STREQUAL "spsc-atomic")
    set(MRING_CONFIG_CONCURRENCY_MODE ${MRING_CONCURRENCY_SPSC_ATOMIC})
elseif(MRING_CONCURRENCY_MODE STREQUAL "spsc-padded")
    set(MRING_CONFIG_CONCURRENCY_MODE ${MRING_CONCURRENCY_SPSC_PADDED})
elseif(MRING_CONCURRENCY_MODE STREQUAL "spsc-shadow")
    set(MRING_CONFIG_CONCURRENCY_MODE ${MRING_CONCURRENCY_SPSC_SHADOW})
elseif(MRING_CONCURRENCY_MODE STREQUAL "spsc-padded-shadow")
    set(MRING_CONFIG_CONCURRENCY_MODE ${MRING_CONCURRENCY_SPSC_PADDED_SHADOW})
else()
    message(FATAL_ERROR "Invalid MRING_CONCURRENCY_MODE")
endif()

if(MRING_CONFIG_CONCURRENCY_MODE EQUAL MRING_CONCURRENCY_SPSC_PADDED OR
   MRING_CONFIG_CONCURRENCY_MODE EQUAL MRING_CONCURRENCY_SPSC_PADDED_SHADOW)
    if(NOT MRING_CACHE_LINE_SIZE MATCHES "^[0-9]+$")
        message(FATAL_ERROR "MRING_CACHE_LINE_SIZE must be an integer")
    endif()
    math(EXPR MRING_CACHE_LINE_REMAINDER "${MRING_CACHE_LINE_SIZE} & (${MRING_CACHE_LINE_SIZE} - 1)")
    if(MRING_CACHE_LINE_SIZE LESS 8 OR NOT MRING_CACHE_LINE_REMAINDER EQUAL 0)
        message(FATAL_ERROR "MRING_CACHE_LINE_SIZE must be a power of two and at least 8")
    endif()
    math(EXPR MRING_CONFIG_ID "${MRING_CONFIG_CONCURRENCY_MODE} * 1000000 + ${MRING_CACHE_LINE_SIZE}")
else()
    set(MRING_CONFIG_ID ${MRING_CONFIG_CONCURRENCY_MODE})
endif()

configure_file(
    ${CMAKE_CURRENT_SOURCE_DIR}/include/mring_config.h.in
    ${CMAKE_CURRENT_BINARY_DIR}/generated/include/mring_config.h
    @ONLY)

add_library(micoring src/mring.c src/mring_zc.c)
add_library(micoring::micoring ALIAS micoring)

target_compile_features(micoring PUBLIC c_std_99)
target_compile_definitions(micoring PUBLIC MRING_CONFIG_ID=${MRING_CONFIG_ID})
target_include_directories(micoring
    PUBLIC
        $<BUILD_INTERFACE:${CMAKE_CURRENT_BINARY_DIR}/generated/include>
        $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
        $<INSTALL_INTERFACE:include>)

if(MRING_STRICT_WARNINGS)
    if(MSVC)
        target_compile_options(micoring PRIVATE /W4 /WX)
    else()
        target_compile_options(micoring PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Werror)
    endif()
endif()

install(TARGETS micoring EXPORT micoringTargets)
install(FILES include/mring.h include/mring_zc.h ${CMAKE_CURRENT_BINARY_DIR}/generated/include/mring_config.h DESTINATION include)

install(EXPORT micoringTargets FILE micoringTargets.cmake NAMESPACE micoring:: DESTINATION lib/cmake/micoring)

write_basic_package_version_file(
    ${CMAKE_CURRENT_BINARY_DIR}/micoringConfigVersion.cmake
    VERSION ${PROJECT_VERSION}
    COMPATIBILITY SameMajorVersion)

configure_package_config_file(
    ${CMAKE_CURRENT_SOURCE_DIR}/cmake/micoringConfig.cmake.in
    ${CMAKE_CURRENT_BINARY_DIR}/micoringConfig.cmake
    INSTALL_DESTINATION lib/cmake/micoring)

install(FILES
    ${CMAKE_CURRENT_BINARY_DIR}/micoringConfig.cmake
    ${CMAKE_CURRENT_BINARY_DIR}/micoringConfigVersion.cmake
    DESTINATION lib/cmake/micoring)

if(MRING_BUILD_TESTS)
    enable_language(CXX)
    add_subdirectory(tests)
endif()

if(MRING_BUILD_BENCHMARKS)
    add_subdirectory(benchmarks)
endif()
