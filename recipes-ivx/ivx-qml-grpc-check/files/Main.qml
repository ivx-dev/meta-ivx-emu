import QtQuick
import fsttm.panel.v1

Item {
    id: root
    // 1. A Repeater over a repeated message field (her card's Act.args).
    Repeater {
        id: rep
        model: probe.act.args
        delegate: Item {
            required property var modelData
            Component.onCompleted: console.log("arg", modelData.key, "=", modelData.value)
        }
    }

    function check() {
        // 2. The plugin_call body built from the repeated Arg{key,value}.
        let args = {}
        const list = probe.act.args
        for (let i = 0; i < list.length; ++i)
            args[list[i].key] = list[i].value
        const body = JSON.stringify({ path: probe.act.path, args: args })

        // 3. The generated QML gRPC client type.
        let client = false
        try {
            const c = Qt.createQmlObject("import fsttm.panel.v1; PanelClient {}", root)
            client = c !== null
            console.log("client object:", c)
        } catch (e) { console.log("client type:", e) }

        // 4. ScreenWrite.guests written from QML, a JS object per Guest.
        try {
            probe.sw = { guests: [ { kind: "music", title: "Song", tool: "music.play" } ] }
        } catch (e) { console.log("ScreenWrite write threw:", e) }

        probe.report(rep.count, body, client)
        probe.finish()
    }
    Component.onCompleted: Qt.callLater(check)
}
