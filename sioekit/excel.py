"""Ler fichas do trabalhador de um ficheiro Excel (.xlsx).

O modelo oficial de Excel descarrega-se dentro do SIOE+ e não é público. A disposição usada aqui
(folhas «Fichas de trabalhador», A, B, C, D; três linhas de títulos; colunas A a BU) foi lida do
tutorial em vídeo da DGAEP «Tutorial para Registo de Trabalhadores em Ficheiro», versão V20260313
do modelo. Não foi comparada com um ficheiro descarregado.

O leitor não depende da posição das colunas: reconhece cada coluna pelo título e, quando o mesmo
título se repete («Código SIOE», «Cargo/Carreira»), pelo grupo que está por cima. Também aceita os
nomes das Instruções de preenchimento e os do webservice. O que não reconhece, diz; nunca adivinha.
Aceita códigos ou as descrições das tabelas, e várias linhas por trabalhador.
"""
import posixpath
import re
from functools import lru_cache
from itertools import islice
import unicodedata
import zipfile
import zlib
from datetime import date, timedelta
from decimal import Context, Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from .model import BAD_CHARS, DATA, FormatError, load_json, local, parse

TAB = load_json((DATA / "tables.json").read_text("utf-8"))
TAB = TAB.get("tabelas", TAB)
MAX_PARTE = 3_000_000_000   # uma folha, depois de descomprimida; lê-se linha a linha
MAX_TOTAL = 6_000_000_000
QUINZE = Context(prec=15)
NUMERO = re.compile(r"-?\d{1,30}(\.\d{1,20})?([eE][-+]?\d{1,3})?$")

# (campo, tipo, tabela, títulos aceites). O primeiro título é o das Instruções de preenchimento V5.
L = "[]"
CAMPOS = [
    ("DataReferencia", "ref", None, ["Data de referência", "Período de referência"]),
    ("CodigoSIOE", "t", None, ["Entidade pagadora", "Código SIOE entidade pagadora", "Código SIOE da entidade pagadora"]),
    ("DadosTrabalhador.Nif", "t", None, ["NIF do trabalhador", "NIF Trabalhador", "NIF"]),
    ("DadosTrabalhador.Nome", "t", None, ["Nome", "Nome completo"]),
    ("DadosTrabalhador.Sexo", "c", "28", ["Sexo"]),
    ("DadosTrabalhador.DataNascimento", "mes", None, ["Data de nascimento", "Data Nascimento"]),
    ("DadosTrabalhador.Nacionalidade", "c", "04", ["Nacionalidade"]),
    ("DadosTrabalhador.TipoDocumentoIdentificacao", "doc", None, ["Tipo de documento de identificação", "Tipo do documento de identificação", "Tipo de Documento"]),
    ("DadosTrabalhador.NumeroDocumentoIdentificacao", "t", None, ["Número do documento de identificação", "N.º do documento de identificação", "Nº do Documento"]),
    ("DadosTrabalhador.DataEntrada", "dia", None, ["Data de entrada na entidade pagadora"]),
    ("DadosTrabalhador.MotivoEntrada", "c", "62", ["Motivo de entrada na entidade pagadora"]),
    ("DadosTrabalhador.Morada.Distrito", "c", "02.A", ["Distrito ou Ilha", "Distrito"]),
    ("DadosTrabalhador.Morada.Municipio", "c", "02.B", ["Município"]),
    ("DadosTrabalhador.Morada.Freguesia", "c", "02.C", ["Freguesia"]),
    (f"DadosTrabalhador.HabilitacoesLiterarias{L}.GrauHabilitacao", "c", "49", ["Grau de habilitação"]),
    (f"DadosTrabalhador.HabilitacoesLiterarias{L}.GrupoAreaTematicaHabilitacao", "c", "50", ["Grupo área temática", "Grupo área temática da habilitação"]),
    (f"DadosTrabalhador.HabilitacoesLiterarias{L}.DataObtencao", "mes", None, ["Data de obtenção"]),
    (f"DadosTrabalhador.ProtecaoSocial{L}.RegimeAplicado", "c", "52", ["Regime aplicado", "Regime de reforma/proteção social aplicado"]),
    (f"DadosTrabalhador.ProtecaoSocial{L}.NumeroIdentificacao", "t", None, ["Nº de identificação", "N.º de identificação", "Número de identificação", "Nº Identificação"]),
    (f"DadosTrabalhador.ProtecaoSocial{L}.DeficienciaDoencaCronica", "bool", None, ["Pessoa com deficiência ou doença crónica (S/N)", "Pessoa com deficiência ou doença crónica"]),
    (f"DadosTrabalhador.ProtecaoSocial{L}.GrauIncapacidade", "int", None, ["Grau de incapacidade (%)", "Grau de incapacidade"]),
    ("DadosTrabalhador.Seniority.Anos", "int", None, ["Antiguidade na AP – Anos", "Antiguidade na AP / Tempo de serviço: Anos"]),
    ("DadosTrabalhador.Seniority.Meses", "int", None, ["Antiguidade na AP – Meses", "Antiguidade na AP / Tempo de serviço: Meses"]),
    ("DadosTrabalhador.Seniority.DataAtualizacao", "dia", None, ["Data de atualização da antiguidade na AP", "Antiguidade na AP / Tempo de serviço: Data de atualização da antiguidade na AP"]),
    ("EntidadeOrigem.CodigoSIOE", "t", None, ["Código SIOE da entidade de origem", "Entidade de origem", "Código SIOE entidade origem"]),
    ("EntidadeOrigem.DataFimEntidadeOrigemAnterior", "dia", None, ["Data de fim na entidade de origem anterior"]),
    ("EntidadeOrigem.MotivoAlteracao", "c", "63", ["Motivo de alteração da entidade de origem"]),
    ("EntidadeOrigem.SituacaoEntidadeOrigem.DataInicioSituacao", "dia", None, ["Data de início na entidade de origem", "Data de Início da situação"]),
    ("EntidadeOrigem.SituacaoEntidadeOrigem.SituacaoProfissao", "c", "53", ["Situação na profissão"]),
    ("EntidadeOrigem.SituacaoEntidadeOrigem.TipoContrato", "c", "51", ["Tipo de contrato / modalidade de vínculo"]),
    ("EntidadeOrigem.CategoriaProfissionalOrigem.DataInicio", "dia", None, ["Data de início em Cargo / Carreira / Categoria", "Data de início categoria profissional"]),
    ("EntidadeOrigem.CategoriaProfissionalOrigem.Cargo", "c", "43.A", ["Tipo de Cargo/carreira na entidade de origem", "Tipo Cargo/Carreira"]),
    ("EntidadeOrigem.CategoriaProfissionalOrigem.Carreira", "c", "43.B", ["Carreira na entidade de origem", "Cargo/carreira na entidade de origem"]),
    ("EntidadeOrigem.CategoriaProfissionalOrigem.Categoria", "c", "43", ["Categoria na entidade de origem"]),
    ("EntidadeOrigem.CategoriaProfissionalOrigem.RemuneracaoBaseCategoria", "dec", None, ["Remuneração base categoria na entidade de origem", "Remuneração base categoria"]),
    ("EntidadeOrigem.AntiguidadeCarreiraOrigem.Anos", "int", None, ["Antiguidade na carreira – Anos"]),
    ("EntidadeOrigem.AntiguidadeCarreiraOrigem.Meses", "int", None, ["Antiguidade na carreira – Meses"]),
    ("EntidadeOrigem.AntiguidadeCarreiraOrigem.DataAtualizacao", "dia", None, ["Data de atualização da antiguidade na carreira"]),
    ("ExercicioFuncoes.CodigoSIOE", "t", None, ["Código SIOE da entidade de exercício de funções", "Entidade de exercício de funções"]),
    ("ExercicioFuncoes.CodigoSIOEUnidadeLocal", "t", None, ["Código SIOE da Unidade Local de exercício de funções", "Unidade local de exercício de funções", "Código SIOE Unidade Local"]),
    ("ExercicioFuncoes.DataEntrada", "dia", None, ["Data de entrada na entidade de exercício de funções"]),
    ("ExercicioFuncoes.MotivoEntrada", "c", "62", ["Motivo de entrada na entidade de exercício de funções"]),
    ("ExercicioFuncoes.EntidadeExercicioFuncoesAnterior", "t", None, ["Entidade de exercício de funções anterior", "Código SIOE Entidade de exercício de funções anterior"]),
    ("ExercicioFuncoes.DataMudancaSituacao", "dia", None, ["Data de mudança de situação", "Data mudança de situação"]),
    ("ExercicioFuncoes.TipoMudancaSituacao", "c", "42", ["Tipo de mudança de situação"]),
    ("ExercicioFuncoes.TipoContrato", "c", "51", ["Tipo de contrato / modalidade de vínculo de exercício de funções"]),
    ("ExercicioFuncoes.DataInicioContrato", "dia", None, ["Data início vínculo", "Data de início do vínculo"]),
    ("ExercicioFuncoes.SituacaoProfissionalExercicioFuncoes.IRCT", "c", "56", ["Instrumento de regulamentação coletiva de trabalho (IRCT)", "IRCT"]),
    ("ExercicioFuncoes.SituacaoProfissionalExercicioFuncoes.AplicabilidadeIRCT", "c", "57", ["Aplicabilidade do IRCT"]),
    ("ExercicioFuncoes.SituacaoProfissionalExercicioFuncoes.ProfissaoCPP", "c", "54", ["Profissão (CPP)", "Profissão"]),
    ("ExercicioFuncoes.SituacaoProfissionalExercicioFuncoes.RegimeTeletrabalho", "c", "55", ["Regime de teletrabalho"]),
    ("ExercicioFuncoes.CategoriaProfissionalExercicioFuncoes.DataInicio", "dia", None, ["Data de Início na categoria profissional de exercício de funções"]),
    ("ExercicioFuncoes.CategoriaProfissionalExercicioFuncoes.Cargo", "c", "43.A", ["Tipo de cargo/carreira"]),
    ("ExercicioFuncoes.CategoriaProfissionalExercicioFuncoes.Carreira", "c", "43.B", ["Cargo/carreira"]),
    ("ExercicioFuncoes.CategoriaProfissionalExercicioFuncoes.Categoria", "c", "43", ["Categoria profissional"]),
    ("Remuneracoes.PosicionamentoRemuneratorio.DataUltimaAlteracaoRemuneracao", "ref", None, ["Data da última promoção e/ou alteração do posicionamento remuneratório"]),
    ("Remuneracoes.PosicionamentoRemuneratorio.AnoUltimaAvaliacao", "t", None, ["Ano a que se refere a última avaliação"]),
    ("Remuneracoes.PosicionamentoRemuneratorio.RegimePontos", "bool", None, ["Alteração do posicionamento remuneratório depende de regime que utiliza pontos"]),
    ("Remuneracoes.PosicionamentoRemuneratorio.NumeroPontosAvaliacao", "dec", None, ["N.º de pontos desde a última progressão/promoção até à avaliação do ano de referência, inclusive, se aplicável", "N.º de pontos"]),
    ("Remuneracoes.RegimeDuracaoTrabalho.Regime", "c", "58", ["Regime de duração do trabalho"]),
    ("Remuneracoes.RegimeDuracaoTrabalho.PeriodoNormalTrabalhoSemanal", "dec", None, ["Período normal de trabalho semanal (PNT)", "Período normal de trabalho semanal"]),
    ("Remuneracoes.RegimeDuracaoTrabalho.DuracaoTempoTrabalho", "c", "59", ["Duração do tempo de trabalho"]),
    ("Remuneracoes.RegimeDuracaoTrabalho.OrganizacaoTempoTrabalho", "c", "60", ["Organização do tempo de trabalho"]),
    ("Remuneracoes.RemuneracaoMesReferencia.NivelRemuneratorio", "t", None, ["Nível remuneratório (TRU)", "Nível remuneratório"]),
    ("Remuneracoes.RemuneracaoMesReferencia.Posicao", "t", None, ["Posição"]),
    ("Remuneracoes.RemuneracaoMesReferencia.Escalao", "t", None, ["Escalão"]),
    ("Remuneracoes.RemuneracaoMesReferencia.Indice", "t", None, ["Índice"]),
    ("Remuneracoes.RemuneracaoMesReferencia.RemuneracaoBaseDevida", "dec", None, ["Remuneração base devida", "Remuneração base Devida (RBd)"]),
    ("Remuneracoes.RemuneracaoMesReferencia.RemuneracaoBaseEfetivamentePaga", "dec", None, ["Remuneração base efetivamente paga", "Remuneração base efetivamente paga (RBp)"]),
    ("Remuneracoes.RemuneracaoMesReferencia.MotivoRemuneracaoInferior", "lista", "61", ["Motivo pelo qual a remuneração paga é inferior à devida"]),
    ("Remuneracoes.RemuneracaoMesReferencia.NumeroHorasNormaisRemuneradas", "dec", None, ["Nº de horas normais remuneradas", "N.º de horas normais remuneradas"]),
    ("Remuneracoes.RemuneracaoMesReferencia.NumeroHorasEfetivamenteTrabalhadas", "dec", None, ["Nº de horas efetivamente trabalhadas", "N.º de horas efetivamente trabalhadas"]),
    ("Remuneracoes.RemuneracaoMesReferencia.RemuneracaoHorasSuplementares", "dec", None, ["Remuneração referente às horas suplementares"]),
    ("Remuneracoes.RemuneracaoMesReferencia.NumeroHorasSuplementares", "dec", None, ["Número de horas suplementares", "Nº de horas suplementares", "N.º de horas suplementares"]),
    (f"Remuneracoes.RemuneracaoMesReferencia.Suplementos{L}.TipoSuplemento", "c", "45", ["Tipo de suplemento/abono", "Tipo de suplemento"]),
    (f"Remuneracoes.RemuneracaoMesReferencia.Suplementos{L}.Valor", "dec", None, ["Valor do suplemento", "Valor do suplemento/abono"]),
    (f"Remuneracoes.RemuneracaoMesReferencia.Suplementos{L}.CaracterRegular", "bool", None, ["Carácter regular", "Caráter regular"]),
]
SEM_CAMPO = ["Entidade pagadora anterior (se aplicável)", "Entidade pagadora anterior",  # existe no formulário, não no webservice
             "Habilitações literárias", "Proteção Social", "Suplementos e outros abonos", "Version"]  # colunas que só remetem para outra folha

# Títulos que se repetem no modelo oficial: decide o grupo (linha de cima) ou o bloco (duas linhas acima).
_O, _X = "EntidadeOrigem.", "ExercicioFuncoes."
CTX = {
    "Código SIOE": [("entidade pagadora", "CodigoSIOE"), ("exercicio de funcoes", _X + "CodigoSIOE")],
    "Tipo Cargo/Carreira": [("origem", _O + "CategoriaProfissionalOrigem.Cargo"), ("exercicio de funcoes", _X + "CategoriaProfissionalExercicioFuncoes.Cargo")],
    "Tipo de Cargo/carreira": [("origem", _O + "CategoriaProfissionalOrigem.Cargo"), ("exercicio de funcoes", _X + "CategoriaProfissionalExercicioFuncoes.Cargo")],
    "Cargo/Carreira": [("origem", _O + "CategoriaProfissionalOrigem.Carreira"), ("exercicio de funcoes", _X + "CategoriaProfissionalExercicioFuncoes.Carreira")],
    "Categoria profissional": [("origem", _O + "CategoriaProfissionalOrigem.Categoria"), ("exercicio de funcoes", _X + "CategoriaProfissionalExercicioFuncoes.Categoria")],
    "Anos": [("antiguidade na carreira", _O + "AntiguidadeCarreiraOrigem.Anos"), ("antiguidade na ap", "DadosTrabalhador.Seniority.Anos")],
    "Meses": [("antiguidade na carreira", _O + "AntiguidadeCarreiraOrigem.Meses"), ("antiguidade na ap", "DadosTrabalhador.Seniority.Meses")],
    "Data de atualização da antiguidade": [("antiguidade na carreira", _O + "AntiguidadeCarreiraOrigem.DataAtualizacao"), ("antiguidade na ap", "DadosTrabalhador.Seniority.DataAtualizacao")],
    "Data de Início": [("exercicio de funcoes", _X + "CategoriaProfissionalExercicioFuncoes.DataInicio")],
    "Data de entrada": [("entidade pagadora", "DadosTrabalhador.DataEntrada")],
    "Motivo de entrada na entidade": [("entidade pagadora", "DadosTrabalhador.MotivoEntrada")],
    "Motivo": [("remuneracao paga e inferior", "Remuneracoes.RemuneracaoMesReferencia.MotivoRemuneracaoInferior")],
}
DOC = {"cartao de cidadao": "CC", "cc": "CC"}  # os códigos dos outros documentos não estão publicados
NIF = "DadosTrabalhador.Nif"
PAI = {"DadosTrabalhador.Morada.Municipio": "DadosTrabalhador.Morada.Distrito", "DadosTrabalhador.Morada.Freguesia": "DadosTrabalhador.Morada.Municipio"}
for _b in ("EntidadeOrigem.CategoriaProfissionalOrigem", "ExercicioFuncoes.CategoriaProfissionalExercicioFuncoes"):
    PAI[_b + ".Carreira"], PAI[_b + ".Categoria"] = _b + ".Cargo", _b + ".Carreira"


@lru_cache(maxsize=100_000)
def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


INFO = {c[0]: c for c in CAMPOS}
TITULOS = {}
for _c in CAMPOS:
    for _t in _c[3] + [_c[0], _c[0].replace(L, "")]:
        TITULOS.setdefault(norm(_t), _c[0])
IGNORAR = {norm(t) for t in SEM_CAMPO}
CTX = {norm(t): v for t, v in CTX.items()}
PS = "DadosTrabalhador.ProtecaoSocial"
_ROTULOS = {}


def descricao(d):
    return d if isinstance(d, str) else d[-1]


def rotulos(tab):
    if tab not in _ROTULOS:
        idx = {}
        for cod, d in TAB[tab].items():
            idx.setdefault(norm(descricao(d)), []).append(cod)
        _ROTULOS[tab] = idx
    return _ROTULOS[tab]


def filhos(tab, cod, pai):
    """O código pertence ao pai indicado? (município no distrito, categoria na carreira, ...)"""
    if pai is None:
        return True
    if tab == "02.B":
        return cod[:2] == pai[:2]
    if tab in ("02.C", "02.C_2013"):
        return cod[:4] == pai[:4]
    return TAB[tab][cod][0] == pai


def codigo(tab, v, pai=None):
    """Código a partir de um código ou de uma descrição. None se não der para ter a certeza."""
    return _codigo(tab, v, pai) if isinstance(v, str) and len(v) < 300 else _codigo.__wrapped__(tab, v, pai)


@lru_cache(maxsize=100_000)
def _codigo(tab, v, pai=None):
    formas = [v] if isinstance(v, str) else [str(int(v)), format(v, "f"), f"{v:.1f}"] if v == v.to_integral_value() else [format(v, "f")]
    for f in formas:
        f = f.strip()
        if f in TAB[tab]:
            return f
        m = re.match(r"([0-9A-Z.]+)\s*[-–—:]\s+\S", f)  # "5 - Contrato sem termo"
        if m and m.group(1) in TAB[tab]:
            return m.group(1)
    if not isinstance(v, str):
        return None
    hits = rotulos(tab).get(norm(v), [])
    if len(hits) > 1:
        hits = [h for h in hits if pai is not None and filhos(tab, h, pai)]
    return hits[0] if len(hits) == 1 else None


# ---------- ler o ficheiro .xlsx

def _stream(z, name, tag, limite=None):
    """Percorre uma parte grande elemento a elemento, sem a carregar toda em memória."""
    limite = limite or MAX_PARTE
    try:
        info = z.getinfo(name)
    except KeyError:
        raise FormatError(f"o ficheiro Excel não tem a parte {name}")
    if info.file_size > limite:
        raise FormatError("o ficheiro Excel é demasiado grande")
    pp, tail, total = ET.XMLPullParser(events=("end",)), b"", 0
    with z.open(info) as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            if not total:
                enc = re.match(rb"\s*(?:\xef\xbb\xbf)?\s*<\?xml[^>]*encoding\s*=\s*[\"']([^\"']*)", chunk[:200])
                if chunk[:2] in (b"\xff\xfe", b"\xfe\xff") or (enc and enc.group(1).lower() not in (b"utf-8", b"utf8")):
                    raise FormatError("codificação não permitida")
            total += len(chunk)
            scan = tail + chunk
            if total > limite or b"<!DOCTYPE" in scan or b"<!ENTITY" in scan or b"\x00" in chunk:
                raise FormatError("o ficheiro Excel é demasiado grande ou tem conteúdo não permitido")
            tail = chunk[-16:]
            try:
                pp.feed(chunk)
                for _, el in pp.read_events():
                    if local(el.tag) == tag:
                        yield el
                        el.clear()
            except ET.ParseError:
                raise FormatError("o ficheiro Excel está estragado")
    try:
        pp.close()
    except ET.ParseError:
        raise FormatError("o ficheiro Excel está estragado")


def _part(z, name, limite=5_000_000):
    try:
        info = z.getinfo(name)
    except KeyError:
        raise FormatError(f"o ficheiro Excel não tem a parte {name}")
    if info.file_size > limite:
        raise FormatError("o ficheiro Excel é demasiado grande")
    with z.open(info) as f:
        return parse(f.read(limite + 1), limite)


def _text(el):
    """Texto de uma célula, sem as anotações fonéticas."""
    out = []
    for ch in el:
        if local(ch.tag) == "t":
            out.append(ch.text or "")
        elif local(ch.tag) == "r":
            out.extend(t.text or "" for t in ch if local(t.tag) == "t")
    return "".join(out)


def _col(ref):
    m = re.match(r"([A-Z]{1,3})[0-9]{1,7}$", ref or "")
    if not m:
        return None
    n = 0
    for ch in m.group(1):
        n = n * 26 + ord(ch) - 64
    return n - 1


def col_name(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _date_styles(z):
    if "xl/styles.xml" not in z.namelist():
        return set()
    root = _part(z, "xl/styles.xml")
    custom = {}
    for nf in root.iter():
        if local(nf.tag) == "numFmt":
            code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", nf.get("formatCode", ""))
            custom[nf.get("numFmtId")] = bool(re.search(r"[dmyDMY]", code))
    out = set()
    for xfs in root:
        if local(xfs.tag) == "cellXfs":
            for i, xf in enumerate(xfs):
                fid = xf.get("numFmtId", "0")
                if custom.get(fid) or (fid.isdigit() and (14 <= int(fid) <= 22 or 27 <= int(fid) <= 36 or 45 <= int(fid) <= 47 or 50 <= int(fid) <= 58)):
                    out.add(str(i))
    return out


def serial(n, d1904=False):
    try:
        return (date(1904, 1, 1) if d1904 else date(1899, 12, 30)) + timedelta(days=int(n))
    except (OverflowError, ValueError):
        return None


ESTRAGADO = (zipfile.BadZipFile, KeyError, IndexError, ValueError, RuntimeError, ET.ParseError, NotImplementedError, zlib.error, EOFError, OSError)


class Livro:
    """Um ficheiro .xlsx aberto. .folhas = [(nome, parte)]; .linhas(parte) dá (número da linha, {coluna: valor})."""

    def __init__(self, path):
        try:
            self.z = zipfile.ZipFile(path)
        except OSError as e:
            raise FormatError(f"{path}: {e.strerror or 'não foi possível abrir'}")
        except (zipfile.BadZipFile, ValueError):
            raise FormatError(f"{path}: não é um ficheiro Excel (.xlsx) válido")
        try:
            infos = self.z.infolist()
            if len(infos) > 5000 or sum(i.file_size for i in infos) > MAX_TOTAL:
                raise FormatError("o ficheiro Excel é demasiado grande")
            wb = _part(self.z, "xl/workbook.xml")
            rels = {r.get("Id"): r.get("Target", "") for r in _part(self.z, "xl/_rels/workbook.xml.rels")}
            self.shared = [_text(si) for si in _stream(self.z, "xl/sharedStrings.xml", "si")] if "xl/sharedStrings.xml" in self.z.namelist() else []
            self.dates = _date_styles(self.z)
            self.d1904 = any(local(e.tag) == "workbookPr" and e.get("date1904") in ("1", "true") for e in wb)
            self.folhas = []
            for sh in (s for e in wb if local(e.tag) == "sheets" for s in e):
                rid = next((v for k, v in sh.attrib.items() if local(k) == "id"), None)
                target = rels.get(rid, "")
                name = posixpath.normpath(target[1:] if target.startswith("/") else "xl/" + target)
                if name.startswith("xl/worksheets/"):  # nunca um caminho fora do ficheiro; folhas de gráfico ficam de fora
                    self.folhas.append((sh.get("name") or name, name))
        except ESTRAGADO as e:
            self.z.close()
            raise e if isinstance(e, FormatError) else FormatError(f"{path}: o ficheiro Excel está estragado")

    def close(self):
        self.z.close()

    def linhas(self, parte):
        n = 0
        try:
            for row in _stream(self.z, parte, "row"):
                cells, nxt = {}, 0
                for c in row:
                    if local(c.tag) != "c":
                        continue
                    i = _col(c.get("r"))
                    i = nxt if i is None else i
                    nxt = i + 1
                    v = _value(c, self.shared, self.dates, self.d1904)
                    if v is not None and v != "":
                        cells[i] = v
                n += 1
                if n > 1_048_576:
                    raise FormatError("o ficheiro Excel tem mais linhas do que o Excel permite")
                yield (int(row.get("r")) if (row.get("r") or "").isdigit() and len(row.get("r")) < 9 else n), cells
        except ESTRAGADO as e:
            raise e if isinstance(e, FormatError) else FormatError("o ficheiro Excel está estragado")


def _value(c, shared, dates, d1904):
    t, v = c.get("t", "n"), next((e for e in c if local(e.tag) == "v"), None)
    if t == "inlineStr":
        return next((_text(e) for e in c if local(e.tag) == "is"), "").strip()
    raw = (v.text or "") if v is not None else ""
    if raw == "":
        return None
    if t == "s":
        return shared[int(raw)].strip()
    if t in ("str", "e"):
        return raw.strip()
    if t == "b":
        return raw.strip() == "1"
    if t == "d":
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", raw)
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else raw
    if not NUMERO.match(raw.strip()):
        return raw.strip()
    try:
        d = Decimal(raw.strip())
    except InvalidOperation:
        return raw.strip()
    if not d.is_finite() or (d and abs(d.adjusted()) > 30):
        return raw.strip()
    if c.get("s") in dates and d == d.to_integral_value() and 0 < d < 2958466:
        return serial(d, d1904) or d
    if d != d.to_integral_value():  # o Excel só garante 15 algarismos: 1501.3999999999999 é 1501.4
        d = QUINZE.plus(d).normalize()
    return d


# ---------- converter cada valor

def _dmy(s):
    s = s.strip()
    for rx, order in ((r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$", (3, 2, 1)), (r"(\d{4})-(\d{1,2})-(\d{1,2})(?:T.*)?$", (1, 2, 3))):
        m = re.match(rx, s)
        if m:
            try:
                return date(*(int(m.group(i)) for i in order))
            except ValueError:
                return None
    return None


def _my(v):
    """(ano, mês) a partir de MM/AAAA, MMAAAA, AAAA-MM, uma data ou um número."""
    if isinstance(v, date):
        return v.year, v.month
    if isinstance(v, Decimal):
        if v != v.to_integral_value():
            return None
        s = str(int(v))
        if len(s) in (5, 6) and 1 <= int(s[:-4]) <= 12 and 1900 <= int(s[-4:]) <= 2100:
            return int(s[-4:]), int(s[:-4])  # 072015 escrito como número
        d = serial(v) if 0 < v < 2958466 else None
        return (d.year, d.month) if d else None
    d = _dmy(v)
    if d:
        return d.year, d.month
    m = re.match(r"(\d{1,2})[/.-]?(\d{4})$", v.strip()) or None
    if m and 1 <= int(m.group(1)) <= 12:
        return int(m.group(2)), int(m.group(1))
    m = re.match(r"(\d{4})-(\d{1,2})$", v.strip())
    return (int(m.group(1)), int(m.group(2))) if m and 1 <= int(m.group(2)) <= 12 else None


def _dec(v):
    if isinstance(v, Decimal):
        return v
    s = v.strip().replace("\u00a0", "").replace(" ", "").replace("€", "")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})*,\d+|-?\d+,\d+", s):       # 1.500,00 ou 1500,5
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):                    # 1.500: mil e quinhentos ou um e meio?
        return None
    elif not re.fullmatch(r"-?\d+(\.\d+)?", s):
        return None
    return Decimal(s) if len(s) <= 40 else None


def texto(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, date):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, Decimal):
        return str(int(v)) if v == v.to_integral_value() else format(v, "f")
    return v


def convert(kind, tab, v, pai=None):
    """Devolve (valor, problema). Com problema, o valor é o texto tal como veio, para o verificador o apanhar."""
    if kind == "t":
        return (texto(v), None) if not isinstance(v, (bool, date)) else (texto(v), "esperava texto")
    if kind == "doc":
        return (DOC.get(norm(texto(v)), texto(v).strip()), None) if not isinstance(v, (bool, date)) else (texto(v), "esperava texto")
    if kind == "c":
        if isinstance(v, (bool, date)):
            return texto(v), f"não está na tabela {tab}"
        c = codigo(tab, v, pai)
        return (c, None) if c is not None else (texto(v), f"não está na tabela {tab}, ou a descrição serve para mais de um código")
    if kind == "lista":
        out, bad = [], None
        for p in (re.split(r"\s*[;\n]\s*", v) if isinstance(v, str) else [v]):
            if p != "":
                c, e = convert("c", tab, p)
                out.append(c)
                bad = bad or e
        return out, bad
    if kind == "dia":
        d = v if isinstance(v, date) else _dmy(v) if isinstance(v, str) else serial(v) if isinstance(v, Decimal) and v == v.to_integral_value() and 0 < v < 2958466 else None
        return (d.isoformat(), None) if d else (texto(v), "data inválida (use DD/MM/AAAA)")
    if kind in ("mes", "ref"):
        ym = None if isinstance(v, bool) else _my(v)
        if not ym or not 1 <= ym[1] <= 12:
            return texto(v), "data inválida (use MM/AAAA)"
        return (f"{ym[0]:04d}-{ym[1]:02d}" if kind == "mes" else f"{ym[1]:02d}/{ym[0]:04d}"), None
    if kind in ("dec", "int"):
        d = None if isinstance(v, (bool, date)) else _dec(v)
        if d is None or (kind == "int" and d != d.to_integral_value()):
            return texto(v), "número inválido ou ambíguo (1.500 pode ser mil e quinhentos ou um e meio; use 1500 ou 1500,00)"
        return (int(d) if kind == "int" else d), None
    if kind == "bool":
        if isinstance(v, bool):
            return v, None
        n = norm(texto(v))
        return (True, None) if n in ("s", "sim", "true", "1", "verdadeiro") else (False, None) if n in ("n", "nao", "false", "0", "falso") else (texto(v), "esperava S ou N")
    raise AssertionError(kind)


# ---------- juntar as linhas em fichas

class Leitura:
    def __init__(self):
        self.folhas, self.problemas, self.fichas = [], [], []

    def problema(self, folha, linha, coluna, msg):
        self.problemas.append((folha, linha, coluna, msg))


def _set(rec, path, v):
    ks = path.split(".")
    for k in ks[:-1]:
        rec = rec.setdefault(k, {})
    rec[ks[-1]] = v


def _get(rec, path):
    for k in path.split("."):
        if not isinstance(rec, dict):
            return None
        rec = rec.get(k)
    return rec


def _titulos(rows, n, extra):
    """Colunas reconhecidas se a linha n for a dos títulos. Devolve ({coluna: campo}, {coluna: título})."""
    def fill(k):  # uma célula unida só tem valor na primeira coluna: vale até à próxima preenchida
        out, cur = {}, ""
        if n - k >= 0:
            for i in range(width):
                if i in rows[n - k][1]:
                    cur = norm(texto(rows[n - k][1][i]))
                out[i] = cur
        return out
    cells = dict(rows[n][1])
    for k in (1, 2):  # título numa célula unida na vertical: está na linha de cima, na mesma coluna
        if n - k >= 0:
            for i, v in rows[n - k][1].items():
                if all(i not in rows[n - j][1] for j in range(k)):
                    cells.setdefault(i, v)
    width = max(cells, default=-1) + 1
    grupo, bloco = fill(1), fill(2)
    found = {}
    for i, v in cells.items():
        t = norm(texto(v))
        campo = extra.get(t)
        if campo is None:
            ctx = grupo.get(i, "") + " | " + bloco.get(i, "")
            campo = next((c for k, c in CTX.get(t, ()) if k in ctx), None)
            if campo is None and t not in CTX:
                campo = TITULOS.get(t)
            if campo is None and t in CTX and n == 0:
                campo = TITULOS.get(t)  # ficheiro simples, sem grupos por cima: vale o nome das Instruções
        if campo is not None and campo not in found.values():
            found[i] = campo
    return found, cells


def load(path, periodo=None, entidade=None, colunas=None):
    """Lê o ficheiro. Devolve uma Leitura com .fichas, .folhas (o que reconheceu) e .problemas."""
    extra = {}
    for titulo, campo in (colunas or {}).items():
        campo = TITULOS.get(norm(campo)) if campo else ""
        if campo is None:
            raise FormatError(f"mapa de colunas: campo desconhecido para «{titulo}»")
        extra[norm(titulo)] = campo
    lei, recs, ordem, lidas_todas, por_nif = Leitura(), {}, [], [], {}
    livro = Livro(path)
    try:
        for nome, parte in livro.folhas:
            rows = list(islice(livro.linhas(parte), 20))
                # a linha de títulos é a que tem mais títulos conhecidos, nas primeiras 20
            best, where, head = {}, None, {}
            for n in range(len(rows)):
                found, cells = _titulos(rows, n, extra)
                if len(found) > len(best):
                    best, where, head = found, n, cells
            if NIF not in best.values():
                lei.folhas.append({"folha": nome, "lida": False, "motivo": "não tem uma coluna com o NIF do trabalhador" if rows else "vazia"})
                continue
            lidas = {i: c for i, c in best.items() if c}
            fora = [f"{col_name(i)} «{texto(v)[:60]}»" for i, v in sorted(head.items()) if i not in best and norm(texto(v)) not in IGNORAR]
            grupos = {c.split(L)[0] for c in lidas.values() if L in c}
            lei.folhas.append({"folha": nome, "lida": True, "linha_titulos": rows[where][0], "colunas": {col_name(i): c.replace(L, "") for i, c in sorted(lidas.items())},
                               "nao_reconhecidas": fora, "linhas": 0})
            lidas_todas.append((nome, (parte, where + 1), lidas, grupos, lei.folhas[-1]))
        # primeiro as folhas que dizem o período ou a entidade; as outras ligam-se ao trabalhador pelo NIF
        lidas_todas.sort(key=lambda x: -sum(c in ("DataReferencia", "CodigoSIOE") for c in x[2].values()) * 1000 - len(x[2]))
        for nome, (parte, salto), lidas, grupos, info in lidas_todas:
            for r, cells in islice(livro.linhas(parte), salto, None):
                row = {c: cells[i] for i, c in lidas.items() if i in cells and not (isinstance(cells[i], str) and norm(cells[i]).startswith("preencher"))}
                if not row:
                    continue
                info["linhas"] += 1
                nif = texto(row[NIF]).strip() if NIF in row else ""
                if not nif:
                    lei.problema(nome, r, "", "linha sem NIF: não foi lida")
                    continue
                vals = {}
                for c, v in row.items():
                    vals[c], err = convert(INFO[c][1], INFO[c][2], v)
                    if err and c not in PAI and INFO[c][2] != "02.C":
                        lei.problema(nome, r, c.replace(L, ""), err)
                ref, ent = vals.get("DataReferencia"), vals.get("CodigoSIOE")
                if ref is None or ent is None:
                    cand = [k for k in por_nif.get(nif, ()) if ref in (None, k[0]) and ent in (None, k[1])]
                    if len(cand) > 1:
                        lei.problema(nome, r, "", f"o NIF {nif} aparece em mais de um período ou entidade e esta linha não diz a qual pertence")
                        continue
                    ref, ent = cand[0][:2] if cand else (ref or periodo, ent or entidade)
                key = (ref, ent, nif)
                if key not in recs:
                    recs[key] = ({}, {}, {})   # ficha, origem de cada campo, o que vale para toda a proteção social
                    ordem.append(key)
                    por_nif.setdefault(nif, []).append(key)
                rec, de, da_ps = recs[key]
                for c, v in vals.items():
                    if L in c:
                        continue
                    if INFO[c][1] == "lista":  # vários motivos: um por linha, ou vários na mesma célula
                        _set(rec, c, (_get(rec, c) or []) + [x for x in v if x not in (_get(rec, c) or [])])
                        continue
                    if c in de and _get(rec, c) != v:
                        lei.problema(nome, r, c, f"valor diferente do que está em {de[c]} para o mesmo trabalhador")
                        continue
                    _set(rec, c, v)
                    de.setdefault(c, f"{nome}, linha {r}")
                for g in grupos:
                    item = {c.split(L + ".")[1]: v for c, v in vals.items() if c.startswith(g + L)}
                    if not item:
                        continue
                    if g == PS and not any(c in lidas.values() for c in (PS + L + ".RegimeAplicado", PS + L + ".NumeroIdentificacao")):
                        da_ps.update(item)  # no modelo oficial a deficiência está na folha principal: vale para o trabalhador
                        continue
                    lst = _get(rec, g)
                    if lst is None:
                        lst = []
                        _set(rec, g, lst)
                    # numa folha com vários grupos as linhas repetem-se; numa folha só de um grupo cada linha conta
                    if len(grupos) > 1 and item in lst:
                        continue
                    lst.append(item)
    finally:
        livro.close()
    for key in ordem:
        rec = recs[key][0]
        if key[0] and not _get(rec, "DataReferencia"):
            rec["DataReferencia"] = key[0]
        if key[1] and not _get(rec, "CodigoSIOE"):
            rec["CodigoSIOE"] = key[1]
        if recs[key][2]:
            itens = _get(rec, PS)
            if itens:
                for it in itens:
                    it.update(recs[key][2])
            else:
                _set(rec, PS, [dict(recs[key][2])])
        _hierarquia(lei, rec, key[2])
        lei.fichas.append(_ordenar(rec))
    return lei


def _hierarquia(lei, rec, nif):
    """Município, freguesia, carreira e categoria: a mesma descrição repete-se; decide-se pelo nível acima."""
    ref = _get(rec, "DataReferencia") or ""
    nova = bool(re.fullmatch(r"\d{2}/\d{4}", ref)) and (int(ref[3:]), int(ref[:2])) >= (2025, 10)
    for c in sorted(PAI, key=lambda c: c.count("Categoria") + c.count("Freguesia")):
        v = _get(rec, c)
        if v is None:
            continue
        tab = INFO[c][2]
        if tab == "02.C" and not nova:
            tab = "02.C_2013"
        pai = _get(rec, PAI[c])
        cod = codigo(tab, v, pai if isinstance(pai, str) else None) if isinstance(v, str) else None
        if cod is None and tab.startswith("02.C") and isinstance(v, str) and v in TAB["02.C" if tab == "02.C_2013" else "02.C_2013"]:
            cod = v  # código da outra versão da tabela: o verificador diz se é o certo para a data
        if cod is None:
            lei.problema("", "", c, f"NIF {nif}: não está na tabela {tab}, ou a descrição serve para mais de um código")
        else:
            _set(rec, c, cod)


def _ordenar(rec):
    """Campos pela ordem do contrato, como numa ficha em JSON."""
    from .model import TIPOS

    def walk(v, tipo):
        if tipo.endswith("[]") and isinstance(v, list):
            return [walk(i, tipo[:-2]) for i in v]
        if tipo in TIPOS and isinstance(v, dict):
            return {n: walk(v[n], t) for n, t in TIPOS[tipo] if n in v}
        return v
    return walk(rec, "FichaTrabalhador")


# ---------- escrever um .xlsx de exemplo (e para os testes)

def _esc(s):
    return BAD_CHARS.sub("", str(s)).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def write(path, folhas):
    """folhas: [(nome, [[valor, ...], ...])]. str, int, Decimal, bool, date ou None."""
    ct = ['<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>']
    wb, rel = [], []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, (nome, rows) in enumerate(folhas, 1):
            out = ['<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
            for r, row in enumerate(rows, 1):
                out.append(f'<row r="{r}">')
                for i, v in enumerate(row):
                    ref = f"{col_name(i)}{r}"
                    if v is None or v == "":
                        continue
                    if isinstance(v, bool):
                        out.append(f'<c r="{ref}" t="b"><v>{int(v)}</v></c>')
                    elif isinstance(v, date):
                        out.append(f'<c r="{ref}" s="1"><v>{(v - date(1899, 12, 30)).days}</v></c>')
                    elif isinstance(v, (int, Decimal)):
                        out.append(f'<c r="{ref}"><v>{format(Decimal(v), "f")}</v></c>')
                    else:
                        out.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{_esc(v)}</t></is></c>')
                out.append("</row>")
            out.append("</sheetData></worksheet>")
            z.writestr(f"xl/worksheets/sheet{n}.xml", "".join(out))
            ct.append(f'<Override PartName="/xl/worksheets/sheet{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
            wb.append(f'<sheet name="{_esc(nome)[:31]}" sheetId="{n}" r:id="rId{n}"/>')
            rel.append(f'<Relationship Id="rId{n}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{n}.xml"/>')
        k = len(folhas) + 1
        z.writestr("[Content_Types].xml", "".join(ct) + "</Types>")
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' + "".join(wb) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(rel) + f'<Relationship Id="rId{k}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", '<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="1"><font/></fonts><fills count="1"><fill/></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
                   '<cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14" applyNumberFormat="1"/></cellXfs></styleSheet>')


def _cell(campo, v, pai=None):
    """Valor como uma pessoa o escreveria no Excel: descrição em vez de código, DD/MM/AAAA, S/N."""
    _, kind, tab, _ = INFO[campo]
    if v is None:
        return None
    if kind == "c":
        d = TAB.get(tab, {}).get(v)
        d = descricao(d) if d is not None else None
        return d if d is not None and codigo(tab, d, pai) == v else v
    if kind == "lista":
        return "; ".join(_cell_code(tab, x) for x in v)
    if kind == "dia":
        return f"{v[8:10]}/{v[5:7]}/{v[:4]}"
    if kind == "mes":
        return f"{v[5:7]}/{v[:4]}"
    if kind == "bool":
        return "S" if v else "N"
    if kind == "doc":
        return "Cartão de Cidadão" if v == "CC" else v
    return v


def _cell_code(tab, v):
    d = TAB[tab].get(v)
    return descricao(d) if d is not None and codigo(tab, descricao(d)) == v else v


# (bloco, grupo, título, campo). Sem título: coluna que só remete para outra folha.
_D, _R = "DadosTrabalhador.", "Remuneracoes."
OFICIAL = [
    ("", "", "Data de referência", "DataReferencia"),
    ("Trabalhador", "Dados do trabalhador", "NIF Trabalhador", NIF), ("", "", "Nome", _D + "Nome"), ("", "", "Sexo", _D + "Sexo"),
    ("", "", "Data Nascimento", _D + "DataNascimento"), ("", "", "Nacionalidade", _D + "Nacionalidade"),
    ("", "Documento de Identificação", "Tipo de Documento", _D + "TipoDocumentoIdentificacao"), ("", "", "Nº do Documento", _D + "NumeroDocumentoIdentificacao"),
    ("", "Morada", "Distrito ou Ilha", _D + "Morada.Distrito"), ("", "", "Município", _D + "Morada.Municipio"), ("", "", "Freguesia", _D + "Morada.Freguesia"),
    ("", "Habilitações literárias", None, "A"), ("", "Proteção Social", None, "B"),
    ("", "Incapacidade por motivo de deficiência ou doença crónica", "Pessoa com deficiência ou doença crónica", PS + L + ".DeficienciaDoencaCronica"),
    ("", "", "Grau de incapacidade", PS + L + ".GrauIncapacidade"),
    ("", "Antiguidade/tempo de serviço", "Antiguidade na AP / Tempo de serviço: Anos", _D + "Seniority.Anos"),
    ("", "", "Antiguidade na AP / Tempo de serviço: Meses", _D + "Seniority.Meses"),
    ("", "", "Antiguidade na AP / Tempo de serviço: Data de atualização da antiguidade na AP", _D + "Seniority.DataAtualizacao"),
    ("Entidade de Origem", "Dados Gerais", "Código SIOE entidade origem", _O + "CodigoSIOE"),
    ("", "Alteração da entidade de origem", "Data de fim na entidade de origem anterior", _O + "DataFimEntidadeOrigemAnterior"), ("", "", "Motivo de alteração da entidade de origem", _O + "MotivoAlteracao"),
    ("", "Situação na origem", "Data de Início da situação", _O + "SituacaoEntidadeOrigem.DataInicioSituacao"), ("", "", "Situação na profissão", _O + "SituacaoEntidadeOrigem.SituacaoProfissao"),
    ("", "", "Tipo de contrato / modalidade de vínculo", _O + "SituacaoEntidadeOrigem.TipoContrato"),
    ("", "Categoria profissional", "Data de início categoria profissional", _O + "CategoriaProfissionalOrigem.DataInicio"), ("", "", "Tipo Cargo/Carreira", _O + "CategoriaProfissionalOrigem.Cargo"),
    ("", "", "Cargo/Carreira", _O + "CategoriaProfissionalOrigem.Carreira"), ("", "", "Categoria profissional", _O + "CategoriaProfissionalOrigem.Categoria"),
    ("", "", "Remuneração base categoria", _O + "CategoriaProfissionalOrigem.RemuneracaoBaseCategoria"),
    ("", "Antiguidade na Carreira", "Anos", _O + "AntiguidadeCarreiraOrigem.Anos"), ("", "", "Meses", _O + "AntiguidadeCarreiraOrigem.Meses"),
    ("", "", "Data de atualização da antiguidade", _O + "AntiguidadeCarreiraOrigem.DataAtualizacao"),
    ("Entidade de exercício de funções", "Dados Gerais", "Código SIOE", _X + "CodigoSIOE"), ("", "", "Código SIOE Unidade Local", _X + "CodigoSIOEUnidadeLocal"),
    ("", "Entrada na entidade", "Data de entrada na entidade de exercício de funções", _X + "DataEntrada"), ("", "", "Motivo de entrada na entidade de exercício de funções", _X + "MotivoEntrada"),
    ("", "", "Código SIOE Entidade de exercício de funções anterior", _X + "EntidadeExercicioFuncoesAnterior"),
    ("", "Mudança de situação", "Data mudança de situação", _X + "DataMudancaSituacao"), ("", "", "Tipo de mudança de situação", _X + "TipoMudancaSituacao"),
    ("", "Tipo de vínculo", "Data início vínculo", _X + "DataInicioContrato"), ("", "", "Tipo de contrato / modalidade de vínculo de exercício de funções", _X + "TipoContrato"),
    ("", "Situação profissional", "Instrumento de regulamentação coletiva de trabalho (IRCT)", _X + "SituacaoProfissionalExercicioFuncoes.IRCT"),
    ("", "", "Aplicabilidade do IRCT", _X + "SituacaoProfissionalExercicioFuncoes.AplicabilidadeIRCT"), ("", "", "Profissão (CPP)", _X + "SituacaoProfissionalExercicioFuncoes.ProfissaoCPP"),
    ("", "", "Regime de teletrabalho", _X + "SituacaoProfissionalExercicioFuncoes.RegimeTeletrabalho"),
    ("", "Categoria profissional", "Data de Início", _X + "CategoriaProfissionalExercicioFuncoes.DataInicio"), ("", "", "Tipo de Cargo/carreira", _X + "CategoriaProfissionalExercicioFuncoes.Cargo"),
    ("", "", "Cargo/Carreira", _X + "CategoriaProfissionalExercicioFuncoes.Carreira"), ("", "", "Categoria profissional", _X + "CategoriaProfissionalExercicioFuncoes.Categoria"),
    ("Remunerações e horas", "Entidade Pagadora", "Código SIOE", "CodigoSIOE"),
    ("", "Posicionamento Remuneratório", "Data da última promoção e/ou alteração do posicionamento remuneratório", _R + "PosicionamentoRemuneratorio.DataUltimaAlteracaoRemuneracao"),
    ("", "", "Ano a que se refere a última avaliação", _R + "PosicionamentoRemuneratorio.AnoUltimaAvaliacao"),
    ("", "", "Alteração do posicionamento remuneratório depende de regime que utiliza pontos", _R + "PosicionamentoRemuneratorio.RegimePontos"),
    ("", "", "N.º de pontos desde a última progressão/promoção até à avaliação do ano de referência, inclusive, se aplicável", _R + "PosicionamentoRemuneratorio.NumeroPontosAvaliacao"),
    ("", "Regime de duração do trabalho", "Regime de duração do trabalho", _R + "RegimeDuracaoTrabalho.Regime"), ("", "", "Período normal de trabalho semanal (PNT)", _R + "RegimeDuracaoTrabalho.PeriodoNormalTrabalhoSemanal"),
    ("", "", "Duração do tempo de trabalho", _R + "RegimeDuracaoTrabalho.DuracaoTempoTrabalho"), ("", "", "Organização do Tempo de Trabalho", _R + "RegimeDuracaoTrabalho.OrganizacaoTempoTrabalho"),
    ("", "Remuneração base", "Nível remuneratório (TRU)", _R + "RemuneracaoMesReferencia.NivelRemuneratorio"), ("", "", "Posição", _R + "RemuneracaoMesReferencia.Posicao"),
    ("", "", "Escalão", _R + "RemuneracaoMesReferencia.Escalao"), ("", "", "Índice", _R + "RemuneracaoMesReferencia.Indice"),
    ("", "", "Remuneração base Devida (RBd)", _R + "RemuneracaoMesReferencia.RemuneracaoBaseDevida"), ("", "", "Remuneração base efetivamente paga (RBp)", _R + "RemuneracaoMesReferencia.RemuneracaoBaseEfetivamentePaga"),
    ("", "", "Motivo pelo qual a remuneração paga é inferior à devida", "D"),
    ("", "Horas no mês de referência", "Nº de horas normais remuneradas", _R + "RemuneracaoMesReferencia.NumeroHorasNormaisRemuneradas"), ("", "", "Nº de horas efetivamente trabalhadas", _R + "RemuneracaoMesReferencia.NumeroHorasEfetivamenteTrabalhadas"),
    ("", "Trabalho suplementar", "Remuneração referente às horas suplementares", _R + "RemuneracaoMesReferencia.RemuneracaoHorasSuplementares"), ("", "", "Nº de horas suplementares", _R + "RemuneracaoMesReferencia.NumeroHorasSuplementares"),
    ("", "Suplementos e outros abonos", None, "C"),
    ("", "Entidade pagadora", "Entidade pagadora anterior (se aplicável)", None), ("", "", "Data de entrada", _D + "DataEntrada"), ("", "", "Motivo de entrada na entidade", _D + "MotivoEntrada"),
]
FOLHAS = [("A", "Qualificações", _D + "HabilitacoesLiterarias", [("Grau de habilitação", "GrauHabilitacao"), ("Grupo área temática", "GrupoAreaTematicaHabilitacao"), ("Data de obtenção", "DataObtencao")]),
          ("B", "Proteção Social", PS, [("Regime de reforma/proteção social aplicado", "RegimeAplicado"), ("Nº Identificação", "NumeroIdentificacao")]),
          ("C", "Suplementos e outros abonos", _R + "RemuneracaoMesReferencia.Suplementos", [("Tipo de Suplemento/abono", "TipoSuplemento"), ("Caráter Regular", "CaracterRegular"), ("Valor do Suplemento/abono", "Valor")])]
VERSAO_MODELO = "V20260313"


def example(path, fichas):
    """Escreve as fichas com a disposição do modelo oficial, tal como aparece no tutorial em vídeo da DGAEP.

    É uma reconstrução: mesmas folhas, mesmas três linhas de títulos, mesmas colunas A a BU. Não é o ficheiro oficial.
    """
    main = [[b or None for b, _, _, _ in OFICIAL], [g or None for _, g, _, _ in OFICIAL], [t for _, _, t, _ in OFICIAL]]
    outras = {nome: [[titulo], [], ["NIF Trabalhador"] + [t for t, _ in cols]] for nome, titulo, _, cols in FOLHAS}
    motivos = [["Motivo pelo qual a remuneração paga é inferior à devida"], [], ["NIF Trabalhador", "Motivo"]]
    for f in fichas:
        row, ps = [], (_get(f, PS) or [{}])[0]
        mot = _get(f, _R + "RemuneracaoMesReferencia.MotivoRemuneracaoInferior") or []
        for _, _, titulo, campo in OFICIAL:
            if campo in ("A", "B", "C"):
                row.append(f"Preencher na folha {campo}")
            elif campo == "D":
                row.append("Preencher na folha D" if mot else None)
            elif campo is None:
                row.append(None)
            elif campo.startswith(PS + L):
                row.append(_cell(campo, ps.get(campo.split(L + ".")[1])))
            elif campo == "DataReferencia":
                ref = _get(f, campo)
                row.append(date(int(ref[3:]), int(ref[:2]), 1) if isinstance(ref, str) and re.fullmatch(r"\d{2}/\d{4}", ref) else ref)
            else:
                row.append(_cell(campo, _get(f, campo), _get(f, PAI[campo]) if campo in PAI else None))
        main.append(row)
        for nome, _, grupo, cols in FOLHAS:
            for item in _get(f, grupo) or []:
                outras[nome].append([_get(f, NIF)] + [_cell(grupo + L + "." + k, item.get(k)) for _, k in cols])
        for m in mot:
            motivos.append([_get(f, NIF), _cell_code("61", m)])
    write(path, [("Fichas de trabalhador", main)] + [(n, outras[n]) for n, _, _, _ in FOLHAS] + [("D", motivos), ("Version", [[], ["VERSION"], [], [VERSAO_MODELO]])])
