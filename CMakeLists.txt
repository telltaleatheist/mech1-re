cmake_minimum_required(VERSION 3.20)
# mw1-original: the game is C++20 (mw3-re's standard).
project(MechWarrior CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# A package build (tools/build_package.py) keeps the build machine's folders
# out of the program: __FILE__ in failsafes and in SDL's asserts names
# mech1-re/, SDL/ and build/ instead, and on Windows the PDB is named without
# its folder (tools/package/check_paths.py checks every shipped file). It must
# come before any target, SDL's and the audio libraries' included.
option(MECHWARRIOR_TRIM_PATHS "Name source files relative to the tree in the program (packages)" OFF)
if(MECHWARRIOR_TRIM_PATHS)
    set(mechwarrior_path_maps "${CMAKE_SOURCE_DIR}=mech1-re")
    if(MECHWARRIOR_SDL_SOURCE_DIR)
        list(APPEND mechwarrior_path_maps "${MECHWARRIOR_SDL_SOURCE_DIR}=SDL")
    endif()
    list(APPEND mechwarrior_path_maps "${CMAKE_BINARY_DIR}=build")  # last: it may sit inside the tree, and the last match wins
    foreach(path_map IN LISTS mechwarrior_path_maps)
        string(REGEX REPLACE "=.*" "" from "${path_map}")
        if(MSVC)
            file(TO_NATIVE_PATH "${from}/" native_from)
            add_compile_options("/d1trimfile:${native_from}" "/d1trimfile:${from}/")
        else()
            add_compile_options("-ffile-prefix-map=${path_map}")
        endif()
    endforeach()
    if(MSVC)
        add_link_options("/PDBALTPATH:%_PDB%")
    endif()
endif()

# Our JSON reader (data/, the story file), shared by the game library and the music (src/Audio).
add_library(mechwarrior_json STATIC src/Support/Json.cpp)
target_compile_features(mechwarrior_json PUBLIC cxx_std_20)

# Our own screen (src/Video): the canvas the game draws into.
add_subdirectory(src/Video)

add_library(mechwarrior_original STATIC
    src/Original/campaign_graphics.cpp
    src/Original/Campaign/MW_MAIN_081B.cpp
    src/Original/Campaign/MW_MAIN_081B_RESOURCES.cpp
    src/Original/Campaign/MW_MAIN_081B_TEXT.cpp
    src/Original/Campaign/MW_MAIN_081B_PLANET.cpp
    src/Original/Campaign/MW_MAIN_081B_REPAIR.cpp
    src/Original/Campaign/MW_MAIN_081B_PILOTS.cpp
    src/Original/Campaign/MW_MAIN_081B_TRAVEL.cpp
    src/Original/Campaign/MW_MAIN_081B_ECONOMY.cpp
    src/Original/Campaign/MW_MAIN_081B_CONTRACTS.cpp
    src/Original/Campaign/MW_MAIN_081B_DEPLOYMENT.cpp
    src/Original/Campaign/MW_MAIN_081B_OPTIONS.cpp
    src/Original/Campaign/MW_MAIN_SAVE_FORMAT.cpp
    src/Original/Campaign/MW_MAIN_081B_SAVE.cpp
    src/Original/Campaign/MW_MAIN_081B_NEWS.cpp
    src/Original/Campaign/MW_MAIN_081B_UI.cpp
    src/Original/Campaign/MW_MAIN_081B_SERVICE.cpp
    src/Original/Campaign/MW_MAIN_081B_MARKET.cpp
    src/Original/Campaign/MW_MAIN_081B_INPUT.cpp
    src/Original/Campaign/MW_MAIN_081B_STARTUP.cpp
    src/Original/Campaign/MW_MAIN_081B_EVENTS.cpp
    src/Original/Campaign/MW_MAIN_081B_EVENT_UI.cpp
    src/Original/Campaign/MW_MAIN_081B_DISK.cpp
    src/Original/Memory/MW_MAIN_1090.cpp
    src/Original/Memory/MW_MAIN_1090_OPTIONS.cpp
    src/Original/Memory/MW_MAIN_1090_LAYOUT.cpp
    src/Original/Memory/MW_0806_STATE.cpp
    src/Original/Memory/NativeStart.cpp
    src/Original/Memory/BtechStartImage.cpp
    src/Original/Launcher/MW_0806.cpp
    src/Original/Combat/BTECH_0810.cpp
    src/Original/Combat/BTECH_0810_IMPORT.cpp
    src/Original/Combat/BTECH_0810_PLATFORM.cpp
    src/Original/Combat/BTECH_0810_RESOURCES.cpp
    src/Original/Combat/BTECH_0810_WORLD.cpp
    src/Original/Combat/BTECH_0810_STARTUP.cpp
    src/Original/Combat/BTECH_0810_INPUT.cpp
    src/Original/Runtime/BTECH_1BF5_INPUT.cpp
    src/Original/Runtime/BTECH_1BF5_KEYBOARD.cpp
    src/Original/Combat/BTECH_0810_POSE.cpp
    src/Original/Combat/BTECH_0810_ANIMATION.cpp
    src/Original/Combat/BTECH_0810_MECH_TICK.cpp
    src/Original/Combat/BTECH_0810_SURFACE.cpp
    src/Original/Combat/BTECH_0810_MOVEMENT.cpp
    src/Original/Combat/BTECH_0810_DAMAGE.cpp
    src/Original/Combat/BTECH_17FB_DAMAGE.cpp
    src/Original/Combat/BTECH_0810_WEAPON_GEOMETRY.cpp
    src/Original/Combat/BTECH_0810_WEAPONS.cpp
    src/Original/Combat/BTECH_0810_PROJECTILES.cpp
    src/Original/Combat/BTECH_0810_PLAYER_CONTROLS.cpp
    src/Original/Combat/BTECH_0810_AI_MOTION.cpp
    src/Original/Combat/BTECH_0810_AI_WEAPONS.cpp
    src/Original/Combat/BTECH_0810_NAVIGATION.cpp
    src/Original/Combat/BTECH_0810_TACTICS.cpp
    src/Original/Combat/BTECH_0810_TACTICAL_NAVIGATION.cpp
    src/Original/Combat/BTECH_0810_AI.cpp
    src/Original/Combat/BTECH_0810_MAIN.cpp
    src/Original/Combat/BTECH_17FB_TACTICS.cpp
    src/Original/Combat/BTECH_0810_EFFECTS.cpp
    src/Original/Combat/BTECH_0810_SCENE.cpp
    src/Original/Memory/BTECH_304E_POSE.cpp
    src/Original/Memory/BTECH_304E_SCENE.cpp
    src/Original/Combat/BTECH_0810_ORDERING.cpp
    src/Original/Combat/BTECH_17FB_ORDERING.cpp
    src/Original/Combat/BTECH_17FB_ORDERS.cpp
    src/Original/Combat/BTECH_17FB_PANELS.cpp
    src/Original/Combat/BTECH_17FB_SCREEN.cpp
    src/Original/Combat/BTECH_17FB_MAP.cpp
    src/Original/Combat/BTECH_0810_COCKPIT.cpp
    src/Original/Combat/BTECH_0810_HUD.cpp
    src/Original/Combat/BTECH_0810_HUD_TEXT.cpp
    src/Original/Combat/BTECH_0810_RADAR.cpp
    src/Original/Combat/BTECH_0810_WEAPON_HUD.cpp
    src/Original/Combat/BTECH_0810_TARGET_HUD.cpp
    src/Original/Combat/BTECH_17FB_RADAR.cpp
    src/Original/Video/BTECH_2A36_PRESENT.cpp
    src/Original/Combat/BTECH_0810_GAUGES.cpp
    src/Original/Combat/BTECH_17FB_HUD.cpp
    src/Original/Combat/BTECH_0810_BRIEFING.cpp
    src/Original/Combat/BTECH_0810_DIALOGS.cpp
    src/Original/Combat/BTECH_0810_INSPECTION.cpp
    src/Original/Combat/BTECH_0810_STAGE_RECOVERY.cpp
    src/Original/Combat/BTECH_0810_RESULTS.cpp
    src/Original/Combat/BTECH_0810_RENDER.cpp
    src/Original/Combat/BTECH_0810_CONTROLS.cpp
    src/Original/Combat/BTECH_17FB_STATE.cpp
    src/Original/Audio/BTECH_1ADF.cpp
    src/Original/Audio/BTECH_1ADF_INSTALL.cpp
    src/Original/Audio/BTECH_229C.cpp
    src/Original/Audio/BTECH_0810_SOUND.cpp
    src/Original/Audio/BTECH_2134.cpp
    src/Original/Runtime/BTECH_0810_STREAMS.cpp
    src/Original/Runtime/BTECH_0810_DIVISION.cpp
    src/Original/Runtime/BTECH_0810_EXIT.cpp
    src/Original/Runtime/BTECH_0810_HEAP.cpp
    src/Original/Runtime/BTECH_1BF5_TAGS.cpp
    src/Original/Runtime/BTECH_1BF5_CLEANUP.cpp
    src/Original/Runtime/BTECH_1BF5_INSTALL.cpp
    src/Original/Runtime/BTECH_1BF5_DIVIDE.cpp
    src/Original/Runtime/BTECH_1BF5_ARCHIVE.cpp
    src/Original/Runtime/BTECH_1BF5_PLATFORM.cpp
    src/Original/Geometry/BTECH_22B6_RESOURCES.cpp
    src/Original/Geometry/BTECH_22B6_WORLD.cpp
    src/Original/Geometry/BTECH_22B6_STARTUP.cpp
    src/Original/Geometry/BTECH_22B6_CAMERA.cpp
    src/Original/Geometry/BTECH_22B6_COMPOSITION.cpp
    src/Original/Geometry/BTECH_22B6_RESOURCE_RENDER.cpp
    src/Original/Geometry/BTECH_22B6_VERTEX_CACHE.cpp
    src/Original/Geometry/BTECH_22B6_POLYGON_COLOURS.cpp
    src/Original/Geometry/BTECH_22B6_WIDE_POLYGONS.cpp
    src/Original/Geometry/BTECH_22B6_WORD_POLYGONS.cpp
    src/Original/Geometry/BTECH_22B6_WIDE_CLIP.cpp
    src/Original/Combat/BTECH_0810_GEOMETRY.cpp
    src/Original/Geometry/BTECH_22B6_HORIZON.cpp
    src/Original/Geometry/BTECH_22B6_PROJECTION.cpp
    src/Original/Geometry/BTECH_22B6_DIVISION.cpp
    src/Original/Video/BTECH_1BF5.cpp
    src/Original/Video/BTECH_2A36.cpp
    src/Original/Video/BTECH_1BF5_BITMAPS.cpp
    src/Original/Video/BTECH_2A36_BITMAPS.cpp
    src/Original/Video/BTECH_2A36_BLIT.cpp
    src/Original/Video/BTECH_2A36_CAPTURE.cpp
    src/Original/Video/BTECH_1BF5_SCREENS.cpp
    src/Original/Video/BTECH_1BF5_SHAPES.cpp
    src/Original/Video/BTECH_1BF5_ELLIPSE.cpp
    src/Original/Video/BTECH_1BF5_POLYGONS.cpp
    src/Original/Video/BTECH_1BF5_POLYGON_CLIP.cpp
    src/Original/Video/BTECH_1BF5_POLYGON_EDGES.cpp
    src/Original/Video/BTECH_1BF5_LINES.cpp
    src/Original/Video/BTECH_2A36_POLYGONS.cpp
    src/Original/Video/BTECH_2A36_LINES.cpp
    src/Original/Video/BTECH_2A36_PIXELS.cpp
    src/Original/Video/BTECH_2A36_CANVAS.cpp
    src/Original/Video/BTECH_1BF5_PIXELS.cpp
    src/Original/Video/BTECH_2A36_SPANS.cpp
    src/Original/Video/BTECH_2A36_SCREENS.cpp
    src/Original/Combat/BTECH_CAMPAIGN_TRANSFER.cpp
    src/Original/Memory/BTECH_304E.cpp
    src/Original/Memory/BTECH_304E_WORLD.cpp
    src/Original/Memory/BTECH_304E_SOUND.cpp
    src/Original/Memory/BTECH_304E_STARTUP.cpp
    src/Original/Memory/BTECH_304E_ORDERS.cpp
    src/Original/Memory/BTECH_304E_RUNTIME.cpp
    src/Original/Memory/BTECH_304E_VIDEO.cpp
    src/Original/Memory/BTECH_304E_COCKPIT.cpp
    src/Original/Memory/BTECH_304E_RENDER.cpp
    src/Original/Memory/BTECH_304E_POLYGONS.cpp
    src/Original/Memory/BTECH_2FEB.cpp
    src/Original/Memory/BTECH_1ADF_STATE.cpp
    src/Original/Memory/BTECH_1BF5_STATE.cpp
    src/Original/Memory/BTECH_22B6_DATA.cpp
    src/Support/CombatPlatform.cpp
    src/Support/CombatRecord.cpp
    src/Support/VideoMode.cpp
    src/Support/CombatInstallation.cpp
    src/Support/BtechImage.cpp
    src/Original/Memory/MW_MAIN_1090_EVENTS.cpp
    src/Original/Memory/MW_MAIN_1AA5.cpp
    src/Original/Memory/MW_MAIN_28BE.cpp
    src/Original/Memory/MW_MAIN_0F41_STATE.cpp
    src/Original/Runtime/MW_MAIN_0F41.cpp
    src/Original/Runtime/MW_MAIN_0F41_SYNTH.cpp
    src/Original/Runtime/MW_MAIN_0800.cpp
    src/Original/Memory/MW_EGA_0800_STATE.cpp
    src/Original/Video/MW_EGA_0800.cpp
    src/Support/GameFiles.cpp
    src/Support/PortDiagnostics.cpp
    src/Support/Problem.cpp
    src/Support/StorySpan.cpp
    src/Support/MidiAddress.cpp
    src/Support/Sha256.cpp
    src/Support/EventLog.cpp
    src/Support/Hmac.cpp
    src/Import/import_table.cpp
    src/Import/Story.cpp
    src/Import/Records.cpp
    src/Import/Events.cpp
    src/Import/StoryHost.cpp
    src/Rules/rule_table.cpp
    src/Rules/new_campaign_fields.cpp
    src/Rules/Rules.cpp
    src/Rules/RulesHost.cpp
    src/Support/NativePieces.cpp
    src/Ui/ui_table.cpp
    src/Ui/ui_actions.cpp
    src/Ui/Ui.cpp
    src/Ui/UiHost.cpp)
target_include_directories(mechwarrior_original PUBLIC src/include)
target_link_libraries(mechwarrior_original PUBLIC mechwarrior_json mechwarrior_video)
set_target_properties(mechwarrior_original PROPERTIES POSITION_INDEPENDENT_CODE ON)

# Unit tests for our own support code (no SDL, no game files): ctest.
option(MECHWARRIOR_BUILD_TESTS "Build the unit tests" ON)
if(MECHWARRIOR_BUILD_TESTS)
    enable_testing()
    add_executable(json_test tests/json_test.cpp src/Support/Json.cpp)
    add_test(NAME json COMMAND json_test)
    # The log keeps every line whoever writes it (src/Support/LogStreams.cpp); its file in the build folder.
    add_executable(log_streams_test tests/log_streams_test.cpp src/Support/LogStreams.cpp)
    target_include_directories(log_streams_test PRIVATE src)
    add_test(NAME log_streams COMMAND log_streams_test "${CMAKE_CURRENT_BINARY_DIR}/log_streams_test.log")
    # The canvas (src/Video, G1): pages, palette codes' colours, present().
    add_executable(canvas_test tests/canvas_test.cpp)
    target_link_libraries(canvas_test PRIVATE mechwarrior_video)
    add_test(NAME canvas COMMAND canvas_test)
    add_executable(story_test tests/story_test.cpp src/Import/Story.cpp src/Import/import_table.cpp src/Import/Records.cpp src/Import/Events.cpp src/Support/Json.cpp src/Support/Sha256.cpp src/Support/Hmac.cpp
        src/Support/BtechImage.cpp)
    target_include_directories(story_test PRIVATE src/include)
    add_test(NAME story COMMAND story_test)
    add_executable(records_test tests/records_test.cpp src/Import/Records.cpp src/Import/Events.cpp src/Import/Story.cpp src/Support/Json.cpp
        src/Support/Sha256.cpp src/Support/Hmac.cpp src/Support/BtechImage.cpp)
    target_include_directories(records_test PRIVATE src/include)
    add_test(NAME records COMMAND records_test)
    # Needs the player's files (MW1O_GAME, MW1O_BTECH_REFERENCE, MW1O_BTECH_1990); skipped without them.
    add_executable(btech_revisions_test tests/btech_revisions_test.cpp src/Import/Story.cpp src/Import/Records.cpp src/Import/Events.cpp
        src/Import/import_table.cpp src/Support/Json.cpp src/Support/Sha256.cpp src/Support/Hmac.cpp src/Support/BtechImage.cpp)
    target_include_directories(btech_revisions_test PRIVATE src/include)
    add_test(NAME btech_revisions COMMAND btech_revisions_test)
    set_tests_properties(btech_revisions PROPERTIES SKIP_RETURN_CODE 77)
    # The UI words (story/words.json) against the player's exes, in memory (MW1O_GAME,
    # optionally MW1O_BTECH_REFERENCE and MW1O_MAIN_1989); and the words' doors and refusals on made-up files.
    add_executable(words_exe_test tests/words_exe_test.cpp src/Import/Story.cpp src/Import/Records.cpp src/Import/Events.cpp
        src/Import/import_table.cpp src/Ui/ui_table.cpp src/Support/Json.cpp src/Support/Sha256.cpp src/Support/Hmac.cpp src/Support/BtechImage.cpp)
    target_include_directories(words_exe_test PRIVATE src/include)
    add_test(NAME words_exe COMMAND words_exe_test)
    set_tests_properties(words_exe PROPERTIES SKIP_RETURN_CODE 77)
    add_executable(words_test tests/words_test.cpp src/Import/Story.cpp src/Import/Records.cpp src/Import/Events.cpp
        src/Support/Json.cpp src/Support/Sha256.cpp src/Support/Hmac.cpp src/Support/BtechImage.cpp)
    target_include_directories(words_test PRIVATE src/include)
    add_test(NAME words COMMAND words_test)
    # data/rules against the rule table's hashes (no game files), and the
    # rules' strict reading on made-up files.
    add_executable(rules_test tests/rules_test.cpp src/Rules/Rules.cpp src/Rules/rule_table.cpp src/Rules/new_campaign_fields.cpp src/Support/Json.cpp
        src/Support/Sha256.cpp)
    add_test(NAME rules COMMAND rules_test "${CMAKE_CURRENT_SOURCE_DIR}/data")
    # The rule table against the player's exes (MW1O_GAME, optionally MW1O_BTECH_REFERENCE); skipped without them.
    add_executable(rules_exe_test tests/rules_exe_test.cpp src/Rules/rule_table.cpp src/Support/BtechImage.cpp src/Support/Sha256.cpp)
    target_include_directories(rules_exe_test PRIVATE src/include)
    add_test(NAME rules_exe COMMAND rules_exe_test)
    set_tests_properties(rules_exe PROPERTIES SKIP_RETURN_CODE 77)
    # data/ui against the layout table's hashes (no game files), and its strict reading.
    add_executable(ui_test tests/ui_test.cpp src/Ui/Ui.cpp src/Ui/ui_table.cpp src/Ui/ui_actions.cpp src/Import/import_table.cpp src/Support/Json.cpp src/Support/Sha256.cpp)
    target_include_directories(ui_test PRIVATE src/include)
    add_test(NAME ui COMMAND ui_test "${CMAKE_CURRENT_SOURCE_DIR}/data")
    # The layout table against the player's exes; skipped without them.
    add_executable(ui_exe_test tests/ui_exe_test.cpp src/Ui/ui_table.cpp src/Support/BtechImage.cpp src/Support/Sha256.cpp)
    target_include_directories(ui_exe_test PRIVATE src/include)
    add_test(NAME ui_exe COMMAND ui_exe_test)
    set_tests_properties(ui_exe PROPERTIES SKIP_RETURN_CODE 77)
    # The whole import at start (story, rules, ui, MW_MAIN's and BTECH's
    # importers) on the player's files; any refusal fails. Skipped without them.
    # The program's start constants and file names against the player's exes; skipped without them.
    add_executable(start_exe_test tests/start_exe_test.cpp)
    target_link_libraries(start_exe_test PRIVATE mechwarrior_original)
    add_test(NAME start_exe COMMAND start_exe_test)
    set_tests_properties(start_exe PROPERTIES SKIP_RETURN_CODE 77)
    add_executable(import_exe_test tests/import_exe_test.cpp)
    target_link_libraries(import_exe_test PRIVATE mechwarrior_original)
    # Combat's drawing on the canvas (G3, G4): the pen and the game's planar form.
    add_executable(ega_canvas_writer_test tests/ega_canvas_writer_test.cpp)
    target_include_directories(ega_canvas_writer_test PRIVATE src/Original/Video)
    target_link_libraries(ega_canvas_writer_test PRIVATE mechwarrior_original)
    add_test(NAME ega_canvas_writer COMMAND ega_canvas_writer_test)
    # The C runtime's kept rules (B5): the near heap's exhaustion and fragmentation, the 1989 long divide.
    add_executable(runtime_test tests/runtime_test.cpp)
    target_link_libraries(runtime_test PRIVATE mechwarrior_original)
    add_test(NAME runtime COMMAND runtime_test)
    # The game's files at play (B6): each rule, on files the test makes; the save's file half, by field.
    add_executable(game_files_test tests/game_files_test.cpp)
    target_link_libraries(game_files_test PRIVATE mechwarrior_original)
    add_test(NAME game_files COMMAND game_files_test "${CMAKE_CURRENT_BINARY_DIR}/game_files_work")
    add_executable(save_roundtrip_test tests/save_roundtrip_test.cpp)
    target_link_libraries(save_roundtrip_test PRIVATE mechwarrior_original)
    find_package(Python3 COMPONENTS Interpreter)
    if(Python3_FOUND)
        add_test(NAME save_roundtrip COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tests/save_roundtrip.py"
            --program $<TARGET_FILE:save_roundtrip_test> --data "${CMAKE_CURRENT_SOURCE_DIR}/data" --work "${CMAKE_CURRENT_BINARY_DIR}/save_roundtrip_work")
    endif()
    # The story's runs of words (story_span.h): bounds, gaps and stops. No game files.
    add_executable(story_span_test tests/story_span_test.cpp)
    target_link_libraries(story_span_test PRIVATE mechwarrior_original)
    add_test(NAME story_span COMMAND story_span_test)
    # Combat's start rows (B4f): each by its id, and every stop of their reader by its message.
    add_executable(start_rows_test tests/start_rows_test.cpp)
    target_link_libraries(start_rows_test PRIVATE mechwarrior_original)
    add_test(NAME start_rows COMMAND start_rows_test "${CMAKE_CURRENT_SOURCE_DIR}/data")
    # Combat's file records (B4e): a file that ends early is refused by name; the game's banks cut, when it is there.
    add_executable(combat_records_test tests/combat_records_test.cpp)
    target_link_libraries(combat_records_test PRIVATE mechwarrior_original)
    target_include_directories(combat_records_test PRIVATE src)
    add_test(NAME combat_records COMMAND combat_records_test "${CMAKE_CURRENT_BINARY_DIR}/combat_records_work")
    # A connected joystick in both games (H3): calibration and reads on fake axes.
    add_executable(joystick_test tests/joystick_test.cpp)
    target_link_libraries(joystick_test PRIVATE mechwarrior_original)
    add_test(NAME joystick COMMAND joystick_test)
    add_test(NAME import_exe COMMAND import_exe_test "${CMAKE_CURRENT_SOURCE_DIR}/data" "${CMAKE_CURRENT_BINARY_DIR}/import_exe_work")
    set_tests_properties(import_exe PROPERTIES SKIP_RETURN_CODE 77)
endif()

# BTECH.EXE's unpacked image on stdout, for tools/import/make_import_table.py.
add_executable(btech_image tools/import/btech_image.cpp src/Support/BtechImage.cpp)
target_include_directories(btech_image PRIVATE src/include)

# No text from MW1's exes in the tracked tree (docs/phase2/PLAN.md 7.4): the
# player's exes (MW1O_GAME, MW1O_BTECH_REFERENCE, MW1O_BTECH_1990) against
# git ls-files. Prints addresses and lengths, never the text; skipped without them.
if(MECHWARRIOR_BUILD_TESTS)
    find_package(Python3 COMPONENTS Interpreter)
    if(Python3_FOUND)
        add_test(NAME text_audit COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tools/phase2/text_audit.py" $<TARGET_FILE:btech_image>)
        set_tests_properties(text_audit PROPERTIES SKIP_RETURN_CODE 77)
        # The trace tools' palette rule against the port's, over every code (G1b).
        add_executable(palette_rule tests/palette_rule.cpp)
        target_link_libraries(palette_rule PRIVATE mechwarrior_video)
        add_test(NAME palette_rule COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tools/trace/test_palette.py" $<TARGET_FILE:palette_rule>)
    endif()
endif()


option(MECHWARRIOR_BUILD_SDL "Build the playable SDL3 game" ON)
if(MECHWARRIOR_BUILD_SDL)
    add_subdirectory(src/Audio)
    set(MECHWARRIOR_SDL_SOURCE_DIR "" CACHE PATH "Optional existing SDL3 source tree; never downloaded")
    if(MECHWARRIOR_SDL_SOURCE_DIR)
        set(SDL_SHARED ON CACHE BOOL "" FORCE)
        set(SDL_STATIC OFF CACHE BOOL "" FORCE)
        set(SDL_TESTS OFF CACHE BOOL "" FORCE)
        set(SDL_INSTALL OFF CACHE BOOL "" FORCE)
        add_subdirectory("${MECHWARRIOR_SDL_SOURCE_DIR}" "${CMAKE_CURRENT_BINARY_DIR}/sdl3")
    else()
        find_package(SDL3 3.4 CONFIG REQUIRED)
    endif()
    # The shared setup kit (extern/re-kit, a submodule; DESIGN.md there): finding the player's copy in a
    # folder or an archive, the launcher contract (--status, --setup). It reads archives through libarchive with
    # zlib and liblzma, static in packages (built from pinned sources, as mech3-re's), else the system's; without
    # it setup reads folders only.
    # tools/deps/build_archive.sh's prefix first (mac or linux), then tools/windows/build_deps_archive.cmd's.
    if(APPLE)
        set(MECHWARRIOR_DEPS_PLATFORM mac)
    else()
        set(MECHWARRIOR_DEPS_PLATFORM linux)
    endif()
    find_path(MECHWARRIOR_LIBARCHIVE_INCLUDE archive.h
              HINTS "${CMAKE_SOURCE_DIR}/deps/archive/include" "${CMAKE_SOURCE_DIR}/build-deps/${MECHWARRIOR_DEPS_PLATFORM}/prefix/include" /opt/homebrew/opt/libarchive/include /usr/local/opt/libarchive/include)
    find_library(MECHWARRIOR_LIBARCHIVE_LIB NAMES archive archive_static
                 HINTS "${CMAKE_SOURCE_DIR}/deps/archive/lib" "${CMAKE_SOURCE_DIR}/build-deps/${MECHWARRIOR_DEPS_PLATFORM}/prefix/lib" /opt/homebrew/opt/libarchive/lib /usr/local/opt/libarchive/lib)
    if(MECHWARRIOR_LIBARCHIVE_INCLUDE AND MECHWARRIOR_LIBARCHIVE_LIB)
        set(REKIT_LIBARCHIVE_INCLUDE "${MECHWARRIOR_LIBARCHIVE_INCLUDE}" CACHE PATH "" FORCE)
        set(REKIT_LIBARCHIVE_LIB "${MECHWARRIOR_LIBARCHIVE_LIB}" CACHE FILEPATH "" FORCE)
    endif()
    if(NOT EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/extern/re-kit/CMakeLists.txt")
        message(FATAL_ERROR "extern/re-kit is missing: git submodule update --init")
    endif()
    add_subdirectory(extern/re-kit "${CMAKE_CURRENT_BINARY_DIR}/re-kit")
    set(MECHWARRIOR_VERSION "dev" CACHE STRING "The program's version, as --status reports it (packages set it)")
    # A release's tag (mw1r-vX.Y.Z), stamped in the program for the launcher (src/Setup/BuildTag.cpp); empty otherwise.
    set(MECHWARRIOR_RELEASE_TAG "" CACHE STRING "The release's tag, mw1r-vX.Y.Z (release packages set it)")
    if(NOT MECHWARRIOR_RELEASE_TAG STREQUAL "" AND NOT MECHWARRIOR_RELEASE_TAG MATCHES "^mw1r-v[0-9]+\\.[0-9]+\\.[0-9]+$")
        message(FATAL_ERROR "MECHWARRIOR_RELEASE_TAG is a release's tag, mw1r-vX.Y.Z, or empty: ${MECHWARRIOR_RELEASE_TAG}")
    endif()
    # The Setup's AppId the program looks for in the registry (src/SDL/SDLSetup.cpp, setup_record_names): the
    # release's, read from tools/package/installer.iss, or a stand-in a test build gives (build_package.py
    # --setup-appid) with its Setup made with the same one, so an installed test copy takes the Setup's path without
    # touching a real install. A release's tag goes only with the release's own.
    file(STRINGS "${CMAKE_CURRENT_SOURCE_DIR}/tools/package/installer.iss" MECHWARRIOR_ISS_APPID
         REGEX "^#define ReleaseGuid \"[0-9A-F-]+\"")  # a CRLF checkout's lines keep their CR
    list(LENGTH MECHWARRIOR_ISS_APPID MECHWARRIOR_ISS_APPID_LINES)
    string(REGEX REPLACE "^#define ReleaseGuid \"([0-9A-F-]+)\".*$" "\\1" MECHWARRIOR_ISS_APPID "${MECHWARRIOR_ISS_APPID}")
    # CMake's regular expressions have no {n}.
    set(MECHWARRIOR_GUID_PATTERN "^[0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F]-[0-9A-F][0-9A-F][0-9A-F][0-9A-F]-[0-9A-F][0-9A-F][0-9A-F][0-9A-F]-[0-9A-F][0-9A-F][0-9A-F][0-9A-F]-[0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F][0-9A-F]$")
    if(NOT MECHWARRIOR_ISS_APPID_LINES EQUAL 1 OR NOT MECHWARRIOR_ISS_APPID MATCHES "${MECHWARRIOR_GUID_PATTERN}")
        message(FATAL_ERROR "tools/package/installer.iss has no one '#define ReleaseGuid \"<GUID>\"' line")
    endif()
    set(MECHWARRIOR_SETUP_APPID "${MECHWARRIOR_ISS_APPID}" CACHE STRING "The Setup's AppId, a GUID in capitals (a test build's stand-in)")
    if(NOT MECHWARRIOR_SETUP_APPID MATCHES "${MECHWARRIOR_GUID_PATTERN}")
        message(FATAL_ERROR "MECHWARRIOR_SETUP_APPID is a GUID in capitals, without braces: ${MECHWARRIOR_SETUP_APPID}")
    endif()
    if(NOT MECHWARRIOR_RELEASE_TAG STREQUAL "" AND NOT MECHWARRIOR_SETUP_APPID STREQUAL MECHWARRIOR_ISS_APPID)
        message(FATAL_ERROR "A release (${MECHWARRIOR_RELEASE_TAG}) has the release's AppId, not the stand-in ${MECHWARRIOR_SETUP_APPID}")
    endif()
    set_source_files_properties(src/SDL/SDLSetup.cpp PROPERTIES COMPILE_DEFINITIONS
                                "MECHWARRIOR_SETUP_APPID=\"${MECHWARRIOR_SETUP_APPID}\";MECHWARRIOR_RELEASE_APPID=\"${MECHWARRIOR_ISS_APPID}\"")
    # The 1.0.0-1.0.2 Setups' known-files table (tools/package/known_files.py writes it), compiled in for the old-install
    # clear (src/Setup/OldInstalls.cpp).
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/tools/package/known-files.txt")
    file(READ "${CMAKE_CURRENT_SOURCE_DIR}/tools/package/known-files.txt" MECHWARRIOR_KNOWN_FILES)
    file(CONFIGURE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/generated/Setup/KnownFiles.h" @ONLY
         CONTENT "#pragma once\n// Generated from tools/package/known-files.txt.\ninline constexpr const char* kKnownFilesTable = R\"KF(@MECHWARRIOR_KNOWN_FILES@)KF\";\n")
    add_library(mechwarrior_setup STATIC src/Setup/Setup.cpp src/Setup/FileCheck.cpp src/Setup/GameFilesTable.cpp src/Setup/ProgramRecord.cpp
                src/Setup/OldInstalls.cpp)
    target_include_directories(mechwarrior_setup PUBLIC src PRIVATE "${CMAKE_CURRENT_BINARY_DIR}/generated")
    target_link_libraries(mechwarrior_setup PUBLIC rekit_core rekit_cabinets rekit_disc mechwarrior_original)  # InstallShield headers and disc images in the recipe; no CD audio or 3DS
    if(WIN32)
        target_link_libraries(mechwarrior_setup PUBLIC shell32 ole32)  # SHGetKnownFolderPath, CoTaskMemFree
    endif()
    add_library(mechwarrior_sdl STATIC
        src/SDL/SDLBackend_Main.cpp src/SDL/SDLBackend_Input.cpp src/SDL/SDLBackend_Time.cpp
        src/SDL/SDLBackend_Config.cpp
        src/SDL/SDLNotice.cpp src/Support/LogStreams.cpp
        src/SDL/SDLBackend_DebugControl.cpp
        src/SDL/SDLBackend_Pilot.cpp src/Support/SupportPilot.cpp src/Support/SupportPilotObservation.cpp
        src/SDL/SDLBackend_Video.cpp src/SDL/SDLPicture.cpp src/SDL/SDLBackend_CombatPlatform.cpp
        src/SDL/SDLBackend_CombatProcess.cpp src/SDL/SDLBackend_Audio.cpp
        src/SDL/SDLMenu.cpp)
    target_link_libraries(mechwarrior_sdl PUBLIC mechwarrior_original SDL3::SDL3 mechwarrior_audio
                          mechwarrior_setup  # the player's folder's names and order (src/Setup/Setup.h)
                          rekit_sdl_core)  # the kit's menu over the game (src/SDL/SDLMenu.cpp)
    if(NOT MSVC)
        target_link_libraries(mechwarrior_sdl PUBLIC m)
    endif()
    target_include_directories(mechwarrior_sdl PRIVATE src/SDL)
    add_executable(mechwarrior src/SDL/SDLMain.cpp src/SDL/SDLSetup.cpp src/Setup/BuildTag.cpp)
    target_link_libraries(mechwarrior PRIVATE mechwarrior_sdl mechwarrior_setup)
    if(TARGET rekit_sdl_core)
        target_link_libraries(mechwarrior PRIVATE rekit_sdl_core)
    endif()
    target_compile_definitions(mechwarrior PRIVATE MECHWARRIOR_VERSION="${MECHWARRIOR_VERSION}")
    if(NOT MECHWARRIOR_RELEASE_TAG STREQUAL "")
        target_compile_definitions(mechwarrior PRIVATE MECHWARRIOR_RELEASE_TAG="${MECHWARRIOR_RELEASE_TAG}")
    endif()
    if(MECHWARRIOR_BUILD_TESTS)
        # The recipe: the walk's verdicts, the install from a folder and from an archive, the carry-over, --status's
        # answer. Its game parts need the player's files (MW1O_GAME); without them only the game-free parts run.
        # The record and the stamp on the program itself: the same program stamped with a tag no release has.
        add_executable(mechwarrior_stamped src/SDL/SDLMain.cpp src/SDL/SDLSetup.cpp src/Setup/BuildTag.cpp)
        target_link_libraries(mechwarrior_stamped PRIVATE mechwarrior_sdl mechwarrior_setup rekit_test_build)  # a test program: the kit's test build (rekit/test_build.h)
        if(TARGET rekit_sdl_core)
            target_link_libraries(mechwarrior_stamped PRIVATE rekit_sdl_core)
        endif()
        target_compile_definitions(mechwarrior_stamped PRIVATE MECHWARRIOR_VERSION="0.0.1" MECHWARRIOR_RELEASE_TAG="mw1r-v0.0.1")
        add_executable(setup_test tests/setup_test.cpp)
        target_link_libraries(setup_test PRIVATE mechwarrior_setup rekit_test_build)
        target_include_directories(setup_test PRIVATE extern/re-kit/tests)
        add_test(NAME setup COMMAND setup_test "${CMAKE_CURRENT_BINARY_DIR}/setup_work")
        add_executable(old_installs_test tests/old_installs_test.cpp)
        target_link_libraries(old_installs_test PRIVATE mechwarrior_setup rekit_test_build)
        target_include_directories(old_installs_test PRIVATE extern/re-kit/tests)
        add_test(NAME old_installs COMMAND old_installs_test "${CMAKE_CURRENT_BINARY_DIR}/old_installs_work")
        # The catalog's download on the kit's screen, from a local catalog signed by the kit's test key (no network).
        add_executable(setup_download_test tests/setup_download_test.cpp src/SDL/SDLSetup.cpp src/Setup/BuildTag.cpp)
        target_link_libraries(setup_download_test PRIVATE mechwarrior_sdl mechwarrior_setup rekit_test_build)
        if(TARGET rekit_sdl_core)
            target_link_libraries(setup_download_test PRIVATE rekit_sdl_core)
        endif()
        target_include_directories(setup_download_test PRIVATE src/SDL
            extern/re-kit/tests extern/re-kit/third_party)
        add_test(NAME setup_download COMMAND setup_download_test "${CMAKE_CURRENT_BINARY_DIR}/setup_download_work")
        # Controllers through the real SDL host (H3b): virtual gamepads and joysticks, plugged in and taken out.
        add_executable(sdl_joystick_test tests/sdl_joystick_test.cpp)
        target_link_libraries(sdl_joystick_test PRIVATE mechwarrior_sdl rekit_test_build)
        target_include_directories(sdl_joystick_test PRIVATE src/SDL)
        add_test(NAME sdl_joystick COMMAND sdl_joystick_test)
        set_tests_properties(sdl_joystick PROPERTIES SKIP_RETURN_CODE 77)
        # The frame in the window, and the mouse in it (docs/WINDOW.md): no window is made on the screen.
        add_executable(picture_test tests/picture_test.cpp)
        target_link_libraries(picture_test PRIVATE mechwarrior_sdl rekit_test_build)
        target_include_directories(picture_test PRIVATE src/SDL)
        add_test(NAME picture COMMAND picture_test "${CMAKE_CURRENT_BINARY_DIR}/picture_work")
        # The kit's menu over the game, the host's half (src/SDL/SDLMenu.cpp), and RESET SETTINGS' part: hidden, silent.
        add_executable(menu_host_test tests/menu_host_test.cpp)
        target_link_libraries(menu_host_test PRIVATE mechwarrior_sdl rekit_test_build)
        target_include_directories(menu_host_test PRIVATE src/SDL)
        add_test(NAME menu_host COMMAND menu_host_test "${CMAKE_CURRENT_BINARY_DIR}/menu_host_work")
        # The music setting and its old keys (src/SDL/SDLBackend_Config.cpp).
        add_executable(music_setting_test tests/music_setting_test.cpp)
        target_include_directories(music_setting_test PRIVATE src/SDL)
        target_link_libraries(music_setting_test PRIVATE mechwarrior_sdl rekit_test_build)
        add_test(NAME music_setting COMMAND music_setting_test)
        # What the player is told at a refused start or a failsafe (src/SDL/SDLNotice.h).
        add_executable(notice_probe tests/notice_probe.cpp)
        target_include_directories(notice_probe PRIVATE src/SDL)
        target_link_libraries(notice_probe PRIVATE mechwarrior_sdl rekit_test_build)
        find_package(Python3 COMPONENTS Interpreter)
        if(Python3_FOUND)
            add_test(NAME notice COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tests/notice_test.py"
                --probe $<TARGET_FILE:notice_probe> --work "${CMAKE_CURRENT_BINARY_DIR}/notice_work")
            # The original soundtrack's render (tools/trace/render_music.py): every song, 44.1 kHz, not silent, as long
            # as the song. Needs the player's files (MW1O_GAME); skipped without them. About six minutes.
            add_test(NAME render_music COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tests/render_music_test.py"
                --port $<TARGET_FILE:mechwarrior> --work "${CMAKE_CURRENT_BINARY_DIR}/render_music_work")
            set_tests_properties(render_music PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 1800
                ENVIRONMENT "SDL_VIDEO_DRIVER=dummy;SDL_AUDIO_DRIVER=dummy;SDL_MAC_BACKGROUND_APP=1")
        endif()
    endif()
    if(WIN32)
        # The icon Explorer, the taskbar and the installer's shortcuts show, and the version details.
        set(MW1R_RC_VERSION "${MECHWARRIOR_VERSION}")
        set(MW1R_RC_NUMBERS "0,0,0,0")
        if(MW1R_RC_VERSION MATCHES "^([0-9]+)\\.([0-9]+)\\.([0-9]+)")
            set(MW1R_RC_NUMBERS "${CMAKE_MATCH_1},${CMAKE_MATCH_2},${CMAKE_MATCH_3},0")
        endif()
        configure_file(tools/package/mechwarrior.rc.in "${CMAKE_CURRENT_BINARY_DIR}/mechwarrior.rc" @ONLY)
        target_sources(mechwarrior PRIVATE "${CMAKE_CURRENT_BINARY_DIR}/mechwarrior.rc")
        # Paths are UTF-8 on Windows too.
        foreach(program mechwarrior mechwarrior_stamped setup_test old_installs_test setup_download_test notice_probe)
            if(MSVC AND TARGET ${program})
                target_sources(${program} PRIVATE tools/package/mechwarrior.manifest)
            endif()
        endforeach()
    endif()
    # A package's program opens no console window (tools/build_package.py
    # sets it). It still writes to redirected stdout/stderr, and a start
    # without a game folder logs to mechwarrior.log beside the saves.
    option(MECHWARRIOR_WINDOWS_GUI "Windows: link mechwarrior as a GUI program (no console)" OFF)
    if(MSVC AND MECHWARRIOR_WINDOWS_GUI)
        target_link_options(mechwarrior PRIVATE /SUBSYSTEM:WINDOWS /ENTRY:mainCRTStartup)
    endif()
    # The music soundfont (docs/phase5/NO_EMULATION_PLAN.md, S2): the programs in data/music/soundfont_programs.txt,
    # cut from FluidR3 GM by tools/soundfont/subset.py and refused unless it hashes as data/music pins. Its source is
    # fetched once per machine (tools/deps/fetch_soundfont.sh), as libarchive's is: a build never downloads.
    find_package(Python3 REQUIRED COMPONENTS Interpreter)
    # MW1O_SOUNDFONT_SOURCE when set, else the cached choice (a reconfigure the build itself runs sees no
    # environment), else build-deps.
    set(MECHWARRIOR_SOUNDFONT_SOURCE "" CACHE FILEPATH "A copy of fluid-soundfont_3.1.orig.tar.gz (default build-deps/soundfont)")
    if(DEFINED ENV{MW1O_SOUNDFONT_SOURCE})
        set(MECHWARRIOR_SOUNDFONT_SOURCE "$ENV{MW1O_SOUNDFONT_SOURCE}" CACHE FILEPATH "" FORCE)
    elseif(NOT MECHWARRIOR_SOUNDFONT_SOURCE)
        set(MECHWARRIOR_SOUNDFONT_SOURCE "${CMAKE_CURRENT_SOURCE_DIR}/build-deps/soundfont/fluid-soundfont_3.1.orig.tar.gz"
            CACHE FILEPATH "" FORCE)
    endif()
    if(NOT EXISTS "${MECHWARRIOR_SOUNDFONT_SOURCE}")
        message(FATAL_ERROR "The music soundfont's source is missing: ${MECHWARRIOR_SOUNDFONT_SOURCE}\n"
            "Fetch it once: tools/deps/fetch_soundfont.sh (Windows: python tools\\soundfont\\subset.py fetch), "
            "or set MW1O_SOUNDFONT_SOURCE to a copy of fluid-soundfont_3.1.orig.tar.gz.")
    endif()
    set(MECHWARRIOR_SOUNDFONT "${CMAKE_CURRENT_BINARY_DIR}/soundfont/FluidR3_GM-subset.sf2")
    add_custom_command(OUTPUT "${MECHWARRIOR_SOUNDFONT}"
        COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tools/soundfont/subset.py" generate
            --source "${MECHWARRIOR_SOUNDFONT_SOURCE}" --out "${MECHWARRIOR_SOUNDFONT}"
        DEPENDS tools/soundfont/subset.py data/music/soundfont_programs.txt data/music/soundfont_subset.sha256
            "${MECHWARRIOR_SOUNDFONT_SOURCE}"
        COMMENT "Cutting the music soundfont from FluidR3 GM" VERBATIM)
    add_custom_target(mechwarrior_soundfont DEPENDS "${MECHWARRIOR_SOUNDFONT}")
    # Our data/ (the rules, the soundfont) beside the program, where the game looks for it;
    # copied on every build so an edited file is picked up.
    add_custom_target(mechwarrior_data ALL
        COMMAND ${CMAKE_COMMAND} -E copy_directory "${CMAKE_CURRENT_SOURCE_DIR}/data" "$<TARGET_FILE_DIR:mechwarrior>/data"
        COMMAND ${CMAKE_COMMAND} -E copy_if_different "${MECHWARRIOR_SOUNDFONT}" "$<TARGET_FILE_DIR:mechwarrior>/data/music"
        # The setup kit's settings for this game (its report page and catalogs), where the kit looks: beside the program.
        COMMAND ${CMAKE_COMMAND} -E copy_if_different "${CMAKE_CURRENT_SOURCE_DIR}/setup-kit-settings.json"
            "$<TARGET_FILE_DIR:mechwarrior>/setup-kit-settings.json")
    add_dependencies(mechwarrior_data mechwarrior_soundfont)
    add_dependencies(mechwarrior mechwarrior_data)
    if(TARGET SDL3::SDL3-shared)
        add_custom_command(TARGET mechwarrior POST_BUILD
            COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "$<TARGET_FILE:SDL3::SDL3-shared>" "$<TARGET_FILE_DIR:mechwarrior>")
    endif()
    # Play without the game's programs (docs/phase2/PLAN.md 8.5, 6f): the
    # traces on a copy of MW1O_GAME with its exes, then with every *.EXE and
    # *.COM deleted, each the same. Minutes, not seconds: skipped unless
    # MW1O_EXE_FREE=1 (and MW1O_GAME) is set; the gate runs it as its own step.
    if(MECHWARRIOR_BUILD_TESTS)
        find_package(Python3 COMPONENTS Interpreter)
        if(Python3_FOUND)
            add_test(NAME status_setup COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tests/status_setup_test.py"
                --program $<TARGET_FILE:mechwarrior> --stamped $<TARGET_FILE:mechwarrior_stamped>
                --tag "${MECHWARRIOR_RELEASE_TAG}" --work "${CMAKE_CURRENT_BINARY_DIR}/status_setup_work")
            add_test(NAME read_only_install COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tests/read_only_install_test.py"
                --port $<TARGET_FILE:mechwarrior> --work "${CMAKE_CURRENT_BINARY_DIR}/read_only_install_work")
            set_tests_properties(read_only_install PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 600)
            # The game's files are never written: the traces and a start leave a writable copy byte-identical.
            add_test(NAME never_written COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tests/never_written_test.py"
                --port $<TARGET_FILE:mechwarrior> --work "${CMAKE_CURRENT_BINARY_DIR}/never_written_work")
            set_tests_properties(never_written PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 900)
            add_test(NAME exe_free COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tools/trace/exe_free.py"
                --port $<TARGET_FILE:mechwarrior> --work "${CMAKE_CURRENT_BINARY_DIR}/exe_free_work")
            set_tests_properties(exe_free PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 3600)
            # The game-event logs (docs/phase5/NO_EMULATION_PLAN.md, T1): opt-in, MW1O_EVENTS=1.
            add_test(NAME events COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tools/trace/events.py"
                check --opt-in --port $<TARGET_FILE:mechwarrior> --work "${CMAKE_CURRENT_BINARY_DIR}/events_work")
            set_tests_properties(events PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 3600)
            # song: and sound: (event-log test aids) stay out of the game checks.
            add_test(NAME feed_calls COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tools/trace/test_feed_calls.py")
            set_tests_properties(feed_calls PROPERTIES ENVIRONMENT "MW1O_FEED_PORT=$<TARGET_FILE:mechwarrior>" TIMEOUT 600)
            # An unknown --only name is refused, so a run never tests less than was asked for.
            add_test(NAME trace_selection COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tools/trace/test_selection.py")
            # The snapshot schema (B1): its exchange fields are the save format's encoder's and cover every byte.
            add_test(NAME snap_schema COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tools/trace/test_schema.py")
            # The soundfont subset: the tool on a bank it builds, then the real subset against the pinned source
            # (its hash, its licence texts, and through TinySoundFont the same regions and samples as the full bank).
            add_executable(soundfont_render_test tests/soundfont_render_test.cpp)
            target_include_directories(soundfont_render_test SYSTEM PRIVATE extern/TinySoundFont)
            target_compile_definitions(soundfont_render_test PRIVATE _CRT_SECURE_NO_WARNINGS)
            add_test(NAME soundfont_subset COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tools/soundfont/test_subset.py"
                --renderer $<TARGET_FILE:soundfont_render_test>)
            add_test(NAME soundfont_bank COMMAND Python3::Interpreter -I "${CMAKE_CURRENT_SOURCE_DIR}/tools/soundfont/subset.py"
                check --source "${MECHWARRIOR_SOUNDFONT_SOURCE}" --renderer $<TARGET_FILE:soundfont_render_test>)
            set_tests_properties(soundfont_bank PROPERTIES TIMEOUT 600)
            # The music (src/Audio/Music, S3): the instrument table read strictly, and played on the subset.
            add_executable(music_test tests/music_test.cpp)
            target_link_libraries(music_test PRIVATE mechwarrior_audio)
            add_dependencies(music_test mechwarrior_soundfont)
            add_test(NAME music COMMAND music_test "${MECHWARRIOR_SOUNDFONT}" "${CMAKE_CURRENT_SOURCE_DIR}/data/music/instruments.json")
        endif()
        # The tone voice (src/Audio/ToneVoice, S5): our square, its place kept, no aliasing.
        add_executable(tone_voice_test tests/tone_voice_test.cpp)
        target_link_libraries(tone_voice_test PRIVATE mechwarrior_audio)
        add_test(NAME tone_voice COMMAND tone_voice_test)
    endif()
    if(MSVC)
        target_link_libraries(mechwarrior_sdl PUBLIC dbghelp)
        # Retain source locations in optimized builds for user crash reports.
        foreach(diagnostic_target mechwarrior_original mechwarrior_sdl mechwarrior)
            target_compile_options(${diagnostic_target} PRIVATE $<$<CONFIG:Release>:/Zi>)
        endforeach()
        target_link_options(mechwarrior PRIVATE $<$<CONFIG:Release>:/DEBUG:FULL>)
    endif()
endif()
# Every test runs with the kit's test switch (RE_KIT_TEST=1: the in-game
# menu's keys and hint off, no network), and on macOS as a silent background
# app (SDL reads both from the environment): a test's SDL never becomes a
# foreground app, takes the keyboard from whoever is at the machine, or plays
# through the speakers.
if(MECHWARRIOR_BUILD_TESTS)
    get_property(mw1_tests DIRECTORY PROPERTY TESTS)
    if(mw1_tests)
        set_property(TEST ${mw1_tests} APPEND PROPERTY ENVIRONMENT "RE_KIT_TEST=1")
        if(APPLE)
            set_property(TEST ${mw1_tests} APPEND PROPERTY ENVIRONMENT "SDL_MAC_BACKGROUND_APP=1" "SDL_AUDIO_DRIVER=dummy")
        endif()
    endif()
endif()
