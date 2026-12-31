# Roteiro de testes

Para cada máquina em que a agenda for testada. Anote os resultados.

| # | Teste | Mint (desktop) | Mint (T480) | Windows 11 |
|---|-------|----------------|-------------|------------|
| 1 | Só as folhas aparecem; fundo totalmente transparente; sombras suaves | | | |
| 2 | Clicar no vão entre a agenda e os bilhetes atinge a janela de trás | | | |
| 3 | Arrastar pelo papel move o app; posição é lembrada ao reabrir | | | |
| 4 | Canto dobrado muda a escala; após soltar, o desenho fica nítido | | | |
| 5 | Digitar "ação, você, pôr, fé, à" com teclas mortas (US-intl / ABNT2) | | | |
| 6 | `--bench`: tempo até o 1º quadro | | | |
| 7 | `--bench`: memória após 4 s | | | |
| 8 | CPU parada (top / Gerenciador de Tarefas) ≈ 0% | | | |
| 9 | Repetir 6–8 com `--software` | | | |
| 10 | Nitidez com escala do sistema em 125% / 150% | | | |
| 11 | Google (cliente próprio, opção avançada): o seletor de arquivo abre **na frente** da agenda (inclusive com "sempre por cima") | | | |
| 12 | Google: conectar com conta real (aviso de app não verificado, autorização, volta para a agenda) | | | |
| 13 | Google: evento criado no celular aparece em até 15 min; apagado no Google some | | | |
| 14 | Google: uma semana depois, continua conectado (app publicado em Produção) | | | |
| 15 | Mão dupla: conectar de novo pede a permissão nova; a agenda "Corvus Agenda" aparece no Google | | | |
| 16 | Tarefa criada aqui aparece no celular em segundos; ✱ deixa amarela; concluir não a tira do celular | | | |
| 17 | Evento criado no celular na agenda das tarefas vira tarefa aqui em até ~25 s com a janela à vista (2 min escondida) | | | |
| 18 | Tarefa que repete: aparece no celular como repetição; mudar/apagar um dia aqui muda só aquele dia lá | | | |
| 19 | 2º computador: mesma conta; "juntar" e "usar só o que está no Google" | | | |
| 20 | Sem internet: gravar, reconectar o cabo, a mudança chega ao Google | | | |
| 20a | Sem conta: ao abrir, o post-it pergunta; conectar por ele vai até "Pronto, tudo ligado!"; "agora não" não volta | | | |
| 20b | Escrever 5 tarefas seguidas, sem parar: a fila some em segundos; no `agenda.log`, "sincronizou em … s" | | | |

Resultados já medidos no desktop (Mint 22.3, X11, GPU NVIDIA):

| Modo | 1º quadro | Memória (RSS) | CPU parada |
|------|-----------|---------------|------------|
| GPU (padrão) | ~0,8 s | ~222 MB | 0 |
| `--software` | ~0,46 s | ~133 MB | 0 |

A diferença de memória vem em boa parte do driver de vídeo carregado no processo.
Para um app quase sempre parado, o renderizador por software pode ser o padrão
mais leve. Isso precisa ser confirmado no T480.

| 21 | Primeira abertura da versão nova: os dados da versão antiga (pastas AgendaPrototipo) aparecem | | | |
| 22 | Preferências → Sobre: versão certa; "copiar as informações" e "abrir a pasta dos registros" funcionam | | | |
| 23 | Arrastar uma tarefa de uma linha para outro horário e para um dia do calendário: acompanha o mouse sem piscar, cai no lugar certo; um clique só seleciona e dois cliques editam | | | |
| 24 | Corvos: um para cada tarefa atrasada da página, hoje e nos dias anteriores; ao abrir a agenda (× e bandeja, minimizar, lembrete), todos bicam a sua e voltam para o lugar; fogem do mouse sem que ele os alcance; bicam a tarefa certa e as letras acendem; concluir manda embora | | | |
| 24b | Corvos: espantado, ele sempre vai bicar a tarefa dele (pousado, parado no ar ou de passagem), não só trocar de lugar; clicar em qualquer lugar, rolar a pauta e gravar uma tarefa também levam um ou dois até lá; tarefa rolada para fora: bica a beirada; o ritmo incomoda na medida, sem atrapalhar quem está lendo a página | | | |
| 25 | Corvos: espantar o mesmo 2 a 4 vezes: ele fica bravo, abre as asas, bica o cursor 2 ou 3 vezes e voa; parados, dão pulinhos | | | |
| 26 | Corvos: durante o voo, nada pisca e nenhum corvo aparece cortado; com todos quietos, CPU ≈ 0% e o clique no vão entre as folhas volta a passar | | | |
| 27 | Ícone novo na barra de tarefas, na bandeja, no menu e (Windows) no instalador e em "Aplicativos instalados" | | | |
| 28 | Flatpak: aparece no menu; mostra as mesmas tarefas do AppImage; abrir um com o outro aberto não abre duas agendas; "Abrir quando o computador ligar" funciona; o login do Google volta do navegador; "programas com prioridade" segura o aviso | | | |
| 29 | Marcador da engrenagem (cor do papel): não fica cortado na borda de cima, levanta com o mouse em cima, abre e fecha as preferências, inclusive clicando na ponta que sai da folha | | | |
| 30 | Celular no Wi-Fi com a agenda aberta: destacar uma tarefa no computador aparece no celular em até ~25 s (nos dados móveis, até 2 min) | | | |
