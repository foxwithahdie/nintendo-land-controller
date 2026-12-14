# All tests run without a controller, a Wii U or any change to networking.
add_test(NAME controller-check-help COMMAND controller-check --help)

find_program(SYSTEM_PYTHON python3 PATHS /usr/bin NO_DEFAULT_PATH REQUIRED)
add_test(NAME launcher COMMAND "${SYSTEM_PYTHON}" "${CMAKE_CURRENT_SOURCE_DIR}/test_launcher.py")
add_test(NAME app-window COMMAND "${SYSTEM_PYTHON}" "${CMAKE_CURRENT_SOURCE_DIR}/test_app.py")
set_tests_properties(app-window PROPERTIES SKIP_RETURN_CODE 77)

# These compile against the patched Vanilla sources.
if(EXISTS "${VANILLA_SOURCE_DIR}/gui/ui/ui_sdl_pad.h")
    add_executable(touchpad-test test_touchpad.c)
    add_executable(sync-cancel-test test_sync_cancel.c)
    foreach(test IN ITEMS touchpad-test sync-cancel-test)
        set_target_properties(${test} PROPERTIES C_EXTENSIONS ON)
        target_include_directories(${test} PRIVATE "${VANILLA_SOURCE_DIR}/gui" "${VANILLA_SOURCE_DIR}/lib")
        # -UNDEBUG: the tests are made of assert(), which Release builds drop
        target_compile_options(${test} PRIVATE -UNDEBUG -Wall -Wextra -Werror -Wno-unused-parameter)
        target_link_libraries(${test} PRIVATE m)
        add_test(NAME ${test} COMMAND ${test})
    endforeach()
    target_link_libraries(touchpad-test PRIVATE PkgConfig::SDL2)
    # Only the functions under test are linked; the rest of the menu is dropped.
    target_compile_options(sync-cancel-test PRIVATE -ffunction-sections -fdata-sections)
    target_link_options(sync-cancel-test PRIVATE -Wl,--gc-sections)
else()
    message(STATUS "Vanilla is not patched yet: skipping the tests that need it")
endif()
