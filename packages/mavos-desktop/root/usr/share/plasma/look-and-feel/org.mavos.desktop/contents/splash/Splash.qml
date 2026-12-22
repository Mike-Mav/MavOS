import QtQuick
Rectangle {
    id: root
    color: "#07090d"
    property int stage
    Image { id: logo; anchors.centerIn: parent; source: "logo.png"; width: 128; height: 128 }
    Rectangle {
        anchors { horizontalCenter: parent.horizontalCenter; top: logo.bottom; topMargin: 40 }
        width: 180; height: 3; radius: 1.5; color: "#1b2330"
        Rectangle { height: 3; radius: 1.5; color: "#22d3ee"; width: parent.width * Math.min(root.stage, 6) / 6; Behavior on width { NumberAnimation { duration: 250 } } }
    }
}
