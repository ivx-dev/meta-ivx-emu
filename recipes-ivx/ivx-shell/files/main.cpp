// SPDX-License-Identifier: Apache-2.0
// ivx-shell: the IVX console's shell client of agl-compositor.
//
// It holds no geometry of its own: the background covers whatever output the compositor
// gives it (the output's mode comes from weston.ini, i.e. IVX_DISPLAY_* in the image, and
// that from the panel: the device tree's DSI panel node on the car, the virtio-gpu size in
// the emulator). Applications get the whole output (no panels, no activation region; an
// activation region equal to the output is refused by agl-compositor anyway).
// The agl_shell protocol part follows AGL's homescreen (apps/homescreen, Apache-2.0).
#include <QGuiApplication>
#include <QQmlContext>
#include <QQuickView>
#include <QScreen>
#include <QTimer>
#include <QtGui/qpa/qplatformnativeinterface.h>
#include <cstdio>
#include <cstring>
#include <systemd/sd-daemon.h>
#include <wayland-client.h>

#include "agl-shell-client-protocol.h"

namespace {

struct Shell {
    agl_shell *shell = nullptr;
    wl_output *output = nullptr;
    uint32_t version = 0;
    bool waiting = true, bound = false;
};

void bound_ok(void *data, agl_shell *) { auto *s = static_cast<Shell *>(data); s->waiting = false; s->bound = true; }
void bound_fail(void *data, agl_shell *) { auto *s = static_cast<Shell *>(data); s->waiting = false; s->bound = false; }

void app_state(void *data, agl_shell *shell, const char *app_id, uint32_t state)
{
    auto *s = static_cast<Shell *>(data);
    static const char *names[] = {"started", "terminated", "activated", "deactivated"};
    fprintf(stderr, "ivx-shell: %s %s\n", app_id, state < 4 ? names[state] : "?");
    if (state == AGL_SHELL_APP_STATE_STARTED && s->output)
        agl_shell_activate_app(shell, app_id, s->output);   // activate-by-default=false: the shell decides
}

void app_on_output(void *, agl_shell *, const char *, const char *) {}

const agl_shell_listener listener = {bound_ok, bound_fail, app_state, app_on_output};

void global_add(void *data, wl_registry *reg, uint32_t name, const char *iface, uint32_t ver)
{
    auto *s = static_cast<Shell *>(data);
    if (strcmp(iface, agl_shell_interface.name) == 0 && ver >= 3) {
        s->version = ver < 4 ? ver : 4;
        s->shell = static_cast<agl_shell *>(wl_registry_bind(reg, name, &agl_shell_interface, s->version));
        agl_shell_add_listener(s->shell, &listener, s);
    }
}
void global_remove(void *, wl_registry *, uint32_t) {}
const wl_registry_listener registry_listener = {global_add, global_remove};

QScreen *pick_screen()
{
    const QByteArray want = qgetenv("IVX_SHELL_OUTPUT");     // default: the primary output
    for (QScreen *s : QGuiApplication::screens())
        if (!want.isEmpty() && s->name() == QString::fromUtf8(want))
            return s;
    return QGuiApplication::primaryScreen();
}

} // namespace

int main(int argc, char *argv[])
{
    setenv("QT_QPA_PLATFORM", "wayland", 1);
    setenv("QT_WAYLAND_DISABLE_WINDOWDECORATION", "1", 1);   // no client-side frame: the surface is the output
    QGuiApplication app(argc, argv);
    app.setDesktopFileName("ivx-shell");
    auto *native = QGuiApplication::platformNativeInterface();
    auto *display = static_cast<wl_display *>(native->nativeResourceForIntegration("display"));

    Shell sh;
    wl_registry *reg = wl_display_get_registry(display);
    wl_registry_add_listener(reg, &registry_listener, &sh);
    wl_display_roundtrip(display);
    wl_registry_destroy(reg);
    if (!sh.shell) {
        fprintf(stderr, "ivx-shell: agl_shell (v3+) not advertised; is agl-compositor running?\n");
        return 1;
    }
    while (sh.waiting && wl_display_dispatch(display) != -1) {}
    if (!sh.bound) {
        fprintf(stderr, "ivx-shell: agl_shell already bound by another shell client\n");
        return 1;
    }

    QScreen *screen = pick_screen();
    if (!screen) {
        fprintf(stderr, "ivx-shell: no output\n");
        return 1;
    }
    sh.output = static_cast<wl_output *>(native->nativeResourceForScreen("output", screen));

    QQuickView view;
    view.setScreen(screen);
    view.setFlags(Qt::FramelessWindowHint);
    view.setResizeMode(QQuickView::SizeRootObjectToView);
    view.rootContext()->setContextProperty("outputName", screen->name());
    view.setSource(QUrl("qrc:/Background.qml"));
    view.show();
    auto *surface = static_cast<wl_surface *>(native->nativeResourceForWindow("surface", &view));
    agl_shell_set_background(sh.shell, surface, sh.output);
    fprintf(stderr, "ivx-shell: background on %s (%dx%d)\n", qPrintable(screen->name()),
            screen->size().width(), screen->size().height());

    // ready after Qt has finished its own setup (as AGL's homescreen does)
    QTimer::singleShot(500, [&sh, display] {
        agl_shell_ready(sh.shell);
        wl_display_flush(display);
        sd_notify(0, "READY=1");
        fprintf(stderr, "ivx-shell: ready\n");
    });
    return app.exec();
}
