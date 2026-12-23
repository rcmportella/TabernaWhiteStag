# Telas e locais

O cadastro de locais e diálogos fica em `screen_registry.py`. Para adicionar
um local persistente:

1. Crie uma subclasse de `MapScreen` (ou `Screen`) com um `tag` único. Um mapa
   comum define também `BACKGROUND_FILE` e `HOTSPOTS`.
2. Em `LOCATION_FACTORIES`, adicione o mesmo tag e a fábrica com o módulo e
   nome da classe, por exemplo:

   ```python
   "forest": _factory("forest", "ForestScreen"),
   ```

3. Adicione um hotspot no mapa de origem, por exemplo
   `Hotspot("Floresta", pygame.Rect(10, 10, 100, 100), on_click=_to("forest"))`.
   Crie também uma saída do novo mapa.

O registro é usado pela navegação de mapas e pelo salvamento e carregamento:
não é necessário alterar `main.py`, `game_context.py` ou `savegame.py`.
As fábricas importam os módulos quando são usadas. Telas temporárias, como
diálogos e menus, não precisam estar em `LOCATION_FACTORIES`: ao salvar, o
local registrado abaixo delas na pilha é utilizado. Tentar salvar sem um
local registrado gera um erro.

Para um destino no mapa do condado, informe o tag registrado em `enter` de
`COUNTY_LOCATIONS`, em `guluvia.py`, e configure os tempos em `TRAVEL_TIMES`
quando necessário. Para um diálogo, adicione sua função construtora em
`DIALOG_FACTORIES` e use `_push_dialog("tag")` no hotspot; não é necessário
importar seu módulo em `main.py`. Telas modais específicas podem continuar
usando `Transition.push()` e `Transition.pop()` diretamente.
O Palácio da Princesa de Prata é acessível pelo mapa do condado após a
Baronesa oferecer a missão do Cetro de Prata. O portão do palácio ainda está
reservado para uma futura expansão; a saída retorna ao mapa do condado.

# Equipamentos

Os equipamentos em `equipment.py` usam preços em peças de ouro e pesos em
libras. Os exemplos incluídos são espada longa, adaga, machado grande, arco curto, armadura
de couro, camisa de malha, cota de malha e poção de cura. `Weapon` e `Armor`
também permitem criar outros equipamentos; `magic_bonus` acrescenta bônus
mágico à CA ou às jogadas de ataque e dano.

```python
from character import Character
from equipment import HealingPotion, chain_shirt, longsword

hero = Character("Hero")
sword = longsword()
armor = chain_shirt()
hero.add_item(sword)
hero.add_item(armor)
hero.equip(sword)
hero.equip(armor)
print(hero.get_armor_class())

hero.add_item(HealingPotion())
print(hero.use_item("Potion of Healing"))
# Para administrar a outro personagem: hero.use_item("Potion of Healing", ally)
```

Cada objeto representa uma unidade; crie objetos separados para itens
repetidos. Equipar exige que o item esteja no inventário; remover o item
equipado também o desequipa. Use `unequip_weapon()` e `unequip_armor()` para
desequipar sem remover. Uma poção usada é retirada do inventário e não pode
ser reutilizada. Para outros efeitos, `Potion` recebe uma função que aplica
o efeito ao alvo e retorna uma mensagem.

Água benta (`HolyWater`) é consumida ao ser usada e causa automaticamente
2d8 de dano radiante a mortos-vivos e ínferos; outros alvos não sofrem dano.
O tipo do monstro deve ser informado em `creature_type` (por exemplo,
`"undead"` ou `"fiend"`); um tipo ausente impede o uso sem consumir o frasco.
Para lançá-la pelo código, use `hero.use_inventory_item(frasco, alvo)`.
O frasco é preservado em salvamentos. Ainda não há interface de combate para
selecionar inimigos nem verificação de alcance.

Cada equipamento expõe `image`, o caminho da imagem em `Resources/Items`, ou
`None` se ela não existir. O nome procurado é o do equipamento com extensão
`.png`, também aceitando o nome sem espaços. `image_name` permite indicar
outro nome de arquivo; poções de cura e rações já usam seus arquivos existentes.
Na loja, itens sem imagem mostram "Sem imagem"; imagens inválidas geram erro.
O nome personalizado é preservado no salvamento.

Armas com `two_handed=True`, como `greataxe()` e `shortbow()`, não podem ser
equipadas junto com um escudo. Equipar uma delas desequipa o escudo; equipar
um escudo desequipa a arma de duas mãos. Ambos permanecem no inventário.
Em salvamentos antigos com arco curto e escudo equipados, o arco permanece
equipado e o escudo passa para o inventário.

`ring_of_protection()` cria um Anel de Proteção +1, com custo de 1.000 po,
peso zero e bônus de +1 à CA. Ele pode ser comprado e equipado no espaço
esquerdo ou direito. Dois anéis iguais podem ser usados ao mesmo tempo, mas
seus bônus não se acumulam. Para equipar um anel pelo código, use
`hero.equip(anel, "ring_left")` ou `hero.equip(anel, "ring_right")`;
`hero.unequip_ring("ring_left")` ou `"ring_right"` o desequipa.
Os dois espaços são preservados nos salvamentos; arquivos anteriores
continuam carregando sem anéis equipados.

A CA usa a fórmula da armadura leve, média ou pesada, inclusive o limite de
Destreza das armaduras médias. Armas à distância usam Destreza e armas com
Finesse usam o maior modificador de Força ou Destreza. No combate, armas
à distância podem atacar até seu alcance longo, com desvantagem além do
alcance normal ou quando um inimigo capaz de agir está adjacente. O arco
curto tem alcance de 80/320 pés; os alcances são preservados no salvamento.
Armas à distância personalizadas aceitam `range_ft` e `long_range_ft`;
se omitidos, armas conhecidas usam seus alcances padrão e outras usam 80/320.
Armas de arremesso ainda não podem ser arremessadas no combate.
O sistema existente
de ataque e personagens ainda usa regras D20 anteriores: não foi convertido
integralmente para 5.2.1. Proficiências, propriedades adicionais
das armas (incluindo Versatile), ações e restrições
de armadura não são aplicados; o chamador deve controlar ações e distância
ao administrar poções.

# Derrota em combate

Após uma derrota, a tela de Game Over oferece o mesmo menu inicial: Novo Jogo,
Continuar, Carregar Jogo e Sair. Continuar recupera o salvamento mais recente;
Carregar Jogo permite escolher um slot.
Ao iniciar um combate, use `combat.run(ctx)` com o contexto do jogo;
a própria rotina encaminha derrotas e fechamento da janela, retornando
`"victory"` para que o chamador aplique as consequências da vitória.

# Monstros nos mapas de batalha

Execute `python editor.py` e pressione `4` para editar monstros. Escolha um
tipo na paleta à esquerda e clique nas posições do mapa; clicar novamente
em uma posição troca seu tipo. O botão direito remove uma posição. Use a
roda do mouse ou Page Up/Down para rolar a paleta e G ou F5 para salvar.

Ao abrir um mapa antigo, as posições sem tipo aparecem como `SEM TIPO`.
Para personalizar o encontro, escolha um tipo para cada posição ou remova
as posições que não serão usadas. O editor impede salvar uma composição
parcial. Ao iniciar o combate, os monstros configurados no mapa substituem
a lista do encontro, cada um na posição escolhida. Mapas sem tipos definidos
continuam usando a composição original do encontro.

Os esqueletos, arqueiros e cavaleiros esqueleto têm suas próprias opções na
paleta. Todos recebem o dobro de dano de concussão (`bludgeoning`), são
imunes a dano de veneno (`poison`) e às condições Envenenado, Enfeitiçado e
Amedrontado. O escudo do cavaleiro acrescenta 2 à CA.

Outros monstros podem declarar `damage_vulnerabilities` e `damage_immunities`
como coleções de tipos de dano em inglês, e `condition_immunities` como
combinação de valores de `Condition`. Para aplicar dano tipado em novas
armas, magias ou habilidades, use `effects.apply_damage(alvo, dano, tipo)`;
ela retorna o dano após as afinidades. Dano sem tipo passado diretamente a
`take_damage` não aplica essas regras. Imunidade tem precedência sobre
vulnerabilidade, e testes de resistência reduzem o dano antes das afinidades.

# Magias

As magias cadastradas expõem `ritual` (booleano), `components` (tupla com
`"V"`, `"S"` e/ou `"M"`) e `material_component` (descrição do material ou
`None`). Esses dados seguem o SRD 5.2.1; "Cure Light Wounds" usa os componentes
de "Cure Wounds". Magias de personagens com componente material exigem os
ingredientes na mochila do conjurador, inclusive quando lançadas por pergaminho.
Cada lançamento consome os ingredientes; quando há alternativas, usa-se uma
disponível. Monstros conjuradores já possuem materiais suficientes e não
precisam armazená-los ou consumi-los; os limites das suas habilidades permanecem.
Componentes podem ser comprados ao equipar o personagem ou na loja de Edrick.
O tempo e a economia de espaços de rituais ainda não são implementados.
Os demais efeitos e atributos existentes não foram convertidos para 5.2.1.

Dragon's Breath permite escolher o elemento ao tocar um aliado ou a si mesmo.
O alvo pode usar sua próxima ação para exalar uma única vez num cone de 15 pés;
um teste de Destreza reduz o dano à metade. O efeito dura até um minuto e
depende da concentração do conjurador.

Magos, clérigos, feiticeiros, paladinos e patrulheiros têm limites de magias
preparadas por nível de personagem conforme o SRD 5.2.1. Truques não ocupam
esse limite. Magias de nível 1 ou superior precisam estar preparadas para
serem lançadas; magias concedidas como sempre preparadas também não ocupam
o limite. Na criação do herói, escolha até o limite da classe entre as magias
de nível 1 disponíveis em `SPELL_LISTS`. Clique novamente para desfazer uma
escolha; mudar de classe limpa a seleção. As magias escolhidas começam
conhecidas e preparadas. Truques não fazem parte dessa seleção.
Paladinos conhecem automaticamente Imposição de Mãos (Lay on Hands), sem
ocupar uma vaga de magia preparada; ela usa a reserva de cura do paladino.
A reserva é salva e recuperada no descanso longo. Salvamentos anteriores
que não registravam essa reserva a recuperam com o valor máximo ao carregar;
se a habilidade estava preparada, ela permanece conhecida como truque.
A ficha do grupo mostra as magias conhecidas e preparadas. Em
**Magias**, selecione entre as magias conhecidas e confirme a lista completa.
As escolhas iniciais e as vagas adicionais podem ser preenchidas até o limite;
trocas exigem descanso longo para magos e clérigos, uma troca por descanso
longo para paladinos e patrulheiros, ou uma troca por nível de feiticeiro.
O estado e as oportunidades de troca são preservados no salvamento.

Por código, registre as magias conhecidas antes de prepará-las:

```python
from character import Character
from spell import SPELL_LIBRARY

hero = Character("Hero", "Wizard")
hero.set_abilities(10, 10, 10, 15, 10, 10)
hero.learn_spell(SPELL_LIBRARY["detect_magic"])
hero.learn_spell(SPELL_LIBRARY["mage_armor"])
hero.prepare_spells([SPELL_LIBRARY["detect_magic"]])
hero.long_rest()
hero.prepare_spells([SPELL_LIBRARY["mage_armor"]])
```

`grant_always_prepared_spell(spell)` registra uma magia concedida que não
conta para o limite. Fora a seleção inicial, ainda não há interface para
adquirir magias ou livro de magias interativo; o código que adiciona magias
é responsável por respeitar as listas de classe. Também não há interface
de descanso longo ainda; o método
existente `long_rest()` ou `party.full_rest()` disponibiliza as trocas.
As regras atuais de espaços não foram convertidas: truques ainda usam
espaços de nível 0, e patrulheiros ainda não recebem espaços automaticamente.
A característica Memorize Spell do mago ainda não foi
implementada.

Na criação, o personagem recebe 1.000 peças de ouro e pode comprar equipamentos
na tela seguinte. Clique nos espaços para ver as opções; use a roda do mouse
ou as setas para percorrer listas maiores. A mochila permite comprar poções e
pacotes de 10 rações repetidamente. A corda (`rope()`) também pode ser
comprada para a mochila e custa 1 po, com peso de 5 libras.
Arma, armadura, escudo e anéis
são equipados automaticamente. O escudo especial concede +3 à CA. Voltar
restaura o ouro e desfaz todas as compras; Prosseguir mantém os itens.
Os preços são mostrados na lista de equipamentos.

# Taverna

Após equipar o herói, a primeira conversa com Theron começa automaticamente;
avance pelas falas para conhecer a estalagem. Nas próximas visitas à taverna,
escolha entre Theron, Aveline e o quadro de avisos. Depois da apresentação,
Theron apresenta as opções diretamente nas conversas seguintes.
As opções de hospedagem, rumores e equipamentos de Theron ainda não estão
disponíveis. Aveline oferece rumores provisórios e vende pacotes de 10 rações
por 1 po. Escolha quem receberá o pacote; a compra usa o ouro do grupo, na
mesma ordem da loja de Ragnar. É possível comprar vários pacotes, mas Aveline
não compra rações. Outras comidas e bebidas serão adicionadas futuramente.
No quadro, consulte os status das missões e clique em um aviso para ver quem
o oferece. As missões só podem ser aceitas nos diálogos com os personagens.
Na aba Recrutas, examine a ficha dos possíveis companheiros antes de
recrutá-los. A ficha pode ser rolada com a roda do
mouse ou com as setas. O carisma do
herói determina o limite de recrutas: zero até 10, um por ponto acima de 10,
até o máximo de cinco; nenhum recruta pode ter carisma maior que o do herói.
O nível do recruta também deve ser igual ou inferior ao do herói. O grupo
inclui o herói e tem no máximo seis integrantes.

Clique no retrato no canto inferior esquerdo da taverna, de Guluvia ou da loja
para consultar a ficha do herói. Use Equipamentos para ver os itens equipados
e a mochila, que lista os itens não equipados. Clique em um item da mochila
para equipá-lo ou usá-lo; itens iguais aparecem em uma linha com a quantidade
entre parênteses, e cada ação afeta uma unidade. Itens com estados diferentes,
como pacotes de rações parcialmente usados, permanecem separados.
Anéis permitem escolher o lado. Equipar uma arma de
duas mãos ou um escudo desequipa o equipamento incompatível. Para consumíveis,
escolha o integrante que receberá o efeito. Cada uso de rações consome uma
unidade, sem outros efeitos de alimentação por enquanto; o pacote desaparece
quando acaba. As setas na parte inferior permitem
percorrer os membros recrutados, tanto na ficha quanto nos equipamentos.
Use a roda do mouse ou as setas do teclado para rolar listas longas. O menu
de pausa continua acessível com Esc.

Faelan começa com uma adaga e uma armadura de couro equipadas. O exemplo na
criação dos recrutas em `tavern.py` pode ser adaptado para os outros: adicione
cada item ao inventário antes de equipá-lo. Os equipamentos iniciais são
aplicados a novas partidas; salvamentos existentes mantêm seus inventários.

O botão para sair para a cidade de Guluvia está sempre disponível;
recrutar companheiros é opcional. Na cidade, passe o mouse pelos locais e
clique na taverna para voltar. Na loja de armas e armaduras, Ragnar compra
armas, armaduras e escudos por 75% do valor e vende os itens definidos em
`equipment.py`. Escolha o integrante que receberá a compra ou venderá um item.
Compras vão à mochila, sem equipar; vender um item equipado o desequipa.
O ouro disponível é o total do grupo: compras usam primeiro o ouro do herói,
depois o dos demais na ordem do grupo; vendas creditam o herói. Preços
fracionários são preservados. A estátua leva à praça: a banca à direita abre
a loja de Edrick, a banca à esquerda está reservada para o futuro e o portão
leva ao mapa do condado. Clique em Galluovia no mapa para voltar à praça.
Em Mere, derrotar os zumbis muda o fundo da aldeia e libera o templo. No diálogo,
é possível investigar o templo imediatamente ou voltar ao mapa do condado;
ao retornar à aldeia, essas opções continuam disponíveis até a conclusão no
templo. Depois de derrotar Malachar, o diálogo de Mere oferece retorno ao
mapa do condado ou a opção de explorar a aldeia.
Na primeira conversa, Edrick explica sua missão se o herói concordar em ajudar;
o quadro apenas informa sobre a missão e não substitui essa conversa. Depois de aceitar,
é possível acessar a loja ou visitar o porão provisório. A loja usa por enquanto
o inventário da loja de armas, sem aplicar o desconto mencionado na conversa.
A escolha é preservada no salvamento; salvamentos anteriores permitem iniciar
a conversa novamente. O Templo de Pelor oferece diálogo com Alarico e uma loja
de poções de cura; os serviços clericais estão reservados para o futuro. O
castelo ainda aguarda interações futuras. Missões,
diálogos e recrutas são provisórios; as aventuras ainda não estão implementadas.

# Salvamento

Durante o jogo, inclusive na cidade e nas telas da taverna, pressione Esc para
salvar, carregar ou voltar à tela principal.
Há quatro slots para salvar ou carregar, selecionáveis nos menus de pausa e
inicial. A lista indica se cada slot está ocupado e identifica o slot atual
após salvar ou carregar. Substituir um slot ocupado pede confirmação;
carregar durante a partida avisa que o progresso não salvo será perdido.
Ao voltar à tela principal, escolha salvar, não salvar ou cancelar; também é
possível carregar a última aventura salva pelo botão Continuar. Se houver uma
sessão em memória, o jogo pede confirmação antes de descartá-la.

O slot 1 usa o arquivo `savegame.json` já existente, preservando salvamentos
anteriores. Os outros slots usam `savegame_2.json` a `savegame_4.json` na
pasta do projeto.
O jogo registra a ordem dos salvamentos para identificar o último slot salvo;
salvamentos anteriores usam a data de modificação até serem salvos novamente.
Se um arquivo estiver ilegível ou a ordem for ambígua, o jogo informa o erro
em vez de escolher outro slot automaticamente.

O salvamento preserva o grupo, atributos, retratos, inventários, magias,
equipamentos, missões aceitas, local atual e conclusão da conversa inicial
com Theron. Salvamentos anteriores apresentam a conversa inicial novamente.
Poções de efeito personalizado e
outros tipos de itens ou magias não cadastrados não são serializados: nesse
caso o jogo informa o erro sem substituir o arquivo existente.

Dados e fórmulas de equipamentos baseados no
[System Reference Document 5.2.1](https://www.dndbeyond.com/srd), publicado
pela Wizards of the Coast sob [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
