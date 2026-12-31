import QtQuick
import PaperKit

// O brilho de neon por trás das letras de um texto (a tarefa que o corvo bicou). Fica antes
// do texto na lista de filhos, para sair por baixo dele. Só existe enquanto está aceso.
Loader {
    id: neon
    required property Item target    // Text ou TextInput
    property real level: 0           // 0–1
    property real room: 0            // largura do campo: o que não cabe termina em "…"
    active: level > 0
    visible: active && target.visible
    opacity: level
    x: target.x - (item ? item.pad : 0)
    y: target.y + target.baselineOffset - (item ? item.baselineOffset : 0)
    sourceComponent: TextGlow {
        text: neon.target.text
        family: neon.target.font.family
        pixelSize: neon.target.font.pixelSize
        room: neon.room
    }
}
