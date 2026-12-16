// Round user picture with a soft glass ring; falls back to the user's initial.
import QtQuick
import QtQuick.Effects

Item {
    id: av
    property real size: 96
    property string source: ""
    property string label: ""
    property bool ring: true
    width: size; height: size

    readonly property bool hasImage: img.status === Image.Ready

    Rectangle {               // glass ring
        anchors.centerIn: parent
        width: av.size + 6; height: width; radius: width / 2
        color: "transparent"
        border.width: av.ring ? 2 : 0
        border.color: "#59FFFFFF"
    }

    Rectangle {               // initial fallback
        anchors.fill: parent
        radius: width / 2
        visible: !av.hasImage
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#8E9BB0" }
            GradientStop { position: 1.0; color: "#5D6878" }
        }
        Text {
            anchors.centerIn: parent
            text: av.label.length ? av.label.charAt(0).toUpperCase() : "?"
            color: "white"
            font.family: "Inter"
            font.pixelSize: av.size * 0.44
            font.weight: Font.DemiBold
        }
    }

    Image {
        id: img
        anchors.fill: parent
        source: av.source ? (av.source.indexOf("/") === 0 ? "file://" + av.source : av.source) : ""
        sourceSize: Qt.size(av.size * 2, av.size * 2)
        fillMode: Image.PreserveAspectCrop
        smooth: true
        visible: false
        layer.enabled: true
    }

    Rectangle {
        id: mask
        anchors.fill: parent
        radius: width / 2
        visible: false
        layer.enabled: true
        layer.smooth: true
    }

    MultiEffect {
        anchors.fill: parent
        source: img
        visible: av.hasImage
        maskEnabled: true
        maskSource: mask
        maskThresholdMin: 0.5
        maskSpreadAtMin: 1.0
    }
}
