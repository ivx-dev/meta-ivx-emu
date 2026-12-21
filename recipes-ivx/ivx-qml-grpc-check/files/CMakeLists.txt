cmake_minimum_required(VERSION 3.16)
project(ivx_qml_grpc_check LANGUAGES CXX)
find_package(Qt6 REQUIRED COMPONENTS Core Gui Qml Quick Protobuf ProtobufQuick ProtobufWellKnownTypes Grpc GrpcQuick)
qt_standard_project_setup(REQUIRES 6.8)

# panel.v1 as a static QML module: messages (QtProtobuf) and the client (QtGrpc).
qt_add_library(panelv1 STATIC)
qt_add_protobuf(panelv1 QML QML_URI fsttm.panel.v1 PROTO_FILES panel.proto)
qt_add_grpc(panelv1 CLIENT QML PROTO_FILES panel.proto)
target_link_libraries(panelv1 PUBLIC Qt6::ProtobufWellKnownTypes)

qt_add_executable(ivx-qml-grpc-check main.cpp probe.h netcheck.h)
qt_add_qml_module(ivx-qml-grpc-check URI IvxCheck QML_FILES Main.qml)
target_link_libraries(ivx-qml-grpc-check PRIVATE Qt6::Quick Qt6::Protobuf Qt6::ProtobufQuick
    Qt6::Grpc Qt6::GrpcQuick panelv1 panelv1plugin)
install(TARGETS ivx-qml-grpc-check RUNTIME DESTINATION bin)
