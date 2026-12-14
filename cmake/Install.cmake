# Install layout, used by `cmake --install` and by the .deb and .rpm packages.
# Everything lives in <prefix>/lib/nintendo-land, mirroring the source tree, so
# the launcher and the app find their parts the same way in both places.
set(appdir lib/nintendo-land)

install(PROGRAMS nintendo-land DESTINATION ${appdir})
install(DIRECTORY app/nintendo_land DESTINATION ${appdir}/app
    PATTERN __pycache__ EXCLUDE)
install(FILES data/controllers.json data/nintendo-land.svg DESTINATION ${appdir}/data)
install(TARGETS controller-check RUNTIME DESTINATION ${appdir}/bin)
# The network helper runs as root through pkexec, so an installed copy must be
# root-owned, which a system package gives us.
install(PROGRAMS "${VANILLA_BINARY_DIR}/bin/vanilla" "${VANILLA_BINARY_DIR}/bin/vanilla-pipe"
    DESTINATION ${appdir}/vanilla/bin)
install(DIRECTORY "${VANILLA_BINARY_DIR}/share/vanilla" DESTINATION ${appdir}/vanilla/share)

install(CODE [[
    set(bindir "$ENV{DESTDIR}${CMAKE_INSTALL_PREFIX}/bin")
    file(MAKE_DIRECTORY "${bindir}")
    file(CREATE_LINK ../lib/nintendo-land/nintendo-land "${bindir}/nintendo-land" SYMBOLIC)
]])

set(LAUNCHER "${CMAKE_INSTALL_PREFIX}/bin/nintendo-land")
if(CMAKE_INSTALL_PREFIX STREQUAL "/usr/local")
    set(LAUNCHER nintendo-land) # packages set their own prefix
endif()
set(ICON nintendo-land)
configure_file(data/nintendo-land.desktop.in io.github.foxwithahdie.NintendoLand.desktop @ONLY)
install(FILES "${CMAKE_BINARY_DIR}/io.github.foxwithahdie.NintendoLand.desktop" DESTINATION share/applications)
install(FILES data/nintendo-land.svg DESTINATION share/icons/hicolor/scalable/apps)
install(FILES "${udev_rules}" DESTINATION lib/udev/rules.d)
install(FILES LICENSE DESTINATION share/doc/nintendo-land RENAME copyright)

set(CPACK_PACKAGE_NAME nintendo-land)
set(CPACK_PACKAGE_VERSION "${PROJECT_VERSION}")
set(CPACK_PACKAGE_CONTACT "https://github.com/foxwithahdie/nintendo-land-controller")
set(CPACK_PACKAGE_DESCRIPTION_SUMMARY "Use a Linux computer as a Wii U GamePad (built on Vanilla)")
set(CPACK_PACKAGING_INSTALL_PREFIX /usr)
set(CPACK_STRIP_FILES ON)
set(script_dir "${PROJECT_SOURCE_DIR}/cmake/packaging")

set(CPACK_DEBIAN_PACKAGE_SHLIBDEPS ON)
set(CPACK_DEBIAN_PACKAGE_DEPENDS
    "python3, python3-gi, gir1.2-gtk-3.0, pkexec, network-manager, procps, util-linux")
set(CPACK_DEBIAN_PACKAGE_SECTION games)
set(CPACK_DEBIAN_PACKAGE_CONTROL_EXTRA "${script_dir}/postinst")

set(CPACK_RPM_PACKAGE_LICENSE "GPL-2.0-only")
set(CPACK_RPM_PACKAGE_REQUIRES "python3, python3-gobject, gtk3, polkit, NetworkManager, procps-ng, util-linux")
set(CPACK_RPM_POST_INSTALL_SCRIPT_FILE "${script_dir}/postinst")
set(CPACK_RPM_EXCLUDE_FROM_AUTO_FILELIST_ADDITION
    /usr/lib/udev /usr/lib/udev/rules.d /usr/share/applications /usr/share/icons
    /usr/share/icons/hicolor /usr/share/icons/hicolor/scalable /usr/share/icons/hicolor/scalable/apps)
include(CPack)
