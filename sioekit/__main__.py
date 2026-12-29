import argparse
import json
import os
import signal
import sqlite3
import sys
import time
import unicodedata
from collections import Counter
from decimal import Decimal
from pathlib import Path

from . import sample
from .model import FormatError, get, keytext, load_json
from .rules import FAQ, INS, KIT, MAN, R, TAB_VERSAO, Entidades, check, pmonth
from .sender import EXPLICA, RECEBIDO, Journal, Sender, status
from .soap import Client

SEV = {"M": "ERRO GRAVE", "E": "ERRO", "A": "AVISO"}


def say(text=""):
    """Escreve no ecrã sem deixar passar caracteres de controlo vindos de um ficheiro ou do serviço."""
    print("".join(c if c in "\n\t" or unicodedata.category(c)[0] != "C" else "?" for c in str(text)))


def read(path, tipo=list, a=None):
    if str(path).lower().endswith((".xlsx", ".xlsm")) and tipo is list:
        from . import excel
        mapa = read(a.colunas, dict) if getattr(a, "colunas", None) else None
        lei = excel.load(path, getattr(a, "periodo", None), getattr(a, "entidade", None), mapa)
        if show_reading(lei, sys.stderr) and not getattr(a, "ignorar_leitura", False):
            raise FormatError("o Excel tem problemas de leitura (lista acima). Corrija-os, ou use --ignorar-leitura para continuar com o que foi lido.")
        return lei.fichas
    try:
        d = load_json(Path(path).read_text("utf-8-sig"))
    except UnicodeDecodeError:
        raise FormatError(f"{path}: o ficheiro não é texto UTF-8")
    if not isinstance(d, tipo):
        raise FormatError(f"{path}: esperava {'uma lista' if tipo is list else 'um objeto'}")
    return d


def show_reading(lei, out=None):
    """Mostra o que o leitor de Excel reconheceu. Devolve o número de problemas."""
    w = lambda t: print("".join(c if c == "\n" or unicodedata.category(c)[0] != "C" else "?" for c in str(t)), file=out or sys.stdout)
    for f in lei.folhas:
        if not f["lida"]:
            w(f"Folha «{f['folha']}»: não lida ({f['motivo']}).")
            continue
        w(f"Folha «{f['folha']}»: títulos na linha {f['linha_titulos']}, {len(f['colunas'])} colunas reconhecidas, {f['linhas']} linhas.")
        if f["nao_reconhecidas"]:
            w("  Colunas NÃO reconhecidas (ignoradas): " + "; ".join(f["nao_reconhecidas"][:40]))
    for folha, linha, col, msg in lei.problemas[:200]:
        w(f"  PROBLEMA {('«' + folha + '» linha ' + str(linha) + ' ') if folha else ''}{col}: {msg}")
    if len(lei.problemas) > 200:
        w(f"  e mais {len(lei.problemas) - 200} problemas")
    n = len(lei.problemas) + sum(len(f.get("nao_reconhecidas", [])) for f in lei.folhas)
    if not lei.fichas:
        n += 1
        w("  PROBLEMA nenhuma ficha lida: nenhuma folha tem uma coluna com o título «NIF do trabalhador».")
    w(f"{len(lei.fichas)} fichas lidas do Excel, {n} problemas de leitura.")
    return n


def c_excel(a):
    from . import excel
    if not a.titulos and not a.ficheiro:
        raise FormatError("falta o ficheiro Excel")
    if a.titulos:
        say(f"Folha «Fichas de trabalhador», modelo {excel.VERSAO_MODELO} (lido do tutorial em vídeo da DGAEP). Títulos na linha 3.")
        for i, (_, grupo, titulo, campo) in enumerate(excel.OFICIAL):
            say(f"{excel.col_name(i)}\t{titulo or grupo}\t{(campo or '(sem campo no webservice)') if campo not in ('A', 'B', 'C', 'D') else 'ver folha ' + campo}".replace(excel.L, ""))
        for nome, titulo, grupo, cols in excel.FOLHAS:
            say(f"Folha «{nome}» ({titulo}): NIF Trabalhador | " + " | ".join(t for t, _ in cols))
        say("Folha «D» (Motivo pelo qual a remuneração paga é inferior à devida): NIF Trabalhador | Motivo")
        say("\nOutros títulos aceites (Instruções de preenchimento e webservice):")
        for c in excel.CAMPOS:
            say(f"{c[0].replace(excel.L, '')}\n    " + " | ".join(c[3]))
        return 0
    lei = excel.load(a.ficheiro, a.periodo, a.entidade, read(a.colunas, dict) if a.colunas else None)
    n = show_reading(lei, sys.stderr)
    if a.mapa:
        for f in lei.folhas:
            for col, campo in f.get("colunas", {}).items():
                say(f"{f['folha']}\t{col}\t{campo}")
    else:
        print(dump(lei.fichas))
    return 1 if n else 0


def dump(obj):
    class Num(float):
        def __init__(self, d):
            self.d = d

        def __repr__(self):
            return format(self.d, "f")
    conv = lambda o: Num(o) if isinstance(o, Decimal) else {k: conv(v) for k, v in o.items()} if isinstance(o, dict) else [conv(v) for v in o] if isinstance(o, list) else o
    return json.dumps(conv(obj), ensure_ascii=False, indent=1)


def entidades(a):
    return Entidades(read(a.entidades, dict)) if a.entidades else Entidades()


def c_verificar(a):
    fichas, ent = read(a.ficheiro, a=a), entidades(a)
    ant = {get(f, "DadosTrabalhador.Nif"): f for f in read(a.anterior, a=a)} if a.anterior else None
    chave = lambda f: tuple(keytext(get(f, k)) for k in ("DataReferencia", "CodigoSIOE", "DadosTrabalhador.Nif"))
    prontas, por_ver, vistos = 0, Counter(), Counter(chave(f) for f in fichas)
    for n, f in enumerate(fichas, 1):
        nif = keytext(get(f, "DadosTrabalhador.Nif"))
        try:
            r = check(f, ent, anterior=(ant or {}).get(nif), novo=None if ant is None else nif not in ant)
        except (ArithmeticError, RecursionError):
            say(f"\nFicha {n} (NIF {nif or 'em falta'})\n  ERRO GRAVE  a ficha tem valores impossíveis de tratar")
            continue
        rep = nif and vistos[chave(f)] > 1
        prontas += r.completa and not rep
        por_ver.update(set(r.por_verificar))
        if r.achados or rep:
            say(f"\nFicha {n} (NIF {nif or 'em falta'})")
        if rep:
            say("  ERRO GRAVE  o mesmo NIF aparece mais do que uma vez neste ficheiro")
        for rid, p in r.achados[:60]:
            sev, src, txt = R[rid]
            say(f"  {SEV[sev]}  {p[:200]}\n    {txt}. [{rid}; {src}]")
        if len(r.achados) > 60:
            say(f"  e mais {len(r.achados) - 60} problemas nesta ficha")
    print(f"\n{prontas} de {len(fichas)} fichas prontas a enviar.")
    for t, c in por_ver.items():
        print(f"Não verificado em {c} fichas. {t}")
    return 0 if prontas == len(fichas) else 1


def c_enviar(a):
    fichas, ent = read(a.ficheiro, a=a), entidades(a)
    ant = read(a.anterior, a=a) if a.anterior else None
    j = Journal(a.diario)
    try:
        s = Sender(Client(a.url, os.environ.get("SIOE_CLIENT_KEY"), a.espera), j, ent, sleep=time.sleep)
        res = s.confirm(fichas) if a.so_confirmar else s.send(fichas, a.incompletas, a.substituir or (), ant)
        return report(res, j)
    finally:
        j.close()


def report(res, j=None):
    for st, n in Counter(v[0] for v in res.values()).most_common():
        say(f"{n:6}  {st}. {EXPLICA[st]}")
    for (tipo, ref, _, nif), (st, d) in res.items():
        if st != RECEBIDO:
            why = d.get("motivo") or ", ".join(map(str, d.get("campos") or [])) or "; ".join(" ".join(map(str, x)) for x in d.get("regras") or d.get("erros") or [])
            say(f"  {tipo} {ref} {nif or '(sem NIF)'}: {st}{': ' + str(why)[:400] if why else ''}")
    if j is not None and j.n:
        say(f"Selo do diário: {j.head} ({j.n} linhas). Guardado noutro sítio, prova mais tarde que o diário não foi refeito.")
    return 0 if res and all(v[0] == RECEBIDO for v in res.values()) else 1


def c_estado(a):
    if not Path(a.diario).exists():
        raise FormatError("esse diário não existe")
    j = Journal(a.diario)
    try:
        if a.selo_anterior and not j.has_seal(a.selo_anterior):
            raise FormatError("o selo indicado não existe neste diário: o diário foi refeito ou cortado, ou é outro")
        return report({tuple(k): status(j.of(k)) for k in j.keys()}, j)
    finally:
        j.close()


def c_fecho(a):
    j = Journal(a.diario)
    try:
        s = Sender(Client(a.url, os.environ.get("SIOE_CLIENT_KEY"), a.espera), j, sleep=time.sleep)
        r = s.close_month(a.periodo, a.entidade, read(a.ficheiro, a=a), read(a.anterior, a=a) if a.anterior else None, read(a.saidas_anteriores) if a.saidas_anteriores else ())
    finally:
        j.close()
    say(dump(r))
    return 0 if r["certo"] else 1


def c_treino(a):
    from .practice import FALHAS, Practice
    if a.lista:
        for k, v in FALHAS.items():
            print(f"{k:16}{v}")
        return 0
    if not 0 <= a.taxa <= 1 or a.demora < 0 or not 0 <= a.porta <= 65535 or not all(pmonth(x, True) for x in a.abertos.split(",")):
        raise FormatError("opções inválidas: --taxa entre 0 e 1, --abertos como 10/2026,11/2026")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    p = Practice(key=os.environ.get("SIOE_CLIENT_KEY") or "chave-de-treino", abertos=a.abertos.split(","), seed=a.semente, taxa=a.taxa, hang=a.demora)
    if a.falhas:
        bad = set(a.falhas.split(",")) - set(FALHAS)
        if bad:
            raise FormatError("falha desconhecida: " + ", ".join(bad))
        p.falhar(*a.falhas.split(","))
    p.start(a.porta)
    print(f"Cópia de treino em {p.url}. Não é o SIOE+. Tudo se apaga ao fechar.", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 0


def c_exemplo(a):
    if not 0 <= a.quantos <= 1_000_000 or not pmonth(a.periodo, True):
        raise FormatError("opções inválidas: --quantos entre 0 e 1000000, --periodo como 11/2026")
    fichas = [sample.worker(i, a.periodo) for i in range(1, a.quantos + 1)]
    if a.excel:
        from . import excel
        excel.example(a.excel, fichas)
        say(f"Escrito {a.excel}, com a disposição do modelo oficial ({excel.VERSAO_MODELO}) tal como aparece no tutorial em vídeo da DGAEP. É uma reconstrução, não o ficheiro oficial.")
        return 0
    print(dump(sample.ENTIDADES if a.entidades else fichas))


def c_regras(a):
    print(f"# Regras verificadas\n\n{len(R)} regras. Esta lista sai de `python3 -m sioekit regras`. Tabelas: {TAB_VERSAO}.\n")
    print(f"Fontes: {MAN} (26-06-2026); {INS} (28-04-2026); {FAQ} (30-11-2026). \"{KIT}\" marca o que não vem de um documento oficial.\n")
    print("| Regra | Efeito | O que verifica | Fonte |\n|---|---|---|---|")
    ef = {"M": "não é criada", "E": "fica Provisória", "A": "aviso"}
    for k, (s, src, t) in R.items():
        print(f"| {k} | {ef[s]} | {t} | {src} |")


def c_contrato(a):
    from .wsdl import compare
    d = compare(a.ficheiros)
    print("\n".join(d) if d else "O contrato do kit coincide com o WSDL.")
    return 1 if d else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m sioekit", description="Verificar, enviar e confirmar fichas do trabalhador do SIOE+.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def cmd(nome, fn, ajuda):
        p = sub.add_parser(nome, help=ajuda)
        p.set_defaults(fn=fn)
        return p
    p = cmd("verificar", c_verificar, "procurar erros antes de enviar")
    p.add_argument("ficheiro")
    p.add_argument("--anterior", help="fichas do mês anterior")
    p.add_argument("--entidades", help="entidades e unidades locais")
    xl = lambda p: (p.add_argument("--periodo", help="para Excel sem coluna de período: MM/AAAA"), p.add_argument("--entidade", help="para Excel sem coluna da entidade pagadora: código SIOE"),
                    p.add_argument("--colunas", help="ficheiro JSON {título da coluna: campo} para títulos que o leitor não reconhece"),
                    p.add_argument("--ignorar-leitura", action="store_true", help="continuar mesmo com problemas na leitura do Excel"))
    xl(p)
    p = cmd("excel", c_excel, "ler um ficheiro Excel e mostrar o que foi reconhecido")
    p.add_argument("ficheiro", nargs="?")
    p.add_argument("--periodo")
    p.add_argument("--entidade")
    p.add_argument("--colunas")
    p.add_argument("--mapa", action="store_true", help="mostrar só a correspondência coluna -> campo")
    p.add_argument("--titulos", action="store_true", help="mostrar os títulos de coluna que o leitor aceita")
    p = cmd("enviar", c_enviar, "enviar e ler de volta")
    p.add_argument("ficheiro")
    p.add_argument("--url", required=True)
    p.add_argument("--diario", default="diario.db")
    p.add_argument("--anterior")
    p.add_argument("--entidades")
    p.add_argument("--espera", type=float, default=20)
    p.add_argument("--incompletas", action="store_true", help="enviar também fichas que vão ficar Provisórias")
    p.add_argument("--substituir", action="append", metavar="NIF", help="substituir o que alguém alterou no portal")
    p.add_argument("--so-confirmar", action="store_true", help="ler tudo outra vez sem enviar")
    xl(p)
    p = cmd("estado", c_estado, "estado de cada ficha, a partir do diário")
    p.add_argument("--diario", default="diario.db")
    p.add_argument("--selo-anterior", metavar="SELO", help="confirmar que um selo guardado antes ainda está no diário")
    p = cmd("fecho", c_fecho, "comparar a lista do SIOE+ com a nossa e com o mês anterior")
    p.add_argument("ficheiro")
    p.add_argument("--url", required=True)
    p.add_argument("--periodo", required=True)
    p.add_argument("--entidade", required=True)
    p.add_argument("--anterior")
    p.add_argument("--saidas-anteriores")
    p.add_argument("--colunas")
    p.add_argument("--ignorar-leitura", action="store_true")
    p.add_argument("--diario", default="diario.db")
    p.add_argument("--espera", type=float, default=20)
    p = cmd("treino", c_treino, "ligar a cópia de treino")
    p.add_argument("--porta", type=int, default=8099)
    p.add_argument("--abertos", default="10/2026,11/2026")
    p.add_argument("--falhas", help="lista de falhas a provocar, por ordem")
    p.add_argument("--taxa", type=float, default=0.0, help="probabilidade de falha em cada pedido")
    p.add_argument("--semente", type=int)
    p.add_argument("--demora", type=float, default=30)
    p.add_argument("--lista", action="store_true", help="mostrar as falhas possíveis")
    p = cmd("exemplo", c_exemplo, "trabalhadores inventados")
    p.add_argument("--quantos", type=int, default=3)
    p.add_argument("--periodo", default="11/2026")
    p.add_argument("--entidades", action="store_true")
    p.add_argument("--excel", metavar="FICHEIRO.xlsx", help="escrever os trabalhadores inventados num Excel de exemplo")
    cmd("regras", c_regras, "lista das regras com a fonte")
    p = cmd("contrato", c_contrato, "comparar com o WSDL oficial")
    p.add_argument("ficheiros", nargs="+")
    a = ap.parse_args(argv)
    try:
        return a.fn(a) or 0
    except (FormatError, OSError, ValueError, RuntimeError, ArithmeticError, MemoryError, sqlite3.Error) as e:
        msg = "o diário não pôde ser escrito ou lido: " + str(e) if isinstance(e, sqlite3.Error) else "memória insuficiente" if isinstance(e, MemoryError) else str(e)
        print("Erro: " + "".join(c if unicodedata.category(c)[0] != "C" else "?" for c in msg)[:500], file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
