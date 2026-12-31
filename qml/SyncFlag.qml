import QtQuick
import PaperKit

// "Sem sincronizar" (2026-12-29, pedido do usuário): marcador laranja do outro lado da folha,
// par do vermelho das pendentes, com a agenda sem sincronia desenhada em neon. Aparece quando a
// conexão com o Google caiu, a conta foi desconectada ou faz um dia que nada sincroniza
// (google.alarm, agenda/gsync.py), e
// pisca como letreiro ligando e desligando, para ninguém passar dias sem saber. Clicar pergunta
// o que fazer (SyncAsk.qml). Depois de "manter sem sincronia", ou de desconectar a conta, ele fica
// ali com a mesma cor, sem piscar nem brilhar, também ao fechar e abrir a agenda. Desligou e ligou
// o PC: volta a piscar (agenda/session.py).
// O desenho é pintado uma vez só (apagado embaixo, aceso por cima): piscar é mostrar e esconder
// a parte acesa, com um timer que dorme entre um passo e outro (theme.unsynced.blinkMs: aceso,
// apagado, aceso…), sem animação contínua. No máximo 3 piscadas por segundo.
Item {
    id: sf
    objectName: "syncFlag"
    required property Item page
    readonly property bool muted: google.alarmMuted
    readonly property real halo: theme.unsynced.haloMargin
    readonly property var maskMargins: ({ l: halo, t: halo, r: halo, b: halo })
    visible: google.alarm !== "" && !page.settingsOpen
    width: theme.unsynced.flagW; height: theme.unsynced.flagH

    readonly property bool blinking: visible && !muted && page.veil === 0 && page.onScreen && !hover.hovered
    property int step: 0                 // passo par = aceso
    readonly property bool lit: !blinking || step % 2 === 0
    onBlinkingChanged: step = 0
    signal asked()

    Timer {
        objectName: "syncBlinkTimer"
        interval: theme.unsynced.blinkMs[sf.step]
        running: sf.blinking
        repeat: true
        onTriggered: sf.step = (sf.step + 1) % theme.unsynced.blinkMs.length
    }

    component Glyph: NeonGlyph {
        width: theme.unsynced.glyphSize; height: width
        anchors.horizontalCenter: parent.horizontalCenter
        y: (sf.height * theme.unsynced.tipFraction - height) / 2 + 2
        veil: sf.page.veil * theme.zoom.veilOpacity
        seedKey: "agenda.syncGlyph"
    }
    component Sheet: StickyFlag {
        width: sf.width; height: sf.height
        angle: theme.unsynced.angle
        tipFraction: theme.unsynced.tipFraction
        veil: sf.page.veil * theme.zoom.veilOpacity
        seedKey: "agenda.syncFlag"
    }

    Item {
        width: parent.width; height: parent.height
        y: hover.hovered ? -2 : 0          // levanta um pouco com o mouse em cima
        Item {                             // apagado
            anchors.fill: parent
            visible: !sf.lit
            Sheet { color: theme.unsynced.flagOff }
            Glyph { }
        }
        Item {                             // aceso
            objectName: "syncLit"
            anchors.fill: parent
            visible: sf.lit
            NeonHalo {
                objectName: "syncHalo"
                visible: !sf.muted && sf.page.veil === 0
                anchors.fill: parent
                anchors.margins: -sf.halo
            }
            Sheet { color: theme.unsynced.flagColor }
            Glyph { lit: true }
        }
    }
    TipHover {
        id: hover
        tip: (sf.muted ? "Sem sincronia com o Google, por escolha sua" : "Sua agenda não está sincronizada com o Google")
           + (google.lastSync ? " (última vez: " + google.lastSync + ")" : "")
    }
    TapHandler { onTapped: sf.asked() }
}
