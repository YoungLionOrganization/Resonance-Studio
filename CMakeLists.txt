cmake_minimum_required(VERSION 3.21)
project(YoungLionResonanceStudio VERSION 0.1.0 LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
option(RESONANCE_INSTALLER "Enable native Qt Installer Framework packaging" OFF)
option(RESONANCE_OFFLINE_RUNTIME "Include a complete portable Python runtime (large offline installer)" OFF)
option(RESONANCE_SOURCE_BACKEND "Developer-only installer with Python source backend" OFF)
set(RESONANCE_COMPILED_BACKEND "" CACHE PATH "Compiled first-party ABI3 payload from scripts/compile_backend.py")
if(RESONANCE_INSTALLER AND UNIX AND NOT APPLE)
  find_program(_resonance_patchelf patchelf)
  if(_resonance_patchelf)
    # Must be set before find_package(Qt6), which generates QtDeploySupport.cmake.
    set(QT_DEPLOY_USE_PATCHELF ON)
  endif()
endif()
find_package(Qt6 6.4 REQUIRED COMPONENTS Core Gui Widgets Multimedia Network)
qt_standard_project_setup()
set(RESONANCE_PYTHON_PREFIX "" CACHE PATH "Relocatable platform-native Python prefix with qualified ACE dependencies (not a venv)")
set(RESONANCE_ACE_SOURCE "" CACHE PATH "Pinned ACE-Step source tree (no model weights required)")
if(RESONANCE_INSTALLER AND Qt6_VERSION VERSION_LESS 6.7)
  message(FATAL_ERROR "Installer deployment requires Qt 6.7 or newer")
endif()
qt_add_executable(resonance-studio src/main.cpp src/workspace.cpp src/workspace_settings.cpp src/workspace_runtime.cpp src/workspace_queue.cpp src/workspace_library.cpp src/workspace.h src/audio_player.cpp src/audio_player.h src/audio_library.cpp src/audio_library.h src/hardware_monitor.cpp src/hardware_monitor.h src/model_catalog.cpp src/model_catalog.h src/runtime_paths.cpp src/runtime_paths.h resources/studio.qrc)
set_target_properties(resonance-studio PROPERTIES AUTORCC ON)
target_link_libraries(resonance-studio PRIVATE Qt6::Core Qt6::Gui Qt6::Widgets Qt6::Multimedia Qt6::Network)
add_executable(resonance-cli src/cli.cpp src/local_session.h)
target_link_libraries(resonance-cli PRIVATE Qt6::Core Qt6::Network)
# Developer builds retain source files. Never copy the source backend into an
# installer app bundle (macOS installs the entire bundle).
if(NOT RESONANCE_INSTALLER)
  add_custom_target(resonance_worker ALL
    COMMAND ${CMAKE_COMMAND} -E copy_directory
      "${CMAKE_CURRENT_SOURCE_DIR}/backends/ace_step"
      "$<TARGET_FILE_DIR:resonance-studio>/backends/ace_step"
    VERBATIM)
endif()
if(RESONANCE_INSTALLER AND APPLE)
  set_target_properties(resonance-studio PROPERTIES MACOSX_BUNDLE TRUE
    MACOSX_BUNDLE_GUI_IDENTIFIER "xyz.younglion.resonance-studio"
    MACOSX_BUNDLE_BUNDLE_NAME "YoungLion Resonance Studio"
    MACOSX_BUNDLE_SHORT_VERSION_STRING "${PROJECT_VERSION}")
  install(TARGETS resonance-studio BUNDLE DESTINATION . COMPONENT studio)
  install(TARGETS resonance-cli RUNTIME DESTINATION resonance-studio.app/Contents/MacOS COMPONENT studio)
  set(RESONANCE_DATA_DIR resonance-studio.app/Contents/Resources)
  set_target_properties(resonance-cli PROPERTIES INSTALL_RPATH "@executable_path/../Frameworks")
else()
  install(TARGETS resonance-studio resonance-cli RUNTIME DESTINATION bin COMPONENT studio)
  set(RESONANCE_DATA_DIR share/resonance-studio)
endif()
if(RESONANCE_INSTALLER AND NOT RESONANCE_SOURCE_BACKEND)
  if(NOT EXISTS "${RESONANCE_COMPILED_BACKEND}/compiled-backend.json")
    message(FATAL_ERROR "Compiled installer payload required. Use scripts/build_installer.py.")
  endif()
  install(DIRECTORY "${RESONANCE_COMPILED_BACKEND}/backends/" DESTINATION ${RESONANCE_DATA_DIR}/backends COMPONENT studio)
  install(DIRECTORY "${RESONANCE_COMPILED_BACKEND}/mcp/" DESTINATION ${RESONANCE_DATA_DIR}/mcp COMPONENT mcp)
  install(FILES "${RESONANCE_COMPILED_BACKEND}/compiled-backend.json" DESTINATION ${RESONANCE_DATA_DIR} COMPONENT studio)
else()
  install(DIRECTORY backends/ace_step DESTINATION ${RESONANCE_DATA_DIR}/backends
    COMPONENT studio FILES_MATCHING PATTERN "*.py")
  install(FILES mcp/resonance_mcp.py DESTINATION ${RESONANCE_DATA_DIR}/mcp COMPONENT mcp)
endif()
install(FILES LICENSE DESTINATION ${RESONANCE_DATA_DIR} COMPONENT studio)
if(RESONANCE_INSTALLER)
  if(NOT IS_DIRECTORY "${RESONANCE_ACE_SOURCE}/acestep")
    message(FATAL_ERROR "Installer needs pinned ACE source. See docs/installer.md.")
  endif()
  if(RESONANCE_OFFLINE_RUNTIME)
  if(NOT RESONANCE_PYTHON_PREFIX)
    message(FATAL_ERROR "Offline installer requires a prepared portable Python prefix.")
  endif()
  if(EXISTS "${RESONANCE_PYTHON_PREFIX}/pyvenv.cfg" OR NOT IS_DIRECTORY "${RESONANCE_ACE_SOURCE}/acestep")
    message(FATAL_ERROR "Use a relocatable Python prefix, not a venv, and a valid ACE source tree.")
  endif()
  if(WIN32)
    set(_python "${RESONANCE_PYTHON_PREFIX}/python.exe")
  else()
    set(_python "${RESONANCE_PYTHON_PREFIX}/bin/python3")
  endif()
  if(NOT EXISTS "${_python}")
    message(FATAL_ERROR "Prepared Python interpreter not found: ${_python}")
  endif()
  execute_process(COMMAND "${_python}" -E -s "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_runtime.py"
    --ace-source "${RESONANCE_ACE_SOURCE}" --worker "${CMAKE_CURRENT_SOURCE_DIR}/backends/ace_step/local_worker.py"
    --expected-prefix "${RESONANCE_PYTHON_PREFIX}"
    RESULT_VARIABLE _runtime_status TIMEOUT 120)
  if(NOT _runtime_status EQUAL 0)
    message(FATAL_ERROR "Prepared runtime preflight failed")
  endif()
  install(DIRECTORY "${RESONANCE_PYTHON_PREFIX}/" DESTINATION ${RESONANCE_DATA_DIR}/runtime/python COMPONENT python USE_SOURCE_PERMISSIONS)
  endif()
  install(DIRECTORY "${RESONANCE_ACE_SOURCE}/" DESTINATION ${RESONANCE_DATA_DIR}/runtime/ace-source
    COMPONENT runtime USE_SOURCE_PERMISSIONS
    PATTERN ".git" EXCLUDE PATTERN ".venv" EXCLUDE PATTERN "checkpoints" EXCLUDE
    PATTERN "__pycache__" EXCLUDE PATTERN ".cache" EXCLUDE PATTERN "outputs" EXCLUDE
    PATTERN ".env" EXCLUDE PATTERN ".env.*" EXCLUDE PATTERN "*.pem" EXCLUDE
    PATTERN "*.key" EXCLUDE PATTERN "*.bin" EXCLUDE
    PATTERN "*.safetensors" EXCLUDE PATTERN "*.ckpt" EXCLUDE PATTERN "*.pt" EXCLUDE
    PATTERN "*.pth" EXCLUDE PATTERN "*.wav" EXCLUDE PATTERN "*.mp3" EXCLUDE)
  install(FILES scripts/check_runtime.py DESTINATION ${RESONANCE_DATA_DIR}/runtime COMPONENT runtime)
  install(FILES packaging/requirements-inference.in DESTINATION ${RESONANCE_DATA_DIR}/runtime COMPONENT runtime)
  if(UNIX AND NOT APPLE)
    set_target_properties(resonance-studio resonance-cli PROPERTIES INSTALL_RPATH "$ORIGIN/../lib")
    qt_generate_deploy_app_script(TARGET resonance-studio OUTPUT_SCRIPT deploy_script
      INCLUDE_PLUGINS qoffscreen qwayland)
  else()
    qt_generate_deploy_app_script(TARGET resonance-studio OUTPUT_SCRIPT deploy_script)
  endif()
  install(SCRIPT "${deploy_script}" COMPONENT studio)
  include(cmake/Installer.cmake)
endif()
include(CTest)
if(BUILD_TESTING)
  add_executable(native_core_tests tests/native_core.cpp src/audio_library.cpp src/hardware_monitor.cpp src/model_catalog.cpp src/runtime_paths.cpp)
  target_include_directories(native_core_tests PRIVATE src)
  target_link_libraries(native_core_tests PRIVATE Qt6::Core)
  add_executable(local_session_tests tests/local_session.cpp)
  target_include_directories(local_session_tests PRIVATE src)
  target_link_libraries(local_session_tests PRIVATE Qt6::Core Qt6::Network)
  add_test(NAME local_session COMMAND local_session_tests)
  set_tests_properties(local_session PROPERTIES TIMEOUT 30)
  add_test(NAME native_core COMMAND native_core_tests)
  add_test(NAME native_workspace COMMAND resonance-studio --smoke-test)
  set_tests_properties(native_workspace PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=offscreen" TIMEOUT 30)
  target_sources(resonance-studio PRIVATE tests/cli_smoke.cpp)
  target_compile_definitions(resonance-studio PRIVATE RESONANCE_CLI_SMOKE)
  target_compile_definitions(resonance-cli PRIVATE RESONANCE_CLI_SMOKE)
  add_test(NAME cli_read_only COMMAND resonance-studio --smoke-test --automation
    --cli-smoke-test $<TARGET_FILE:resonance-cli>)
  add_test(NAME cli_generation COMMAND resonance-studio --smoke-test --automation-generate
    --cli-smoke-test $<TARGET_FILE:resonance-cli>)
  add_test(NAME cli_control COMMAND resonance-studio --smoke-test --automation-generate
    --automation-control --automation-results --cli-smoke-test $<TARGET_FILE:resonance-cli>)
  add_test(NAME cli_headless COMMAND resonance-studio --smoke-test --headless --automation
    --cli-smoke-test $<TARGET_FILE:resonance-cli>)
  set_tests_properties(cli_read_only cli_generation cli_control cli_headless PROPERTIES
    ENVIRONMENT "QT_QPA_PLATFORM=offscreen" TIMEOUT 45
    PASS_REGULAR_EXPRESSION "CLI session smoke passed")
endif()
