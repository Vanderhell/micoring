add_executable(micoring_test_all ../src/mring.c test_all.c)
target_compile_features(micoring_test_all PRIVATE c_std_99)
target_compile_definitions(micoring_test_all PRIVATE MRING_TEST=1)
target_include_directories(micoring_test_all PRIVATE
    ${PROJECT_BINARY_DIR}/generated/include ${PROJECT_SOURCE_DIR}/include)

add_executable(micoring_zc_test ../src/mring_zc.c test_zc.c)
target_compile_features(micoring_zc_test PRIVATE c_std_99)
target_compile_definitions(micoring_zc_test PRIVATE MRING_TEST=1)
target_include_directories(micoring_zc_test PRIVATE
    ${PROJECT_BINARY_DIR}/generated/include ${PROJECT_SOURCE_DIR}/include)

add_executable(micoring_test_harness_selftest test_harness_selftest.c)
target_compile_features(micoring_test_harness_selftest PRIVATE c_std_99)

add_subdirectory(consumers/add_subdirectory_consumer)
add_subdirectory(consumers/cpp_consumer)

if(NOT MRING_CONCURRENCY_MODE STREQUAL "single-context")
    find_package(Threads REQUIRED)
    add_executable(micoring_spsc_stress spsc_stress.cpp ../src/mring.c)
    target_compile_features(micoring_spsc_stress PRIVATE c_std_99 cxx_std_11)
    target_compile_definitions(micoring_spsc_stress PRIVATE MRING_TEST=1)
    target_include_directories(micoring_spsc_stress PRIVATE
        ${PROJECT_BINARY_DIR}/generated/include ${PROJECT_SOURCE_DIR}/include)
    target_link_libraries(micoring_spsc_stress PRIVATE Threads::Threads)
endif()

if(MRING_CONCURRENCY_MODE STREQUAL "spsc-padded")
    add_executable(micoring_spsc_stress_padded_shadow spsc_stress.cpp ../src/mring.c)
    target_compile_features(micoring_spsc_stress_padded_shadow PRIVATE c_std_99 cxx_std_11)
    target_compile_definitions(micoring_spsc_stress_padded_shadow PRIVATE
        MRING_TEST=1 MRING_EXPERIMENT_PADDED_SHADOW=1 MRING_CONFIG_ID=${MRING_CONFIG_ID})
    target_include_directories(micoring_spsc_stress_padded_shadow PRIVATE
        ${PROJECT_BINARY_DIR}/generated/include ${PROJECT_SOURCE_DIR}/include)
    target_link_libraries(micoring_spsc_stress_padded_shadow PRIVATE Threads::Threads)
endif()

if(BUILD_TESTING)
    add_test(NAME micoring_runtime COMMAND micoring_test_all)
    add_test(NAME micoring_zero_copy_functional COMMAND micoring_zc_test)
    add_test(NAME micoring_harness_selftest COMMAND micoring_test_harness_selftest)
    add_test(NAME micoring_add_subdirectory_consumer COMMAND micoring_add_subdirectory_consumer)
    add_test(NAME micoring_cpp_consumer COMMAND micoring_cpp_consumer)

    function(mring_add_compile_fail_test name source)
        add_test(NAME "compile_fail_${name}"
            COMMAND ${CMAKE_COMMAND}
                -DPROJECT_BINARY_DIR=${PROJECT_BINARY_DIR}
                -DPROJECT_SOURCE_DIR=${PROJECT_SOURCE_DIR}
                -DC_COMPILER=${CMAKE_C_COMPILER}
                -DMSVC_COMPILER=${MSVC}
                -DTEST_SOURCE=${PROJECT_SOURCE_DIR}/tests/compile_fail/${source}
                -DTEST_NAME=${name}
                -DTEST_DEFINE=${ARGN}
                -P ${CMAKE_CURRENT_SOURCE_DIR}/run_compile_fail.cmake)
    endfunction()
    mring_add_compile_fail_test(duplicate_typed_prefix duplicate_typed_prefix.c)
    mring_add_compile_fail_test(incomplete_user_atomic_backend incomplete_user_atomic_backend.c)
    mring_add_compile_fail_test(invalid_concurrency_mode invalid_concurrency_mode.c)
    if(MRING_CONCURRENCY_MODE STREQUAL "spsc-atomic")
        mring_add_compile_fail_test(unsupported_atomic_backend unsupported_atomic_backend.c)
    endif()
    if(MRING_CONFIG_CONCURRENCY_MODE EQUAL 1)
        set(MRING_MISMATCH_CONFIG_ID 2)
    else()
        set(MRING_MISMATCH_CONFIG_ID 1)
    endif()
    mring_add_compile_fail_test(profile_id_mismatch profile_id_mismatch.c
        "-DMRING_CONFIG_ID=${MRING_MISMATCH_CONFIG_ID}")

    add_test(NAME micoring_install_consumer
        COMMAND ${CMAKE_COMMAND}
            -DPROJECT_BINARY_DIR=${PROJECT_BINARY_DIR}
            -DPROJECT_SOURCE_DIR=${PROJECT_SOURCE_DIR}
            "-DPARENT_GENERATOR=${CMAKE_GENERATOR}"
            "-DPARENT_GENERATOR_TOOLSET=${CMAKE_GENERATOR_TOOLSET}"
            "-DPARENT_C_COMPILER=${CMAKE_C_COMPILER}"
            "-DPARENT_CXX_COMPILER=${CMAKE_CXX_COMPILER}"
            "-DPARENT_MAKE_PROGRAM=${CMAKE_MAKE_PROGRAM}"
            "-DPARENT_MULTI_CONFIG=$<BOOL:${CMAKE_CONFIGURATION_TYPES}>"
            "-DPARENT_C_FLAGS=${CMAKE_C_FLAGS}"
            "-DPARENT_CXX_FLAGS=${CMAKE_CXX_FLAGS}"
            "-DPARENT_LINK_FLAGS=${CMAKE_EXE_LINKER_FLAGS}"
            "-DPARENT_MSVC_RUNTIME_LIBRARY=${CMAKE_MSVC_RUNTIME_LIBRARY}"
            -DCONFIGURATION=$<CONFIG>
            -P ${CMAKE_CURRENT_SOURCE_DIR}/run_install_consumer.cmake)

    if(TARGET micoring_spsc_stress)
        add_test(NAME micoring_spsc_stress COMMAND micoring_spsc_stress)
        set_tests_properties(micoring_spsc_stress PROPERTIES TIMEOUT 180)
    endif()
    if(NOT MRING_CONCURRENCY_MODE STREQUAL "single-context")
        add_executable(micoring_zc_stress zc_stress.cpp ../src/mring_zc.c)
        target_compile_features(micoring_zc_stress PRIVATE c_std_99 cxx_std_11)
        target_compile_definitions(micoring_zc_stress PRIVATE MRING_TEST=1)
        target_include_directories(micoring_zc_stress PRIVATE
            ${PROJECT_BINARY_DIR}/generated/include ${PROJECT_SOURCE_DIR}/include)
        target_link_libraries(micoring_zc_stress PRIVATE Threads::Threads)
        add_test(NAME micoring_zero_copy_spsc_stress COMMAND micoring_zc_stress)
        set_tests_properties(micoring_zero_copy_spsc_stress PROPERTIES TIMEOUT 300)
    endif()
    if(TARGET micoring_spsc_stress_padded_shadow)
        add_test(NAME micoring_spsc_stress_padded_shadow COMMAND micoring_spsc_stress_padded_shadow)
        set_tests_properties(micoring_spsc_stress_padded_shadow PROPERTIES TIMEOUT 180)
    endif()
endif()
