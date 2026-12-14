cmake_minimum_required(VERSION 3.21)
project(NintendoLand VERSION 0.1.0 LANGUAGES C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build configuration" FORCE)
endif()

option(NINTENDO_LAND_BUILD_VANILLA "Build Vanilla and its network helper" ON)
set(VANILLA_SOURCE_DIR "${PROJECT_SOURCE_DIR}/vanilla" CACHE PATH "Vanilla checkout (see scripts/fetch-vanilla)")
set(VANILLA_BINARY_DIR "${VANILLA_SOURCE_DIR}/build" CACHE PATH "Where Vanilla is built. A source checkout runs it from vanilla/build")
include(ProcessorCount)
ProcessorCount(cores)
if(cores EQUAL 0)
    set(cores 4)
endif()
set(VANILLA_BUILD_JOBS ${cores} CACHE STRING "Parallel jobs for the Vanilla build")

# ---- controller check --------------------------------------------------------
include(cmake/Controllers.cmake)
set(generated "${CMAKE_BINARY_DIR}/generated")
set(udev_rules "${CMAKE_BINARY_DIR}/70-nintendo-land-controllers.rules")
generate_controller_files("${PROJECT_SOURCE_DIR}/data/controllers.json"
    "${generated}/controller_list.h" "${udev_rules}")

find_package(PkgConfig REQUIRED)
pkg_check_modules(SDL2 REQUIRED IMPORTED_TARGET sdl2)

add_executable(controller-check src/controller_check.c)
set_target_properties(controller-check PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
target_include_directories(controller-check PRIVATE "${generated}")
target_link_libraries(controller-check PRIVATE PkgConfig::SDL2 m)
if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(controller-check PRIVATE -Wall -Wextra -Wpedantic)
endif()

# ---- Vanilla -------------------------------------------------------------
if(NINTENDO_LAND_BUILD_VANILLA)
    if(NOT EXISTS "${VANILLA_SOURCE_DIR}/CMakeLists.txt")
        message(FATAL_ERROR "Vanilla is missing from ${VANILLA_SOURCE_DIR}. Run scripts/fetch-vanilla first.")
    endif()
    # Vanilla is a separate CMake project that assumes it owns CMAKE_SOURCE_DIR,
    # so it is configured and built on its own.
    add_custom_target(vanilla ALL
        COMMAND "${CMAKE_COMMAND}" -S "${VANILLA_SOURCE_DIR}" -B "${VANILLA_BINARY_DIR}"
            "-DCMAKE_BUILD_TYPE=${CMAKE_BUILD_TYPE}"
            -DVANILLA_BUILD_GUI=ON -DVANILLA_BUILD_PIPE=ON
        COMMAND "${CMAKE_COMMAND}" --build "${VANILLA_BINARY_DIR}" --parallel "${VANILLA_BUILD_JOBS}"
        BYPRODUCTS "${VANILLA_BINARY_DIR}/bin/vanilla" "${VANILLA_BINARY_DIR}/bin/vanilla-pipe"
        COMMENT "Building Vanilla and vanilla-pipe"
        USES_TERMINAL VERBATIM
    )
endif()

include(CTest)
if(BUILD_TESTING)
    add_subdirectory(tests)
endif()

if(NINTENDO_LAND_BUILD_VANILLA)
    include(cmake/Install.cmake)
endif()
