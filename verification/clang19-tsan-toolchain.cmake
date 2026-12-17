# WSL Ubuntu 24.04 host toolchain for executable Clang 19 TSan tests.
set(CMAKE_C_COMPILER "/usr/bin/clang-19")
set(CMAKE_CXX_COMPILER "/usr/bin/clang++-19")
set(CMAKE_AR "/usr/bin/llvm-ar-19")
set(CMAKE_RANLIB "/usr/bin/llvm-ranlib-19")
set(CMAKE_C_FLAGS "-fsanitize=thread -fno-omit-frame-pointer" CACHE STRING "" FORCE)
set(CMAKE_CXX_FLAGS "-fsanitize=thread -fno-omit-frame-pointer" CACHE STRING "" FORCE)
set(CMAKE_EXE_LINKER_FLAGS "-fsanitize=thread" CACHE STRING "" FORCE)
