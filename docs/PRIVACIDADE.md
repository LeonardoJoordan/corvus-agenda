---
title: Política de privacidade · Corvus Agenda
---

# Política de privacidade do Corvus Agenda

Vale para o Corvus Agenda no computador (Windows e Linux) e no Android.
Última atualização: 31 de dezembro de 2026.
O mesmo texto está em <https://leobelisario.com/CorvusAgenda/privacidade/>.

O Corvus Agenda (até a versão 1.3.0, Agenda Insistente) é um programa gratuito e de código aberto,
mantido por Leonardo Joordan Belisário Lima da Silva (Léo Belisário). Não há servidor do projeto: o
programa não coleta dados. As tarefas ficam no aparelho de quem o usa e, se a pessoa quiser, na conta
do Google dela.

## O que fica no seu aparelho

- As tarefas, as repetições, as preferências e uma cópia dos eventos das agendas do Google que você
  escolheu mostrar.
- A autorização do Google, quando você conecta a conta. No computador, num arquivo que só o seu usuário
  lê. No Android, quem a guarda é o próprio Google Play Services.
- Registros de funcionamento e de erros, sem o texto das tarefas, sem senhas e sem o seu e-mail.

Nada disso é enviado ao autor nem a terceiros. Não há anúncios, estatísticas de uso nem rastreadores.

## Google Agenda

Conectar a conta é opcional. Quando você conecta, o programa conversa direto com o Google, a partir do
seu aparelho, para:

- **ler as suas agendas** e os eventos das que você escolher, para mostrá-los na folha (permissão
  `calendar.readonly`). Elas nunca são alteradas;
- **criar e manter uma agenda própria**, chamada "Corvus Agenda" (ou "Agenda Insistente", em contas
  conectadas antes da versão 2.0.0), com as suas tarefas: texto, horário, local e detalhes. É ela que
  leva as tarefas aos seus outros aparelhos (permissão `calendar.app.created`, que só alcança agendas
  criadas pelo próprio programa).

Os dados do Google ficam no seu aparelho e na sua conta. Eles não são vendidos, não são compartilhados,
não são usados para publicidade nem para treinar modelos de inteligência artificial, e ninguém além de
você os lê.

O uso das informações recebidas das APIs do Google segue a
[Política de dados do usuário dos serviços de API do Google](https://developers.google.com/terms/api-services-user-data-policy),
incluindo os requisitos de uso limitado.

## Permissões no Android

- **Notificações, aparecer sobre outros apps, alarmes e vibração:** para a agenda lembrar você na hora
  certa.
- **Iniciar com o aparelho:** para os lembretes continuarem depois de reiniciar.
- **Internet e estado da rede:** só para o Google Agenda.
- **Acesso ao uso de apps (opcional):** só se você escolher programas que a agenda não deve interromper.
  Serve para saber qual aplicativo está aberto naquele momento. Essa informação não é guardada nem
  enviada.
- **Sensor de movimento:** para perceber que você chacoalhou o aparelho, enquanto a agenda está aberta.

Se o backup do Android estiver ligado no seu aparelho, o sistema pode incluir as tarefas e as
preferências no backup da sua própria conta do Google.

## Assistentes de inteligência artificial

No computador, o programa pode ser usado por um assistente de IA, por meio de um servidor MCP. Isso só
acontece se você configurar o assistente para isso. Nesse caso, as tarefas que ele consultar passam pelo
serviço que você escolheu, sob as regras dele.

## Como apagar tudo

- Nas preferências, "Desconectar" encerra a ligação com o Google. Você também pode cortar o acesso em
  <https://myaccount.google.com/permissions>.
- A agenda criada no Google é sua: apague-a no próprio Google Agenda, se quiser.
- No Windows, o desinstalador pergunta se deve apagar as tarefas. No Linux, apague as pastas
  `~/.local/share/AgendaInsistente` e `~/.config/AgendaInsistente`. No Android, basta desinstalar.

## Contato

Dúvidas sobre privacidade: abra um chamado em
<https://github.com/LeonardoJoordan/corvus-agenda/issues>. Para falar em particular, use o contato
descrito no arquivo SECURITY.md do repositório.

Se esta política mudar, a data no alto muda junto, e o histórico fica público no GitHub.

[Página inicial do Corvus Agenda](index.html)
