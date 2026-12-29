"""Envio com confirmação.

"Recebido" quer dizer: a ficha foi lida de volta no destino, está igual à enviada e no estado Submetido,
em duas leituras seguidas, a segunda depois de tudo enviado. Se alguma leitura discordou, são precisas três:
uma leitura pode vir de uma cópia antiga.
O diário só acrescenta. O estado de cada ficha calcula-se a partir do diário; não é guardado em lado nenhum.
Cada linha do diário leva um selo que depende de todas as anteriores: uma linha mexida ou tirada do meio nota-se.
"""
import fcntl
import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone

from .model import FormatError, dec, diff, empty, fingerprint, get, keytext
from .rules import check, check_exit, pmonth
from .soap import NoAnswer, Refused

RECEBIDO = "RECEBIDO"
PROVISORIO = "PROVISÓRIO"
DIFERENTE = "DIFERENTE"
NAO_ESTA = "NÃO ESTÁ LÁ"
NAO_SEI = "SEM CONFIRMAÇÃO"
RECUSADO = "RECUSADO"
RETIDO = "RETIDO ANTES DE SAIR"
ALTERADO = "JÁ EXISTE DIFERENTE NO SIOE+"
NAO_ENVIADO = "NÃO ENVIADO"
EXPLICA = {
    RECEBIDO: "Lido de volta mais do que uma vez, igual ao enviado, estado Submetido.",
    PROVISORIO: "Está lá e é igual, mas ficou Provisório: falta completar.",
    DIFERENTE: "O que lá está não é o que foi enviado.",
    NAO_ESTA: "O serviço aceitou, mas a ficha não aparece.",
    NAO_SEI: "Não foi possível ler de volta. Não contar como entregue.",
    RECUSADO: "O serviço recusou.",
    RETIDO: "O verificador encontrou erros; não foi enviado.",
    ALTERADO: "Alguém pode ter corrigido no portal. Não foi substituído.",
    NAO_ENVIADO: "O envio parou antes desta ficha. Repetir o comando retoma.",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS diario(
  id INTEGER PRIMARY KEY, quando TEXT NOT NULL, tipo TEXT NOT NULL, periodo TEXT NOT NULL, entidade TEXT NOT NULL,
  nif TEXT NOT NULL, facto TEXT NOT NULL, impressao TEXT, dados TEXT NOT NULL, selo TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS por_ficha ON diario(tipo, periodo, entidade, nif, id);
CREATE TRIGGER IF NOT EXISTS sem_update BEFORE UPDATE ON diario BEGIN SELECT RAISE(ABORT, 'o diário só acrescenta'); END;
CREATE TRIGGER IF NOT EXISTS sem_delete BEFORE DELETE ON diario BEGIN SELECT RAISE(ABORT, 'o diário só acrescenta'); END;
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class JournalError(RuntimeError):
    pass


def seal(prev, row):
    return hashlib.sha256((prev + "\n" + json.dumps(list(row))).encode()).hexdigest()


class Journal:
    def __init__(self, path, clock=now):
        path = str(path)
        if os.path.islink(path):
            raise JournalError("o diário não pode ser uma ligação para outro ficheiro")
        try:  # nunca segue ligações nem apaga o que lá estiver
            self.lock = os.fdopen(os.open(path + ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600))
        except OSError as e:
            raise JournalError(f"não foi possível preparar o diário: {e.strerror}")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.lock.close()
            raise JournalError("Já há um envio a decorrer com este diário.")
        self.db, self.clock = None, clock
        try:
            if not os.path.exists(path):  # tem NIF: só o dono lê
                os.close(os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
            self.db = sqlite3.connect(path, isolation_level=None)
            self.db.execute("PRAGMA synchronous=FULL")
            cols = [r[1] for r in self.db.execute("PRAGMA table_info(diario)")]
            if cols and "selo" not in cols:
                raise JournalError("este diário foi criado por uma versão anterior do kit")
            self.db.executescript(SCHEMA)
            self.head, self.n = self._verify()
        except (sqlite3.Error, OSError, JournalError) as e:
            self.close()
            raise e if isinstance(e, JournalError) else JournalError(f"o diário não pode ser usado: {e}")

    def _verify(self):
        """Confirma os selos de todas as linhas. Devolve o último selo e o número de linhas."""
        prev, n = "", 0
        for row in self.db.execute("SELECT id,quando,tipo,periodo,entidade,nif,facto,impressao,dados,selo FROM diario ORDER BY id"):
            n += 1
            try:
                ok = row[0] == n and row[9] == seal(prev, row[1:9]) and isinstance(json.loads(row[8]), dict)
            except (ValueError, TypeError):
                ok = False
            if not ok:
                raise JournalError(f"o diário foi alterado fora do kit (linha {n}). Não é de confiança.")
            prev = row[9]
        return prev, n

    def has_seal(self, selo):
        return bool(selo) and self.db.execute("SELECT 1 FROM diario WHERE selo=?", (selo,)).fetchone() is not None

    def commit(self):
        if self.db.in_transaction:
            self.db.execute("COMMIT")

    def close(self):
        try:
            if self.db is not None:
                self.commit()
                self.db.close()
        except sqlite3.Error:
            pass
        finally:
            self.lock.close()

    def add(self, key, facto, impressao=None, **dados):
        """Acrescenta uma linha. O ENVIO fica gravado em disco antes de a mensagem sair."""
        row = (self.clock(), *key, facto, impressao, json.dumps(dados, sort_keys=True))
        selo = seal(self.head, row)
        if not self.db.in_transaction:
            self.db.execute("BEGIN")
        self.db.execute("INSERT INTO diario(id,quando,tipo,periodo,entidade,nif,facto,impressao,dados,selo) VALUES(?,?,?,?,?,?,?,?,?,?)", (self.n + 1, *row, selo))
        self.head, self.n = selo, self.n + 1
        if facto == "ENVIO":
            self.commit()

    def of(self, key):
        return [(f, i, json.loads(d)) for f, i, d in self.db.execute(
            "SELECT facto,impressao,dados FROM diario WHERE tipo=? AND periodo=? AND entidade=? AND nif=? ORDER BY id", key)]

    def keys(self):
        return self.db.execute("SELECT DISTINCT tipo,periodo,entidade,nif FROM diario ORDER BY tipo,substr(periodo,4),periodo,nif").fetchall()

    def ours(self, key):
        """Última versão que lemos lá e que era nossa."""
        return next((i for f, i, d in reversed(self.of(key)) if f == "LEITURA" and d.get("igual")), None)


def _valores(v):
    if isinstance(v, dict):
        for x in v.values():
            yield from _valores(x)
    elif isinstance(v, list):
        for x in v:
            yield from _valores(x)
    elif not empty(v) and not isinstance(v, bool):
        yield str(v)
        if not isinstance(v, str):  # 1501.00 também aparece como 1501
            try:
                yield format(dec(v).normalize(), "f")
            except ArithmeticError:
                pass


def sem_valores(texto, rec, key):
    """Tira de um texto vindo do serviço os valores da ficha, para não irem parar ao diário."""
    texto = str(texto)
    for s in sorted({s for s in _valores(rec) if len(s) >= 4 and s not in key}, key=len, reverse=True):
        texto = texto.replace(s, "[valor]")
    return texto[:300]


def certainty(facts):
    """(leituras boas seguidas, quantas são precisas), desde o último envio."""
    last_try = max((n for n, f in enumerate(facts) if f[0] == "ENVIO"), default=-1)
    good = [bool(d.get("igual")) and d.get("estado") == "Submetido" for f, _, d in facts[last_try + 1:] if f == "LEITURA"]
    streak = len(good) - max((n + 1 for n, g in enumerate(good) if not g), default=0)
    return streak, 2 if all(good) else 3


def status(facts):
    """Estado e pormenor, só a partir do diário."""
    last_try = max((n for n, f in enumerate(facts) if f[0] == "ENVIO"), default=-1)
    recusa = next((d for f, _, d in reversed(facts[last_try + 1:]) if f == "RECUSA"), None)
    parado = None
    for facto, _, d in reversed(facts):
        if facto == "PARADO":  # só conta para fichas sem mais história
            parado = parado or d
            continue
        if facto == "RETIDO":
            return (ALTERADO if d.get("alterado") else RETIDO), d
        if facto in ("ENVIO", "SEM_LEITURA"):
            return NAO_SEI, d
        if facto == "LEITURA":
            if d.get("existe") and d.get("igual"):
                if d.get("estado") != "Submetido":
                    return PROVISORIO, d
                tem, precisa = certainty(facts)
                return (RECEBIDO, d) if tem >= precisa else (NAO_SEI, {"motivo": f"{tem} de {precisa} leituras iguais seguidas"})
            if recusa is not None:
                return RECUSADO, recusa
            return (DIFERENTE if d.get("existe") else NAO_ESTA), d
    return (NAO_ENVIADO, parado) if parado else (NAO_SEI, {})


class Sender:
    def __init__(self, client, journal, entidades=None, sleep=lambda s: None, envios=3, leituras=3, parar=5):
        self.c, self.j, self.ent, self.sleep = client, journal, entidades, sleep
        self.envios, self.leituras, self.parar, self.mudos = envios, leituras, parar, 0

    def _falhou(self, key):
        """O serviço não deu conta desta ficha? Serve para parar quando falha em várias seguidas."""
        facts = self.j.of(key)
        f, _, d = facts[-1] if facts else ("", None, {})
        return f in ("SEM_LEITURA", "ENVIO", "RESPOSTA", "RECUSA") or (f == "LEITURA" and not d.get("igual"))

    def _read(self, fn, tries=None):
        """Lê até obter uma resposta utilizável. None se nunca a obtiver."""
        why = ""
        calado = self.mudos >= 2 * self.leituras  # o serviço deixou de responder: uma só tentativa, sem esperas
        for n in range(1 if calado else tries or self.leituras):
            if n:
                self.sleep(2 ** n)
            try:
                got = fn()
                self.mudos = 0
                return got, ""
            except (NoAnswer, Refused, FormatError) as e:
                self.mudos = self.mudos + 1 if isinstance(e, NoAnswer) else 0
                why = str(e)[:300]
        return None, why

    def _read_ficha(self, key):
        _, ref, ent, nif = key

        def fn():
            fichas, estado = self.c.ler(ref, ent, nif)
            if len(fichas) > 1:
                raise NoAnswer("vieram várias fichas para o mesmo trabalhador")
            f = fichas[0] if fichas else None
            if f and (get(f, "DadosTrabalhador.Nif"), f.get("DataReferencia"), f.get("CodigoSIOE")) != (nif, ref, ent):
                raise NoAnswer("a leitura devolveu outra ficha")
            return f, estado
        return self._read(fn)

    def _read_saida(self, key):
        _, ref, ent, nif = key

        def fn():
            hit = [s for s in self.c.saidas(ref, ent) if s.get("NIF") == nif]
            if len(hit) > 1:
                raise NoAnswer("vieram várias saídas para o mesmo trabalhador")
            return (hit[0] if hit else None), "Submetido"
        return self._read(fn)

    def _note(self, key, rec, tipo, got, why):
        """Regista uma leitura e diz se confirma."""
        if got is None:
            self.j.add(key, "SEM_LEITURA", motivo=sem_valores(why, rec, key))
            return False
        f, estado = got
        estado = estado if estado in ("Submetido", "Provisório") else None if estado is None else "desconhecido"
        d = diff(rec, f, tipo) if f else []
        self.j.add(key, "LEITURA", fingerprint(f, tipo) if f else None, existe=f is not None, igual=f is not None and not d, estado=estado, campos=d)
        return f is not None and not d

    def _deliver(self, key, rec, tipo, read, submit, substituir):
        got, why = read(key)
        if got is None:
            self.j.add(key, "SEM_LEITURA", motivo=sem_valores(why, rec, key))
            return
        there = got[0]
        if there and not diff(rec, there, tipo):
            self._note(key, rec, tipo, got, "")
            if got[1] == "Submetido":
                return  # já lá está: não se envia outra vez
        elif there and fingerprint(there, tipo) != self.j.ours(key) and not substituir:
            self.j.add(key, "RETIDO", alterado=True, campos=diff(rec, there, tipo))
            return
        antes, mine = (fingerprint(there, tipo) if there else None), fingerprint(rec, tipo)
        for n in range(self.envios):
            if n:
                self.sleep(5 * 2 ** n)
            self.j.add(key, "ENVIO", mine, tentativa=n + 1)
            recusado = False
            try:
                submit()
                self.j.add(key, "RESPOSTA", ok=True)
            except NoAnswer as e:
                self.j.add(key, "RESPOSTA", ok=False, motivo=sem_valores(e, rec, key))
            except Refused as e:
                recusado = True
                self.j.add(key, "RECUSA", erros=[[c, sem_valores(m, rec, key)] for c, m in e.erros])
            for m in range(self.leituras):
                if m:
                    self.sleep(2 ** m)
                got, why = read(key)
                if self._note(key, rec, tipo, got, why) and got[1] == "Submetido":
                    return
                if recusado:
                    break
            if got is None:
                return  # sem leitura não se insiste às cegas
            if got[0] and not diff(rec, got[0], tipo):
                return  # está igual mas Provisório: reenviar o mesmo não o completa
            agora = fingerprint(got[0], tipo) if got[0] else None
            if agora not in (antes, mine):
                return  # ficou lá outra coisa: uma pessoa tem de ver

    def _settle(self, key, rec, tipo, read):
        """Volta a ler até haver leituras iguais suficientes, ou até uma falhar ou discordar."""
        for _ in range(3):
            facts = self.j.of(key)
            tem, precisa = certainty(facts)
            if tem == 0 or tem >= precisa:
                return
            if facts[-1][0] == "RETIDO":
                return
            got, why = read(key)
            self._note(key, rec, tipo, got, why)
            if got is None:
                return

    def abertos(self, ent):
        got, _ = self._read(lambda: self.c.periodos(ent))
        return got

    def _key(self, tipo, ref, ent, nif, n):
        return (tipo, keytext(ref, n), keytext(ent, n), keytext(nif, n))

    def send(self, fichas, incompletas=False, substituir=(), anteriores=None):
        """Trata cada ficha por ordem de período. Devolve {chave: (estado, pormenor)}."""
        out, abertos, entregues, seguidas = {}, {}, [], 0
        ant = {keytext(get(a, "DadosTrabalhador.Nif")): a for a in anteriores or [] if isinstance(a, dict)}
        keyed = {}
        for n, r in enumerate(fichas, 1):
            k = self._key("ficha", get(r, "DataReferencia"), get(r, "CodigoSIOE"), get(r, "DadosTrabalhador.Nif"), n)
            keyed.setdefault(k, []).append(r)
        for key in sorted(keyed, key=lambda k: (pmonth(k[1], True) or (0, 0), k)):
            recs, ref, ent, nif = keyed[key], key[1], key[2], key[3]
            if seguidas >= self.parar:
                self.j.add(key, "PARADO", motivo=f"o serviço falhou em {seguidas} fichas seguidas")
                continue
            if len(recs) > 1:
                self.j.add(key, "RETIDO", motivo="o mesmo trabalhador aparece mais do que uma vez")
            else:
                rec = recs[0]
                try:
                    r = check(rec, self.ent, anterior=ant.get(nif), novo=(nif not in ant) if anteriores is not None else None)
                    retido = None if r.criavel and (r.completa or incompletas) else {"regras": [list(a) for a in r.sev("M") + r.sev("E")][:60]}
                except (ArithmeticError, RecursionError, FormatError):
                    retido = {"motivo": "a ficha tem valores impossíveis de tratar"}
                if retido:
                    self.j.add(key, "RETIDO", **retido)
                else:
                    if ent not in abertos:
                        abertos[ent] = self.abertos(ent)
                    if abertos[ent] is None:
                        self.j.add(key, "SEM_LEITURA", motivo="não foi possível saber se o período está aberto")
                    elif ref not in abertos[ent]:
                        self.j.add(key, "RETIDO", motivo="o período não está aberto")
                    else:
                        try:
                            self._deliver(key, rec, "FichaTrabalhador", self._read_ficha, lambda rec=rec: self.c.submeter(rec), nif in substituir)
                            entregues.append((key, rec))
                        except (FormatError, ArithmeticError, RecursionError) as e:
                            self.j.add(key, "RETIDO", motivo=str(e)[:200] or "a ficha tem valores impossíveis de tratar")
            seguidas = seguidas + 1 if self._falhou(key) else 0
            self.j.commit()
        for key, rec in entregues:
            self._settle(key, rec, "FichaTrabalhador", self._read_ficha)
            self.j.commit()
        for key in keyed:
            out[key] = status(self.j.of(key))
        return out

    def send_exits(self, ref, ent, saidas):
        out = {}
        for n, s in enumerate(saidas, 1):
            key = self._key("saida", ref, ent, get(s, "NIF"), n)
            r = check_exit(s, ref)
            if not r.completa:
                self.j.add(key, "RETIDO", regras=[list(a) for a in r.sev("M") + r.sev("E")][:60])
            else:
                got, why = self._read_ficha(("ficha", ref, ent, key[3]))
                if got is None:
                    self.j.add(key, "SEM_LEITURA", motivo=sem_valores(why, s, key))
                elif not got[0] or got[1] != "Submetido":
                    self.j.add(key, "RETIDO", motivo="não há ficha submetida deste trabalhador no período (Guia p. 19)")
                else:
                    try:
                        self._deliver(key, s, "SaidaTrabalhador", self._read_saida, lambda: self.c.submeter_saida(ref, ent, s), False)
                        self._settle(key, s, "SaidaTrabalhador", self._read_saida)
                    except (FormatError, ArithmeticError) as e:
                        self.j.add(key, "RETIDO", motivo=str(e)[:200])
            self.j.commit()
            out[key] = status(self.j.of(key))
        return out

    def confirm(self, fichas):
        """Lê tudo outra vez, sem enviar nada."""
        out, seguidas = {}, 0
        for n, rec in enumerate(fichas, 1):
            key = self._key("ficha", get(rec, "DataReferencia"), get(rec, "CodigoSIOE"), get(rec, "DadosTrabalhador.Nif"), n)
            if key in out:
                self.j.add(key, "RETIDO", motivo="o mesmo trabalhador aparece mais do que uma vez")
            elif "" in key or any(k.startswith("(inválido") for k in key):
                self.j.add(key, "RETIDO", motivo="a ficha não tem NIF, período ou entidade utilizáveis")
            elif seguidas >= self.parar:
                self.j.add(key, "PARADO", motivo=f"o serviço não respondeu em {seguidas} fichas seguidas")
            else:
                got, why = self._read_ficha(key)
                try:
                    if self._note(key, rec, "FichaTrabalhador", got, why):
                        self._settle(key, rec, "FichaTrabalhador", self._read_ficha)
                except (ArithmeticError, RecursionError, FormatError):
                    self.j.add(key, "RETIDO", motivo="a ficha tem valores impossíveis de tratar")
                seguidas = seguidas + 1 if got is None else 0
            self.j.commit()
            out[key] = status(self.j.of(key))
        return out

    def close_month(self, ref, ent, fichas, anteriores=None, saidas_anteriores=()):
        """Compara a lista do SIOE+ com a nossa e com o mês anterior (Guia pp. 29-30)."""
        nif = lambda f, k="DadosTrabalhador.Nif": keytext(get(f, k))
        nossos = {nif(f) for f in fichas} - {""}
        got, why = self._read(lambda: self.c.listar(ref, ent))
        if got is None:
            return {"lido": False, "motivo": why, "certo": False}
        saiu = {nif(s, "NIF") for s in saidas_anteriores}
        prev = {nif(f) for f in anteriores or []} - saiu - {""}
        r = {"lido": True, "no_sioe": len(got), "nossos": len(nossos), "em_falta": sorted(nossos - set(got)), "a_mais": sorted(set(got) - nossos),
             "por_completar": sorted(n for n in got if got[n] != "Submetido"), "do_mes_anterior_em_falta": sorted(prev - set(got))}
        r["certo"] = not (r["em_falta"] or r["a_mais"] or r["por_completar"] or r["do_mes_anterior_em_falta"])
        return r
