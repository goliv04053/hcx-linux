![HCX](docs/banner.png)

# HCX para Linux

[English](README.md) · **Português (Brasil)**

Abra e explore no GNOME as pilhas HyperCard do Macintosh clássico.

![Cartão de abertura do jogo Clue Deluxe, em cores](docs/screenshots/pt_BR/main.png)

O HCX é um leitor de pilhas HyperCard. Esta é a versão para Linux (GTK 4 + Libadwaita, escrita em
Python) do [HCX original](https://github.com/pgostation/hcx) do pgostation, que era escrito em
Objective-C para macOS. Ele roda os scripts HyperTalk das pilhas e os externos (XCMDs e XFCNs) mais
usados, e assim jogos, livros e ferramentas dos anos 1980 e 1990 voltam a funcionar. Licença
GPL-3.0.

Versão atual: **3.4.1** (o que mudou em cada versão: [CHANGELOG.md](CHANGELOG.md), em inglês).

## Instalar (AppImage)

1. Baixe o `HCX-x86_64.AppImage` da
   [página de versões](https://github.com/goliv04053/hcx-linux/releases/latest).
2. Torne o arquivo executável e abra:

   ```sh
   chmod +x HCX-x86_64.AppImage
   ./HCX-x86_64.AppImage                       # abre a janela vazia
   ./HCX-x86_64.AppImage ~/Downloads/H2G2.img  # abre direto um arquivo
   ```

   Você também pode dar dois cliques nele pelo Arquivos (Nautilus), depois de marcar "Executável
   como programa" nas Propriedades.

Para ter o HCX na grade de aplicativos, com ícone e atualizações, abra o AppImage com o
[Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) e mande colocá-lo no menu de aplicativos.
O Gear Lever acha as versões novas sozinho, na página de
versões.

O AppImage tem só 1 MB, porque usa o Python 3, o GTK 4 e a Libadwaita (1.5 ou mais nova) que já
vêm no sistema. O Fedora Workstation (GNOME 40 ou mais novo) já tem tudo. Se faltar algo, o HCX
avisa, e você instala com:

```sh
sudo dnf install python3-gobject gtk4 libadwaita
```

Opcionais:

- As pilhas que falam (`speak`) usam o speech-dispatcher, que o Fedora Workstation já traz junto
  com o leitor de tela. Sem ele, elas funcionam em silêncio:
  `sudo dnf install speech-dispatcher python3-speechd espeak-ng`.
- Sons e filmes tocam pelo GStreamer (`gstreamer1-plugins-good`).
- Se o AppImage reclamar de FUSE (raro no Fedora), rode
  `./HCX-x86_64.AppImage --appimage-extract-and-run`.

## Rodar do código-fonte

É Python puro, sem nada para compilar:

```sh
sudo dnf install python3-gobject gtk4 libadwaita
git clone https://github.com/goliv04053/hcx-linux
cd hcx-linux
python3 -m hcx                  # ou: python3 -m hcx ~/Downloads/H2G2.img
```

Para gerar o AppImage, rodar os testes ou mexer no código, veja o [CONTRIBUTING.md](CONTRIBUTING.md)
(em inglês).

## O que o HCX abre

- Pilhas HyperCard 1.x e 2.x, inclusive as protegidas com "acesso privado".
- Pilhas em MacBinary (`.bin`), BinHex (`.hqx`), AppleSingle e AppleDouble (arquivos `._`), ou com o
  resource fork num arquivo `.rsrc` separado.
- Arquivos StuffIt (`.sit`, `.sit.hqx`, do StuffIt 1.5 ao 5), Compact Pro (`.cpt`, `.cpt.hqx`) e
  DiskDoubler, inclusive os autoextraíveis (`.sea`), sem descompactar antes. Imagens de disco dentro
  de um arquivo compactado também abrem.
- Imagens de disco HFS (`.img`, `.dsk`, `.image`, DiskCopy 4.2, mapa de partições da Apple). Quando
  a imagem tem várias pilhas, o HCX mostra a lista para você escolher.

![Escolha de uma pilha numa imagem de disco com mais de cem pilhas](docs/screenshots/pt_BR/choose-stack.png)

Abra um arquivo pelo menu ☰, com Ctrl+O, arrastando para dentro da janela ou pelo Arquivos. Na
primeira vez, a pilha é convertida num pacote `.hcxs` em `~/.local/share/hcx/stacks`; das próximas
vezes ela abre na hora. O arquivo original nunca é alterado.

## Como usar

### Cartões

- **Próximo e anterior**: ← e → (ou Page Up e Page Down, espaço), ou as setas no topo.
- **Primeiro e último cartão**: Home e End, Ctrl+Home e Ctrl+End, ou o Ctrl+1 e o Ctrl+4 do
  HyperCard.
- **Voltar e avançar** pelos cartões visitados: Alt+← e Alt+→, como num navegador (Backspace também
  volta).
- **Zoom**: Ctrl++, Ctrl+− e Ctrl+0, Ctrl+roda do mouse, ou os botões no canto inferior direito.
- **Buscar** (Ctrl+F) procura o texto em todos os campos de todos os cartões, como o Find do
  HyperCard, e marca a palavra encontrada. Enter ou Ctrl+G vai para a próxima ocorrência, e
  Shift+Ctrl+G para a anterior.

![A pilha Black Rockfish com uma palavra encontrada pela barra de busca](docs/screenshots/pt_BR/find.png)

### Botões, campos e o inspetor

- A barra de baixo tem as ferramentas **Navegar**, **Botões** e **Campos**. Com Botões ou Campos
  você seleciona, arrasta, redimensiona pelos cantos, move com as setas (Shift move 10 pontos) e
  apaga com Delete. Ao apagar aparece **Desfazer**, e o Ctrl+Z também desfaz.
- **Botões e campos novos** vêm do botão +: escolha um dos 11 estilos de botão ou 5 de campo e
  clique no lugar do cartão (ou arraste o estilo até o cartão), como na paleta do HCX original.
- **Editar fundo** (Ctrl+B) mostra só o fundo, com uma faixa e o botão **Concluir** no topo.
- O **inspetor** (F9 ou Ctrl+I) mostra as propriedades da pilha, do fundo, do cartão e do botão ou
  campo selecionado, com os scripts HyperTalk (só para leitura). As opções da pilha (não pode
  modificar, não pode apagar, não pode interromper, não pode espiar) se mudam por ali.
- Numa pilha marcada como "não pode modificar", só a ferramenta Navegar funciona; uma faixa no topo
  oferece **Permitir alterações**.

![O inspetor com as propriedades e o script de um cartão, numa pilha travada](docs/screenshots/pt_BR/inspector.png)

### Salvar, imprimir e exportar

- **Salvar** (Ctrl+S) guarda as suas edições (texto dos campos, botões e campos movidos,
  propriedades do inspetor) no pacote `.hcxs`, e elas estarão lá quando você abrir a pilha de novo.
  Ao fechar uma janela com alterações, o HCX pergunta antes.
- **Imprimir cartão** (Ctrl+P) usa o diálogo de impressão do GNOME, que também gera PDF. **Copiar
  cartão como imagem** (Shift+Ctrl+C) e **Exportar cartão como PNG** ficam no menu ☰.
- **Exportar pacote** copia o pacote `.hcxs` para outra pasta.

### Sons e fontes do Mac

- Os sons das pilhas tocam pelo GStreamer. Os sons comprimidos do Mac (MACE 3:1, MACE 6:1 e IMA
  4:1), dentro da pilha ou em arquivos AIFF-C, são convertidos na hora. A aba Pilha do inspetor tem
  um botão para ouvir cada um.
- As fontes do Mac (Chicago, Geneva, New York, Monaco…) são da Apple e não podem vir com o HCX,
  então ele usa fontes parecidas do Linux, um pouco mais largas. Se você tiver uma imagem de disco
  do Mac (por exemplo o CD do System 7.5.3, que a Apple distribuiu de graça), abra no HCX: ele
  oferece **Usar**, copia as fontes para `~/.local/share/hcx/fonts`, e daí em diante as pilhas
  aparecem com as letras originais, pixel por pixel. Se o disco tiver uma pilha Home, o `go home`
  passa a usá-la.

## HyperTalk e externos

O HCX tem um **interpretador HyperTalk completo**, escrito do zero em Python seguindo o *HyperCard
Script Language Guide* da Apple e conferido com um HyperCard 2.2 de verdade:

- variáveis locais e globais, `if`/`else` (de uma linha e em bloco), todas as formas de `repeat`,
  `exit`, `next`, `pass`, `return`, `send`, `do` e `value()`;
- handlers e funções, com o caminho de mensagens do HyperCard (botão → cartão → fundo → pilha →
  pilhas em uso → HyperCard); um handler pode redefinir um comando do próprio HyperCard;
- pedaços de texto (`char`, `word`, `item`, `line`, intervalos e pedaços dentro de pedaços), e as
  propriedades de objetos, de trechos de texto e de janelas;
- `go` (também `in a new window`), todas as formas de `find`, `mark`, `sort` (com `by`), `put`,
  `get`, `set`, contas, `answer` e `ask` (como diálogos do GNOME), `lock screen` com
  `visual effect`, menus criados por script, arquivos (`open`, `read`, `write`, `close file`),
  `wait`, `idle`, `the mouse`, `the clickLoc` e cerca de cem funções. Ordenar, comparar e buscar
  texto seguem a ordem e as regras do Mac; datas e horas são as do Mac, qualquer que seja o idioma
  do Linux.

Os **XCMDs e XFCNs** são código de máquina 68000 do Mac e não rodam no Linux. Os mais comuns foram
reescritos em Python com o mesmo nome e os mesmos parâmetros, então os scripts chamam como sempre.
Muitos foram conferidos caso a caso com o código original rodando num emulador (`tools/xemu`):

- **Textos e recursos**: GetStr, Get1Str, SetStr, ResID, listOfResources, ResText, CopyRes, e os
  recursos CSTR, STR, TEXT e twtx da pilha.
- **Menus e listas**: PopUpMenu, HPopUpMenu, FullHPop e PopItUp (menu no lugar do clique, com
  submenus), ListSelect, ShowList, StripEm, CharInStr.
- **Diálogos**: ShowDialog (tipos 1 a 7), DialogDisplay e Dialoger desenham os recursos DLOG e DITL
  que o autor criou no ResEdit, com botões, caixas de marcar, campos de texto, listas, ícones e
  figuras nos mesmos lugares do Mac.
- **Escolher arquivos**: FileName, NewFileName, StandardFile, `answer file` e `ask file` abrem a
  janela de arquivos do GNOME.
- **Janelas**: Picture (imagens PICT, desenhadas como o QuickDraw desenha), Palette (as paletas de
  botões do HyperCard 2, dos recursos PLTE), TextXWindow, Movie.
- **Cores**: AddColor (botões, campos, retângulos e figuras coloridas, inclusive as cores já
  guardadas na pilha), colorizeHC, GetDepth.
- **Arquivos e pastas**: FileCopy, GetDir, GetFilesInDir, GetFileSize, GetPathInfo, DeleteFile,
  CreateFolder, AppendDataToFile, AppendStyleDataToFile, GetFileIndexedEntry.
- **Texto e área de transferência**: FullFind, FullReplace, FullSort, Substitute, Search,
  SelectionToClip, AppendToClip, ChangeFontSizes, RemoveAttribute, RemoveUB, GetCharWidth,
  GetClickedWord, FontExists.
- **Fala**: `speak` (com `with voice`), `the speech`, `the voices`, `stop speech`, e os externos Say,
  MacinTalkSay, SpeakString, Talk, SetRate, SetPitch, Vocalise e SpeakText, pelo speech-dispatcher
  ou pelo eSpeak NG. As vozes do Mac (Agnes, Fred, Victoria…) viram uma voz parecida, masculina,
  feminina ou infantil.
- **Sistema**: MainScreenRect, GetScreenRects, PlayAIFFFile; MaxMem, SetDepth, HideDesktop e
  SetCustomIconBit não fazem nada, porque o Linux não precisa deles.

Um externo que não está nesta lista é ignorado em silêncio, como se não tivesse feito nada.

**Arquivos criados pelos scripts** (anotações, buscas salvas…) ficam numa pasta própria,
`~/.local/share/hcx/files`. Os scripts só leem e gravam ali, ou num arquivo que você mesmo escolheu
na janela de arquivos, então uma pilha antiga nunca apaga nem altera os seus arquivos.

## No jeito do GNOME

A moldura em volta do cartão segue o guia de interface do GNOME (HIG); o cartão continua com a cara
do Mac.

- **Idiomas**: inglês, português do Brasil, espanhol e japonês (o HCX original era em inglês e
  japonês). O HCX segue o idioma do sistema; ☰ > **Preferências** (Ctrl+,) > **Idioma** escolhe
  outro, que vale depois de reiniciar. Para traduzir, veja o [TRANSLATING.md](TRANSLATING.md).
- Janela de **atalhos de teclado** (Ctrl+?), F9 para o inspetor, F10 para o menu principal.
- Erros em palavras simples, com o texto técnico em **Detalhes**. Quando uma pilha não abre, o
  motivo aparece na própria janela, com um botão para abrir outra.
- A importação de uma pilha grande mostra uma barra de progresso com **Cancelar**.
- Desfazer em vez de confirmação ao apagar; faixas para estados que duram (editando o fundo, pilha
  travada).
- A janela lembra o tamanho e se estava maximizada. Abrir uma pilha que já está aberta traz a
  janela dela para a frente.

## Pilhas testadas

| | |
|---|---|
| ![Uma tabela periódica colorida](docs/screenshots/stacks/periodic-table.png) | ![Um traçador de gráficos de funções](docs/screenshots/stacks/hypograph.png) |
| *Periodic Table*: pilha educativa colorida com o AddColor | *HypoGraph*: gráficos de funções desenhados em HyperTalk |
| ![O jogo Carrot Patch com o aviso de shareware](docs/screenshots/stacks/carrot-patch.png) | ![Uma carta de tarô colorida](docs/screenshots/stacks/colors.png) |
| *Carrot Patch*: jogo em preto e branco, com um diálogo do próprio script | *Tirada Celta*: figuras coloridas guardadas fora da pilha |

O HCX foi testado com as coleções HyperCardVol1 e HyperCardVol2, o Pantechnicon (847 pilhas), os 632
arquivos de HyperCard do acervo de Mac da Universidade de Michigan, as pilhas dos disquetes do
HyperCard 1.x e 2.x e o *Hitchhiker's Guide to the Galaxy* da Voyager. Cada pilha pertence aos seus
autores e não faz parte deste projeto.

## Diferenças em relação ao Mac

- **Fontes**: sem as suas próprias fontes do Mac (veja acima), o texto usa fontes do Linux e pode
  quebrar a linha num lugar um pouco diferente.
- **As edições vão para o pacote `.hcxs`**, nunca para o arquivo HyperCard original.
- Imagens de disco HFS+ (Mac OS Estendido) ainda não são lidas; as HFS clássicas, sim.
- As partes do HyperTalk que dependem do próprio Mac (AppleEvents, `the mouse` fora da janela,
  impressão de relatórios, ferramentas de pintura) não fazem nada.

O que ainda falta, e em que ordem, está no [ROADMAP.md](ROADMAP.md) (em inglês).

## Perguntas frequentes

### O HCX altera a minha pilha?

Não. Na primeira vez que você abre uma pilha, o HCX converte para um pacote `.hcxs` em
`~/.local/share/hcx/stacks`, e as suas edições são salvas ali. O arquivo original só é lido.

### Um botão não faz nada. Por quê?

A pilha pode chamar um externo (XCMD ou XFCN) ou um comando HyperTalk que o HCX ainda não conhece.
Rode `HCX_DEBUG=1 ./HCX-x86_64.AppImage pilha.img` num terminal: cada comando, externo ou função
desconhecida aparece como `hcx: unhandled: …`, e os erros de script como `hcx: script error: …`.
Cole essas linhas numa issue. O `HCX_TRACE=1` mostra cada passo do HyperTalk.

### Uma pilha japonesa aparece com caracteres estranhos

O HCX reconhece sozinho as pilhas japonesas, mas algumas são difíceis de distinguir. Escolha ☰ >
**Codificação do texto** > **Japonês (Shift-JIS)**, e a pilha é importada de novo com essa
codificação.

### Dá para editar os scripts?

Ainda não: o inspetor mostra os scripts só para leitura. Um editor de scripts está no
[roadmap](ROADMAP.md).

### Onde ficam os meus dados?

- Pilhas importadas e as suas edições: `~/.local/share/hcx/stacks`.
- Fontes do Mac do seu disco: `~/.local/share/hcx/fonts`.
- Arquivos criados pelas pilhas: `~/.local/share/hcx/files`.
- Idioma e tamanho da janela: `~/.config/hcx`.

### Achei um erro. Onde aviso?

Nas [issues deste repositório](https://github.com/goliv04053/hcx-linux/issues), não no HCX
original. Diga a versão do HCX (janela Sobre), a pilha (com um link, se puder) e o que aconteceu. O
botão **Detalhes** das mensagens de erro mostra o texto técnico.

## Créditos

- HCX original: pgostation (2013). O código dele não foi copiado: esta versão segue a mesma ideia e
  mantém o nome e o ID do app.
- Porte para Linux: feito pelo Claude (Anthropic) em 2026, a pedido de Gabriel, que também ajudou
  reunindo a documentação e as pilhas de teste.
- As licenças do código que veio de outros projetos (ícones do HyperCardPreview, decodificador MACE
  do FFmpeg, leitores de StuffIt, DiskDoubler e Compact Pro do The Unarchiver, Musashi) estão no
  [CREDITS.md](CREDITS.md) (em inglês).
