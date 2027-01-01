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

option(CORDA_BUILD_GRAFITE_NODE "Build the offline GRAFITE instrument node" OFF)
if(CORDA_BUILD_GRAFITE_NODE)
    if(NOT TARGET grafite::core)
        set(CORDA_GRAFITE_SOURCE "" CACHE PATH "Path to a GRAFITE checkout")
        if(NOT EXISTS "${CORDA_GRAFITE_SOURCE}/include/grafite/core/node.hpp")
            message(FATAL_ERROR "Set CORDA_GRAFITE_SOURCE or provide grafite::core")
        endif()
        add_subdirectory("${CORDA_GRAFITE_SOURCE}" grafite-host EXCLUDE_FROM_ALL)
    endif()
    add_library(grafite_corda_node STATIC src/instrument_node.cpp)
    add_library(grafite::corda_node ALIAS grafite_corda_node)
    target_link_libraries(grafite_corda_node PUBLIC grafite::corda grafite::core)
    if(PROJECT_IS_TOP_LEVEL AND BUILD_TESTING)
        add_executable(test_instrument_node tests/test_instrument_node.cpp)
        target_link_libraries(test_instrument_node PRIVATE grafite::corda_node)
        add_test(NAME instrument_node
            COMMAND "${Python3_EXECUTABLE}" -B
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/test_instrument_node.py"
                    "$<TARGET_FILE:test_instrument_node>")
    endif()
endif()

option(CORDA_BUILD_GRAFITE_SESSION "Build the optional GRAFITE session provider" OFF)
if(CORDA_BUILD_GRAFITE_SESSION)
    if(NOT TARGET grafite::corda_node OR NOT TARGET grafite::session)
        message(FATAL_ERROR "Corda sessions require CORDA_BUILD_GRAFITE_NODE and grafite::session")
    endif()
    find_package(Threads REQUIRED)
    add_library(grafite_corda_session STATIC src/session.cpp)
    target_link_libraries(grafite_corda_session PRIVATE Threads::Threads)
    add_library(grafite::corda_session ALIAS grafite_corda_session)
    target_link_libraries(grafite_corda_session PUBLIC grafite::corda_node grafite::session)
    if(PROJECT_IS_TOP_LEVEL)
        add_executable(corda_session apps/corda_session.cpp)
        target_link_libraries(corda_session PRIVATE grafite::corda_session)
        if(BUILD_TESTING)
            add_executable(test_corda_session tests/test_corda_session.cpp)
            target_link_libraries(test_corda_session PRIVATE grafite::corda_session)
            add_test(NAME corda_session
                COMMAND "${Python3_EXECUTABLE}" -B
                        "${CMAKE_CURRENT_SOURCE_DIR}/tests/test_corda_session.py"
                        "$<TARGET_FILE:test_corda_session>" "$<TARGET_FILE:corda_session>")
        endif()
    endif()
endif()
