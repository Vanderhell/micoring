set(MRING_CONFIG_CONCURRENCY_MODE 2)
set(MRING_CACHE_LINE_SIZE 64)
set(MRING_CONFIG_ID ${MRING_CONFIG_CONCURRENCY_MODE})
get_filename_component(MICORING_ROOT "${CMAKE_CURRENT_LIST_DIR}/../../.." ABSOLUTE)
set(generated_dir "${CMAKE_BINARY_DIR}/generated")
file(MAKE_DIRECTORY "${generated_dir}")
configure_file("${MICORING_ROOT}/include/mring_config.h.in"
    "${generated_dir}/mring_config.h" @ONLY)
idf_component_register(SRCS "main.c" "${MICORING_ROOT}/src/mring.c"
    "${MICORING_ROOT}/src/mring_zc.c"
    INCLUDE_DIRS "${generated_dir}" "${MICORING_ROOT}/include"
    REQUIRES esp_driver_spi esp_driver_gpio esp_hw_support esp_mm)
target_compile_definitions(${COMPONENT_LIB} PUBLIC MRING_CONFIG_ID=${MRING_CONFIG_ID})
