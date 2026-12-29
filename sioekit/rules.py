"""Verificador: cada regra aponta para o documento oficial e a página de onde vem.

Gravidade
  M  a ficha nem chega a ser criada (campos mínimos, FAQ 2.47)
  E  a ficha seria criada mas ficaria no estado Provisório
  A  aviso: confirmar antes de enviar
"""
import calendar
import json
import re
from datetime import date
from decimal import Decimal

from .model import DATA, TIPOS, BAD_CHARS, empty, get

_T = json.loads((DATA / "tables.json").read_text("utf-8"))
TAB, TAB_VERSAO = _T["tabelas"], _T["versao"]

MAN = "Documentação WebServices v2.1"
INS = "Instruções de preenchimento V5"
FAQ = "FAQ Trabalhadores nov. 2026"
KIT = "Decisão do kit"

R = {}


def rule(rid, sev, src, text):
    assert rid not in R
    R[rid] = (sev, src, text)


rule("G01", "E", f"{KIT}: a DGAEP não publica a reação a campos desconhecidos", "Campo que não existe na documentação; pode ser ignorado sem aviso")
rule("G02", "E", f"{MAN} pp. 24-37", "Tipo de valor errado (texto, número, sim/não)")
rule("G03", "M", f"{KIT}: XML 1.0", "Carácter invisível que o XML não permite")
rule("M01", "M", f"{FAQ} 2.47 (p. 23-24); {MAN} pp. 25-26", "Falta um campo mínimo")
rule("M02", "M", f"{MAN} p. 25", "Data de referência deve ser MM/AAAA")
rule("M03", "M", f"{FAQ} 8.2 (p. 49)", "NIF: 9 dígitos, ou sigla do país seguida do número")
rule("M04", "A", f"{KIT}: regra geral do NIF", "O dígito de controlo do NIF não confere")
rule("M05", "M", f"{MAN} p. 26", "Nome: 3 a 100 caracteres, só letras, números e espaços")
rule("M06", "M", "Tabela 28", "Código de sexo não existe na tabela")
rule("M07", "M", f"{MAN} p. 27", "Data de nascimento deve ser AAAA-MM")
rule("M08", "M", f"{INS} p. 3", "Idade na data de referência deve estar entre 14 e 99 anos")
rule("M09", "M", "Tabela 04", "País não existe na tabela")
rule("M10", "M", f"{MAN} p. 27; {INS} p. 3", "Nacionalidade portuguesa obriga a documento CC")
rule("M11", "M", f"{INS} p. 3", "Número de CC deve ter 8 dígitos")
rule("M12", "M", f"{MAN} p. 27", "Número de documento: máximo 50 caracteres")
rule("M13", "A", f"{MAN} p. 27", "Só o código CC está documentado; confirmar o código do documento com a DGAEP")
rule("M14", "M", f"{MAN} p. 27", "Data de entrada inválida ou anterior ao nascimento")
rule("M15", "M", f"{INS} p. 3", "Data de entrada posterior ao período de referência")
rule("M16", "A", f"{INS} p. 3", "Trabalhador novo com entrada fora do período; só é aceite no primeiro carregamento")
rule("M17", "M", "Tabela 62", "Motivo de entrada não existe na tabela")
rule("M18", "M", f"{MAN} p. 26", "Código SIOE deve ter só dígitos")
rule("M19", "M", f"{MAN} p. 32; {INS} p. 9", "A unidade local não pertence à entidade de exercício de funções")
rule("M20", "M", f"{MAN} p. 29", "A entidade de origem não está ativa no período")
rule("D01", "E", f"{MAN} pp. 27-28", "Falta um campo obrigatório dos dados do trabalhador")
rule("D02", "E", "Tabela 02.A", "Distrito não existe na tabela (6 dígitos)")
rule("D03", "E", f"{MAN} p. 27; Tabela 02.B", "Município não existe ou não pertence ao distrito")
rule("D04", "E", f"{MAN} p. 27; Tabela 02.C", "Freguesia não existe ou não pertence ao município, na versão da tabela para este período")
rule("D05", "E", "Tabela 49", "Grau de habilitação não existe na tabela")
rule("D06", "E", f"{INS} p. 5; {FAQ} 2.45 (p. 23)", "A área temática só se preenche a partir do grau 6")
rule("D07", "A", f"{INS} p. 5; {FAQ} 2.14 (p. 14)", "Grau 6 ou superior sem área temática")
rule("D08", "E", "Tabela 50, nível 3", "Área temática não existe na tabela (usar nível 3)")
rule("D09", "E", f"{INS} p. 5", "Data de obtenção inválida ou posterior ao período")
rule("D10", "E", "Tabela 52", "Regime de reforma não existe na tabela")
rule("D11", "E", f"{INS} p. 5", "CGA e Segurança Social obrigam ao número de identificação")
rule("D12", "E", f"{MAN} p. 28", "Grau de incapacidade de 1 a 100, obrigatório se houver deficiência ou doença crónica")
rule("D13", "E", f"{INS} p. 5", "Grau de incapacidade só se preenche quando a resposta anterior é sim")
rule("D14", "E", f"{MAN} pp. 29 e 32", "Antiguidade: anos 0 a 70, meses 0 a 11, com data de atualização")
rule("D15", "E", f"{MAN} p. 29; {FAQ} 2.4 (p. 11)", "Data de atualização da antiguidade passa 180 dias da anterior")
rule("D16", "E", f"{INS} pp. 5-6 e 8", "Antiguidade obrigatória em entidades não empresariais")
rule("D17", "E", f"{INS} pp. 5-6 e 8", "Antiguidade não se preenche para quem não é trabalhador por conta de outrem")
rule("O01", "E", f"{INS} p. 7", "Falta um campo obrigatório da entidade de origem")
rule("O02", "E", f"{MAN} p. 31", "Data de início da situação inválida ou posterior ao período")
rule("O03", "E", "Tabela 53", "Situação na profissão não existe na tabela")
rule("O04", "E", f"{MAN} p. 31", "Trabalhador por conta de outrem obriga ao tipo de contrato na origem")
rule("O05", "E", "Tabela 51", "Tipo de contrato não existe na tabela")
rule("O06", "E", f"{MAN} p. 32", "Data de início na categoria inválida, anterior à situação ou posterior ao período")
rule("O07", "E", f"{MAN} pp. 32 e 34; Tabela 43", "Cargo, carreira e categoria não encaixam entre si na tabela 43")
rule("O08", "E", f"{MAN} p. 32; {INS} p. 8", "Contrato sem termo obriga à remuneração base da categoria")
rule("O09", "E", f"{MAN} p. 30", "Data de fim na origem anterior deve ser anterior ao início na nova")
rule("O10", "E", "Tabela 63", "Motivo de alteração da origem não existe na tabela")
rule("O11", "A", f"{INS} p. 7", "Data de fim e motivo de alteração da origem andam juntos")
rule("X01", "E", f"{MAN} pp. 32-34", "Falta um campo obrigatório do exercício de funções")
rule("X02", "E", f"{MAN} p. 33; {INS} p. 9", "Data de entrada em funções inválida, antes dos 14 anos ou posterior ao período")
rule("X03", "E", "Tabela 62", "Motivo de entrada em funções não existe na tabela")
rule("X04", "E", f"{MAN} p. 33", "Data de mudança de situação inválida ou anterior à entrada")
rule("X05", "E", "Tabela 42", "Tipo de mudança de situação não existe na tabela")
rule("X06", "A", f"{INS} pp. 9-10", "Data e tipo de mudança de situação andam juntos")
rule("X07", "E", f"{MAN} p. 33", "Trabalhador por conta de outrem obriga ao tipo de contrato e à categoria em funções")
rule("X08", "E", f"{FAQ} 2.9 a 2.11 (p. 13)", "Bolseiros, estagiários e emprego-inserção não preenchem contrato, IRCT nem categoria em funções")
rule("X09", "E", f"{MAN} p. 33", "Data de início do contrato inválida ou anterior à entrada em funções")
rule("X10", "E", "Tabelas 56 e 57", "IRCT ou aplicabilidade não existe na tabela")
rule("X11", "E", "Tabela 54, nível 5", "Profissão CPP não existe na tabela (usar nível 5)")
rule("X12", "E", "Tabela 55", "Regime de teletrabalho não existe na tabela")
rule("X13", "E", f"{MAN} p. 34", "Data de início na categoria em funções inválida ou anterior ao contrato")
rule("X14", "A", f"{INS} p. 10 (a {MAN} p. 34 diz que é facultativa)", "Categoria em funções em falta: os dois documentos não concordam")
rule("P01", "E", f"{MAN} pp. 35-37", "Falta um campo obrigatório das remunerações")
rule("P02", "E", f"{MAN} p. 35", "Contrato sem termo obriga ao posicionamento remuneratório")
rule("P03", "A", f"{INS} p. 11 (a {MAN} p. 35 só o exige sem termo)", "Posicionamento remuneratório incompleto: os dois documentos não concordam")
rule("P04", "E", f"{MAN} p. 35", "Data da última alteração deve ser MM/AAAA e não posterior ao período")
rule("P05", "E", f"{MAN} p. 35", "Regime de pontos obriga ao ano da avaliação, à data e aos pontos")
rule("P06", "E", f"{MAN} p. 35", "Ano da avaliação inválido ou posterior ao período")
rule("P07", "E", f"{MAN} p. 35", "Pontos de 0 a 30, em passos de 0,5")
rule("P08", "E", "Tabelas 58, 59 e 60", "Regime, duração ou organização do tempo de trabalho não existe na tabela")
rule("P09", "E", f"{MAN} p. 36", "Período normal semanal: 0 ou mais, em passos de 0,5")
rule("P10", "A", f"{MAN} p. 36", "Período normal semanal acima de 42 horas")
rule("P11", "E", f"{INS} p. 12", "Usar Nível e Posição, ou Escalão e Índice, nunca os dois pares")
rule("P12", "E", f"{MAN} p. 36", "Nível, posição, escalão e índice: máximo 5 caracteres")
rule("P13", "A", f"{INS} p. 12 (o exemplo da {MAN} p. 36 é A001)", "Nível remuneratório deve ser só o número")
rule("P14", "E", f"{FAQ} 3.3 (p. 27)", "Não há valores negativos")
rule("P15", "E", f"{INS} pp. 12-13", "Valores em euros têm no máximo 2 casas decimais")
rule("P16", "E", f"{MAN} p. 36", "A remuneração paga não pode ser superior à devida")
rule("P17", "E", f"{MAN} p. 36; Tabela 61", "Pago menos do que o devido: indicar 1 a 3 motivos da tabela 61")
rule("P18", "A", f"{INS} p. 13", "Há motivo de redução mas o pago é igual ao devido")
rule("P19", "E", f"{MAN} p. 37", "Horas normais: mais de 0 se houve pagamento, 0 se não houve")
rule("P20", "E", f"{MAN} p. 37", "Horas até 999, em passos de 0,5")
rule("P21", "A", f"{FAQ} 4.33 (p. 38)", "Horas normais acima de período semanal / 5 x 30")
rule("P22", "E", f"{MAN} p. 37; {FAQ} 2.23 (p. 16)", "É obrigatório pelo menos um suplemento; sem nenhum, usar 5001 com valor zero")
rule("P23", "E", "Tabela 45", "Tipo de suplemento não existe na tabela")
rule("P24", "E", f"{FAQ} 4.29 (p. 36)", "O código 5089 não se usa na ficha do trabalhador")
rule("P25", "A", f"{INS} p. 13", "Só o subsídio de refeição (5001) se regista com valor zero")
rule("P26", "E", f"{MAN} p. 37; {FAQ} 4.31 (p. 37)", "Valor e número de horas suplementares têm de vir os dois, acima de zero")
rule("P27", "A", f"{FAQ} 4.30 (p. 37)", "Horas trabalhadas inferiores às horas suplementares que deviam incluir")
rule("S01", "M", f"{MAN} pp. 40-41; {INS} p. 14", "Falta um campo obrigatório da saída")
rule("S02", "M", f"{INS} p. 14", "Data de saída fora do período de referência")
rule("S03", "M", "Tabela 65", "Motivo ou submotivo de saída não existe, ou não pertence um ao outro")
rule("S04", "E", f"{INS} p. 14", "Entidade de destino só se preenche em saídas sem cessação do contrato")
rule("S05", "E", f"{INS} p. 14", "Entrada no destino deve ser posterior à saída")

MINIMOS = ["DadosTrabalhador.Nif", "DadosTrabalhador.Nome", "DadosTrabalhador.Sexo", "DadosTrabalhador.DataNascimento",
           "DadosTrabalhador.Nacionalidade", "DadosTrabalhador.TipoDocumentoIdentificacao",
           "DadosTrabalhador.NumeroDocumentoIdentificacao", "DadosTrabalhador.DataEntrada", "DadosTrabalhador.MotivoEntrada",
           "EntidadeOrigem.CodigoSIOE", "ExercicioFuncoes.CodigoSIOE", "ExercicioFuncoes.CodigoSIOEUnidadeLocal",
           "CodigoSIOE", "DataReferencia"]
# A documentação não diz que códigos da tabela 51 contam como "sem termo". Leitura do kit, a confirmar com a DGAEP.
SEM_TERMO = {"5", "9", "10"}
CONTA_OUTREM = "1"
SIMPLIFICADOS = {"2", "3", "4"}
DIAS_TRABALHO_SEMANA = 5


def pdate(s):
    if not isinstance(s, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s):
        return None
    try:
        return date(int(s[:4]), int(s[5:7]), int(s[8:]))
    except ValueError:
        return None


def pmonth(s, ref=False):
    """AAAA-MM, ou MM/AAAA quando ref=True. Devolve (ano, mês)."""
    if not isinstance(s, str):
        return None
    m = re.fullmatch(r"([0-9]{2})/([0-9]{4})", s) if ref else re.fullmatch(r"([0-9]{4})-([0-9]{2})", s)
    if not m:
        return None
    a, b = m.groups()
    y, mo = (int(b), int(a)) if ref else (int(a), int(b))
    return (y, mo) if 1 <= mo <= 12 and y >= 1900 else None


def month_end(ym):
    return date(ym[0], ym[1], calendar.monthrange(*ym)[1])


def nif_ok(n):
    s = sum(int(c) * w for c, w in zip(n, range(9, 1, -1))) % 11
    return int(n[8]) == (0 if s < 2 else 11 - s)


def is_num(v):
    return isinstance(v, (int, Decimal)) and not isinstance(v, bool)


def half(v):
    return Decimal(v) * 2 == int(Decimal(v) * 2)


class Entidades:
    """O que se sabe sobre as entidades. Sem isto, as regras M19, M20 e D16 não se conseguem verificar."""

    def __init__(self, d=None):
        self.d = d or {}

    def unidades(self, cod):
        return self.d.get(cod, {}).get("unidades_locais")

    def ativa(self, cod):
        return self.d.get(cod, {}).get("ativa")

    def empresarial(self, cod):
        return self.d.get(cod, {}).get("empresarial")


class Result:
    def __init__(self):
        self.achados, self.por_verificar = [], []

    def add(self, rid, path):
        if (rid, path) not in self.achados:
            self.achados.append((rid, path))

    def sev(self, s):
        return [a for a in self.achados if R[a[0]][0] == s]

    @property
    def criavel(self):
        return not self.sev("M")

    @property
    def completa(self):
        return self.criavel and not self.sev("E")

    def ids(self):
        return {a[0] for a in self.achados}


def clean(v):
    """Retira o que está vazio. Zero e false ficam."""
    if isinstance(v, dict):
        v = {k: clean(x) for k, x in v.items()}
        return {k: x for k, x in v.items() if not empty(x)}
    if isinstance(v, list):
        return [x for x in map(clean, v) if not empty(x)]
    return v


def _types(res, v, tipo, path):
    if empty(v):
        return
    if tipo.endswith("[]"):
        if not isinstance(v, list):
            return res.add("G02", path)
        for i, x in enumerate(v):
            _types(res, x, tipo[:-2], f"{path}[{i + 1}]")
    elif tipo in TIPOS:
        if not isinstance(v, dict):
            return res.add("G02", path or tipo)
        campos = dict(TIPOS[tipo])
        for k, x in v.items():
            p = f"{path}.{k}" if path else k
            if k not in campos:
                res.add("G01", p)
            else:
                _types(res, x, campos[k], p)
    else:
        ok = {"string": isinstance(v, str), "bool": isinstance(v, bool), "decimal": is_num(v),
              "int": isinstance(v, int) and not isinstance(v, bool)}[tipo]
        if not ok:
            res.add("G02", path)
        elif isinstance(v, str) and BAD_CHARS.search(v):
            res.add("G03", path)


def _tab(res, v, tab, rid, path):
    if v is not None and v not in TAB[tab]:
        res.add(rid, path)
        return False
    return v is not None


def _hier(res, cat, base):
    cargo, carr, categ = (get(cat, k) for k in ("Cargo", "Carreira", "Categoria"))
    if cargo and cargo not in TAB["43.A"]:
        res.add("O07", f"{base}.Cargo")
    if carr and (carr not in TAB["43.B"] or TAB["43.B"][carr][0] != cargo):
        res.add("O07", f"{base}.Carreira")
    if categ and (categ not in TAB["43"] or TAB["43"][categ][0] != carr):
        res.add("O07", f"{base}.Categoria")


def _antig(res, a, path, fim, antes):
    d = pdate(get(a, "DataAtualizacao"))
    anos, meses = a.get("Anos"), a.get("Meses")
    if not d or d > fim or (anos is not None and not 0 <= anos <= 70) or (meses is not None and not 0 <= meses <= 11):
        res.add("D14", path)
    p = pdate(get(antes, "DataAtualizacao")) if antes else None
    if d and p and (d - p).days > 180:
        res.add("D15", f"{path}.DataAtualizacao")


def check(rec, entidades=None, anterior=None, novo=None):
    """anterior: ficha do mesmo trabalhador no período anterior. novo: True se não existia no período anterior."""
    res, ent = Result(), entidades or Entidades()
    if not isinstance(rec, dict):
        res.add("G02", "ficha")
        return res
    rec, anterior = clean(rec), clean(anterior)
    _types(res, rec, "FichaTrabalhador", "")
    for p in MINIMOS:
        if get(rec, p) is None:
            res.add("M01", p)
    if "G02" in res.ids():
        return res  # com tipos errados as regras seguintes não fazem sentido
    g = lambda p: get(rec, p)
    ref = pmonth(g("DataReferencia"), ref=True)
    if g("DataReferencia") and not ref:
        res.add("M02", "DataReferencia")
    if not ref:
        res.por_verificar.append("todas as regras que dependem da data de referência")
        return res
    fim, ini = month_end(ref), date(ref[0], ref[1], 1)
    T, O, X, P = "DadosTrabalhador", "EntidadeOrigem", "ExercicioFuncoes", "Remuneracoes"

    # campos mínimos
    nif = g(f"{T}.Nif")
    if nif:
        if re.fullmatch(r"[0-9]{9}", nif):
            if not nif_ok(nif):
                res.add("M04", f"{T}.Nif")
        elif not (re.fullmatch(r"[A-Z]{2}[0-9A-Za-z]{4,20}", nif) and nif[:2] in TAB["04"] and nif[:2] != "PT"):
            res.add("M03", f"{T}.Nif")
    nome = g(f"{T}.Nome")
    if nome and (not 3 <= len(nome) <= 100 or not all(c.isalnum() or c == " " for c in nome) or nome != " ".join(nome.split())):
        res.add("M05", f"{T}.Nome")
    _tab(res, g(f"{T}.Sexo"), "28", "M06", f"{T}.Sexo")
    nasc = pmonth(g(f"{T}.DataNascimento"))
    if g(f"{T}.DataNascimento") and not nasc:
        res.add("M07", f"{T}.DataNascimento")
    if nasc and not 14 * 12 <= (ref[0] - nasc[0]) * 12 + ref[1] - nasc[1] < 100 * 12:
        res.add("M08", f"{T}.DataNascimento")
    nac, doc, num = g(f"{T}.Nacionalidade"), g(f"{T}.TipoDocumentoIdentificacao"), g(f"{T}.NumeroDocumentoIdentificacao")
    _tab(res, nac, "04", "M09", f"{T}.Nacionalidade")
    if doc and doc != "CC":
        res.add("M10" if nac == "PT" else "M13", f"{T}.TipoDocumentoIdentificacao")
    if num and doc == "CC" and not re.fullmatch(r"[0-9]{8}", num):
        res.add("M11", f"{T}.NumeroDocumentoIdentificacao")
    elif num and len(num) > 50:
        res.add("M12", f"{T}.NumeroDocumentoIdentificacao")
    ent_t = pdate(g(f"{T}.DataEntrada"))
    if g(f"{T}.DataEntrada") and (not ent_t or (nasc and (ent_t.year, ent_t.month) < nasc)):
        res.add("M14", f"{T}.DataEntrada")
    elif ent_t and ent_t > fim:
        res.add("M15", f"{T}.DataEntrada")
    elif ent_t and novo and ent_t < ini:
        res.add("M16", f"{T}.DataEntrada")
    _tab(res, g(f"{T}.MotivoEntrada"), "62", "M17", f"{T}.MotivoEntrada")
    for p in ("CodigoSIOE", f"{O}.CodigoSIOE", f"{X}.CodigoSIOE", f"{X}.CodigoSIOEUnidadeLocal", f"{X}.EntidadeExercicioFuncoesAnterior"):
        if g(p) and not re.fullmatch(r"[0-9]+", g(p)):
            res.add("M18", p)
    uls = ent.unidades(g(f"{X}.CodigoSIOE"))
    if uls is None:
        res.por_verificar.append("M19: não foi dada a lista de unidades locais da entidade")
    elif g(f"{X}.CodigoSIOEUnidadeLocal") and g(f"{X}.CodigoSIOEUnidadeLocal") not in uls:
        res.add("M19", f"{X}.CodigoSIOEUnidadeLocal")
    ativa = ent.ativa(g(f"{O}.CodigoSIOE"))
    if ativa is None:
        res.por_verificar.append("M20: não se sabe se a entidade de origem está ativa")
    elif not ativa:
        res.add("M20", f"{O}.CodigoSIOE")

    # dados do trabalhador
    for k in ("Distrito", "Municipio", "Freguesia"):
        if not g(f"{T}.Morada.{k}"):
            res.add("D01", f"{T}.Morada.{k}")
    dis, mun, fre = (g(f"{T}.Morada.{k}") for k in ("Distrito", "Municipio", "Freguesia"))
    _tab(res, dis, "02.A", "D02", f"{T}.Morada.Distrito")
    if mun and (mun not in TAB["02.B"] or (dis and mun[:2] != dis[:2])):
        res.add("D03", f"{T}.Morada.Municipio")
    tf = "02.C" if ref >= (2025, 10) else "02.C_2013"
    if fre and ((fre not in TAB[tf] and fre != "000000") or (mun and fre[:4] != mun[:4])):
        res.add("D04", f"{T}.Morada.Freguesia")
    habs = g(f"{T}.HabilitacoesLiterarias") or []
    if not habs:
        res.add("D01", f"{T}.HabilitacoesLiterarias")
    for i, h in enumerate(habs, 1):
        p = f"{T}.HabilitacoesLiterarias[{i}]"
        grau, area, dt = get(h, "GrauHabilitacao"), get(h, "GrupoAreaTematicaHabilitacao"), get(h, "DataObtencao")
        for k, v in (("GrauHabilitacao", grau), ("DataObtencao", dt)):
            if not v:
                res.add("D01", f"{p}.{k}")
        if _tab(res, grau, "49", "D05", f"{p}.GrauHabilitacao"):
            if area and int(grau) < 6:
                res.add("D06", f"{p}.GrupoAreaTematicaHabilitacao")
            if not area and int(grau) >= 6:
                res.add("D07", f"{p}.GrupoAreaTematicaHabilitacao")
        _tab(res, area, "50", "D08", f"{p}.GrupoAreaTematicaHabilitacao")
        m = pmonth(dt)
        if dt and (not m or m > ref or (nasc and m < nasc)):
            res.add("D09", f"{p}.DataObtencao")
    prot = g(f"{T}.ProtecaoSocial") or []
    if not prot:
        res.add("D01", f"{T}.ProtecaoSocial")
    for i, s in enumerate(prot, 1):
        p = f"{T}.ProtecaoSocial[{i}]"
        reg, de, gi = get(s, "RegimeAplicado"), s.get("DeficienciaDoencaCronica"), s.get("GrauIncapacidade")
        if not reg:
            res.add("D01", f"{p}.RegimeAplicado")
        if de is None:
            res.add("D01", f"{p}.DeficienciaDoencaCronica")
        _tab(res, reg, "52", "D10", f"{p}.RegimeAplicado")
        if reg in ("1", "2") and not get(s, "NumeroIdentificacao"):
            res.add("D11", f"{p}.NumeroIdentificacao")
        if de is True and (gi is None or not 1 <= gi <= 100):
            res.add("D12", f"{p}.GrauIncapacidade")
        if de is False and gi is not None:
            res.add("D13", f"{p}.GrauIncapacidade")

    # entidade de origem
    sit = g(f"{O}.SituacaoEntidadeOrigem.SituacaoProfissao")
    tc_o = g(f"{O}.SituacaoEntidadeOrigem.TipoContrato")
    ds = g(f"{O}.SituacaoEntidadeOrigem.DataInicioSituacao")
    co = sit == CONTA_OUTREM
    for k, v in (("SituacaoProfissao", sit), ("DataInicioSituacao", ds)):
        if not v:
            res.add("O01", f"{O}.SituacaoEntidadeOrigem.{k}")
    dsd = pdate(ds)
    if ds and (not dsd or dsd > fim):
        res.add("O02", f"{O}.SituacaoEntidadeOrigem.DataInicioSituacao")
    _tab(res, sit, "53", "O03", f"{O}.SituacaoEntidadeOrigem.SituacaoProfissao")
    if co and not tc_o:
        res.add("O04", f"{O}.SituacaoEntidadeOrigem.TipoContrato")
    _tab(res, tc_o, "51", "O05", f"{O}.SituacaoEntidadeOrigem.TipoContrato")
    cat = g(f"{O}.CategoriaProfissionalOrigem") or {}
    if co:
        for k in ("DataInicio", "Cargo", "Carreira", "Categoria"):
            if not get(cat, k):
                res.add("O01", f"{O}.CategoriaProfissionalOrigem.{k}")
    dc = pdate(get(cat, "DataInicio"))
    if get(cat, "DataInicio") and (not dc or dc > fim or (dsd and dc < dsd)):
        res.add("O06", f"{O}.CategoriaProfissionalOrigem.DataInicio")
    _hier(res, cat, f"{O}.CategoriaProfissionalOrigem")
    if co and tc_o in SEM_TERMO and cat.get("RemuneracaoBaseCategoria") is None:
        res.add("O08", f"{O}.CategoriaProfissionalOrigem.RemuneracaoBaseCategoria")
    df, ma = g(f"{O}.DataFimEntidadeOrigemAnterior"), g(f"{O}.MotivoAlteracao")
    dfd = pdate(df)
    if df and (not dfd or (dsd and dfd >= dsd)):
        res.add("O09", f"{O}.DataFimEntidadeOrigemAnterior")
    _tab(res, ma, "63", "O10", f"{O}.MotivoAlteracao")
    if bool(df) != bool(ma):
        res.add("O11", f"{O}.MotivoAlteracao")
    emp = ent.empresarial(g(f"{O}.CodigoSIOE"))
    if emp is None:
        res.por_verificar.append("D16: não se sabe se a entidade de origem é empresarial")
    for p in (f"{T}.Seniority", f"{O}.AntiguidadeCarreiraOrigem"):
        a = g(p)
        if a:
            if sit and not co:
                res.add("D17", p)
            _antig(res, a, p, fim, get(anterior, p) if anterior else None)
        elif co and emp is False:
            res.add("D16", p)

    # exercício de funções
    for k in ("DataEntrada", "MotivoEntrada", "DataInicioContrato"):
        if not g(f"{X}.{k}"):
            res.add("X01", f"{X}.{k}")
    for k in ("ProfissaoCPP", "RegimeTeletrabalho"):
        if not g(f"{X}.SituacaoProfissionalExercicioFuncoes.{k}"):
            res.add("X01", f"{X}.SituacaoProfissionalExercicioFuncoes.{k}")
    de = pdate(g(f"{X}.DataEntrada"))
    if g(f"{X}.DataEntrada") and (not de or de > fim or (nasc and (de.year - nasc[0]) * 12 + de.month - nasc[1] < 14 * 12)):
        res.add("X02", f"{X}.DataEntrada")
    _tab(res, g(f"{X}.MotivoEntrada"), "62", "X03", f"{X}.MotivoEntrada")
    dm, tm = g(f"{X}.DataMudancaSituacao"), g(f"{X}.TipoMudancaSituacao")
    dmd = pdate(dm)
    if dm and (not dmd or (de and dmd < de)):
        res.add("X04", f"{X}.DataMudancaSituacao")
    _tab(res, tm, "42", "X05", f"{X}.TipoMudancaSituacao")
    if bool(dm) != bool(tm):
        res.add("X06", f"{X}.TipoMudancaSituacao")
    tc, sp = g(f"{X}.TipoContrato"), g(f"{X}.SituacaoProfissionalExercicioFuncoes") or {}
    cx = g(f"{X}.CategoriaProfissionalExercicioFuncoes") or {}
    _tab(res, tc, "51", "O05", f"{X}.TipoContrato")
    if co:
        if not tc:
            res.add("X07", f"{X}.TipoContrato")
        for k in ("DataInicio", "Cargo", "Carreira"):
            if not get(cx, k):
                res.add("X07", f"{X}.CategoriaProfissionalExercicioFuncoes.{k}")
        if get(cx, "Carreira") and not get(cx, "Categoria"):
            res.add("X14", f"{X}.CategoriaProfissionalExercicioFuncoes.Categoria")
    if sit in SIMPLIFICADOS:
        for p, v in ((f"{X}.TipoContrato", tc), (f"{X}.SituacaoProfissionalExercicioFuncoes.IRCT", get(sp, "IRCT")),
                     (f"{X}.CategoriaProfissionalExercicioFuncoes", cx)):
            if v:
                res.add("X08", p)
    dic = pdate(g(f"{X}.DataInicioContrato"))
    if g(f"{X}.DataInicioContrato") and (not dic or dic > fim or (de and dic < de)):
        res.add("X09", f"{X}.DataInicioContrato")
    _tab(res, get(sp, "IRCT"), "56", "X10", f"{X}.SituacaoProfissionalExercicioFuncoes.IRCT")
    _tab(res, get(sp, "AplicabilidadeIRCT"), "57", "X10", f"{X}.SituacaoProfissionalExercicioFuncoes.AplicabilidadeIRCT")
    _tab(res, get(sp, "ProfissaoCPP"), "54", "X11", f"{X}.SituacaoProfissionalExercicioFuncoes.ProfissaoCPP")
    _tab(res, get(sp, "RegimeTeletrabalho"), "55", "X12", f"{X}.SituacaoProfissionalExercicioFuncoes.RegimeTeletrabalho")
    dcx = pdate(get(cx, "DataInicio"))
    if get(cx, "DataInicio") and (not dcx or dcx > fim or (dic and dcx < dic)):
        res.add("X13", f"{X}.CategoriaProfissionalExercicioFuncoes.DataInicio")
    _hier(res, cx, f"{X}.CategoriaProfissionalExercicioFuncoes")

    _pay(res, rec, ref, co, tc)
    return res


def _pay(res, rec, ref, co, tc):
    P = "Remuneracoes"
    g = lambda p: get(rec, f"{P}.{p}")
    pos = g("PosicionamentoRemuneratorio") or {}
    p = f"{P}.PosicionamentoRemuneratorio"
    sem_termo = co and tc in SEM_TERMO
    du, rp = get(pos, "DataUltimaAlteracaoRemuneracao"), pos.get("RegimePontos")
    ano, pts = get(pos, "AnoUltimaAvaliacao"), pos.get("NumeroPontosAvaliacao")
    if sem_termo and (not du or rp is None):
        res.add("P02", p)
    elif co and (not du or rp is None or not ano):
        res.add("P03", p)
    dum = pmonth(du, ref=True)
    if du and (not dum or dum > ref):
        res.add("P04", f"{p}.DataUltimaAlteracaoRemuneracao")
    if rp is True and (not ano or pts is None or not du):
        res.add("P05", p)
    if ano and (not re.fullmatch(r"(19|20)[0-9]{2}", ano) or int(ano) > ref[0]):
        res.add("P06", f"{p}.AnoUltimaAvaliacao")
    if pts is not None and (not 0 <= pts <= 30 or not half(pts)):
        res.add("P07", f"{p}.NumeroPontosAvaliacao")

    d, dp = g("RegimeDuracaoTrabalho") or {}, f"{P}.RegimeDuracaoTrabalho"
    for k, t in (("Regime", "58"), ("DuracaoTempoTrabalho", "59"), ("OrganizacaoTempoTrabalho", "60")):
        if not get(d, k):
            res.add("P01", f"{dp}.{k}")
        _tab(res, get(d, k), t, "P08", f"{dp}.{k}")
    pnt = d.get("PeriodoNormalTrabalhoSemanal")
    if pnt is None:
        res.add("P01", f"{dp}.PeriodoNormalTrabalhoSemanal")
    elif pnt < 0 or not half(pnt):
        res.add("P09", f"{dp}.PeriodoNormalTrabalhoSemanal")
    elif pnt > 42:
        res.add("P10", f"{dp}.PeriodoNormalTrabalhoSemanal")

    m, mp = g("RemuneracaoMesReferencia") or {}, f"{P}.RemuneracaoMesReferencia"
    niv, posi, esc, ind = (get(m, k) for k in ("NivelRemuneratorio", "Posicao", "Escalao", "Indice"))
    if (niv or posi) and (esc or ind):
        res.add("P11", mp)
    for k in ("NivelRemuneratorio", "Posicao", "Escalao", "Indice"):
        if get(m, k) and len(m[k]) > 5:
            res.add("P12", f"{mp}.{k}")
    if niv and not re.fullmatch(r"[0-9]+", niv):
        res.add("P13", f"{mp}.NivelRemuneratorio")
    dev, pago = m.get("RemuneracaoBaseDevida"), m.get("RemuneracaoBaseEfetivamentePaga")
    hn, he = m.get("NumeroHorasNormaisRemuneradas"), m.get("NumeroHorasEfetivamenteTrabalhadas")
    vs, hs = m.get("RemuneracaoHorasSuplementares"), m.get("NumeroHorasSuplementares")
    for k, v in (("RemuneracaoBaseDevida", dev), ("RemuneracaoBaseEfetivamentePaga", pago), ("NumeroHorasNormaisRemuneradas", hn)):
        if v is None:
            res.add("P01", f"{mp}.{k}")
    sup = m.get("Suplementos") or []
    euros = [("RemuneracaoBaseDevida", dev), ("RemuneracaoBaseEfetivamentePaga", pago), ("RemuneracaoHorasSuplementares", vs)]
    euros += [(f"Suplementos[{i}].Valor", s.get("Valor")) for i, s in enumerate(sup, 1)]
    base = get(rec, "EntidadeOrigem.CategoriaProfissionalOrigem.RemuneracaoBaseCategoria")
    for path, v in [(f"{mp}.{k}", v) for k, v in euros] + [("EntidadeOrigem.CategoriaProfissionalOrigem.RemuneracaoBaseCategoria", base)]:
        if v is not None and v < 0:
            res.add("P14", path)
        if v is not None and Decimal(v) * 100 != int(Decimal(v) * 100):
            res.add("P15", path)
    mot = m.get("MotivoRemuneracaoInferior") or []
    if dev is not None and pago is not None:
        if pago > dev:
            res.add("P16", f"{mp}.RemuneracaoBaseEfetivamentePaga")
        if pago < dev and not 1 <= len(mot) <= 3:
            res.add("P17", f"{mp}.MotivoRemuneracaoInferior")
        if pago == dev and mot:
            res.add("P18", f"{mp}.MotivoRemuneracaoInferior")
    if any(x not in TAB["61"] for x in mot):
        res.add("P17", f"{mp}.MotivoRemuneracaoInferior")
    if hn is not None and pago is not None and (hn > 0) != (pago > 0):
        res.add("P19", f"{mp}.NumeroHorasNormaisRemuneradas")
    for k, v in (("NumeroHorasNormaisRemuneradas", hn), ("NumeroHorasEfetivamenteTrabalhadas", he), ("NumeroHorasSuplementares", hs)):
        if v is not None and (not 0 <= v <= 999 or not half(v)):
            res.add("P20", f"{mp}.{k}")
    if hn is not None and pnt is not None and hn > Decimal(pnt) / DIAS_TRABALHO_SEMANA * 30:
        res.add("P21", f"{mp}.NumeroHorasNormaisRemuneradas")
    if not sup:
        res.add("P22", f"{mp}.Suplementos")
    for i, s in enumerate(sup, 1):
        sp = f"{mp}.Suplementos[{i}]"
        t = get(s, "TipoSuplemento")
        for k, v in (("TipoSuplemento", t), ("CaracterRegular", s.get("CaracterRegular")), ("Valor", s.get("Valor"))):
            if v is None:
                res.add("P01", f"{sp}.{k}")
        _tab(res, t, "45", "P23", f"{sp}.TipoSuplemento")
        if t == "5089":
            res.add("P24", f"{sp}.TipoSuplemento")
        if s.get("Valor") == 0 and t != "5001":
            res.add("P25", f"{sp}.Valor")
    if (vs or 0) > 0 and not (hs or 0) > 0 or (hs or 0) > 0 and not (vs or 0) > 0:
        res.add("P26", f"{mp}.NumeroHorasSuplementares")
    if he is not None and hs and he < hs:
        res.add("P27", f"{mp}.NumeroHorasEfetivamenteTrabalhadas")


def check_exit(s, data_ref):
    res = Result()
    if not isinstance(s, dict):
        res.add("G02", "saída")
        return res
    s = clean(s)
    _types(res, s, "SaidaTrabalhador", "")
    for k in ("NIF", "DataSaida", "MotivoSaida", "SubmotivoSaida"):
        if not get(s, k):
            res.add("S01", k)
    if "G02" in res.ids():
        return res
    ref, d = pmonth(data_ref, ref=True), pdate(get(s, "DataSaida"))
    if not ref:
        res.add("M02", "DataReferencia")
    elif get(s, "DataSaida") and (not d or (d.year, d.month) != ref):
        res.add("S02", "DataSaida")
    mo, su = get(s, "MotivoSaida"), get(s, "SubmotivoSaida")
    if mo and su and (mo not in TAB["65.1"] or TAB["65.2"].get(su, [None])[0] != mo):
        res.add("S03", "SubmotivoSaida")
    dest, dd = get(s, "CodigoSIOEEntidadeDestino"), get(s, "DataEntradaEntidadeDestino")
    if (dest or dd) and mo != "2":
        res.add("S04", "CodigoSIOEEntidadeDestino")
    ddd = pdate(dd)
    if dd and (not ddd or (d and ddd <= d)):
        res.add("S05", "DataEntradaEntidadeDestino")
    return res
