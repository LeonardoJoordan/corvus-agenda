import QtQuick
import PaperKit

// A engrenagem das preferências num marcador de página da cor do papel (2026-12-30, pedido do
// usuário: solta na folha ela não combinava com o resto, e em azul ficou forte demais), com o
// traço dos outros ícones. Fica sempre no canto de cima, à esquerda, também nas preferências: o
// mesmo marcador que abriu fecha. Medidas e cores em theme "gear", as mesmas no Android.
Item {
    id: gf
    objectName: "gearFlag"
    required property Item page
    readonly property var maskMargins: ({ l: 4, t: 5, r: 4, b: 4 })
    signal toggled()
    x: theme.gear.x; y: theme.gear.y
    width: theme.gear.flagW; height: theme.gear.flagH

    Item {
        width: parent.width; height: parent.height
        y: hover.hovered || gf.page.settingsOpen ? -2 : 0     // levanta um pouco, como os outros dois
        StickyFlag {
            anchors.fill: parent
            color: theme.gear.flagColor
            angle: theme.gear.angle
            tipFraction: theme.gear.tipFraction
            bodyOpacity: theme.gear.bodyOpacity
            veil: gf.page.veil * theme.zoom.veilOpacity
            seedKey: "ctl.gearFlag"
        }
        InkGlyph {
            glyph: "gear"
            width: theme.gear.glyphSize; height: width
            anchors.horizontalCenter: parent.horizontalCenter
            y: (gf.height * theme.gear.tipFraction - height) / 2 + 1
            tone: "ink"
            veil: gf.page.veil * theme.zoom.veilOpacity
            seedKey: "ctl.gear"
        }
    }
    TipHover { id: hover; tip: gf.page.settingsOpen ? "Voltar para a agenda" : "Preferências" }
    TapHandler { onTapped: gf.toggled() }
}
