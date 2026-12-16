// Madz Glass — macOS-style SDDM login theme for Madz OS (Qt 6 / SDDM 0.21+)
// Blurred wallpaper, big clock on top, round avatar + pill password box at the bottom,
// Sleep / Restart / Shut Down along the bottom edge, session picker bottom-left.
import QtQuick
import QtQuick.Effects

Rectangle {
    id: root
    width: 1920
    height: 1080
    color: "#0a0f1e"

    readonly property string fontFamily: (config.font && config.font.length) ? config.font : "Inter"
    readonly property color accent: (config.accent && config.accent.length) ? config.accent : "#3D9BFF"
    // Madz Knight sets corner=sharp: chamfer-like small radii instead of pills
    readonly property bool sharp: config.corner === "sharp"
    readonly property real s: Math.max(0.6, Math.min(width / 1920, height / 1080) * 1.25)   // UI scale

    property int userIndex: userModel.lastIndex >= 0 ? userModel.lastIndex : 0
    property int sessionIndex: sessionModel.lastIndex >= 0 ? sessionModel.lastIndex : 0
    property string userName: userList.currentItem ? userList.currentItem.uName : userModel.lastUser
    property string userReal: userList.currentItem ? userList.currentItem.uReal : ""
    property string userIcon: userList.currentItem ? userList.currentItem.uIcon : ""
    property bool busy: false

    function doLogin() {
        if (busy) return
        busy = true
        message.text = ""
        sddm.login(root.userName, password.text, root.sessionIndex)
    }

    Connections {
        target: sddm
        function onLoginFailed() {
            busy = false
            password.text = ""
            message.text = "Incorrect password, try again"
            shake.restart()
            password.forceActiveFocus()
        }
        function onLoginSucceeded() { message.text = "" }
    }

    // ---- Background: pre-blurred Madz wallpaper + soft vignette -------------
    Image {
        anchors.fill: parent
        source: Qt.resolvedUrl(config.background || "background.jpg")
        fillMode: Image.PreserveAspectCrop
        asynchronous: false
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#40000000" }
            GradientStop { position: 0.45; color: "#00000000" }
            GradientStop { position: 1.0; color: "#73000000" }
        }
    }

    // ---- Clock -----------------------------------------------------------------
    Column {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.top
        anchors.topMargin: root.height * 0.08
        spacing: -8 * root.s

        Text {
            id: dateText
            anchors.horizontalCenter: parent.horizontalCenter
            font.family: root.fontFamily
            font.pixelSize: 22 * root.s
            font.weight: Font.DemiBold
            color: "#E6FFFFFF"
        }
        Text {
            id: timeText
            anchors.horizontalCenter: parent.horizontalCenter
            font.family: root.fontFamily
            font.pixelSize: 112 * root.s
            font.weight: Font.Bold
            color: "#F2FFFFFF"
            style: Text.Raised
            styleColor: "#22000000"
        }
        Timer {
            interval: 1000; running: true; repeat: true; triggeredOnStart: true
            onTriggered: {
                var d = new Date()
                timeText.text = Qt.formatTime(d, "h:mm")
                dateText.text = Qt.formatDate(d, "dddd d MMMM")
            }
        }
    }

    // ---- User + password (bottom centre, like macOS Sonoma) -------------------
    Column {
        id: loginBox
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: root.height * 0.13
        spacing: 12 * root.s

        // Other users (macOS shows a row of avatars when more than one account exists)
        ListView {
            id: userList
            anchors.horizontalCenter: parent.horizontalCenter
            readonly property bool multi: count > 1
            opacity: multi ? 1 : 0
            enabled: multi
            height: multi ? 64 * root.s : 1
            width: Math.min(count, 6) * 76 * root.s
            orientation: ListView.Horizontal
            interactive: false
            model: userModel
            currentIndex: root.userIndex
            delegate: Item {
                property string uName: model.name
                property string uReal: model.realName
                property string uIcon: model.icon
                width: 76 * root.s; height: 64 * root.s
                opacity: ListView.isCurrentItem ? 1 : 0.6
                Avatar {
                    anchors.centerIn: parent
                    size: 52 * root.s
                    source: model.icon
                    label: model.realName || model.name
                    ring: parent.ListView.isCurrentItem
                }
                MouseArea {
                    anchors.fill: parent
                    onClicked: { root.userIndex = index; password.text = ""; message.text = ""; password.forceActiveFocus() }
                }
            }
        }

        Avatar {
            anchors.horizontalCenter: parent.horizontalCenter
            size: 104 * root.s
            source: root.userIcon
            label: root.userReal || root.userName
            ring: true
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.userReal || root.userName
            font.family: root.fontFamily
            font.pixelSize: 19 * root.s
            font.weight: Font.DemiBold
            color: "white"
        }

        // Pill password field with frosted look
        Item {
            id: field
            anchors.horizontalCenter: parent.horizontalCenter
            width: 260 * root.s
            height: 38 * root.s

            Rectangle {
                anchors.fill: parent
                radius: root.sharp ? 3 : height / 2
                color: password.activeFocus ? "#40FFFFFF" : "#2EFFFFFF"
                border.width: 1
                border.color: password.activeFocus ? Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.7) : "#40FFFFFF"
                Behavior on color { ColorAnimation { duration: 150 } }
            }

            TextInput {
                id: password
                anchors.left: parent.left
                anchors.right: go.left
                anchors.leftMargin: 16 * root.s
                anchors.rightMargin: 6 * root.s
                anchors.verticalCenter: parent.verticalCenter
                echoMode: TextInput.Password
                passwordCharacter: "●"
                font.family: root.fontFamily
                font.pixelSize: 15 * root.s
                font.letterSpacing: 1
                color: "white"
                selectionColor: root.accent
                clip: true
                focus: true
                enabled: !root.busy
                Keys.onReturnPressed: root.doLogin()
                Keys.onEnterPressed: root.doLogin()
                Keys.onEscapePressed: { text = ""; message.text = "" }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    visible: password.text.length === 0
                    text: "Enter Password"
                    font: password.font
                    color: "#B3FFFFFF"
                }
            }

            // Round arrow button (appears when typing, like macOS)
            Rectangle {
                id: go
                anchors.right: parent.right
                anchors.rightMargin: 5 * root.s
                anchors.verticalCenter: parent.verticalCenter
                width: 28 * root.s; height: width; radius: root.sharp ? 2 : width / 2
                color: goMouse.containsMouse ? "#66FFFFFF" : "#40FFFFFF"
                opacity: password.text.length > 0 || root.busy ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 150 } }
                Text {
                    anchors.centerIn: parent
                    anchors.verticalCenterOffset: -1 * root.s
                    text: root.busy ? "…" : "→"
                    color: "white"
                    font.family: root.fontFamily
                    font.pixelSize: 17 * root.s
                    font.weight: Font.Bold
                }
                MouseArea { id: goMouse; anchors.fill: parent; hoverEnabled: true; onClicked: root.doLogin() }
            }

            SequentialAnimation {
                id: shake
                loops: 2
                NumberAnimation { target: field; property: "anchors.horizontalCenterOffset"; to: -12; duration: 45 }
                NumberAnimation { target: field; property: "anchors.horizontalCenterOffset"; to: 12; duration: 90 }
                NumberAnimation { target: field; property: "anchors.horizontalCenterOffset"; to: 0; duration: 45 }
            }
        }

        Text {
            id: message
            anchors.horizontalCenter: parent.horizontalCenter
            height: 18 * root.s
            text: keyboard.capsLock ? "Caps Lock is on" : ""
            font.family: root.fontFamily
            font.pixelSize: 13 * root.s
            color: "#E6FFFFFF"
        }
    }

    // ---- Bottom bar: session picker (left) and power actions (centre) --------
    ListView {
        id: sessionList
        width: 1; height: 1; opacity: 0; interactive: false
        model: sessionModel
        currentIndex: root.sessionIndex
        delegate: Item { width: 1; height: 1; property string sName: model.name }
    }

    Rectangle {
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        anchors.margins: 24 * root.s
        visible: sessionList.count > 1
        height: 30 * root.s
        width: sessionText.implicitWidth + 28 * root.s
        radius: root.sharp ? 3 : height / 2
        color: sessMouse.containsMouse ? "#40FFFFFF" : "#26FFFFFF"
        Text {
            id: sessionText
            anchors.centerIn: parent
            text: "☰  " + (sessionList.currentItem ? sessionList.currentItem.sName : "Session")
            font.family: root.fontFamily
            font.pixelSize: 13 * root.s
            color: "white"
        }
        MouseArea {
            id: sessMouse
            anchors.fill: parent
            hoverEnabled: true
            onClicked: root.sessionIndex = (root.sessionIndex + 1) % sessionList.count
        }
    }

    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 28 * root.s
        spacing: 44 * root.s
        PowerButton { kind: "sleep"; label: "Sleep"; visible: sddm.canSuspend; onActivated: sddm.suspend() }
        PowerButton { kind: "restart"; label: "Restart"; visible: sddm.canReboot; onActivated: sddm.reboot() }
        PowerButton { kind: "power"; label: "Shut Down"; visible: sddm.canPowerOff; onActivated: sddm.powerOff() }
    }

    Component.onCompleted: password.forceActiveFocus()
}
