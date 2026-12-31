# Compilar e empacotar

O mesmo `build.py` serve para os dois sistemas: compila com o Nuitka (pasta
`build/main.dist`) e, em seguida, monta o pacote do sistema em que está rodando.

| Sistema | Resultado |
|---|---|
| Windows | `build/CorvusAgenda-<versão>-instalador.exe` (Inno Setup, por usuário, sem administrador) |
| Linux | `build/CorvusAgenda-<versão>-x86_64.AppImage` (+ `.sha256`) |
| Linux, à parte | `build/CorvusAgenda-<versão>-x86_64.flatpak` (+ `.sha256`), por `packaging/flatpak/build_flatpak.py` |

A versão vem de `agenda/__init__.py` (`__version__`). Não há nada para trocar no código
entre um sistema e outro.

## Antes de tudo: o cliente do Google

O arquivo `agenda/google_client.json` (cliente OAuth "App para computador" do projeto)
**não está no git**. Copie-o para essa pasta em cada computador onde for compilar. O
`build.py` se recusa a compilar sem ele; para um pacote sem Google embutido (cada pessoa
usa um cliente próprio), rode com `--sem-google`.

## Windows 11

Uma vez:

1. Python 3.13 de 64 bits (python.org), com "Add python.exe to PATH".
2. Inno Setup 6 (jrsoftware.org). O `build.py` procura o `ISCC.exe` no PATH e nas pastas
   padrão de instalação.
3. Um compilador C: na primeira compilação o Nuitka oferece baixar o MinGW sozinho
   (`--assume-yes-for-downloads` já aceita). Com o Visual Studio Build Tools instalado,
   ele usa o MSVC.

Na pasta do projeto (PowerShell ou cmd):

```bat
py -3.13 -m venv .venv-build
.venv-build\Scripts\python -m pip install -U pip
.venv-build\Scripts\python -m pip install -r requirements-build.txt
copy C:\caminho\do\cliente.json agenda\google_client.json
.venv-build\Scripts\python build.py
```

Use um venv **só para compilar**: o `build.py` se recusa se encontrar o pacote `PySide6`
completo ou os Addons (o programa usa só o PySide6-Essentials).

O instalador:

- instala em `%LOCALAPPDATA%\Programs\Corvus Agenda`, sem pedir administrador. Por cima de uma
  Agenda Insistente (até a 1.3.0), atualiza na pasta que já existe, com o nome antigo, e troca o
  executável e os atalhos;
- cria o atalho no menu Iniciar e, se marcado, na Área de Trabalho;
- "Abrir a agenda quando o computador ligar" vem marcado (valor `Agenda Insistente`, nome interno que ficou, em
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, o mesmo da caixa em
  Preferências → Lembretes). Numa atualização, vale o que estiver nas preferências;
- antes de atualizar ou desinstalar, fecha a agenda aberta com `CorvusAgenda.exe --sair` (e o executável antigo, se houver);
- na desinstalação, pergunta se apaga também os dados (desmarcado por padrão). Os dados
  ficam em `%APPDATA%\AgendaInsistente` (banco), `%LOCALAPPDATA%\AgendaInsistente`
  (registros, credenciais do Google) e `HKCU\Software\AgendaInsistente` (preferências).

Linha de comando e MCP no Windows: `agendactl.cmd` na pasta do programa
(`"%LOCALAPPDATA%\Programs\Corvus Agenda\agendactl.cmd" status`). Para um cliente MCP,
o comando é o próprio executável com os argumentos `ctl mcp`.

O instalador não é assinado: o Windows SmartScreen avisa "O Windows protegeu o computador"
até o programa ganhar reputação (ou ser assinado com um certificado de código).

## Linux

Uma vez: Python 3.13, `gcc`, `patchelf` (`sudo apt install build-essential patchelf`) e o
`appimagetool` (https://github.com/AppImage/appimagetool/releases), salvo como
`./appimagetool` na raiz do projeto (fora do git) com `chmod +x`, ou indicado em
`APPIMAGETOOL=/caminho`. `ccache` acelera as compilações seguintes.

```bash
python3.13 -m venv .venv-build
.venv-build/bin/pip install -U pip
.venv-build/bin/pip install -r requirements-build.txt
cp /caminho/do/cliente.json agenda/google_client.json
.venv-build/bin/python build.py
```

O AppImage roda direto (`chmod +x` e dois cliques). Não instala atalho no menu sozinho;
"Abrir a agenda quando o computador ligar" (Preferências → Lembretes) cria
`~/.config/autostart/agenda-insistente.desktop` apontando para o AppImage, e o caminho se
atualiza se o arquivo mudar de pasta. Linha de comando: `./CorvusAgenda-….AppImage ctl -h`.

O AppImage carrega a glibc da máquina onde foi compilado como mínimo: compilado no Mint 22
(Ubuntu 24.04, glibc 2.39), não roda em distribuições mais antigas que isso.

## Linux: Flatpak

O Flatpak não passa pelo Nuitka: leva o programa como está e usa o Python do runtime do GNOME.
Uma vez: `sudo apt install flatpak flatpak-builder` e, do Flathub, o runtime e o SDK:

```bash
flatpak install --user flathub org.gnome.Platform//50 org.gnome.Sdk//50
```

Para montar, instalar e abrir:

```bash
.venv-build/bin/python packaging/flatpak/build_flatpak.py       # ou --sem-google
flatpak install --user build/CorvusAgenda-<versão>-x86_64.flatpak
flatpak run com.leobelisario.CorvusAgenda
flatpak run --command=agendactl com.leobelisario.CorvusAgenda dia    # linha de comando e MCP
```

O manifesto (`packaging/flatpak/com.leobelisario.CorvusAgenda.yaml`) explica cada permissão. As que
importam para quem mexe no código:

- **As pastas de dados são as mesmas do AppImage.** Trocar de um para o outro não perde nada, e só uma
  agenda fica aberta por vez (o canal local fica numa pasta que os dois enxergam: `flatpak.shared_dir`).
- **Só X11** (no Wayland, pelo XWayland): janela recortada, "sempre por cima" e posição não existem lá.
- **Os processos do computador não aparecem no sandbox.** "Programas com prioridade" reconhece o programa
  pela janela (`WM_CLASS`), e a lista vem dos atalhos do sistema, só leitura.
- O início com o sistema grava o mesmo arquivo do AppImage, com `flatpak run` no comando.

## Ícones

`assets/icons/corvus-agenda.svg` é a fonte de todos. Para trocar o desenho:

```bash
.venv/bin/python tools/make_icons.py NOVO.svg     # sem o arquivo, só refaz os tamanhos
```

Saem dali o PNG de 512 (janela, AppImage) e o de 256 (bandeja), o `.ico` (Windows, de 16 a 256 px) e o
`.icns` (macOS, de 16 a 1024 px; ainda não há versão para Mac que o use).

## Opções do build.py

| Opção | Efeito |
|---|---|
| `--sem-pacote` | só a pasta `build/main.dist` |
| `--so-pacote` | só o instalador/AppImage, reaproveitando `build/main.dist` |
| `--sem-google` | sem o cliente OAuth embutido |

`AGENDA_BUILD_JOBS` limita os processos do compilador C (padrão: até 4).

## Conferir o pacote

O `build.py` confere se os arquivos principais estão na pasta, roda `--version` no executável e
**compara o desenho**: a mesma foto (demonstração, seis tarefas atrasadas) tirada pelo código e pelo
programa compilado tem de sair igual, com os corvos na tela. Isso existe porque o Nuitka mexe nas ligações
de sinais do PySide6: na 2.0.0-beta.1, compilada, os corvos existiam e não apareciam, sem erro nenhum no
registro (ver a função `_on` em `agenda/paperkit/items.py`). Depois, à mão:

1. `CorvusAgenda --demo` abre a demonstração (banco separado, sem Google).
2. Preferências → Sobre mostra a versão; "abrir a pasta dos registros" funciona.
3. Preferências → Sincronização mostra só "Conta → conectar" (cliente embutido).
4. `CorvusAgenda ctl --version` (Windows: `agendactl.cmd --version`).
5. Instalar por cima de uma versão aberta: ela fecha sozinha, e os dados continuam.
6. **Instalar por cima da Agenda Insistente 1.3.0** (antes de publicar a 2.0.0): as tarefas e o
   Google continuam; um programa só em "Aplicativos instalados"; o menu Iniciar e a Área de
   Trabalho sem o atalho antigo; o `AgendaInsistente.exe` sumiu da pasta; ligando o computador,
   abre uma agenda só (e nenhuma, se o início automático estava desligado).

O roteiro completo está em [ROTEIRO_DE_TESTES.md](ROTEIRO_DE_TESTES.md).
