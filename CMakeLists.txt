cmake_minimum_required(VERSION 3.21)
project(grafite_corda LANGUAGES CXX)

find_package(simdjson CONFIG REQUIRED)
find_package(OpenSSL REQUIRED COMPONENTS Crypto)

add_library(grafite_corda STATIC src/sample_bank.cpp)
add_library(grafite::corda ALIAS grafite_corda)
target_compile_features(grafite_corda PUBLIC cxx_std_20)
target_include_directories(grafite_corda PUBLIC include)
target_link_libraries(grafite_corda PRIVATE simdjson::simdjson OpenSSL::Crypto)

if(PROJECT_IS_TOP_LEVEL)
    include(CTest)
    if(BUILD_TESTING)
        find_package(Python3 REQUIRED COMPONENTS Interpreter)
        add_executable(test_sample_bank tests/test_sample_bank.cpp)
        target_link_libraries(test_sample_bank PRIVATE grafite::corda)
        add_test(NAME sample_bank
            COMMAND "${Python3_EXECUTABLE}" -B
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/test_sample_bank.py"
                    "$<TARGET_FILE:test_sample_bank>")
    endif()
endif()
