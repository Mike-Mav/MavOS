import QtQuick
import calamares.slideshow 1.0
Presentation {
    id: show
    // Slide laisse des marges : le fond couvre toute la présentation
    Rectangle { parent: show; anchors.fill: parent; z: -1; color: "#07090d" }
    Slide {
        Text {
            anchors.centerIn: parent; width: parent.width * 0.7; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
            color: "#e8edf4"; font.pixelSize: 20
            text: "MavOS copie le système sur votre disque.\n\nAu premier démarrage, ouvrez MavOS Center pour consulter le score de sécurité."
        }
    }
}
