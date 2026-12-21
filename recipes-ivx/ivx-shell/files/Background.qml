import QtQuick

// The IVX console's background: plain, with the geometry it was given, readable in a
// screenshot (tests check it). Nina's surface takes this place later.
Rectangle {
    id: root
    color: "#101418"
    Text {
        anchors.centerIn: parent
        color: "#8a96a3"
        font.pixelSize: Math.max(12, root.height / 16)
        text: "IVX  " + outputName + "  " + root.width + "×" + root.height
    }
}
