"""Cada regra tem pelo menos um caso que a dispara, e só a ela. O resultado esperado vem dos documentos, não do código."""
import copy
import unittest
from decimal import Decimal as D

from sioekit.rules import R, Entidades, check, check_exit
from sioekit.sample import ENTIDADES, OUTRA, worker

E = Entidades(ENTIDADES)
T, O, X, M = "DadosTrabalhador", "EntidadeOrigem", "ExercicioFuncoes", "Remuneracoes.RemuneracaoMesReferencia"
HAB, PRO, SUP = f"{T}.HabilitacoesLiterarias.0", f"{T}.ProtecaoSocial.0", f"{M}.Suplementos.0"
SIT, CO, CX = f"{O}.SituacaoEntidadeOrigem", f"{O}.CategoriaProfissionalOrigem", f"{X}.CategoriaProfissionalExercicioFuncoes"
SP, POS, DUR = f"{X}.SituacaoProfissionalExercicioFuncoes", "Remuneracoes.PosicionamentoRemuneratorio", "Remuneracoes.RegimeDuracaoTrabalho"
DEL = object()


def edit(rec, *changes):
    rec = copy.deepcopy(rec)
    for path, val in changes:
        *ps, last = path.split(".")
        d = rec
        for p in ps:
            d = d[int(p)] if isinstance(d, list) else d.setdefault(p, {})
        if val is DEL:
            del d[last]
        else:
            d[last] = val
    return rec


CASES = [
    ("G01", [(f"{T}.Altura", "180")]), ("G02", [(f"{M}.RemuneracaoBaseDevida", "1500,00")]), ("G02", [(f"{PRO}.DeficienciaDoencaCronica", 0)]),
    ("G02", [(f"{T}.Seniority.Anos", True)]), ("G03", [(f"{PRO}.NumeroIdentificacao", "12\x0034")]),
    *[("M01", [(p, DEL)]) for p in (f"{T}.Nif", f"{T}.Nome", f"{T}.Sexo", f"{T}.DataNascimento", f"{T}.Nacionalidade", f"{T}.TipoDocumentoIdentificacao",
                                   f"{T}.NumeroDocumentoIdentificacao", f"{T}.DataEntrada", f"{T}.MotivoEntrada", "CodigoSIOE", f"{X}.CodigoSIOEUnidadeLocal")],
    ("M01", [(f"{T}.Nome", "")]), ("M02", [("DataReferencia", "2026-11")]), ("M02", [("DataReferencia", "13/2026")]),
    ("M03", [(f"{T}.Nif", "12345")]), ("M03", [(f"{T}.Nif", "ZZ999999999")]), ("M04", [(f"{T}.Nif", "000000018")]),
    ("M05", [(f"{T}.Nome", "Jo")]), ("M05", [(f"{T}.Nome", "Ana-Maria Sousa")]), ("M05", [(f"{T}.Nome", "a" * 101)]),
    ("M05", [(f"{T}.Nome", "Ana  Sousa")]), ("M06", [(f"{T}.Sexo", "3")]), ("M07", [(f"{T}.DataNascimento", "06/1990")]),
    ("M08", [(f"{T}.DataNascimento", "1926-11")]), ("M09", [(f"{T}.Nacionalidade", "XX")]), ("M10", [(f"{T}.TipoDocumentoIdentificacao", "PASS")]),
    ("M11", [(f"{T}.NumeroDocumentoIdentificacao", "1234567")]),
    ("M12 M13", [(f"{T}.Nacionalidade", "BR"), (f"{T}.TipoDocumentoIdentificacao", "PASS"), (f"{T}.NumeroDocumentoIdentificacao", "9" * 51)]),
    ("M13", [(f"{T}.Nacionalidade", "BR"), (f"{T}.TipoDocumentoIdentificacao", "PASS")]), ("M14", [(f"{T}.DataEntrada", "2026-02-30")]),
    ("M14", [(f"{T}.DataEntrada", "1950-01-01")]), ("M15", [(f"{T}.DataEntrada", "2026-12-01")]), ("M17", [(f"{T}.MotivoEntrada", "05")]),
    ("M18", [(f"{X}.EntidadeExercicioFuncoesAnterior", "99900000A")]), ("M19", [(f"{X}.CodigoSIOEUnidadeLocal", "999000201")]),
    ("M20", [(f"{O}.CodigoSIOE", "999000003")]),
    ("D01", [(f"{T}.Morada.Freguesia", DEL)]), ("D01", [(f"{T}.HabilitacoesLiterarias", [])]), ("D01", [(f"{T}.ProtecaoSocial", DEL)]),
    ("D01", [(f"{HAB}.DataObtencao", DEL)]), ("D01", [(f"{PRO}.DeficienciaDoencaCronica", DEL)]),
    ("D02", [(f"{T}.Morada.Distrito", "11")]), ("D02", [(f"{T}.Morada.Distrito", "110001")]), ("D03", [(f"{T}.Morada.Distrito", "130000")]),
    ("D04", [(f"{T}.Morada.Freguesia", "110606")]), ("D04", [(f"{T}.Morada.Freguesia", "010103")]),
    ("D05", [(f"{HAB}.GrauHabilitacao", "13")]), ("D06", [(f"{HAB}.GrauHabilitacao", "5")]), ("D07", [(f"{HAB}.GrupoAreaTematicaHabilitacao", DEL)]),
    ("D08", [(f"{HAB}.GrupoAreaTematicaHabilitacao", "061")]), ("D09", [(f"{HAB}.DataObtencao", "2026-12")]),
    ("D10", [(f"{PRO}.RegimeAplicado", "01")]), ("D11", [(f"{PRO}.NumeroIdentificacao", DEL)]), ("D12", [(f"{PRO}.DeficienciaDoencaCronica", True)]),
    ("D12", [(f"{PRO}.DeficienciaDoencaCronica", True), (f"{PRO}.GrauIncapacidade", 101)]), ("D13", [(f"{PRO}.GrauIncapacidade", 60)]),
    ("D14", [(f"{T}.Seniority.Anos", 71)]), ("D14", [(f"{T}.Seniority.Meses", 12)]), ("D14", [(f"{O}.AntiguidadeCarreiraOrigem.DataAtualizacao", DEL)]),
    ("D16", [(f"{T}.Seniority", DEL)]),
    ("O01", [(f"{SIT}.DataInicioSituacao", DEL)]), ("O01", [(f"{CO}.Categoria", DEL)]), ("O02", [(f"{SIT}.DataInicioSituacao", "01/01/2020")]),
    ("O03", [(f"{SIT}.SituacaoProfissao", "6"), (f"{T}.Seniority", DEL), (f"{O}.AntiguidadeCarreiraOrigem", DEL)]),
    ("O04", [(f"{SIT}.TipoContrato", DEL)]), ("O05", [(f"{SIT}.TipoContrato", "01")]), ("O06", [(f"{CO}.DataInicio", "2019-12-31")]),
    ("O07", [(f"{CO}.Carreira", "0101")]), ("O07", [(f"{CX}.Categoria", "2001001")]), ("O07", [(f"{CX}.Cargo", "1")]),
    ("O08", [(f"{CO}.RemuneracaoBaseCategoria", DEL)]), ("O09", [(f"{O}.DataFimEntidadeOrigemAnterior", "2020-01-01"), (f"{O}.MotivoAlteracao", "1")]),
    ("O10", [(f"{O}.DataFimEntidadeOrigemAnterior", "2019-12-31"), (f"{O}.MotivoAlteracao", "9")]), ("O11", [(f"{O}.MotivoAlteracao", "1")]),
    ("X01", [(f"{X}.DataEntrada", DEL)]), ("X01", [(f"{SP}.ProfissaoCPP", DEL)]), ("X02", [(f"{X}.DataEntrada", "1975-01-01")]),
    ("X02 X09", [(f"{X}.DataEntrada", "2026-12-01")]), ("X03", [(f"{X}.MotivoEntrada", "20")]),
    ("X04", [(f"{X}.DataMudancaSituacao", "2019-01-01"), (f"{X}.TipoMudancaSituacao", "7")]),
    ("X05", [(f"{X}.DataMudancaSituacao", "2026-11-01"), (f"{X}.TipoMudancaSituacao", "8")]), ("X06", [(f"{X}.TipoMudancaSituacao", "7")]),
    ("X07 P03", [(f"{X}.TipoContrato", DEL), (f"{POS}.AnoUltimaAvaliacao", DEL), (f"{POS}.RegimePontos", False), (f"{POS}.NumeroPontosAvaliacao", DEL)]),
    ("X07", [(f"{CX}.DataInicio", DEL)]), ("X09", [(f"{X}.DataInicioContrato", "2019-12-31")]),
    ("X10", [(f"{SP}.IRCT", "13")]), ("X10", [(f"{SP}.AplicabilidadeIRCT", "0")]), ("X11", [(f"{SP}.ProfissaoCPP", "2521.1")]), ("X11", [(f"{SP}.ProfissaoCPP", "2512")]),
    ("X12", [(f"{SP}.RegimeTeletrabalho", "4")]), ("X13", [(f"{CX}.DataInicio", "2019-12-31")]), ("X14", [(f"{CX}.Categoria", DEL)]),
    ("P01", [(f"{DUR}.Regime", DEL)]), ("P01", [(f"{DUR}.PeriodoNormalTrabalhoSemanal", DEL)]), ("P01", [(f"{M}.NumeroHorasNormaisRemuneradas", DEL)]),
    ("P01", [(f"{SUP}.Valor", DEL)]), ("P01", [(f"{SUP}.CaracterRegular", DEL)]), ("P02", [(POS, DEL)]), ("P04", [(f"{POS}.DataUltimaAlteracaoRemuneracao", "12/2026")]),
    ("P05", [(f"{POS}.NumeroPontosAvaliacao", DEL)]), ("P06", [(f"{POS}.AnoUltimaAvaliacao", "2027")]), ("P07", [(f"{POS}.NumeroPontosAvaliacao", D("4.3"))]),
    ("P07", [(f"{POS}.NumeroPontosAvaliacao", D("30.5"))]), ("P08", [(f"{DUR}.OrganizacaoTempoTrabalho", "14")]),
    ("P09", [(f"{DUR}.PeriodoNormalTrabalhoSemanal", D("35.2"))]), ("P10", [(f"{DUR}.PeriodoNormalTrabalhoSemanal", D("42.5"))]),
    ("P11", [(f"{M}.Escalao", "1")]), ("P12", [(f"{M}.Posicao", "123456")]), ("P13", [(f"{M}.NivelRemuneratorio", "A001")]),
    ("P14", [(f"{SUP}.Valor", D("-1"))]), ("P15", [(f"{SUP}.Valor", D("1.005"))]), ("P16", [(f"{M}.RemuneracaoBaseDevida", D("1.00"))]),
    ("P17", [(f"{M}.RemuneracaoBaseEfetivamentePaga", D("1.00"))]), ("P17", [(f"{M}.RemuneracaoBaseEfetivamentePaga", D("1.00")), (f"{M}.MotivoRemuneracaoInferior", ["1", "2", "3", "4"])]),
    ("P17", [(f"{M}.RemuneracaoBaseEfetivamentePaga", D("1.00")), (f"{M}.MotivoRemuneracaoInferior", ["01"])]), ("P18", [(f"{M}.MotivoRemuneracaoInferior", ["2"])]),
    ("P19", [(f"{M}.NumeroHorasNormaisRemuneradas", 0)]),
    ("P19", [(f"{M}.RemuneracaoBaseEfetivamentePaga", 0), (f"{M}.MotivoRemuneracaoInferior", ["2"])]),
    ("P20", [(f"{M}.NumeroHorasEfetivamenteTrabalhadas", D("999.5"))]), ("P20", [(f"{M}.NumeroHorasEfetivamenteTrabalhadas", D("1.25"))]),
    ("P21", [(f"{M}.NumeroHorasNormaisRemuneradas", D("210.5"))]), ("P22", [(f"{M}.Suplementos", [])]), ("P23", [(f"{SUP}.TipoSuplemento", "01")]),
    ("P24", [(f"{SUP}.TipoSuplemento", "5089")]), ("P25", [(f"{SUP}.TipoSuplemento", "999"), (f"{SUP}.Valor", 0)]),
    ("P26", [(f"{M}.NumeroHorasSuplementares", 10)]), ("P26", [(f"{M}.RemuneracaoHorasSuplementares", 10), (f"{M}.NumeroHorasSuplementares", 0)]),
    ("P27", [(f"{M}.NumeroHorasEfetivamenteTrabalhadas", 5), (f"{M}.NumeroHorasSuplementares", 10), (f"{M}.RemuneracaoHorasSuplementares", 90)]),
]
SIMPLES = [(f"{SIT}.SituacaoProfissao", "2"), (f"{SIT}.TipoContrato", DEL), (CO, DEL), (f"{O}.AntiguidadeCarreiraOrigem", DEL), (f"{T}.Seniority", DEL),
           (f"{X}.TipoContrato", DEL), (CX, DEL), (POS, DEL)]
GOOD = [
    [], [(f"{SUP}.Valor", 0)], [(f"{T}.Nome", "João Ângelo Conceição 3")], SIMPLES,
    [(f"{T}.Nif", "CV999999999"), (f"{T}.Nacionalidade", "CV")], [(f"{T}.DataNascimento", "1926-12")], [(f"{T}.DataNascimento", "2005-01")],
    [(f"{T}.Morada", {"Distrito": "000000", "Municipio": "000000", "Freguesia": "000000"})],
    [(f"{PRO}.RegimeAplicado", "3"), (f"{PRO}.NumeroIdentificacao", DEL)], [(f"{PRO}.DeficienciaDoencaCronica", True), (f"{PRO}.GrauIncapacidade", 60)],
    [(f"{HAB}.GrauHabilitacao", "5"), (f"{HAB}.GrupoAreaTematicaHabilitacao", DEL)],
    [(f"{M}.RemuneracaoBaseEfetivamentePaga", 0), (f"{M}.NumeroHorasNormaisRemuneradas", 0), (f"{M}.MotivoRemuneracaoInferior", ["999"])],
    [(f"{M}.RemuneracaoBaseDevida", 0), (f"{M}.RemuneracaoBaseEfetivamentePaga", 0), (f"{M}.NumeroHorasNormaisRemuneradas", 0)],
    [(f"{DUR}.PeriodoNormalTrabalhoSemanal", 42)], [(f"{O}.DataFimEntidadeOrigemAnterior", "2019-12-31"), (f"{O}.MotivoAlteracao", "1")],
    [(f"{M}.NumeroHorasSuplementares", D("10.0")), (f"{M}.RemuneracaoHorasSuplementares", D("120.00")), (f"{M}.NumeroHorasEfetivamenteTrabalhadas", 220)],
]
SAIDA = {"NIF": "000000019", "DataSaida": "2026-11-15", "MotivoSaida": "2", "SubmotivoSaida": "207"}
EXITS = [("", {}), ("", {"CodigoSIOEEntidadeDestino": OUTRA, "DataEntradaEntidadeDestino": "2026-11-16"}), ("S01", {"MotivoSaida": None}),
         ("S02", {"DataSaida": "2026-12-01"}), ("S02", {"DataSaida": "15/11/2026"}), ("S03", {"SubmotivoSaida": "101"}), ("S03", {"MotivoSaida": "3"}),
         ("", {"MotivoSaida": "9", "SubmotivoSaida": "999"}), ("S04", {"MotivoSaida": "1", "SubmotivoSaida": "103", "CodigoSIOEEntidadeDestino": OUTRA}),
         ("S05", {"DataEntradaEntidadeDestino": "2026-11-15"}), ("G01", {"Notas": "x"})]


class Rules(unittest.TestCase):
    def test_each_rule_alone(self):
        seen = set()
        for want, ch in CASES:
            with self.subTest(want, ch=[c[0] for c in ch]):
                got = check(edit(worker(1), *ch), E).ids()
                self.assertEqual(got, set(want.split()))
                seen |= got
        old = edit(worker(1, "05/2026"), (f"{T}.Seniority.DataAtualizacao", "2026-05-01"))
        self.assertEqual(check(worker(1), E, anterior=old).ids(), {"D15"})
        ok = edit(old, (f"{T}.Seniority.DataAtualizacao", "2026-05-05"), (f"{O}.AntiguidadeCarreiraOrigem.DataAtualizacao", "2026-05-05"))
        self.assertEqual(check(worker(1), E, anterior=ok).ids(), set())
        self.assertEqual(check(worker(1), E, novo=True).ids(), {"M16"})
        self.assertEqual(check(worker(1), E, novo=False).ids(), set())
        self.assertEqual(check(edit(worker(1), *SIMPLES, (f"{T}.Seniority", worker(1)[T]["Seniority"])), E).ids(), {"D17"})
        self.assertEqual(check(edit(worker(1), *SIMPLES, (f"{X}.TipoContrato", "5")), E).ids(), {"X08"})
        seen |= {"D15", "M16", "D17", "X08"}
        for want, ch in EXITS:
            with self.subTest(want, saida=ch):
                got = check_exit({**SAIDA, **ch}, "11/2026").ids()
                self.assertEqual(got, set(want.split()))
                seen |= got
        self.assertEqual(set(R) - seen, set(), "regras sem caso")

    def test_good(self):
        for ch in GOOD:
            with self.subTest(ch=[c[0] for c in ch]):
                r = check(edit(worker(1), *ch), E)
                self.assertEqual(r.achados, [])
                self.assertEqual(r.por_verificar, [])

    def test_parish_table_by_date(self):
        from sioekit.rules import TAB
        so_2025 = sorted(set(TAB["02.C"]) - set(TAB["02.C_2013"]) - {"000000"})[0]
        so_2013 = sorted(set(TAB["02.C_2013"]) - set(TAB["02.C"]))[0]
        for f, ok_antes in ((so_2025, False), (so_2013, True)):
            for ref, antes in (("09/2025", True), ("10/2025", False)):
                r = edit(worker(1, ref), (f"{T}.Morada", {"Distrito": f[:2] + "0000", "Municipio": f[:4] + "00", "Freguesia": f}))
                self.assertEqual("D04" in check(r, E).ids(), ok_antes != antes, (f, ref))

    def test_unknown_is_said(self):
        self.assertEqual(len(check(worker(1)).por_verificar), 3)

    def test_never_crashes(self):
        import random
        rng, junk = random.Random(5), [None, "", 0, -1, True, [], {}, [None], [{}], ["x"], {"a": 1}, "x" * 200, D("1E+30"), "\ud800", "00/0000", "9999-99", 10 ** 30, D("0.001")]
        def paths(d, pre=""):
            for k, v in (d.items() if isinstance(d, dict) else enumerate(d)):
                yield f"{pre}{k}"
                if isinstance(v, (dict, list)):
                    yield from paths(v, f"{pre}{k}.")
        ps = list(paths(worker(1)))
        for _ in range(6000):
            r = worker(1)
            for p in rng.sample(ps, 2):
                try:
                    r = edit(r, (p, rng.choice(junk)))
                except (KeyError, TypeError, IndexError, AttributeError, ValueError):
                    continue
            check(r, E)
        for j in junk:
            check(j, E)
            check_exit(j, "11/2026")


if __name__ == "__main__":
    unittest.main()
