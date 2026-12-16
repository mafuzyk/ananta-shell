pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Effects

Item {
    id: frame
    property alias source: sourceImage.source
    property real radius: 24
    property int sampleWidth: 720
    property int sampleHeight: -1
    property bool retainWhileLoading: true
    property real shade: 0
    property real blur:0
    readonly property bool ready: sourceImage.status === Image.Ready
    readonly property bool failed: sourceImage.status === Image.Error
    // The software scene graph has no shader effects. Clip the image directly.
    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software
    Image {
        id: sourceImage
        anchors.fill: parent
        visible: false
        sourceSize: Qt.size(frame.sampleWidth, frame.sampleHeight)
        fillMode:Image.PreserveAspectCrop
        asynchronous:true; autoTransform:true; retainWhileLoading:frame.retainWhileLoading
        layer.enabled: !frame.software
        layer.smooth:true
    }
    Rectangle {
        id: stencil
        anchors.fill:parent
        visible:false;layer.enabled:!frame.software;radius:frame.radius
    }
    MultiEffect {
        anchors.fill:parent
        visible: !frame.software
        blurEnabled:frame.blur>0;blur:frame.blur;blurMax:32;autoPaddingEnabled:false
        source:sourceImage; maskEnabled:true; maskSource:stencil; brightness: -frame.shade
    }
    Loader {
        anchors.fill: parent
        active: frame.software && frame.visible && frame.ready && frame.blur <= 0
        sourceComponent: ArtMask {
            id: crop
            picture: sourceImage
            readonly property real curve: Math.min(frame.radius, width / 2, height / 2)
            onCurveChanged: requestPaint()
            onOutline: ctx => ctx.roundedRect(0, 0, width, height, curve, curve)
            Rectangle {
                anchors.fill: parent
                radius: crop.curve
                visible: frame.shade !== 0
                color: Qt.alpha(frame.shade > 0 ? "black" : "white", Math.abs(frame.shade))
            }
        }
    }
}
