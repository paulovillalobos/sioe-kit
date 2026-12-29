"""Leitor de Excel: reconhece colunas pelo título, converte sem adivinhar, e não rebenta com ficheiros hostis."""
import contextlib
import io
import json
import os
import tempfile
import time
import unittest
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

from sioekit import excel as X
from sioekit.__main__ import dump, main
from sioekit.model import FormatError, diff
from sioekit.practice import Practice
from sioekit.rules import Entidades, check
from sioekit.sample import ENT, ENTIDADES, fake_nif, worker

SAL = "Remuneração base devida"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(list(argv))
    return rc, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.n = 0

    def xlsx(self, *folhas):
        self.n += 1
        p = f"{self.d.name}/{self.n}.xlsx"
        X.write(p, [(f"F{i}", rows) if isinstance(rows, list) else rows for i, rows in enumerate(folhas, 1)])
        return p

    def one(self, head, *rows, **k):
        return X.load(self.xlsx([head, *rows]), **k)


class RoundTrip(Base):
    def test_same_records_back(self):
        recs = [worker(i) for i in range(1, 41)]
        m = recs[0]["Remuneracoes"]["RemuneracaoMesReferencia"]
        m["Suplementos"] += [dict(m["Suplementos"][0]), {"TipoSuplemento": "5002", "CaracterRegular": False, "Valor": Decimal("0")}]
        m["RemuneracaoBaseEfetivamentePaga"], m["MotivoRemuneracaoInferior"] = Decimal("1200.55"), ["2", "1"]
        recs[1]["DadosTrabalhador"]["HabilitacoesLiterarias"].append({"GrauHabilitacao": "11", "GrupoAreaTematicaHabilitacao": "0611", "DataObtencao": "2019-07"})
        p = f"{self.d.name}/a.xlsx"
        X.example(p, recs)
        lei = X.load(p)
        self.assertEqual(lei.problemas, [])
        self.assertEqual([(f["folha"], f["lida"]) for f in lei.folhas], [("Fichas de trabalhador", True), ("A", True), ("B", True), ("C", True), ("D", True), ("Version", False)])
        self.assertEqual([f["nao_reconhecidas"] for f in lei.folhas[:5]], [[]] * 5)
        self.assertEqual([f["linha_titulos"] for f in lei.folhas[:5]], [3] * 5)
        cols = lei.folhas[0]["colunas"]
        self.assertEqual(len(cols), 69)  # 73 colunas: 3 só remetem para outra folha e 1 não tem campo no webservice
        self.assertEqual((cols["AJ"], cols["AO"], cols["BU"]), ("ExercicioFuncoes.MotivoEntrada", "ExercicioFuncoes.TipoContrato", "DadosTrabalhador.MotivoEntrada"))  # as três letras que as FAQ da DGAEP indicam
        self.assertEqual((cols["AG"], cols["AX"], cols["AA"], cols["AV"], cols["AD"], cols["P"], cols["AT"], cols["BT"]),
                         ("ExercicioFuncoes.CodigoSIOE", "CodigoSIOE", "EntidadeOrigem.CategoriaProfissionalOrigem.Carreira", "ExercicioFuncoes.CategoriaProfissionalExercicioFuncoes.Carreira",
                          "EntidadeOrigem.AntiguidadeCarreiraOrigem.Anos", "DadosTrabalhador.Seniority.Anos", "ExercicioFuncoes.CategoriaProfissionalExercicioFuncoes.DataInicio", "DadosTrabalhador.DataEntrada"))
        self.assertEqual(len(X.OFICIAL), 73)
        self.assertEqual(len(lei.fichas), 40)
        ent = Entidades(ENTIDADES)
        for a, b in zip(recs, lei.fichas):
            self.assertEqual(diff(a, b), [])
            self.assertEqual(check(a, ent).achados, check(b, ent).achados)
        self.assertEqual(len(lei.fichas[0]["Remuneracoes"]["RemuneracaoMesReferencia"]["Suplementos"]), 3)  # dois iguais contam os dois
        self.assertEqual(list(lei.fichas[0]), list(recs[0]))

    def test_everything_on_one_sheet(self):
        """Tudo numa folha, com as linhas repetidas por suplemento: o resto não se duplica."""
        r = worker(1)
        m = r["Remuneracoes"]["RemuneracaoMesReferencia"]
        m["Suplementos"].append({"TipoSuplemento": "5002", "CaracterRegular": False, "Valor": Decimal("10")})
        heads = [c[3][0] for c in X.CAMPOS]
        rows = []
        for s in m["Suplementos"]:
            row = []
            for c in X.CAMPOS:
                if X.L not in c[0]:
                    row.append(X._cell(c[0], X._get(r, c[0]), X._get(r, X.PAI[c[0]]) if c[0] in X.PAI else None))
                else:
                    g, k = c[0].split(X.L + ".")
                    item = s if g.endswith("Suplementos") else X._get(r, g)[0]
                    row.append(X._cell(c[0], item.get(k)))
            rows.append(row)
        lei = self.one(heads, *rows)
        self.assertEqual((lei.problemas, len(lei.fichas)), ([], 1))
        self.assertEqual(diff(r, lei.fichas[0]), [])

    def test_period_and_entity_from_options(self):
        lei = self.one(["NIF", "Nome"], [fake_nif(1), "Ana"], periodo="11/2026", entidade=ENT)
        self.assertEqual(lei.fichas, [{"DataReferencia": "11/2026", "CodigoSIOE": ENT, "DadosTrabalhador": {"Nif": fake_nif(1), "Nome": "Ana"}}])
        self.assertNotIn("DataReferencia", self.one(["NIF", "Nome"], [fake_nif(1), "Ana"]).fichas[0])


class Cells(Base):
    def test_values(self):
        C = X.convert
        ok = [("dec", None, "1.501,50", Decimal("1501.50")), ("dec", None, "1501,5", Decimal("1501.5")), ("dec", None, "1500.5", Decimal("1500.5")), ("dec", None, " 1 500,00 € ", Decimal("1500.00")),
              ("dec", None, Decimal("0"), Decimal("0")), ("int", None, "12", 12), ("int", None, Decimal("7"), 7),
              ("bool", None, "Sim", True), ("bool", None, "NÃO", False), ("bool", None, "s", True), ("bool", None, False, False), ("bool", None, Decimal("1"), True),
              ("dia", None, "15/06/1966", "1966-06-15"), ("dia", None, date(1966, 6, 15), "1966-06-15"), ("dia", None, "1966-06-15", "1966-06-15"), ("dia", None, Decimal("24273"), "1966-06-15"),
              ("mes", None, "15/06/1966", "1966-06"), ("mes", None, "06/1966", "1966-06"), ("mes", None, "061966", "1966-06"), ("mes", None, Decimal("61966"), "1966-06"),
              ("mes", None, date(1966, 6, 15), "1966-06"), ("mes", None, "1966-06", "1966-06"), ("mes", None, Decimal("24273"), "1966-06"),
              ("ref", None, "11/2026", "11/2026"), ("ref", None, Decimal("112026"), "11/2026"), ("ref", None, date(2026, 11, 30), "11/2026"),
              ("c", "28", "Feminino", "2"), ("c", "28", " feminino ", "2"), ("c", "28", "2", "2"), ("c", "28", Decimal("2"), "2"), ("c", "54", Decimal("2512"), "2512.0"),
              ("c", "51", "5 - qualquer texto", "5"), ("c", "04", "Portugal", "PT"), ("lista", "61", "Doença; Acidente de trabalho", ["2", "1"]),
              ("t", None, Decimal("123456789"), "123456789"), ("t", None, Decimal("2024"), "2024"), ("t", None, " Ana ", " Ana ")]
        for kind, tab, v, want in ok:
            with self.subTest(v=v, kind=kind):
                self.assertEqual(C(kind, tab, v), (want, None))
        bad = [("dec", None, "1.500"), ("dec", None, "mil"), ("dec", None, "1,5,0"), ("dec", None, True), ("int", None, "1,5"), ("bool", None, "talvez"), ("bool", None, Decimal("2")),
               ("dia", None, "31/02/2020"), ("dia", None, "06/1966"), ("dia", None, Decimal("1.5")), ("mes", None, "13/2020"), ("mes", None, "ontem"), ("ref", None, True),
               ("c", "28", "Outro"), ("c", "28", Decimal("9")), ("c", "28", date(2020, 1, 1)), ("lista", "61", "Doença; Preguiça")]
        for kind, tab, v in bad:
            with self.subTest(v=v, kind=kind):
                got, err = C(kind, tab, v)
                self.assertIsNotNone(err)
                self.assertNotIsInstance(got, (Decimal, int)) if kind in ("dec", "int") else None

    def test_bad_value_stays_visible(self):
        lei = self.one(["NIF", SAL, "Sexo"], [fake_nif(1), "1.500", "Outro"], periodo="11/2026", entidade=ENT)
        self.assertEqual([p[2] for p in lei.problemas], ["Remuneracoes.RemuneracaoMesReferencia.RemuneracaoBaseDevida", "DadosTrabalhador.Sexo"])
        f = lei.fichas[0]
        self.assertEqual((f["Remuneracoes"]["RemuneracaoMesReferencia"]["RemuneracaoBaseDevida"], f["DadosTrabalhador"]["Sexo"]), ("1.500", "Outro"))
        ids = {a[0] for a in check(f, Entidades(ENTIDADES)).achados}
        self.assertIn("G02", ids)

    def test_same_name_in_different_places(self):
        """Uma freguesia com o mesmo nome em dois municípios: decide-se pelo município."""
        idx = X.rotulos("02.C")
        nome, cods = next((n, c) for n, c in idx.items() if len({x[:4] for x in c}) > 1 and len(c) == len({x[:4] for x in c}))
        for cod in cods[:2]:
            mun, dis = cod[:4] + "00", cod[:2] + "0000"
            lei = self.one(["NIF", "Distrito ou Ilha", "Município", "Freguesia"], [fake_nif(1), X.TAB["02.A"][dis], mun, X.TAB["02.C"][cod]], periodo="11/2026")
            self.assertEqual((lei.problemas, lei.fichas[0]["DadosTrabalhador"]["Morada"]), ([], {"Distrito": dis, "Municipio": mun, "Freguesia": cod}))
        lei = self.one(["NIF", "Freguesia"], [fake_nif(1), X.TAB["02.C"][cods[0]]], periodo="11/2026")
        self.assertEqual(len(lei.problemas), 1)
        self.assertEqual(lei.fichas[0]["DadosTrabalhador"]["Morada"]["Freguesia"], X.TAB["02.C"][cods[0]])

    def test_real_excel_cell_kinds(self):
        """Datas como número com formato de data, textos partilhados, NIF como número."""
        p = f"{self.d.name}/r.xlsx"
        X.write(p, [("A", [["NIF", "Nome", "Data de entrada na entidade pagadora", SAL], [Decimal("123456789"), "Ana", date(2020, 1, 31), Decimal("1501.4")]])])
        with zipfile.ZipFile(p) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        s = parts["xl/worksheets/sheet1.xml"].decode()
        s = s.replace('<c r="B2" t="inlineStr"><is><t xml:space="preserve">Ana</t></is></c>', '<c r="B2" t="s"><v>0</v></c>').replace("<v>1501.4</v>", "<v>1501.3999999999999</v>")
        self.assertIn('t="s"', s)
        parts["xl/worksheets/sheet1.xml"] = s.encode()
        parts["xl/sharedStrings.xml"] = '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><r><t>An</t></r><r><t>a Maria</t></r><rPh><t>XX</t></rPh></si></sst>'.encode()
        with zipfile.ZipFile(p, "w") as z:
            for n, b in parts.items():
                z.writestr(n, b)
        f = X.load(p, periodo="11/2026", entidade=ENT).fichas[0]
        self.assertEqual(f["DadosTrabalhador"], {"Nif": "123456789", "Nome": "Ana Maria", "DataEntrada": "2020-01-31"})
        self.assertEqual(f["Remuneracoes"]["RemuneracaoMesReferencia"]["RemuneracaoBaseDevida"], Decimal("1501.4"))


class Official(Base):
    """A disposição do modelo oficial, como aparece no tutorial em vídeo da DGAEP."""

    def test_a_row_filled_like_the_one_in_the_video(self):
        head = [[b or None for b, _, _, _ in X.OFICIAL], [g or None for _, g, _, _ in X.OFICIAL], [t for _, _, t, _ in X.OFICIAL]]
        row = [None] * 73
        row[:12] = [date(2022, 1, 1), Decimal("123456789"), "Pessoa Inventada", "Feminino", "01/1990", "Portugal", "Cartão de Cidadão", Decimal("12345678"), "Lisboa", "Lisboa", "Alcântara", "Preencher na folha A"]
        row[12], row[13], row[14] = "Preencher na folha B", "N", None
        lei = X.load(self.xlsx(("Fichas de trabalhador", head + [row]), ("B", [["Proteção Social"], [], ["NIF Trabalhador", "Regime de reforma/proteção social aplicado", "Nº Identificação"],
                                                                              [Decimal("123456789"), "Regime geral de segurança social", Decimal("12345678901")]]),
                               ("D", [["Motivo pelo qual a remuneração paga é inferior à devida"], [], ["NIF Trabalhador", "Motivo"], [Decimal("123456789"), "Doença"], [Decimal("123456789"), "Acidente de trabalho"]]),
                               ("Version", [[], ["VERSION"], [], ["V20260313"]])), entidade=ENT)
        self.assertEqual(lei.problemas, [])
        f = lei.fichas[0]
        self.assertEqual(f["DataReferencia"], "01/2022")
        self.assertEqual(f["DadosTrabalhador"], {"Nif": "123456789", "Nome": "Pessoa Inventada", "Sexo": "2", "DataNascimento": "1990-01", "Nacionalidade": "PT", "TipoDocumentoIdentificacao": "CC",
                                                 "NumeroDocumentoIdentificacao": "12345678", "Morada": {"Distrito": "110000", "Municipio": "110600", "Freguesia": X.codigo("02.C_2013", "Alcântara", "110600")},
                                                 "ProtecaoSocial": [{"RegimeAplicado": "2", "NumeroIdentificacao": "12345678901", "DeficienciaDoencaCronica": False}]})
        self.assertEqual(f["Remuneracoes"]["RemuneracaoMesReferencia"]["MotivoRemuneracaoInferior"], ["2", "1"])

    def test_repeated_titles_need_their_group(self):
        """«Código SIOE» sozinho, sem o grupo por cima, não se adivinha."""
        lei = self.one(["Relatório"], ["NIF Trabalhador", "Código SIOE", "Anos", "Motivo", "Categoria profissional"], [fake_nif(1), "999000001", Decimal("3"), "Doença", "x"])
        self.assertEqual(lei.folhas[0]["colunas"], {"A": "DadosTrabalhador.Nif"})
        self.assertEqual(len(lei.folhas[0]["nao_reconhecidas"]), 4)
        lei = self.one([None, "Entidade Pagadora", "Antiguidade na Carreira"], ["NIF Trabalhador", "Código SIOE", "Anos"], [fake_nif(1), "999000001", Decimal("3")])
        self.assertEqual(lei.folhas[0]["colunas"], {"A": "DadosTrabalhador.Nif", "B": "CodigoSIOE", "C": "EntidadeOrigem.AntiguidadeCarreiraOrigem.Anos"})

    def test_title_in_a_cell_merged_downwards(self):
        lei = self.one(["Data de referência", "Trabalhador"], [None, "Dados do trabalhador"], [None, "NIF Trabalhador", "Nome"], [date(2026, 11, 1), fake_nif(1), "Ana"])
        self.assertEqual(lei.fichas[0], {"DataReferencia": "11/2026", "DadosTrabalhador": {"Nif": fake_nif(1), "Nome": "Ana"}})


class Headers(Base):
    def test_titles(self):
        lei = self.one(["Relatório de dezembro"], [], ["  nif DO TRABALHADOR ", "NOME\n", "Municipio", "Observações", "Entidade pagadora anterior (se aplicável)", "Vencimento"],
                       [fake_nif(1), "Ana", "110600", "nada", "x", Decimal("900")], colunas={"Vencimento": SAL})
        f = lei.folhas[0]
        self.assertEqual((f["linha_titulos"], f["nao_reconhecidas"]), (3, ["D «Observações»"]))
        self.assertEqual(f["colunas"], {"A": "DadosTrabalhador.Nif", "B": "DadosTrabalhador.Nome", "C": "DadosTrabalhador.Morada.Municipio", "F": "Remuneracoes.RemuneracaoMesReferencia.RemuneracaoBaseDevida"})
        self.assertEqual(lei.fichas[0]["Remuneracoes"]["RemuneracaoMesReferencia"]["RemuneracaoBaseDevida"], Decimal("900"))
        lei = self.one(["NIF", "Observações"], [fake_nif(1), "x"], colunas={"Observações": ""})
        self.assertEqual(lei.folhas[0]["nao_reconhecidas"], [])
        with self.assertRaises(FormatError):
            self.one(["NIF"], [fake_nif(1)], colunas={"X": "CampoQueNaoExiste"})
        donos = {}
        for c in X.CAMPOS:
            for t in c[3]:
                donos.setdefault(X.norm(t), set()).add(c[0])
        self.assertEqual({t: d for t, d in donos.items() if len(d) > 1}, {})  # nenhum título serve para dois campos

    def test_rows_that_do_not_fit(self):
        p = self.xlsx([["Nome", "Sexo"], ["Ana", "2"]], [["NIF", "Nome"], [None, "Sem Nif"], [fake_nif(1), "Ana"], [fake_nif(1), "Outra"]])
        lei = X.load(p)
        self.assertEqual([f["lida"] for f in lei.folhas], [False, True])
        self.assertEqual([p_[3][:14] for p_ in lei.problemas], ["linha sem NIF:", "valor diferent"])
        self.assertEqual(lei.fichas[0]["DadosTrabalhador"]["Nome"], "Ana")

    def test_two_periods_and_a_sheet_that_does_not_say_which(self):
        main_ = [["Data de referência", "NIF", "Nome"], ["10/2026", fake_nif(1), "Ana"], ["11/2026", fake_nif(1), "Ana"], ["11/2026", fake_nif(2), "Rui"]]
        sup = [["NIF", "Tipo de suplemento/abono", "Valor do suplemento"], [fake_nif(1), "5001", Decimal("10")], [fake_nif(2), "5001", Decimal("20")]]
        for folhas in ((main_, sup), (sup, main_)):  # a ordem das folhas não interessa
            lei = X.load(self.xlsx(*folhas))
            self.assertEqual(len(lei.fichas), 3)
            self.assertEqual(len(lei.problemas), 1)
            self.assertIn("mais de um período", lei.problemas[0][3])
            rui = [f for f in lei.fichas if f["DadosTrabalhador"]["Nif"] == fake_nif(2)][0]
            self.assertEqual(rui["Remuneracoes"]["RemuneracaoMesReferencia"]["Suplementos"], [{"TipoSuplemento": "5001", "Valor": Decimal("20")}])


class Hostile(Base):
    def test_broken_files(self):
        good = self.xlsx([["NIF", "Nome"], [fake_nif(1), "Ana"]])
        with zipfile.ZipFile(good) as z:
            parts = {n: z.read(n) for n in z.namelist()}

        def variant(**ch):
            self.n += 1
            p = f"{self.d.name}/h{self.n}.xlsx"
            with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
                for n, b in {**parts, **ch}.items():
                    if b is not None:
                        z.writestr(n, b)
            return p
        S, W, R = "xl/worksheets/sheet1.xml", "xl/workbook.xml", "xl/_rels/workbook.xml.rels"
        sheet = parts[S].decode()
        files = [variant(**{S: None}), variant(**{W: None}), variant(**{R: None}), variant(**{W: b"<a"}), variant(**{S: b'<!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>'}),
                 variant(**{R: parts[R].replace(b"worksheets/sheet1.xml", b"../../../../etc/passwd")}), variant(**{R: parts[R].replace(b"worksheets/sheet1.xml", b"/etc/passwd")}),
                 variant(**{S: sheet.replace('t="inlineStr"><is><t xml:space="preserve">Ana</t></is>', 't="s"><v>99999</v>').encode()}),
                 variant(**{S: sheet.replace('t="inlineStr"><is><t xml:space="preserve">Ana</t></is>', '><v>1e999999999</v>').encode()}),
                 variant(**{S: sheet.replace('r="B2"', 'r="ZZZZZZZZ9"').replace('r="A2"', 'r="lixo"').encode()}),
                 variant(**{S: b"\0" * 3_000_000}), variant(**{S: ("<a>" * 200000 + "</a>" * 200000).encode()}),
                 variant(**{S: sheet.replace("<sheetData>", "<sheetData>" + '<row r="1048577000"><c r="A1"><v>1</v></c></row>').encode()}),
                 variant(**{f"lixo/{i}.xml": b"" for i in range(5100)})]
        for name, data in (("vazio.xlsx", b""), ("texto.xlsx", b"isto nao e um excel"), ("meio.xlsx", Path(good).read_bytes()[:300]), ("antigo.xlsx", b"\xd0\xcf\x11\xe0" + b"\0" * 600)):
            Path(self.d.name, name).write_bytes(data)
            files.append(f"{self.d.name}/{name}")
        files += [self.d.name, "/nao/existe.xlsx"]
        for f in files:
            with self.subTest(f=os.path.basename(f)):
                t = time.time()
                for cmd in (["excel", f], ["verificar", f], ["verificar", f, "--ignorar-leitura"]):
                    rc, out, err = run(*cmd)
                    self.assertIn(rc, (0, 1, 2), err)
                self.assertLess(time.time() - t, 15)
        self.assertEqual(run("excel", files[5])[0], 1)   # a folha com caminho para fora é ignorada: nada lido
        self.assertEqual(run("excel", files[10])[0], 2)  # bomba de zeros
        big, X.MAX_PARTE = X.MAX_PARTE, 100_000
        try:
            self.assertEqual(run("excel", variant(**{S: sheet.replace("</sheetData>", " " * 300_000 + "</sheetData>").encode()}))[0], 2)  # folha maior do que o limite
        finally:
            X.MAX_PARTE = big
        self.assertEqual(run("excel", files[13])[0], 2)  # milhares de ficheiros lá dentro
        self.assertEqual(run("excel", files[8])[1].count("1e999999999"), 1)  # número absurdo fica como texto

    def test_hostile_text_does_not_reach_the_screen(self):
        p = self.xlsx([["NIF", "Nome", "Col\u202eMá"], ["0000\u202e1", "Ana\u200b", "x"]], ("Folha\u202eX", [["a"]]))
        rc, out, err = run("verificar", p, "--ignorar-leitura")
        for ch in ("\x1b", "\u202e", "\u200b"):
            self.assertNotIn(ch, out + err)
        self.assertIn("Col?Má", err)


class Commands(Base):
    def test_from_excel_to_received(self):
        p = Practice().start()
        self.addCleanup(p.stop)
        os.environ["SIOE_CLIENT_KEY"] = p.key
        x, e = f"{self.d.name}/t.xlsx", f"{self.d.name}/e.json"
        Path(e).write_text(json.dumps(ENTIDADES))
        self.assertEqual(run("exemplo", "--quantos", "12", "--excel", x)[0], 0)
        self.assertEqual(run("verificar", x, "--entidades", e)[0], 0)
        rc, out, err = run("enviar", x, "--entidades", e, "--url", p.url, "--diario", f"{self.d.name}/d.db")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("12  RECEBIDO", out)
        self.assertEqual(len(p.fichas), 12)
        rc, out, _ = run("fecho", x, "--url", p.url, "--periodo", "11/2026", "--entidade", ENT, "--diario", f"{self.d.name}/d.db")
        self.assertEqual((rc, json.loads(out)["certo"]), (0, True))
        self.assertIn("Fichas de trabalhador\tB\tDadosTrabalhador.Nif", run("excel", x, "--mapa")[1])
        out = run("excel", "--titulos")[1]
        self.assertIn("BU\tMotivo de entrada na entidade\tDadosTrabalhador.MotivoEntrada", out)
        self.assertIn("Remuneração base devida", out)

    def test_reading_problems_stop_the_send(self):
        p = Practice().start()
        self.addCleanup(p.stop)
        os.environ["SIOE_CLIENT_KEY"] = p.key
        x = self.xlsx([["NIF", "Nome", "Observações"], [fake_nif(1), "Ana", "x"]])
        for cmd in (["verificar", x], ["enviar", x, "--url", p.url, "--diario", f"{self.d.name}/d.db"]):
            rc, out, err = run(*cmd)
            self.assertEqual(rc, 2)
            self.assertIn("Observações", err)
        self.assertEqual(run("verificar", x, "--ignorar-leitura")[0], 1)
        self.assertEqual(p.pedidos, [])

    def test_size(self):
        recs = [worker(i) for i in range(1, 3001)]
        p = f"{self.d.name}/g.xlsx"
        X.example(p, recs)
        t = time.time()
        lei = X.load(p)
        self.assertEqual((len(lei.fichas), lei.problemas), (3000, []))
        self.assertEqual(diff(recs[-1], lei.fichas[-1]), [])
        self.assertLess(time.time() - t, 60)


if __name__ == "__main__":
    unittest.main()
