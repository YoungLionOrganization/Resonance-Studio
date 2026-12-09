cmake_minimum_required(VERSION 3.21)
project(YoungLionResonanceStudio VERSION 0.1.0 LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
find_package(Qt6 6.4 REQUIRED COMPONENTS Core Gui Widgets Multimedia)
qt_standard_project_setup()
qt_add_executable(resonance-studio src/main.cpp src/workspace.cpp src/workspace_settings.cpp src/workspace_queue.cpp src/workspace_library.cpp src/workspace.h src/audio_player.cpp src/audio_player.h src/audio_library.cpp src/audio_library.h src/hardware_monitor.cpp src/hardware_monitor.h src/model_catalog.cpp src/model_catalog.h src/runtime_paths.cpp src/runtime_paths.h resources/studio.qrc)
set_target_properties(resonance-studio PROPERTIES AUTORCC ON)
target_link_libraries(resonance-studio PRIVATE Qt6::Core Qt6::Gui Qt6::Widgets Qt6::Multimedia)
# Keep development and installed builds relocatable, including multi-config generators.
add_custom_target(resonance_worker ALL
  COMMAND ${CMAKE_COMMAND} -E copy_directory
    "${CMAKE_CURRENT_SOURCE_DIR}/backends/ace_step"
    "$<TARGET_FILE_DIR:resonance-studio>/backends/ace_step"
  VERBATIM)
install(TARGETS resonance-studio RUNTIME DESTINATION bin)
install(DIRECTORY backends/ace_step DESTINATION share/resonance-studio/backends
  FILES_MATCHING PATTERN "*.py")
include(CTest)
if(BUILD_TESTING)
  add_executable(native_core_tests tests/native_core.cpp src/audio_library.cpp src/hardware_monitor.cpp src/model_catalog.cpp src/runtime_paths.cpp)
  target_include_directories(native_core_tests PRIVATE src)
  target_link_libraries(native_core_tests PRIVATE Qt6::Core)
  add_test(NAME native_core COMMAND native_core_tests)
  add_test(NAME native_workspace COMMAND resonance-studio --smoke-test)
  set_tests_properties(native_workspace PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=offscreen" TIMEOUT 30)
endif()
