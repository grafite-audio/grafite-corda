cmake_minimum_required(VERSION 3.21)
project(grafite_corda LANGUAGES CXX)

find_package(simdjson CONFIG REQUIRED)
find_package(OpenSSL REQUIRED COMPONENTS Crypto)

add_library(grafite_corda STATIC
    src/sample_bank.cpp
    src/rendered_voice.cpp
    src/impulse_voice.cpp
    src/polyphonic_player.cpp)
add_library(grafite::corda ALIAS grafite_corda)
target_compile_features(grafite_corda PUBLIC cxx_std_20)
target_include_directories(grafite_corda PUBLIC include)
target_link_libraries(grafite_corda PRIVATE simdjson::simdjson OpenSSL::Crypto)

if(PROJECT_IS_TOP_LEVEL)
    add_executable(corda_render apps/corda_render.cpp)
    target_link_libraries(corda_render PRIVATE grafite::corda)
    add_executable(corda_sequence apps/corda_sequence.cpp)
    target_link_libraries(corda_sequence PRIVATE grafite::corda)
    add_executable(benchmark_polyphony audit/benchmark_polyphony.cpp)
    target_link_libraries(benchmark_polyphony PRIVATE grafite::corda)
    include(CTest)
    if(BUILD_TESTING)
        find_package(Python3 REQUIRED COMPONENTS Interpreter)
        foreach(test_name IN ITEMS sample_bank rendered_voice impulse_voice polyphonic_player)
            add_executable(test_${test_name} tests/test_${test_name}.cpp)
            target_link_libraries(test_${test_name} PRIVATE grafite::corda)
            add_test(NAME ${test_name}
                COMMAND "${Python3_EXECUTABLE}" -B
                        "${CMAKE_CURRENT_SOURCE_DIR}/tests/test_${test_name}.py"
                        "$<TARGET_FILE:test_${test_name}>")
        endforeach()
        add_test(NAME sequence
            COMMAND "${Python3_EXECUTABLE}" -B
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/test_sequence.py"
                    "$<TARGET_FILE:corda_sequence>")
        set_tests_properties(rendered_voice impulse_voice PROPERTIES
            ENVIRONMENT "CORDA_RENDER=$<TARGET_FILE:corda_render>")
    endif()
endif()
