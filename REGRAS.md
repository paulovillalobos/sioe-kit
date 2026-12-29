# Regras verificadas

97 regras. Esta lista sai de `python3 -m sioekit regras`. Tabelas: SIOE+ Tabelas V11.2, 14-10-2026.

Fontes: Documentação WebServices v2.1 (26-06-2026); Instruções de preenchimento V5 (28-04-2026); FAQ Trabalhadores nov. 2026 (30-11-2026). "Decisão do kit" marca o que não vem de um documento oficial.

| Regra | Efeito | O que verifica | Fonte |
|---|---|---|---|
| G01 | fica Provisória | Campo que não existe na documentação; pode ser ignorado sem aviso | Decisão do kit: a DGAEP não publica a reação a campos desconhecidos |
| G02 | fica Provisória | Tipo de valor errado (texto, número, sim/não) | Documentação WebServices v2.1 pp. 24-37 |
| G03 | não é criada | Carácter invisível que o XML não permite | Decisão do kit: XML 1.0 |
| M01 | não é criada | Falta um campo mínimo | FAQ Trabalhadores nov. 2026 2.47 (p. 23-24); Documentação WebServices v2.1 pp. 25-26 |
| M02 | não é criada | Data de referência deve ser MM/AAAA | Documentação WebServices v2.1 p. 25 |
| M03 | não é criada | NIF: 9 dígitos, ou sigla do país seguida do número | FAQ Trabalhadores nov. 2026 8.2 (p. 49) |
| M04 | aviso | O dígito de controlo do NIF não confere | Decisão do kit: regra geral do NIF |
| M05 | não é criada | Nome: 3 a 100 caracteres, só letras, números e espaços | Documentação WebServices v2.1 p. 26 |
| M06 | não é criada | Código de sexo não existe na tabela | Tabela 28 |
| M07 | não é criada | Data de nascimento deve ser AAAA-MM | Documentação WebServices v2.1 p. 27 |
| M08 | não é criada | Idade na data de referência deve estar entre 14 e 99 anos | Instruções de preenchimento V5 p. 3 |
| M09 | não é criada | País não existe na tabela | Tabela 04 |
| M10 | não é criada | Nacionalidade portuguesa obriga a documento CC | Documentação WebServices v2.1 p. 27; Instruções de preenchimento V5 p. 3 |
| M11 | não é criada | Número de CC deve ter 8 dígitos | Instruções de preenchimento V5 p. 3 |
| M12 | não é criada | Número de documento: máximo 50 caracteres | Documentação WebServices v2.1 p. 27 |
| M13 | aviso | Só o código CC está documentado; confirmar o código do documento com a DGAEP | Documentação WebServices v2.1 p. 27 |
| M14 | não é criada | Data de entrada inválida ou anterior ao nascimento | Documentação WebServices v2.1 p. 27 |
| M15 | não é criada | Data de entrada posterior ao período de referência | Instruções de preenchimento V5 p. 3 |
| M16 | aviso | Trabalhador novo com entrada fora do período; só é aceite no primeiro carregamento | Instruções de preenchimento V5 p. 3 |
| M17 | não é criada | Motivo de entrada não existe na tabela | Tabela 62 |
| M18 | não é criada | Código SIOE deve ter só dígitos | Documentação WebServices v2.1 p. 26 |
| M19 | não é criada | A unidade local não pertence à entidade de exercício de funções | Documentação WebServices v2.1 p. 32; Instruções de preenchimento V5 p. 9 |
| M20 | não é criada | A entidade de origem não está ativa no período | Documentação WebServices v2.1 p. 29 |
| D01 | fica Provisória | Falta um campo obrigatório dos dados do trabalhador | Documentação WebServices v2.1 pp. 27-28 |
| D02 | fica Provisória | Distrito não existe na tabela (6 dígitos) | Tabela 02.A |
| D03 | fica Provisória | Município não existe ou não pertence ao distrito | Documentação WebServices v2.1 p. 27; Tabela 02.B |
| D04 | fica Provisória | Freguesia não existe ou não pertence ao município, na versão da tabela para este período | Documentação WebServices v2.1 p. 27; Tabela 02.C |
| D05 | fica Provisória | Grau de habilitação não existe na tabela | Tabela 49 |
| D06 | fica Provisória | A área temática só se preenche a partir do grau 6 | Instruções de preenchimento V5 p. 5; FAQ Trabalhadores nov. 2026 2.45 (p. 23) |
| D07 | aviso | Grau 6 ou superior sem área temática | Instruções de preenchimento V5 p. 5; FAQ Trabalhadores nov. 2026 2.14 (p. 14) |
| D08 | fica Provisória | Área temática não existe na tabela (usar nível 3) | Tabela 50, nível 3 |
| D09 | fica Provisória | Data de obtenção inválida ou posterior ao período | Instruções de preenchimento V5 p. 5 |
| D10 | fica Provisória | Regime de reforma não existe na tabela | Tabela 52 |
| D11 | fica Provisória | CGA e Segurança Social obrigam ao número de identificação | Instruções de preenchimento V5 p. 5 |
| D12 | fica Provisória | Grau de incapacidade de 1 a 100, obrigatório se houver deficiência ou doença crónica | Documentação WebServices v2.1 p. 28 |
| D13 | fica Provisória | Grau de incapacidade só se preenche quando a resposta anterior é sim | Instruções de preenchimento V5 p. 5 |
| D14 | fica Provisória | Antiguidade: anos 0 a 70, meses 0 a 11, com data de atualização | Documentação WebServices v2.1 pp. 29 e 32 |
| D15 | fica Provisória | Data de atualização da antiguidade passa 180 dias da anterior | Documentação WebServices v2.1 p. 29; FAQ Trabalhadores nov. 2026 2.4 (p. 11) |
| D16 | fica Provisória | Antiguidade obrigatória em entidades não empresariais | Instruções de preenchimento V5 pp. 5-6 e 8 |
| D17 | fica Provisória | Antiguidade não se preenche para quem não é trabalhador por conta de outrem | Instruções de preenchimento V5 pp. 5-6 e 8 |
| O01 | fica Provisória | Falta um campo obrigatório da entidade de origem | Instruções de preenchimento V5 p. 7 |
| O02 | fica Provisória | Data de início da situação inválida ou posterior ao período | Documentação WebServices v2.1 p. 31 |
| O03 | fica Provisória | Situação na profissão não existe na tabela | Tabela 53 |
| O04 | fica Provisória | Trabalhador por conta de outrem obriga ao tipo de contrato na origem | Documentação WebServices v2.1 p. 31 |
| O05 | fica Provisória | Tipo de contrato não existe na tabela | Tabela 51 |
| O06 | fica Provisória | Data de início na categoria inválida, anterior à situação ou posterior ao período | Documentação WebServices v2.1 p. 32 |
| O07 | fica Provisória | Cargo, carreira e categoria não encaixam entre si na tabela 43 | Documentação WebServices v2.1 pp. 32 e 34; Tabela 43 |
| O08 | fica Provisória | Contrato sem termo obriga à remuneração base da categoria | Documentação WebServices v2.1 p. 32; Instruções de preenchimento V5 p. 8 |
| O09 | fica Provisória | Data de fim na origem anterior deve ser anterior ao início na nova | Documentação WebServices v2.1 p. 30 |
| O10 | fica Provisória | Motivo de alteração da origem não existe na tabela | Tabela 63 |
| O11 | aviso | Data de fim e motivo de alteração da origem andam juntos | Instruções de preenchimento V5 p. 7 |
| X01 | fica Provisória | Falta um campo obrigatório do exercício de funções | Documentação WebServices v2.1 pp. 32-34 |
| X02 | fica Provisória | Data de entrada em funções inválida, antes dos 14 anos ou posterior ao período | Documentação WebServices v2.1 p. 33; Instruções de preenchimento V5 p. 9 |
| X03 | fica Provisória | Motivo de entrada em funções não existe na tabela | Tabela 62 |
| X04 | fica Provisória | Data de mudança de situação inválida ou anterior à entrada | Documentação WebServices v2.1 p. 33 |
| X05 | fica Provisória | Tipo de mudança de situação não existe na tabela | Tabela 42 |
| X06 | aviso | Data e tipo de mudança de situação andam juntos | Instruções de preenchimento V5 pp. 9-10 |
| X07 | fica Provisória | Trabalhador por conta de outrem obriga ao tipo de contrato e à categoria em funções | Documentação WebServices v2.1 p. 33 |
| X08 | fica Provisória | Bolseiros, estagiários e emprego-inserção não preenchem contrato, IRCT nem categoria em funções | FAQ Trabalhadores nov. 2026 2.9 a 2.11 (p. 13) |
| X09 | fica Provisória | Data de início do contrato inválida ou anterior à entrada em funções | Documentação WebServices v2.1 p. 33 |
| X10 | fica Provisória | IRCT ou aplicabilidade não existe na tabela | Tabelas 56 e 57 |
| X11 | fica Provisória | Profissão CPP não existe na tabela (usar nível 5) | Tabela 54, nível 5 |
| X12 | fica Provisória | Regime de teletrabalho não existe na tabela | Tabela 55 |
| X13 | fica Provisória | Data de início na categoria em funções inválida ou anterior ao contrato | Documentação WebServices v2.1 p. 34 |
| X14 | aviso | Categoria em funções em falta: os dois documentos não concordam | Instruções de preenchimento V5 p. 10 (a Documentação WebServices v2.1 p. 34 diz que é facultativa) |
| P01 | fica Provisória | Falta um campo obrigatório das remunerações | Documentação WebServices v2.1 pp. 35-37 |
| P02 | fica Provisória | Contrato sem termo obriga ao posicionamento remuneratório | Documentação WebServices v2.1 p. 35 |
| P03 | aviso | Posicionamento remuneratório incompleto: os dois documentos não concordam | Instruções de preenchimento V5 p. 11 (a Documentação WebServices v2.1 p. 35 só o exige sem termo) |
| P04 | fica Provisória | Data da última alteração deve ser MM/AAAA e não posterior ao período | Documentação WebServices v2.1 p. 35 |
| P05 | fica Provisória | Regime de pontos obriga ao ano da avaliação, à data e aos pontos | Documentação WebServices v2.1 p. 35 |
| P06 | fica Provisória | Ano da avaliação inválido ou posterior ao período | Documentação WebServices v2.1 p. 35 |
| P07 | fica Provisória | Pontos de 0 a 30, em passos de 0,5 | Documentação WebServices v2.1 p. 35 |
| P08 | fica Provisória | Regime, duração ou organização do tempo de trabalho não existe na tabela | Tabelas 58, 59 e 60 |
| P09 | fica Provisória | Período normal semanal: 0 ou mais, em passos de 0,5 | Documentação WebServices v2.1 p. 36 |
| P10 | aviso | Período normal semanal acima de 42 horas | Documentação WebServices v2.1 p. 36 |
| P11 | fica Provisória | Usar Nível e Posição, ou Escalão e Índice, nunca os dois pares | Instruções de preenchimento V5 p. 12 |
| P12 | fica Provisória | Nível, posição, escalão e índice: máximo 5 caracteres | Documentação WebServices v2.1 p. 36 |
| P13 | aviso | Nível remuneratório deve ser só o número | Instruções de preenchimento V5 p. 12 (o exemplo da Documentação WebServices v2.1 p. 36 é A001) |
| P14 | fica Provisória | Não há valores negativos | FAQ Trabalhadores nov. 2026 3.3 (p. 27) |
| P15 | fica Provisória | Valores em euros têm no máximo 2 casas decimais | Instruções de preenchimento V5 pp. 12-13 |
| P16 | fica Provisória | A remuneração paga não pode ser superior à devida | Documentação WebServices v2.1 p. 36 |
| P17 | fica Provisória | Pago menos do que o devido: indicar 1 a 3 motivos da tabela 61 | Documentação WebServices v2.1 p. 36; Tabela 61 |
| P18 | aviso | Há motivo de redução mas o pago é igual ao devido | Instruções de preenchimento V5 p. 13 |
| P19 | fica Provisória | Horas normais: mais de 0 se houve pagamento, 0 se não houve | Documentação WebServices v2.1 p. 37 |
| P20 | fica Provisória | Horas até 999, em passos de 0,5 | Documentação WebServices v2.1 p. 37 |
| P21 | aviso | Horas normais acima de período semanal / 5 x 30 | FAQ Trabalhadores nov. 2026 4.33 (p. 38) |
| P22 | fica Provisória | É obrigatório pelo menos um suplemento; sem nenhum, usar 5001 com valor zero | Documentação WebServices v2.1 p. 37; FAQ Trabalhadores nov. 2026 2.23 (p. 16) |
| P23 | fica Provisória | Tipo de suplemento não existe na tabela | Tabela 45 |
| P24 | fica Provisória | O código 5089 não se usa na ficha do trabalhador | FAQ Trabalhadores nov. 2026 4.29 (p. 36) |
| P25 | aviso | Só o subsídio de refeição (5001) se regista com valor zero | Instruções de preenchimento V5 p. 13 |
| P26 | fica Provisória | Valor e número de horas suplementares têm de vir os dois, acima de zero | Documentação WebServices v2.1 p. 37; FAQ Trabalhadores nov. 2026 4.31 (p. 37) |
| P27 | aviso | Horas trabalhadas inferiores às horas suplementares que deviam incluir | FAQ Trabalhadores nov. 2026 4.30 (p. 37) |
| S01 | não é criada | Falta um campo obrigatório da saída | Documentação WebServices v2.1 pp. 40-41; Instruções de preenchimento V5 p. 14 |
| S02 | não é criada | Data de saída fora do período de referência | Instruções de preenchimento V5 p. 14 |
| S03 | não é criada | Motivo ou submotivo de saída não existe, ou não pertence um ao outro | Tabela 65 |
| S04 | fica Provisória | Entidade de destino só se preenche em saídas sem cessação do contrato | Instruções de preenchimento V5 p. 14 |
| S05 | fica Provisória | Entrada no destino deve ser posterior à saída | Instruções de preenchimento V5 p. 14 |
