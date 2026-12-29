"""Trabalhadores inventados. Os NIF começam por 0, que nunca é atribuído a ninguém."""
from decimal import Decimal

ENT, UL, OUTRA = "999000001", "999000101", "999000002"
ENTIDADES = {ENT: {"nome": "Entidade de Treino", "ativa": True, "empresarial": False, "unidades_locais": [UL, "999000102"]},
             OUTRA: {"nome": "Outra Entidade de Treino", "ativa": True, "empresarial": False, "unidades_locais": ["999000201"]},
             "999000003": {"nome": "Entidade Extinta de Treino", "ativa": False, "empresarial": False, "unidades_locais": ["999000301"]}}


def fake_nif(i):
    b = f"{i:08d}"
    assert b[0] == "0"
    s = sum(int(c) * w for c, w in zip(b, range(9, 1, -1))) % 11
    return b + str(0 if s < 2 else 11 - s)


def worker(i=1, ref="11/2026"):
    y, m = ref[3:], ref[:2]
    pay = Decimal("1500.00") + i % 40
    return {
        "DataReferencia": ref, "CodigoSIOE": ENT,
        "DadosTrabalhador": {
            "Nif": fake_nif(i), "Nome": f"Pessoa Inventada {i}", "Sexo": str(1 + i % 2), "DataNascimento": f"{1965 + i % 30}-06",
            "Nacionalidade": "PT", "TipoDocumentoIdentificacao": "CC", "NumeroDocumentoIdentificacao": f"{i:08d}",
            "DataEntrada": "2020-01-01", "MotivoEntrada": "4",
            "Morada": {"Distrito": "110000", "Municipio": "110600", "Freguesia": "110601"},
            "HabilitacoesLiterarias": [{"GrauHabilitacao": "10", "GrupoAreaTematicaHabilitacao": "0611", "DataObtencao": "2015-07"}],
            "ProtecaoSocial": [{"RegimeAplicado": "2", "NumeroIdentificacao": f"000{i:08d}", "DeficienciaDoencaCronica": False}],
            "Seniority": {"Anos": 6, "Meses": int(m) - 1, "DataAtualizacao": f"{y}-{m}-01"}},
        "EntidadeOrigem": {
            "CodigoSIOE": ENT,
            "SituacaoEntidadeOrigem": {"DataInicioSituacao": "2020-01-01", "SituacaoProfissao": "1", "TipoContrato": "5"},
            "CategoriaProfissionalOrigem": {"DataInicio": "2020-01-01", **CARREIRA, "RemuneracaoBaseCategoria": pay},
            "AntiguidadeCarreiraOrigem": {"Anos": 6, "Meses": int(m) - 1, "DataAtualizacao": f"{y}-{m}-01"}},
        "ExercicioFuncoes": {
            "CodigoSIOE": ENT, "CodigoSIOEUnidadeLocal": UL, "DataEntrada": "2020-01-01", "MotivoEntrada": "4",
            "TipoContrato": "5", "DataInicioContrato": "2020-01-01",
            "SituacaoProfissionalExercicioFuncoes": {"ProfissaoCPP": "2512.0", "RegimeTeletrabalho": "3"},
            "CategoriaProfissionalExercicioFuncoes": {"DataInicio": "2020-01-01", **CARREIRA}},
        "Remuneracoes": {
            "PosicionamentoRemuneratorio": {"DataUltimaAlteracaoRemuneracao": "01/2025", "RegimePontos": True,
                                            "AnoUltimaAvaliacao": "2024", "NumeroPontosAvaliacao": Decimal("4.5")},
            "RegimeDuracaoTrabalho": {"Regime": "1", "PeriodoNormalTrabalhoSemanal": Decimal("35.0"),
                                      "DuracaoTempoTrabalho": "8", "OrganizacaoTempoTrabalho": "1"},
            "RemuneracaoMesReferencia": {
                "NivelRemuneratorio": "16", "Posicao": "2", "RemuneracaoBaseDevida": pay, "RemuneracaoBaseEfetivamentePaga": pay,
                "NumeroHorasNormaisRemuneradas": Decimal("210.0"), "NumeroHorasEfetivamenteTrabalhadas": Decimal("203.0"),
                "Suplementos": [{"TipoSuplemento": "5001", "CaracterRegular": True, "Valor": Decimal("132.00")}]}}}


CARREIRA = {"Cargo": "2", "Carreira": "2003", "Categoria": "2003001"}
