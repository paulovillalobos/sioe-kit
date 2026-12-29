# sioe-kit

Ferramenta de linha de comandos para as fichas do trabalhador do SIOE+, o registo mensal de trabalhadores que as entidades públicas enviam à DGAEP (Lei n.º 104/2019). Verifica as fichas antes de saírem, envia-as por webservice e confirma, lendo de volta, que ficaram lá como foram enviadas.

Não é um projeto da DGAEP nem da ARTE. Parte só da documentação pública e ainda não foi ligada ao SIOE+ real: para isso é preciso o WSDL e as credenciais que só uma entidade aderente recebe. Por agora fala com uma cópia de treino que corre na própria máquina.

O que traz:

- um verificador com 97 regras, cada uma com o documento e a página de onde vem;
- o envio, que só dá uma ficha como RECEBIDO depois de a ler de volta e comparar campo a campo;
- a cópia de treino, que imita o serviço e pode falhar de 16 maneiras (perder a ficha, alterar um valor, responder tarde), para testar uma integração sem credenciais nem dados reais;
- um leitor de Excel para o modelo do SIOE+.

Python 3.9 ou mais recente, sem dependências.

## Notas sobre a documentação oficial

Ao escrever as regras apareceram algumas coisas que podem poupar tempo a quem está a integrar.

Os exemplos do manual de webservices (v2.1) usam códigos que não existem nas tabelas: `MotivoEntrada` 05, `TipoContrato` 01, `Distrito` 11, `ProfissaoCPP` 2521.1 e outros. Copiados tal como estão, dão erro. A lista está em [DIVERGENCIAS.md](DIVERGENCIAS.md).

Pela documentação, a resposta a um envio traz `Sucesso` e a lista de erros, mas não o estado em que a ficha ficou. Uma ficha com dados em falta é criada na mesma, como Provisória (FAQ 2.47; as Perguntas e Respostas técnicas, n.º 5, confirmam que o contrato do webservice não obriga a nenhum campo), e as provisórias não passam para o mês seguinte (Guia, p. 15). É por isso que o envio lê sempre de volta.

O modelo de Excel não usa os nomes das Instruções de preenchimento («NIF Trabalhador», «Data Nascimento») e repete títulos («Código SIOE» aparece duas vezes). `python3 -m sioekit excel --titulos` mostra as 73 colunas.

## Experimentar

Ligar a cópia de treino, numa janela:

```bash
python3 -m sioekit treino
```

Noutra janela:

```bash
export SIOE_CLIENT_KEY=chave-de-treino
python3 -m sioekit exemplo --quantos 20 > fichas.json
python3 -m sioekit exemplo --entidades > entidades.json
python3 -m sioekit verificar fichas.json --entidades entidades.json
python3 -m sioekit enviar fichas.json --entidades entidades.json --url http://127.0.0.1:8099/SIOEService
python3 -m sioekit estado
```

Para ver o que acontece quando corre mal:

```bash
python3 -m sioekit treino --lista
python3 -m sioekit treino --taxa 0.3 --semente 7 --demora 2
```

## A partir de um ficheiro Excel

```bash
python3 -m sioekit exemplo --quantos 20 --excel fichas.xlsx
python3 -m sioekit excel fichas.xlsx --mapa
python3 -m sioekit verificar fichas.xlsx --entidades entidades.json
```

O modelo oficial de Excel descarrega-se dentro do SIOE+ e não é público. A disposição usada pelo kit foi lida do tutorial em vídeo da DGAEP («Tutorial para Registo de Trabalhadores em Ficheiro»), versão V20260313 do modelo:

- Folha «Fichas de trabalhador»: 73 colunas, de A a BU, com três linhas de títulos (bloco, grupo, campo) e dados a partir da linha 4.
- Folha A, Qualificações. Folha B, Proteção Social. Folha C, Suplementos e outros abonos. Folha D, Motivo pelo qual a remuneração paga é inferior à devida. Uma linha por item, ligada pelo NIF.
- As três colunas que as FAQ da DGAEP indicam pela letra (AJ, AO e BU) ficam no mesmo sítio nesta reconstrução.

`exemplo --excel` escreve um ficheiro com essa disposição. `python3 -m sioekit excel --titulos` mostra as 73 colunas e o campo de cada uma.

Como lê:

- Reconhece cada coluna pelo título. Quando o título se repete («Código SIOE», «Cargo/Carreira», «Anos»), decide pelo grupo que está por cima; sem grupo, não adivinha. Também aceita os nomes das Instruções de preenchimento. Maiúsculas, acentos e espaços a mais não interessam.
- Procura a linha de títulos nas primeiras 20 linhas de cada folha. Folhas sem uma coluna com o NIF não são lidas.
- Aceita o código ou a descrição da tabela («Feminino» ou «2»), datas como DD/MM/AAAA, MM/AAAA ou como data do Excel, valores como 1500, 1500,00 ou 1.500,00, e S/N.
- Junta as folhas pelo NIF. Vários motivos, habilitações ou suplementos são várias linhas.
- Uma coluna que não reconhece, um valor que não consegue converter ou dois valores diferentes para o mesmo trabalhador aparecem na lista de problemas. Com problemas de leitura, `verificar` e `enviar` param. `--ignorar-leitura` continua com o que foi lido.
- Um título diferente resolve-se com `--colunas mapa.json`: `{"Vencimento": "Remuneração base devida", "Observações": ""}`.
- Se o ficheiro não disser a entidade pagadora: `--entidade CODIGO`. Se não disser o período: `--periodo 11/2026`.

O que o leitor não adivinha: `1.500` sem casas decimais (mil e quinhentos, ou um e meio) e uma descrição que serve para mais de um código. Nesses casos o valor fica como veio e o verificador assinala-o.

O que falta confirmar com um ficheiro descarregado do SIOE+: os títulos lidos do vídeo letra a letra, os códigos de «Tipo de Documento» além de «Cartão de Cidadão», e o texto exato das células que remetem para outra folha. As saídas por Excel ainda não são lidas.

## O que significa cada estado

| Estado | Significado |
|---|---|
| RECEBIDO | Duas leituras seguidas iguais ao enviado e no estado Submetido. Três, se alguma leitura discordou |
| PROVISÓRIO | Está lá e é igual, mas falta completar |
| DIFERENTE | O que lá está não é o que foi enviado. São indicados os campos |
| NÃO ESTÁ LÁ | O serviço aceitou, mas a ficha não aparece |
| SEM CONFIRMAÇÃO | Não foi possível ler de volta. Não contar como entregue |
| RECUSADO | O serviço recusou, com os erros que devolveu |
| RETIDO ANTES DE SAIR | O verificador encontrou erros, ou o período está fechado |
| JÁ EXISTE DIFERENTE NO SIOE+ | Alguém pode ter corrigido no portal. Só se substitui com `--substituir NIF` |
| NÃO ENVIADO | O serviço falhou em 5 fichas seguidas e o envio parou. Repetir o comando retoma |

RECEBIDO vale para o momento da leitura. `enviar --so-confirmar` volta a ler tudo sem enviar nada. `fecho` compara a lista do SIOE+ com a nossa e com o mês anterior.

O programa sai com 0 se está tudo certo, 1 se há algo a tratar e 2 se não conseguiu trabalhar.

## Dados pessoais

- O diário guarda o NIF, os nomes dos campos diferentes, uma impressão digital da ficha e os erros que o serviço devolver. Não guarda outros valores da ficha nem a chave.
- O diário só acrescenta. Cada linha leva um selo que depende de todas as anteriores: se alguém mexer numa linha ou tirar uma do meio, o kit recusa o diário.
- No fim de cada envio o kit mostra o último selo. Guardado noutro sítio, prova mais tarde que o diário não foi refeito nem cortado: `python3 -m sioekit estado --selo-anterior SELO`.
- O diário e o ficheiro de bloqueio só podem ser lidos pelo dono (0600).
- Dos erros que o serviço devolve, o kit tira a chave e os valores da ficha antes de os guardar, e guarda no máximo 5 por tentativa.
- A chave de cliente lê-se da variável `SIOE_CLIENT_KEY`.
- Os trabalhadores de exemplo são inventados. Os NIF começam por 0.

## Medições

Num servidor de 16 processadores, com a cópia de treino na mesma máquina:

| O quê | Resultado |
|---|---|
| Verificar 100 000 fichas (ficheiro de 247 MB) | 24 s, 1 GB de memória |
| Ler um Excel com 20 000 fichas | 17 s, 580 MB de memória |
| Ler um Excel com 100 000 fichas | 92 s, 2,7 GB de memória |
| Enviar e confirmar 4 000 fichas | 45 s, 64 MB de memória. É uma ficha de cada vez, de propósito |
| Enviar e confirmar 20 000 fichas | 3 min 38 s, 215 MB de memória, diário de 23 MB |
| Fecho do mês com 60 000 trabalhadores | 4 s |
| Uma ficha | até 5 MB por mensagem. Acima disso fica retida, não se tenta enviar |
| Uma resposta do serviço | até 64 MB. Acima disso não conta como resposta |
| Um pedido | tempo total limitado a 4 vezes `--espera`, por mais devagar que a resposta venha |
| Serviço que deixa de responder | pára ao fim de 5 fichas seguidas sem sucesso. As restantes ficam NÃO ENVIADO |
| Serviço que aceita e perde | cerca de 50 s por ficha (3 envios com esperas), e pára à quinta |

## O que fica por saber

- Se o serviço devolver na leitura exatamente o que recebeu sem o ter guardado de forma duradoura, o kit diz RECEBIDO. Só o `fecho`, feito mais tarde, o pode mostrar.
- Quem tiver acesso de escrita ao diário pode refazê-lo por inteiro, com selos novos. Só se nota com um selo guardado fora.
- A cópia de treino aguenta 64 ligações ao mesmo tempo. Com mais, recusa as novas (HTTP 503) até haver vaga. Não é um serviço de produção.

## Antes de ligar ao SIOE+ real

Esta versão recusa qualquer endereço fora desta máquina. Foi feita só com documentos públicos, e o WSDL oficial não é público. Falta:

1. Uma entidade pública com Termo de Adesão assinado e acesso ao ambiente de testes. O caminho tem sete etapas e começa por um pedido à DGAEP (Procedimentos para Acesso aos Webservices do SIOE+).
2. Comparar o kit com o WSDL oficial: `python3 -m sioekit contrato ficheiro.wsdl`. Mostra nomes, tipos e ordem dos campos que não batam certo. A ordem importa: um serviço deste tipo pode ignorar em silêncio um campo fora de ordem.
3. Acrescentar a autenticação da iAP e fazer os testes de integração com a DGAEP.

## O que não faz

- Atividade Social. Pelas FAQ, o formulário ainda vai ser disponibilizado.
- Prestadores de serviços (tarefas e avenças). O formulário também ainda não existe.
- Ler diretamente um sistema de recursos humanos. A entrada é um Excel com os títulos das Instruções, ou JSON com os nomes de campo da documentação.
- Dar razão a um documento oficial contra outro. Onde não concordam, avisa. Ver [DIVERGENCIAS.md](DIVERGENCIAS.md).

A cópia de treino usa as mesmas regras do verificador para decidir se uma ficha fica Submetida. Serve para testar o envio, não para provar que as regras são as do SIOE+ real.

## Testes

```bash
python3 -m unittest discover -s tests -t .
python3 tests/mutants.py
```

`tests/test_excel.py` cobre o leitor de Excel, incluindo ficheiros Excel estragados ou hostis. `tests/test_attacks.py` guarda os ataques que rebentaram versões anteriores: ficheiros hostis, um serviço que mente ou empata, carga a mais e um diário mexido por fora. `tests/mutants.py` estraga o código de propósito, uma linha de cada vez, e confirma que os testes dão por isso.

As regras estão em [REGRAS.md](REGRAS.md).

## Autor e licença

Feito por Paulo Villalobos, da FOAAP Tecnologias. https://github.com/paulovillalobos

Licença EUPL-1.2. As tabelas de classificação em `sioekit/data/tables.json` são da DGAEP (Tabelas de classificação Trabalhadores V11.2, de 14-10-2026).

Erros e sugestões: abrir um issue neste repositório. Quem tiver o WSDL oficial ou um modelo de Excel descarregado do SIOE+ pode confirmar em minutos o que aqui está marcado como por confirmar.
