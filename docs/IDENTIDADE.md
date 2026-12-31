# Identidade: Corvus Agenda

O nome foi decidido em 29/12/2026. No mesmo dia, antes dele, o ramo de desenvolvimento usou "Corvus
Mantra", que nunca foi publicado.

## O nome

| Onde | Como se escreve |
|---|---|
| Nome, em qualquer idioma e lugar | **Corvus Agenda** |
| Subtítulo (o "sobrenome") | **Insistentemente eficiente!** · *Insistently efficient!* · *¡Insistentemente eficiente!* |
| Os dois juntos | Corvus Agenda - Insistentemente eficiente! |
| Site | `leobelisario.com/CorvusAgenda` (os parecidos, como `corvus-agenda`, redirecionam para ele) |
| Repositório | `corvus-agenda` |
| Arquivos e executável | `CorvusAgenda` |
| Android | `com.leobelisario.corvusagenda` |
| Flatpak | `com.leobelisario.CorvusAgenda` |

O nome não se traduz; o subtítulo, sim. É "o Corvus Agenda" (o programa) e "a agenda" (como ela
fala de si nas cutucadas e nas birras, sempre no feminino). Nas frases da interface, "a agenda"
continua: "abrir a agenda", "encerrar a agenda".

É **um nome só**, em latim: "Corvus Agenda" sempre inteiro e nessa ordem. Não é a palavra portuguesa
"agenda" com um apelido: nada de "Agenda Corvus", e nada de assinar "Corvus" depois ou embaixo de
"AGENDA", que se lê ao contrário.

Na folha aparecem o nome e o "sobrenome": no topo, a marca (um desenho só, a pincel, meio de lado, com
um risco vermelho: `data/marca.svg`) e embaixo "Insistentemente eficiente!", frase de Leonardo (30/12/2026), também desenhada, na mesma cor e
com o mesmo pincel (`data/lema.svg`): em letra de texto, parecia mais uma frase do dia. Em outro idioma, outro
desenho: `tools/fazer_lema.py`. O
bilhete do "Psiu!" assina "— sua agenda insistente", porque é ali que ela insiste.

- **Corvus** é a constelação do Corvo. No mito contado por Ovídio, Apolo manda o corvo buscar
  água; ele para à espera de os figos amadurecerem, atrasa-se e volta com uma desculpa. É o
  problema que o programa resolve. Os corvos de verdade são conhecidos pela memória e por
  planejar.
- **Agenda**, em latim, quer dizer "coisas que devem ser feitas"; a palavra é a mesma em português,
  espanhol e inglês. Cada corvo na tela é uma delas. Em inglês, *to have an agenda* é também ter
  segundas intenções, o que combina com um corvo debochado.

## Para que serve

Toda agenda depende de a pessoa lembrar de abri-la, e quem precisa de agenda é justamente quem
esquece. Esta assume parte da tarefa: além dos compromissos, ela lembra que existe. Na dúvida
sobre uma decisão, a pergunta é: *isto ajuda a pessoa a continuar usando a agenda mesmo quando
se esquece dela?* Sempre com respeito a quem manda: horários, tela cheia, programas com
prioridade e o direito de desligar tudo.

## A história que a agenda conta

Fica em Preferências → Sobre, no computador e no Android, e é um texto só: `data/historia.json`, copiado
para `app/src/main/assets/historia.json` do projeto Android. O texto é de Leonardo (30/12/2026). Tem três
partes: o nome (o mito, como está acima), por que ela insiste, e a **lenda dos corvos**: a cada tarefa
atrasada, um pequeno corvo deixa as estrelas e pousa na agenda; concluída a tarefa, ele volta para o céu.
"Faça suas tarefas. Liberte os corvos." Só ali o nome aparece no feminino ("a Corvus Agenda") e encurtado
("o Corvus nasceu"), porque o autor o escreveu assim.

A lenda e a tela dizem a mesma coisa: corvo na folha é tarefa atrasada, ele a bica porque quer ir embora,
e vai quando ela é resolvida. Por isso não há corvo de enfeite, nem na própria aba Sobre.

## O que ficou com o nome antigo, de propósito

Até a versão 1.3.0, o programa se chamava **Agenda Insistente**. Estes identificadores não
aparecem para quem usa e **não devem mudar**: são eles que ligam a versão nova ao que já existe.

| Identificador | Onde | O que quebraria se mudasse |
|---|---|---|
| Pastas `AgendaInsistente/Agenda` | `agenda/paths.py` (`ORG`) | tarefas, preferências e login do Google ficariam para trás |
| Marca `agenda-insistente/v1` | `agenda/gtwoway.py` e, no Android, `google/TwoWay.kt` | cada aparelho criaria a sua agenda no Google |
| `AppId` do instalador | `packaging/windows/corvus-agenda.iss` | dois programas instalados no Windows |
| Valor `Agenda Insistente` no início automático | `agenda/autostart.py` e o `.iss` | as duas versões abririam ao ligar; quem desligou voltaria a ver a agenda abrir |
| `agenda-insistente.desktop` no autostart | `agenda/autostart.py` | o mesmo, no Linux |
| Canal local `agenda-insistente-…` | `agenda/ipc.py` | a versão antiga e a nova poderiam ficar abertas juntas, no mesmo banco |
| `agendactl` e o servidor MCP `agenda` | linha de comando e MCP | integrações já configuradas parariam |

A agenda criada no Google antes da 2.0.0 continua se chamando "Agenda Insistente". O programa não
a renomeia: quem quiser muda o nome no próprio Google, e nada se perde, porque a busca é pela
marca na descrição.
