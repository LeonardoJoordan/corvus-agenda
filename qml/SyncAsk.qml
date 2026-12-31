import QtQuick
import PaperKit

// O que fazer com a sincronização parada: o marcador laranja (SyncFlag) abre este pedacinho de
// papel embaixo dele, com as folhas esmaecidas, como a pergunta de apagar. "sincronizar" vem
// marcado e leva à aba Sincronização, onde a pessoa entra na conta (ou, se a conta está boa e só
// a conversa com o Google falhou, já tenta de novo). "manter sem sincronia" apaga o neon, que
// fica na folha até voltar a sincronizar. Esc ou clicar fora: nada muda.
Item {
    id: sa
    property bool shown: false
    property int choice: 0
    property string reason: "login"      // google.alarm ao abrir: pode mudar com o papel aberto
    property string last: ""
    property real anchorRight: 0
    property real anchorBottom: 0
    readonly property alias card: card
    readonly property var options: [["sincronizar", "sync"], ["manter sem sincronia", "mute"]]
    visible: shown
    signal syncRequested()

    function ask(anchor) {
        var p = anchor.mapToItem(sa, 0, 0)
        anchorRight = p.x + anchor.width
        anchorBottom = p.y + anchor.height
        reason = google.alarm
        last = google.lastSync
        choice = 0
        shown = true
        card.forceActiveFocus()
    }
    function answer(i) {
        var what = options[i][1]
        close()
        if (what === "mute") { google.muteAlarm(true); return }
        syncRequested()
        if (google.connected && google.alarm === "stale") google.syncNow()
    }
    function close() {
        if (!shown) return
        shown = false
        card.focus = false
    }

    MouseArea { anchors.fill: parent; onPressed: sa.close() }   // clicar fora desiste

    PaperCard {
        id: card
        objectName: "syncAskCard"
        seedKey: "sync.ask"
        width: theme.unsynced.askW
        height: body.implicitHeight + 2 * theme.unsynced.askPadY
        x: Math.max(shadowMargin, sa.anchorRight + theme.unsynced.askPadX - width)
        y: sa.anchorBottom + 8

        Keys.onShortcutOverride: (event) => { if (sa.shown && event.key === Qt.Key_Escape) event.accepted = true }
        Keys.onEscapePressed: sa.close()
        Keys.onLeftPressed: sa.choice = 0
        Keys.onRightPressed: sa.choice = 1
        Keys.onTabPressed: sa.choice = 1 - sa.choice
        Keys.onReturnPressed: sa.answer(sa.choice)
        Keys.onEnterPressed: sa.answer(sa.choice)

        MouseArea { anchors.fill: parent }       // o papel não desiste

        Column {
            id: body
            x: theme.unsynced.askPadX
            y: theme.unsynced.askPadY
            width: parent.width - 2 * theme.unsynced.askPadX
            spacing: 5
            Text {
                textFormat: Text.PlainText
                width: parent.width
                wrapMode: Text.WordWrap
                text: "Sua agenda não está sincronizada"
                font.family: theme.fonts.display
                font.bold: true
                font.pixelSize: theme.unsynced.askTitleSize
                color: theme.palette.ink
            }
            Text {
                textFormat: Text.PlainText
                objectName: "syncAskText"
                width: parent.width
                wrapMode: Text.WordWrap
                text: (sa.reason === "off" ? "A conta do Google está desconectada. O que você anotar aqui fica só "
                                             + "neste computador."
                     : sa.reason === "login" ? "O Google pede que você entre na conta de novo. Até lá, o que você "
                                               + "anotar aqui fica só neste computador."
                                : "Não estou conseguindo falar com o Google. O que você anotar fica guardado "
                                  + "aqui e vai para lá quando a conexão voltar.")
                    + (sa.last ? "\nÚltima sincronização: " + sa.last + "." : "")
                font.family: theme.fonts.body
                font.pixelSize: theme.unsynced.askTextSize
                color: theme.palette.inkMuted
            }
            Item { width: 1; height: 3 }
            Row {
                spacing: theme.unsynced.askGap
                Repeater {
                    model: sa.options
                    delegate: MarkerAction {
                        required property var modelData
                        required property int index
                        objectName: "syncAsk." + modelData[1]
                        text: modelData[0]
                        font.pixelSize: theme.unsynced.askChoiceSize
                        seedKey: "sync.ask.mark." + index
                        marked: sa.choice === index
                        onEntered: sa.choice = index
                        onClicked: sa.answer(index)
                    }
                }
            }
        }
    }
}
