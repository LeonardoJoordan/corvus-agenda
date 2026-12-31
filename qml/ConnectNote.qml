import QtQuick
import PaperKit

// Primeira vez (2026-12-30, pedido do usuário): a pessoa instala, usa e acha que já está
// sincronizando, porque nada a convidava a entrar na conta. Este post-it pergunta na abertura
// (agenda/gsync.py, invite) e acompanha até o fim: esperando o navegador, trazendo as tarefas,
// pronto, ou o que deu errado, sempre com o próximo passo. Ninguém sai dele achando que conectou.
//
// "agora não" vale para sempre (conectar continua nas preferências). Esc ou clicar fora fecha sem
// responder: volta na próxima abertura. Fechado enquanto as tarefas vêm, reabre sozinho se faltar
// uma decisão ou se algo der errado. Não fecha quando a janela perde o foco: o navegador abre por cima.
//
// Uso: connectNote.open(); placed(): mudou de tamanho (a máscara acompanha).
Item {
    id: cn
    property bool shown: false
    property bool gaveUp: false          // cancelou a espera do navegador: não é erro
    property bool arrived: false         // deu certo: as sincronizações seguintes não mudam o texto
    property bool watching: false        // pediu para conectar por aqui: conta o que aconteceu
    property int choice: 0
    readonly property alias note: note
    visible: shown
    signal placed()
    signal settingsRequested()

    readonly property string step: arrived ? "done" : now
    readonly property string now: google.busy === "connect" ? "browser"
        : !google.connected ? (google.error !== "" && watching && !gaveUp ? "failed" : "ask")
        : google.twoWay === "reconnect" ? "readonly"
        : google.twoWay === "choice" ? "choice"
        : google.busy !== "" ? "loading"
        : google.error !== "" ? "trouble"
        : google.twoWay === "on" ? "done" : "loading"
    onStepChanged: choice = 0
    onNowChanged: {
        if (!watching) return
        if (now === "done") { arrived = true; watching = false }
        else if (!shown && (now === "failed" || now === "readonly" || now === "choice" || now === "trouble"))
            show()
    }

    readonly property var words: ({
        ask: ["Quer suas tarefas\nem todo lugar?",
              "Por enquanto, o que você anotar fica só neste computador. Conecte sua conta do Google "
              + "para ver as mesmas tarefas no celular e em outros computadores."],
        browser: ["Continue no navegador",
                  "Abri a página do Google: escolha a sua conta e permita o acesso. Eu espero aqui."],
        loading: ["Conta conectada!",
                  (google.account ? google.account + "\n" : "") + "Estou trazendo suas tarefas"
                  + (google.progress !== "" ? " (" + google.progress + ")" : "") + ". Pode levar um "
                  + "minutinho; se quiser, já pode usar a agenda."],
        done: ["Pronto, tudo ligado!",
               (google.account ? google.account + "\n" : "") + "O que você anotar aqui aparece nos outros "
               + "aparelhos com esta conta. E o que anotar lá aparece aqui."],
        failed: ["Não consegui conectar",
                 google.error + "\nPor enquanto, o que você anotar fica só neste computador."],
        trouble: ["Conectei, mas falta sincronizar",
                  google.error + "\nO que você anotar fica guardado aqui e vai para o Google quando der certo."],
        readonly: ["Faltou uma permissão",
                   "Do jeito que ficou, eu só consigo ler a sua agenda do Google. Conecte de novo e deixe as "
                   + "duas permissões marcadas, para as tarefas irem e virem."],
        choice: ["Esta conta já tem tarefas",
                 "Elas vieram de outro aparelho, e este computador tem " + google.needsChoice
                 + (google.needsChoice === 1 ? " tarefa que não está" : " tarefas que não estão")
                 + " lá. Falta você dizer o que fazer com elas."]
    })[step]
    readonly property var options: ({
        ask: [["conectar minha conta", "connect"], ["agora não, usar só neste computador", "later"]],
        browser: [["cancelar", "cancel"]],
        loading: [["usar a agenda", "close"]],
        done: [["começar", "close"]],
        failed: [["tentar de novo", "connect"], ["agora não, usar só neste computador", "later"]],
        trouble: [["tentar de novo", "sync"], ["fechar", "close"]],
        readonly: [["conectar de novo", "connect"], ["deixar assim", "close"]],
        choice: [["escolher", "settings"], ["depois", "close"]]
    })[step]

    function open() {
        if (shown) return
        gaveUp = arrived = watching = false
        show()
    }
    function show() {
        choice = 0
        jit.shuffle()
        shown = true
        note.forceActiveFocus()
    }
    function close() {
        if (!shown) return
        shown = false
        note.focus = false
    }
    function back() { if (step === "browser") answer(0); else close() }     // Esc
    function answer(i) {
        var what = options[i][1]
        if (what === "connect") { gaveUp = false; watching = true; google.connectAccount(); return }
        if (what === "cancel") { gaveUp = true; google.cancelConnect(); return }
        if (what === "sync") { watching = true; google.syncNow(); return }
        close()
        if (what === "later") google.declineInvite()
        else if (what === "settings") { watching = false; settingsRequested() }
    }

    PostItJitter { id: jit }       // nunca cai no mesmo lugar (theme.postit)
    // clicar fora fecha; esperando o navegador, só o "cancelar"
    MouseArea { anchors.fill: parent; onPressed: if (cn.step !== "browser") cn.close() }

    Item {
        id: note
        objectName: "connectNoteCard"
        readonly property var maskMargins: ({ l: 16, t: 26, r: 22, b: 24 })
        width: theme.connect.noteW
        height: Math.round(body.implicitHeight + theme.connect.padTop + theme.connect.padBottom)
        anchors.centerIn: parent
        anchors.horizontalCenterOffset: jit.dx
        anchors.verticalCenterOffset: jit.dy
        onHeightChanged: if (cn.shown) Qt.callLater(cn.placed)

        Keys.onShortcutOverride: (event) => { if (cn.shown && event.key === Qt.Key_Escape) event.accepted = true }
        Keys.onEscapePressed: cn.back()
        Keys.onUpPressed: cn.choice = Math.max(0, cn.choice - 1)
        Keys.onDownPressed: cn.choice = Math.min(cn.options.length - 1, cn.choice + 1)
        Keys.onTabPressed: cn.choice = (cn.choice + 1) % cn.options.length
        Keys.onReturnPressed: cn.answer(cn.choice)
        Keys.onEnterPressed: cn.answer(cn.choice)

        MouseArea { anchors.fill: parent }       // o post-it não fecha

        PaperSheet {
            shadow: theme.cardShadow
            x: -28; y: -28
            width: note.width + 56; height: note.height + 56
            bleed: 28
            fold: 34
            seedKey: "note.connect"
        }
        Tape {
            width: 150; height: 46
            anchors.horizontalCenter: parent.horizontalCenter
            y: -24
            angle: -1.4 + 2 * jit.da
            seedKey: "tape.connect"
        }
        Column {
            id: body
            x: theme.connect.padX
            y: theme.connect.padTop
            width: parent.width - 2 * theme.connect.padX
            spacing: theme.connect.textGap
            Text {
                textFormat: Text.PlainText
                objectName: "connectTitle"
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                text: cn.words[0]
                font.family: theme.fonts.display
                font.bold: true
                font.pixelSize: theme.connect.titleSize
                lineHeight: 0.9
                color: theme.palette.ink
            }
            Text {
                textFormat: Text.PlainText
                objectName: "connectText"
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: cn.words[1]
                font.family: theme.fonts.body
                font.pixelSize: theme.connect.textSize
                color: theme.palette.inkMuted
            }
            Item { width: 1; height: theme.connect.choicesGap - 2 * body.spacing }
            Column {
                width: parent.width
                spacing: theme.connect.choiceGap
                Repeater {
                    model: cn.options
                    delegate: MarkerAction {
                        required property var modelData
                        required property int index
                        anchors.horizontalCenter: parent.horizontalCenter
                        objectName: "connect." + modelData[1]
                        text: modelData[0]
                        font.pixelSize: theme.connect.choiceSize
                        seedKey: "connect.mark." + modelData[1]
                        marked: cn.choice === index
                        onEntered: cn.choice = index
                        onClicked: cn.answer(index)
                    }
                }
            }
        }
    }
}
