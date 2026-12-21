#pragma once
#include <QObject>
#include <QCoreApplication>
#include <QDebug>
#include "panel.qpb.h"

using namespace fsttm::panel::v1;

// What QML reads (an Act with args, as her card sends it) and writes (a ScreenWrite).
class Probe : public QObject {
    Q_OBJECT
    Q_PROPERTY(fsttm::panel::v1::Act act READ act CONSTANT)
    Q_PROPERTY(fsttm::panel::v1::ScreenWrite sw READ sw WRITE setSw NOTIFY swChanged)
public:
    Probe() {
        Arg a; a.setKey("volume"); a.setValue("40");
        Arg b; b.setKey("room"); b.setValue("\"kitchen\"");
        m_act.setPath("music/volume");
        m_act.setArgs({a, b});
    }
    Act act() const { return m_act; }
    ScreenWrite sw() const { return m_sw; }
    void setSw(const ScreenWrite &s) { m_sw = s; emit swChanged(); }
    Q_INVOKABLE void report(int repeated, const QString &body, bool clientType) {
        m_repeated = repeated; m_body = body; m_client = clientType;
    }
    Q_INVOKABLE void finish() {
        const QString want = "{\"path\":\"music/volume\",\"args\":{\"volume\":\"40\",\"room\":\"\\\"kitchen\\\"\"}}";
        bool ok1 = m_repeated == 2, ok2 = m_body == want;
        bool ok3 = m_sw.guests().size() == 1 && m_sw.guests().at(0).title() == "Song"
                   && m_sw.guests().at(0).kind() == "music";
        qInfo().noquote() << (ok1 ? "PASS" : "FAIL") << "Repeater over Act.args: delegates =" << m_repeated;
        qInfo().noquote() << (ok2 ? "PASS" : "FAIL") << "plugin_call body from QML:" << m_body;
        qInfo().noquote() << (ok3 ? "PASS" : "FAIL") << "ScreenWrite.guests written from QML: n ="
                          << m_sw.guests().size()
                          << (m_sw.guests().isEmpty() ? QString() : m_sw.guests().at(0).title());
        qInfo().noquote() << (m_client ? "PASS" : "FAIL") << "QML gRPC client type (Panel client) creatable";
        QCoreApplication::exit(ok1 && ok2 && ok3 && m_client ? 0 : 1);
    }
signals:
    void swChanged();
private:
    Act m_act;
    ScreenWrite m_sw;
    int m_repeated = -1;
    QString m_body;
    bool m_client = false;
};
