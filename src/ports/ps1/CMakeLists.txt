# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

cmake_minimum_required(VERSION 3.21)

project(macondo_ps1 LANGUAGES C CXX ASM)

if(NOT DEFINED MACONDO_GENERATED_DIR)
    message(FATAL_ERROR "Set MACONDO_GENERATED_DIR to the generated P-code/resource headers directory")
endif()

psn00bsdk_add_executable(macondo_ps1 GPREL main_native.c)
target_sources(macondo_ps1 PRIVATE
    main_native.c
    "${MACONDO_GENERATED_DIR}/maco_game.c"
    ../../ports/native/maco_core.c
    ../../ports/native/plat_ps1.c
    ../../hal/hal_ps1.c
    save.c)
target_include_directories(macondo_ps1 PRIVATE
    "${MACONDO_GENERATED_DIR}"
    "${CMAKE_CURRENT_SOURCE_DIR}/../native"
    "${CMAKE_CURRENT_SOURCE_DIR}/../common")
target_compile_definitions(macondo_ps1 PRIVATE MACONDO_PS1 MACONDO_NATIVE_AOT MACONDO_DISABLE_FILE_PCODE)
target_compile_options(macondo_ps1 PRIVATE -ffunction-sections -fdata-sections)
target_link_options(macondo_ps1 PRIVATE -Wl,--gc-sections)
psn00bsdk_add_cd_image(macondo_disc macondo_ps1 iso.xml DEPENDS macondo_ps1 system.cnf
    "${MACONDO_GENERATED_DIR}/ps1_textures.dat"
    "${MACONDO_GENERATED_DIR}/ps1_maps.dat"
    "${MACONDO_GENERATED_DIR}/ps1_audio.dat"
    "${MACONDO_GENERATED_DIR}/ps1_videos.dat")
