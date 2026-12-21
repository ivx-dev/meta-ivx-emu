#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include "probe.h"
#include "netcheck.h"

int main(int argc, char *argv[]) {
    QGuiApplication app(argc, argv);
    const QStringList a = app.arguments();
    if (int i = a.indexOf("--net"); i > 0 && i + 1 < a.size()) {
        int j = a.indexOf("--rounds");
        NetCheck net(a[i + 1], j > 0 && j + 1 < a.size() ? a[j + 1].toInt() : 30);
        net.start();
        return app.exec();
    }
    Probe probe;
    QQmlApplicationEngine engine;
    engine.rootContext()->setContextProperty("probe", &probe);
    QObject::connect(&engine, &QQmlApplicationEngine::objectCreationFailed, &app,
                     [] { QCoreApplication::exit(2); }, Qt::QueuedConnection);
    engine.loadFromModule("IvxCheck", "Main");
    return app.exec();
}
