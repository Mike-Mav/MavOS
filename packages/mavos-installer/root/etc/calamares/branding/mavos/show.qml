import QtQuick
import calamares.slideshow 1.0
Presentation {
    Slide {
        Rectangle { anchors.fill: parent; color: "#07090d" }
        Text {
            anchors.centerIn: parent; width: parent.width * 0.7; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
            color: "#e8edf4"; font.pixelSize: 20
            text: "MavOS copie le système sur votre disque.\n\nAu premier démarrage, ouvrez MavOS Center pour consulter le score de sécurité."
        }
    }
}
