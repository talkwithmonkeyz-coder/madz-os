// macOS-style round power action with a label underneath (icons drawn, no icon theme needed).
import QtQuick

Item {
    id: btn
    property string kind: "power"     // sleep | restart | power
    property string label: ""
    signal activated()
    readonly property real s: parent && parent.parent && parent.parent.s ? parent.parent.s : 1
    width: Math.max(circle.width, caption.implicitWidth)
    height: circle.height + 6 * s + caption.implicitHeight

    Rectangle {
        id: circle
        anchors.horizontalCenter: parent.horizontalCenter
        width: 40 * btn.s; height: width; radius: width / 2
        color: mouse.containsMouse ? "#4DFFFFFF" : "#2EFFFFFF"
        border.width: 1
        border.color: "#33FFFFFF"
        Behavior on color { ColorAnimation { duration: 120 } }

        Canvas {
            id: icon
            anchors.centerIn: parent
            width: parent.width * 0.5; height: width
            onPaint: {
                var c = getContext("2d"); var w = width, h = height, r = w * 0.38
                c.reset(); c.strokeStyle = "white"; c.fillStyle = "white"; c.lineWidth = Math.max(1.6, w * 0.09); c.lineCap = "round"
                if (btn.kind === "power") {
                    c.beginPath(); c.arc(w/2, h/2 + 1, r, -Math.PI/2 + 0.75, -Math.PI/2 - 0.75 + 2*Math.PI); c.stroke()
                    c.beginPath(); c.moveTo(w/2, h*0.08); c.lineTo(w/2, h*0.48); c.stroke()
                } else if (btn.kind === "restart") {
                    c.beginPath(); c.arc(w/2, h/2, r, -Math.PI/2 + 0.5, 1.5*Math.PI - 0.1); c.stroke()
                    var ax = w/2 + r * Math.cos(-Math.PI/2 + 0.5), ay = h/2 + r * Math.sin(-Math.PI/2 + 0.5)
                    c.beginPath(); c.moveTo(ax + w*0.16, ay - h*0.08); c.lineTo(ax, ay); c.lineTo(ax + w*0.02, ay - h*0.22); c.stroke()
                } else {
                    c.beginPath(); c.arc(w*0.5, h*0.5, r, 0, 2*Math.PI); c.fill()
                    c.globalCompositeOperation = "destination-out"
                    c.beginPath(); c.arc(w*0.68, h*0.36, r*0.85, 0, 2*Math.PI); c.fill()
                }
            }
        }
        MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; onClicked: btn.activated() }
    }

    Text {
        id: caption
        anchors.top: circle.bottom
        anchors.topMargin: 6 * btn.s
        anchors.horizontalCenter: parent.horizontalCenter
        text: btn.label
        color: "#E6FFFFFF"
        font.family: "Inter"
        font.pixelSize: 12 * btn.s
    }
}
