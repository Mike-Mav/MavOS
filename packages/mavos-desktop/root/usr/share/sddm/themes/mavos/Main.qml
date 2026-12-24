import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: root
    width: 1280; height: 800
    color: "#07090d"
    property int session: sessionModel.lastIndex

    function submit() { message.text = ""; sddm.login(user.text, password.text, session) }

    Image { anchors.fill: parent; source: config.background; fillMode: Image.PreserveAspectCrop }

    Connections {
        target: sddm
        function onLoginFailed() { password.text = ""; message.text = "Identifiant ou mot de passe incorrect"; password.forceActiveFocus() }
    }

    component Field: TextField {
        Layout.fillWidth: true
        implicitHeight: 44
        color: "#e8edf4"; placeholderTextColor: "#9aa7b8"; font.pixelSize: 15
        leftPadding: 14; selectByMouse: true
        background: Rectangle { color: "#10141b"; radius: 6; border.width: parent.activeFocus ? 2 : 1; border.color: parent.activeFocus ? "#22d3ee" : "#36445a" }
    }

    ColumnLayout {
        anchors.verticalCenter: parent.verticalCenter
        x: Math.max(40, root.width * 0.09)
        width: Math.min(340, root.width - 80)
        spacing: 14
        Image { source: "logo.png"; Layout.preferredWidth: 64; Layout.preferredHeight: 64 }
        Text { text: sddm.hostName; color: "#e8edf4"; font.pixelSize: 26; font.weight: Font.DemiBold; Layout.bottomMargin: 8 }
        Field { id: user; text: userModel.lastUser; placeholderText: "Identifiant"; onAccepted: password.forceActiveFocus() }
        Field { id: password; placeholderText: "Mot de passe"; echoMode: TextInput.Password; onAccepted: root.submit() }
        Text { id: message; color: "#ff5563"; font.pixelSize: 14; Layout.fillWidth: true; wrapMode: Text.WordWrap; visible: text !== "" }
        Text { text: "Verrouillage majuscule actif"; color: "#ffb547"; font.pixelSize: 14; visible: keyboard.capsLock }
        Button {
            id: go
            text: "Se connecter"; Layout.fillWidth: true; implicitHeight: 44; onClicked: root.submit(); Keys.onReturnPressed: root.submit()
            contentItem: Text { text: go.text; color: "#02060c"; font.pixelSize: 15; font.weight: Font.DemiBold; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            background: Rectangle { radius: 6; color: go.down ? "#1f6fd6" : "#2f8cff"; border.width: go.activeFocus ? 2 : 0; border.color: "#22d3ee" }
        }
        ComboBox { id: sessions; model: sessionModel; textRole: "name"; currentIndex: sessionModel.lastIndex; onActivated: root.session = currentIndex; Layout.fillWidth: true; palette.button: "#10141b"; palette.buttonText: "#e8edf4"; palette.window: "#10141b"; palette.windowText: "#e8edf4"; palette.text: "#e8edf4"; palette.base: "#10141b"; palette.highlight: "#122036"; palette.light: "#1b2330"; palette.midlight: "#1b2330"; palette.mid: "#36445a"; palette.dark: "#e8edf4" }
    }

    Row {
        anchors { right: parent.right; bottom: parent.bottom; margins: 28 }
        spacing: 22
        Repeater {
            model: [ { t: "Veille", ok: sddm.canSuspend, f: function() { sddm.suspend() } }, { t: "Redémarrer", ok: sddm.canReboot, f: function() { sddm.reboot() } }, { t: "Éteindre", ok: sddm.canPowerOff, f: function() { sddm.powerOff() } } ]
            delegate: Button {
                required property var modelData
                visible: modelData.ok; text: modelData.t; flat: true; onClicked: modelData.f()
                contentItem: Text { text: parent.text; color: parent.hovered || parent.activeFocus ? "#22d3ee" : "#9aa7b8"; font.pixelSize: 14 }
                background: Item {}
            }
        }
    }
    Component.onCompleted: (user.text === "" ? user : password).forceActiveFocus()
}
