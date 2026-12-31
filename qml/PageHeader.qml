import QtQuick
import PaperKit

// A marca e o divisor permanecem no mesmo lugar ao virar a folha.
Item {
    id: header
    property alias dividerSeed: divider.seedKey
    property bool showTagline: true      // some quando algo ocupa o lugar dela (post-its, abas)
    readonly property var style: theme.layout.dailyHeader
    anchors.horizontalCenter: parent.horizontalCenter
    y: style.top
    width: style.width
    height: style.height

    Item {
        // O nome é um desenho só ("Corvus" e "Agenda" na mesma letra), não uma fonte: data/marca.svg
        BrandMark {
            id: mark
            objectName: "brandMark"
            x: header.style.markX
            y: header.style.markY
            width: header.style.markWidth
            height: width * ratio
            tone: "brand"
        }
        BrandMark {
            part: "risco"
            x: mark.x
            y: mark.y
            width: mark.width
            height: mark.height
            tone: "accent"
        }
        // o lema também é desenho (data/lema.svg), com o pincel da marca: em letra comum parecia
        // mais uma frase do dia
        BrandMark {
            part: "lema"
            objectName: "tagline"
            visible: header.showTagline
            x: header.style.taglineX
            y: header.style.taglineY
            width: header.style.taglineWidth
            height: width * ratio
            tone: "brand"
        }
    }

    InkStrike {
        id: divider
        x: header.style.dividerX - width / 2
        readonly property real length: header.showTagline ? header.style.dividerLength : header.style.dividerShort
        y: header.style.dividerTop + (length - height) / 2      // girado em volta do meio
        width: length
        height: header.style.flourishHeight
        rotation: 90
        tone: "inkFaint"
        seedKey: "agenda.divider"
    }
}
