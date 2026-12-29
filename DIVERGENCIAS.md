# Onde os documentos oficiais não batem certo

Encontrado ao ler a Documentação Faced WebServices v2.1 (26-06-2026), as Tabelas V11.2 (14-10-2026), as Instruções V5 (28-04-2026), as FAQ de novembro de 2026, as Perguntas e Respostas técnicas v1.5 (dezembro de 2026) e os Procedimentos para Acesso aos Webservices (15-09-2026).

## Exemplos da documentação que não existem nas tabelas

| Campo | Exemplo | Na tabela |
|---|---|---|
| MotivoEntrada (p. 26) | 05 | 5, sem zero à esquerda (tabela 62) |
| RegimeAplicado (p. 28) | 01 | 1 (tabela 52) |
| TipoContrato (pp. 31 e 33) | 01 | 1 (tabela 51) |
| TipoSuplemento (p. 37) | 01 | 5001 a 5090 e 999 (tabela 45) |
| Distrito (p. 27) | 11 | 110000, 6 dígitos (tabela 02.A) |
| Município (p. 27) | 1106 | 110600, 6 dígitos (tabela 02.B) |
| Freguesia (p. 27) | 110606 | não existe na versão de 2013 nem na de 2025 (tabela 02.C) |
| Cargo, carreira, categoria (p. 32) | 01, 0101, 010101 | 1, 1001, 1001001 (tabela 43) |
| ProfissaoCPP (p. 34) | 2521.1 | não existe; existe 2521.0 (tabela 54) |

Quem copiar os exemplos envia códigos que não estão nas tabelas.

## Regras diferentes entre documentos

| Assunto | Documentação | Outro documento | O que o kit faz |
|---|---|---|---|
| Nível remuneratório | exemplo A001 (p. 36) | só o número (Instruções p. 12) | avisa |
| Posicionamento remuneratório | só com contrato sem termo (p. 35) | sempre, por conta de outrem (Instruções p. 11) | erro no primeiro caso, aviso no segundo |
| Categoria em funções | facultativa (p. 34) | obrigatória (Instruções p. 10) | avisa |
| Número de identificação da proteção social | sempre obrigatório (p. 28) | só para CGA e Segurança Social (Instruções p. 5) | segue as Instruções |
| Número de documento | até 50 caracteres (p. 27) | 8 dígitos se for CC (Instruções p. 3) | aplica os dois |
| Nome do campo NIF | `NIF` na tabela mínima (p. 25), `Nif` na completa (p. 26) | | usa `Nif` na ficha; confirmar no WSDL |

As Perguntas e Respostas v1.5 ainda mandam pedir o acesso e assinar o protocolo com a AMA (n.ºs 12 e 15). Os Procedimentos para Acesso já dizem ARTE, e o pedido começa na DGAEP.

## O modelo de Excel e as Instruções de preenchimento

O modelo de Excel (versão V20260313, visto no tutorial em vídeo da DGAEP) não usa os nomes de campo das Instruções V5.

| Nas Instruções | No modelo de Excel |
|---|---|
| NIF do trabalhador | NIF Trabalhador |
| Data de nascimento | Data Nascimento |
| Número do documento de identificação | Nº do Documento |
| Regime aplicado | Regime de reforma/proteção social aplicado |
| Remuneração base devida | Remuneração base Devida (RBd) |

No modelo há títulos iguais em grupos diferentes: «Código SIOE» (entidade de exercício de funções e entidade pagadora), «Cargo/Carreira» e «Categoria profissional» (origem e exercício de funções), «Anos» e «Meses». Só o grupo por cima os distingue.

## O que os documentos não dizem

- Os códigos de TipoDocumentoIdentificacao além de CC.
- Que códigos da tabela 51 contam como contrato "sem termo". O kit usa 5, 9 e 10.
- Os códigos de erro do serviço.
- Se um segundo envio por webservice substitui o primeiro. As FAQ (2.5) só o dizem para o ficheiro Excel.
- Se a resposta a um envio avisa que a ficha ficou Provisória.
- Quais são os campos obrigatórios para o webservice. As Perguntas e Respostas (n.º 5) dizem que o contrato não obriga a nenhum e que o que faltar se preenche no portal.
- O nome só aceita letras, números e espaços (p. 26). Não dizem o que fazer com nomes com hífen ou apóstrofo.
