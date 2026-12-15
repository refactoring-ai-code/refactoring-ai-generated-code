cmake_minimum_required(VERSION 3.31)
project(GenesisCpp LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
# This sealed profile uses headers and translation units without C++ module imports.
set(CMAKE_CXX_SCAN_FOR_MODULES OFF)
find_package(ZLIB 1.3.1 REQUIRED)

add_library(cpp_logic STATIC src/normalize.cpp src/scale.cpp)
target_include_directories(cpp_logic PUBLIC include)
target_compile_definitions(cpp_logic PRIVATE GENESIS_OFFSET=2)
target_compile_options(cpp_logic PRIVATE -fprofile-instr-generate -fcoverage-mapping)
target_link_libraries(cpp_logic PRIVATE ZLIB::ZLIB)

add_executable(cpp_tests tests/test_main.cpp)
target_link_libraries(cpp_tests PRIVATE cpp_logic)
target_link_options(cpp_tests PRIVATE -fprofile-instr-generate)

enable_testing()
add_test(NAME disabled COMMAND cpp_tests disabled)
add_test(NAME enabled COMMAND cpp_tests enabled)
set_tests_properties(disabled enabled PROPERTIES SKIP_RETURN_CODE 77)
