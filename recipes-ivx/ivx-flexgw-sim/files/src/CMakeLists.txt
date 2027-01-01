# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.22)
project(ivx-flexgw-sim CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Threads REQUIRED)
find_package(PkgConfig REQUIRED)
# Static: the image has no jsoncpp, and one program is no reason to bring it.
find_library(JSONCPP libjsoncpp.a REQUIRED)
pkg_check_modules(GRPC REQUIRED IMPORTED_TARGET grpc++ protobuf)
pkg_check_modules(CRYPTO REQUIRED IMPORTED_TARGET libcrypto)
find_program(PROTOC protoc REQUIRED)
find_program(GRPC_CPP_PLUGIN grpc_cpp_plugin REQUIRED)
# The Databroker's interface files, as kuksa-databroker installs them (kuksa/val/v1, v2).
set(KUKSA_PROTOS "" CACHE PATH "Directory with kuksa/val/v1 and kuksa/val/v2")

set(generated "${CMAKE_CURRENT_BINARY_DIR}/proto")
file(MAKE_DIRECTORY "${generated}")
foreach(name kuksa/val/v1/types kuksa/val/v1/val kuksa/val/v2/types kuksa/val/v2/val)
    set(out "${generated}/${name}.pb.cc" "${generated}/${name}.grpc.pb.cc")
    add_custom_command(OUTPUT ${out}
        COMMAND "${PROTOC}" "-I${KUKSA_PROTOS}" "--cpp_out=${generated}" "--grpc_out=${generated}"
                "--plugin=protoc-gen-grpc=${GRPC_CPP_PLUGIN}" "${KUKSA_PROTOS}/${name}.proto"
        DEPENDS "${KUKSA_PROTOS}/${name}.proto" VERBATIM)
    list(APPEND sources ${out})
endforeach()

add_library(kuksa STATIC ${sources})
target_include_directories(kuksa PUBLIC "${generated}")
target_link_libraries(kuksa PUBLIC PkgConfig::GRPC)

add_library(parts STATIC values.cpp can_route.cpp moving.cpp follows.cpp)
target_compile_options(parts PRIVATE -Wall -Wextra)
target_link_libraries(parts PUBLIC "${JSONCPP}")

add_executable(ivx-flexgw-sim main.cpp broker.cpp)
target_compile_options(ivx-flexgw-sim PRIVATE -Wall -Wextra)
target_link_libraries(ivx-flexgw-sim PRIVATE parts kuksa PkgConfig::CRYPTO Threads::Threads)
install(TARGETS ivx-flexgw-sim RUNTIME DESTINATION bin)

# The same program with a laptop's door in it, for a test unit alone (recipe ivx-probe).
option(IVX_PROBE "Build ivx-probe in ivx-flexgw-sim's stead" OFF)
if(IVX_PROBE)
    set_target_properties(ivx-flexgw-sim PROPERTIES OUTPUT_NAME ivx-probe)
    target_sources(ivx-flexgw-sim PRIVATE probe.cpp)
    target_compile_definitions(ivx-flexgw-sim PRIVATE IVX_PROBE)
endif()

add_executable(parts-test test.cpp probe.cpp)
target_link_libraries(parts-test PRIVATE parts)
enable_testing()
add_test(NAME parts COMMAND parts-test)
