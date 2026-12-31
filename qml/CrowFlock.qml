import QtQuick
import PaperKit

// Os corvos: um para cada tarefa da página aberta que passou da hora (agenda/flock.py decide
// tudo; aqui só se desenha e se responde onde está cada tarefa). Não há nenhuma área
// de mouse: os cliques passam por eles, e o ponteiro é só observado (shell.pointerMoved).
Item {
    id: stage
    property Item page               // a DailyPage
    property bool veiled: false      // post-it por cima: param, embranquecidos
    property bool busy: false        // escrevendo, arrastando, menu aberto…: ninguém vai bicar

    readonly property bool shown: !page.settingsOpen
    opacity: shown ? 1 : 0
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: theme.crow.hideMs } }

    Binding { target: crows; property: "quiet"; value: stage.busy }
    Binding { target: crows; property: "paused"; value: stage.veiled || !stage.shown || !stage.page.onScreen }

    // no ritmo da tela, e só enquanto alguém se mexe
    FrameAnimation { running: crows.awake; onTriggered: crows.frame(frameTime) }

    Repeater {
        model: crows.actors
        PaperCrow {
            required property QtObject modelData
            actor: modelData
            veil: stage.veiled ? theme.zoom.veilOpacity : 0
            Behavior on veil { NumberAnimation { duration: theme.zoom.fadeMs } }
        }
    }

    Connections {
        target: crows
        function onTargetAsked(id) {
            var box = stage.page.boxOf(id)
            if (!box) {                               // rolada para fora: a beira do lado dela
                var y = stage.page.edgeOf(id)
                if (y < 0) return
                var q = stage.page.mapToItem(stage, stage.page.width * theme.crow.edgeAt, y)
                crows.setHidden(q.x, q.y)
                return
            }
            var p = box.mapToItem(stage, box.width / 2, box.height / 2)
            var e = stage.page.taskOf(agenda.resolveId(id)).textEnd(stage)
            crows.setTarget(p.x, p.y, e.x, e.y)
        }
    }

    // rolar a pauta também é motivo para um deles ir lembrar da tarefa
    Connections { target: stage.page; function onScrollYChanged() { scrolled.restart() } }
    Timer { id: scrolled; interval: 400; onTriggered: crows.stir() }

    // a agenda apareceu (estava escondida, minimizada ou atrás de outra janela): todos vão
    // mostrar a tarefa atrasada, que é quando a pessoa está olhando
    readonly property bool onScreen: page.onScreen
    onOnScreenChanged: if (onScreen) crows.call()
    Connections { target: shell; function onAppeared() { crows.call() } }
}
