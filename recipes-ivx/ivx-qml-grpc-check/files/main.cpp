#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include "probe.h"

int main(int argc, char *argv[]) {
    QGuiApplication app(argc, argv);
    Probe probe;
    QQmlApplicationEngine engine;
    engine.rootContext()->setContextProperty("probe", &probe);
    QObject::connect(&engine, &QQmlApplicationEngine::objectCreationFailed, &app,
                     [] { QCoreApplication::exit(2); }, Qt::QueuedConnection);
    engine.loadFromModule("IvxCheck", "Main");
    return app.exec();
}
