#pragma once
// --net HOST:PORT [--rounds N]: her panel over gRPC from the guest (through QEMU's NAT
// to 10.0.2.2). Stream first, then GetState, then N rounds of SetPrefs (voice toggled):
// each reply is a unary answer with her "prefs" event right behind it on the stream.
// Counts the prefs events that arrive per call, and their order against the reply.
#include <QObject>
#include <QTimer>
#include <QElapsedTimer>
#include <QCoreApplication>
#include <QDebug>
#include <QtGrpc/QGrpcHttp2Channel>
#include <QtGrpc/QGrpcCallReply>
#include <QtGrpc/QGrpcServerStream>
#include "panel.qpb.h"
#include "panel_client.grpc.qpb.h"

using namespace fsttm::panel::v1;

class NetCheck : public QObject {
    Q_OBJECT
public:
    NetCheck(const QString &hostport, int rounds) : m_rounds(rounds) {
        m_client.attachChannel(std::make_shared<QGrpcHttp2Channel>(QUrl("http://" + hostport)));
    }
    void start() {
        m_clock.start();
        m_stream = m_client.Stream(google::protobuf::Empty{});
        connect(m_stream.get(), &QGrpcServerStream::messageReceived, this, [this] {
            auto ev = m_stream->read<Event>();
            if (!ev) return;
            ++m_events;
            if (ev->hasPrefs()) {
                ++m_prefsEvents;
                if (m_waiting) { m_gotEvent = true; m_eventBeforeReply = !m_gotReply; settle(); }
                else ++m_stray;
            }
        });
        connect(m_stream.get(), &QGrpcServerStream::finished, this, [this](const QGrpcStatus &s) {
            qInfo() << "stream finished:" << s.message();
        });
        QTimer::singleShot(500, this, [this] {   // the stream is subscribed before anything is asked
            auto r = m_client.GetState(google::protobuf::Empty{});
            auto *raw = r.release();
            connect(raw, &QGrpcCallReply::finished, this, [this, raw](const QGrpcStatus &s) {
                auto st = raw->read<State>();
                qInfo().noquote() << "GetState:" << (s.isOk() ? "ok" : s.message())
                                  << "voice =" << (st && st->prefs().hasVoice() ? st->prefs().voice() : false)
                                  << "events so far =" << m_events;
                raw->deleteLater();
                round();
            });
        });
    }
private:
    void round() {
        if (m_done == m_rounds) return finish();
        Prefs p; p.setVoice(m_done % 2 == 0 ? false : true);
        m_waiting = true; m_gotReply = m_gotEvent = false;
        m_t0 = m_clock.elapsed();
        auto r = m_client.SetPrefs(p);
        auto *raw = r.release();
        connect(raw, &QGrpcCallReply::finished, this, [this, raw](const QGrpcStatus &s) {
            if (!s.isOk()) qInfo() << "SetPrefs failed:" << s.message();
            m_gotReply = true; raw->deleteLater(); settle();
        });
        m_timeout.singleShot(2000, this, [this, n = m_done] { if (m_waiting && m_done == n) { ++m_lost; next(); } });
    }
    void settle() {
        if (!(m_gotReply && m_gotEvent)) return;
        m_maxMs = qMax(m_maxMs, m_clock.elapsed() - m_t0);
        if (m_eventBeforeReply) ++m_before;
        next();
    }
    void next() { m_waiting = false; ++m_done; QTimer::singleShot(20, this, [this] { round(); }); }
    void finish() {
        qInfo().noquote() << (m_lost == 0 ? "PASS" : "FAIL") << "unary-then-stream over" << m_rounds
                          << "rounds: prefs events" << m_prefsEvents << "lost" << m_lost
                          << "stray" << m_stray << "| event before its reply" << m_before
                          << "| slowest round" << m_maxMs << "ms | all events" << m_events;
        QCoreApplication::exit(m_lost == 0 ? 0 : 1);
    }
    Panel::Client m_client;
    std::unique_ptr<QGrpcServerStream> m_stream;
    QElapsedTimer m_clock;
    QTimer m_timeout;
    int m_rounds, m_done = 0, m_lost = 0, m_stray = 0, m_before = 0, m_events = 0, m_prefsEvents = 0;
    bool m_waiting = false, m_gotReply = false, m_gotEvent = false, m_eventBeforeReply = false;
    qint64 m_t0 = 0, m_maxMs = 0;
};
