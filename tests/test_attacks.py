"""Cada teste aqui é um ataque que rebentou uma versão anterior do kit.

Ficheiros hostis, um serviço que mente ou empata, carga a mais e um diário mexido por fora.
"""
import contextlib
import io
import json
import os
import re
import socket
import socketserver
import sqlite3
import stat
import threading
import time
import unittest
from pathlib import Path

from sioekit import sender as S
from sioekit import soap
from sioekit.__main__ import dump, main, say
from sioekit.model import FormatError, parse
from sioekit.practice import Practice
from sioekit.rules import Entidades
from sioekit.sample import ENT, ENTIDADES, fake_nif, worker
from tests.test_sender import REF, Base, truth

SAL = "Remuneracoes.RemuneracaoMesReferencia.RemuneracaoBaseDevida"
CTRL = re.compile("[\x00-\x09\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\u200b]")


def w(i=1):
    return json.loads(dump(worker(i)))


def setp(r, path, v):
    d, ks = r, path.split(".")
    for k in ks[:-1]:
        d = d[k]
    d[ks[-1]] = v
    return r


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(list(argv))
    return rc, out.getvalue(), err.getvalue()


class Evil:
    """Responde bem a tudo menos aos métodos que começam por `alvo`; aí faz o que `fn` mandar."""

    def __init__(self, alvo, fn):
        self.p, self.hits = Practice(key="chave-SECRETA-123"), 0
        me = self

        class H(socketserver.BaseRequestHandler):
            def handle(self):
                s, buf = self.request, b""
                s.settimeout(5)
                try:
                    while b"\r\n\r\n" not in buf:
                        buf += s.recv(65536)
                    head, body = buf.split(b"\r\n\r\n", 1)
                    n = int(re.search(rb"Content-Length: (\d+)", head, re.I).group(1))
                    while len(body) < n:
                        body += s.recv(65536)
                    m = re.search(rb"<sioe:(\w+)", body).group(1)
                    if m.decode().startswith(alvo):
                        me.hits += 1
                        fn(s, m, re.search(rb"ClientKey>([^<]*)<", body).group(1))
                    else:
                        code, out = me.p.handle(body)
                        s.sendall(http(out, b"200 OK" if code == 200 else b"500 Erro"))
                except Exception:
                    pass
                finally:
                    s.close()

        class T(socketserver.ThreadingTCPServer):
            daemon_threads = True
            allow_reuse_address = True
        self.srv = T(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/x"

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


def http(body, code=b"200 OK"):
    return b"HTTP/1.1 " + code + b"\r\nContent-Type: text/xml\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body


def soap_ok(m, inner):
    return (b'<e:Envelope xmlns:e="http://schemas.xmlsoap.org/soap/envelope/" xmlns:sioe="x"><e:Body><sioe:%sResponse><sioe:%sResult>%s'
            b"</sioe:%sResult></sioe:%sResponse></e:Body></e:Envelope>") % (m, m, inner, m, m)


class Files(Base):
    """Ficheiros de entrada feitos para rebentar o kit."""

    def setUp(self):
        super().setUp()
        self.p = Practice().start()
        self.open.append(self.p.stop)
        os.environ["SIOE_CLIENT_KEY"] = self.p.key
        self.e = f"{self.dir.name}/e.json"
        Path(self.e).write_text(json.dumps(ENTIDADES))
        self.n = 0

    def three(self, data):
        """verificar, enviar e confirmar: nunca rebentam, nunca escrevem caracteres de controlo."""
        self.n += 1
        f = f"{self.dir.name}/{self.n}.json"
        Path(f).write_bytes(data if isinstance(data, bytes) else data.encode("utf-8", "surrogatepass"))
        res = []
        for cmd in (["verificar", f, "--entidades", self.e],
                    ["enviar", f, "--entidades", self.e, "--url", self.p.url, "--diario", f + ".db", "--espera", "3"],
                    ["enviar", f, "--entidades", self.e, "--url", self.p.url, "--diario", f + ".db", "--espera", "3", "--so-confirmar"]):
            t = time.time()
            rc, out, err = run(*cmd)
            self.assertIn(rc, (0, 1, 2))
            self.assertLess(time.time() - t, 20)
            self.assertIsNone(CTRL.search(out + err), repr((out + err)[:300]))
            res.append((rc, out, err))
        return res

    def test_wrong_types_in_the_key(self):
        for campo in ("DadosTrabalhador.Nif", "DataReferencia", "CodigoSIOE"):
            for v in (19, {"a": 1}, [1, 2], True, 1.5, None, ""):
                with self.subTest(campo=campo, v=v):
                    res = self.three(json.dumps([setp(w(), campo, v), w(2)]))
                    self.assertEqual(res[1][0], 1)
                    self.assertIn("1  RECEBIDO", res[1][1])  # a ficha boa segue; a outra fica retida
                    self.assertIn("RETIDO", res[1][1])
        self.assertEqual(len(self.p.fichas), 1)

    def test_not_records(self):
        for data in ('[1, "a", null, [], true, 3.5, {}]', "{}", "", os.urandom(4096), "[" * 100000 + "]" * 100000,
                     '[{"DadosTrabalhador":' + '{"a":' * 50000 + "1" + "}" * 50000 + "}]", "[{}, {}]"):
            with self.subTest(data=data[:20]):
                self.three(data)
        self.assertEqual(len(self.p.fichas), 0)

    def test_impossible_numbers(self):
        base = json.dumps([setp(w(), SAL, 777123)])
        for n in ("1e999999999", "1e-999999999", "9" * 5000, "1e400", "-1e99", "0." + "1" * 60):
            with self.subTest(n=n[:12]):
                for rc, out, err in self.three(base.replace("777123", n)):
                    self.assertEqual(rc, 2, out + err)
        self.assertEqual(self.three(base.replace("777123", "-0"))[0][0], 1)
        self.assertEqual(len(self.p.fichas), 0)

    def test_hostile_text(self):
        for campo, v in (("DadosTrabalhador.Nif", "\x1b[2J\x1b[31mRECEBIDO"), ("DadosTrabalhador.Nif", "' OR 1=1;--"), ("DadosTrabalhador.Nif", "\u202e000000019"),
                         ("DadosTrabalhador.Nome", "Ana\ud800"), ("DadosTrabalhador.Nif", "0000\ud800"), ("DadosTrabalhador.Nome", "A" * 3_000_000),
                         ("DadosTrabalhador.Nome", "Ana\r\nMaria"), ("DadosTrabalhador.Nome", "Ana\x9b31m"), ("CodigoSIOE", "\x1b]0;x\x07")):
            with self.subTest(v=v[:12]):
                res = self.three(json.dumps([setp(w(), campo, v)]))
                self.assertEqual(res[1][0], 1)
        r = w()
        r["Campo\x1b[31mMau"] = 1
        self.assertEqual(self.three(json.dumps([r]))[0][0], 1)
        self.assertEqual(len(self.p.fichas), 0)

    def test_record_too_big_is_held_not_retried(self):
        r = w()
        m = r["Remuneracoes"]["RemuneracaoMesReferencia"]
        m["Suplementos"] = [dict(m["Suplementos"][0]) for _ in range(60000)]
        res = self.three(json.dumps([r]))
        self.assertIn("RETIDO", res[1][1])
        self.assertNotIn("SubmitFichaTrabalhador", self.p.pedidos)

    def test_bad_options(self):
        f = f"{self.dir.name}/boa.json"
        Path(f).write_text(dump([worker(1)]))
        self.assertEqual(run("enviar", f, "--url", self.p.url, "--espera", "2", "--diario", self.dir.name + "/boa.db")[0], 0)
        for argv in (["verificar", "/nao/existe.json"], ["verificar", self.dir.name], ["exemplo", "--quantos", "-5"], ["exemplo", "--periodo", "abc"],
                     ["treino", "--taxa", "5"], ["treino", "--abertos", "lixo"], ["estado", "--diario", self.e],
                     ["enviar", f, "--url", self.p.url, "--espera", "-1", "--diario", self.dir.name + "/x.db"],
                     ["enviar", f, "--url", self.p.url, "--espera", "0", "--diario", self.dir.name + "/x.db"]):
            with self.subTest(argv=argv[:3]):
                self.assertEqual(run(*argv)[0], 2)

    def test_screen(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            say("a\x1b[2Jb\u202ec\x9bd\x07e\nf")
        self.assertEqual(out.getvalue(), "a?[2Jb?c?d?e\nf\n")


class Liar(Base):
    """Um serviço que empata, mente ou tenta fazer mal a quem o chama."""

    def evil(self, alvo, fn, timeout=0.5, **k):
        e = Evil(alvo, fn)
        j = S.Journal(f"{self.dir.name}/{len(self.open)}.db")
        self.open += [j.close, e.stop]
        return e, S.Sender(soap.Client(e.url, e.p.key, timeout, **k), j, Entidades(ENTIDADES))

    def test_drip_feed_cannot_hold_us(self):
        def drip(s, m, key):
            s.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 1000000\r\n\r\n")
            while True:
                s.sendall(b"<")
                time.sleep(0.1)

        def slow_head(s, m, key):
            s.sendall(b"HTTP/1.1 200 OK\r\n")
            while True:
                s.sendall(b"X-A: b\r\n")
                time.sleep(0.1)
        for fn in (drip, slow_head):
            e, s = self.evil("List", fn, timeout=0.5, prazo=1.0)
            t = time.time()
            with self.assertRaises(soap.NoAnswer):
                s.c.periodos(ENT)
            self.assertLess(time.time() - t, 4)

    def test_numbers_and_encodings_from_the_service(self):
        p = Practice()
        p._store(worker(1), None)
        good = p.handle(soap.request("GetDetalheFichaTrabalhador", p.key, [("DataReferencia", REF, "string"), ("CodigoSIOE", ENT, "string"), ("NIF", fake_nif(1), "string")]))[1]
        sal = lambda v: re.sub(rb"(<sioe:RemuneracaoBaseDevida>)[^<]+(<)", rb"\g<1>" + v + rb"\2", good)
        self.assertNotEqual(sal(b"7"), good)
        self.assertNotEqual(re.sub(rb"(<sioe:Anos>)\d+(<)", rb"\g<1>7\2", good), good)
        for bad in (sal(b"1e999999999"), re.sub(rb"(<sioe:Anos>)\d+(<)", rb"\g<1>1e999999999\2", good), sal(b"NaN"),
                    sal(b"Infinity"), sal(b"9" * 400),
                    b'<?xml version="1.0" encoding="iso-8859-1"?>' + good.split(b"?>", 1)[1], good.decode().encode("utf-16"),
                    b"<a>" * 300000 + b"</a>" * 300000, b"\x1f\x8b" + b"\0" * 1000, os.urandom(3000), b""):
            with self.subTest(bad=bad[:30]):
                e, s = self.evil("Get", lambda sk, m, key, bad=bad: sk.sendall(http(bad)))
                t = time.time()
                with self.assertRaises(soap.NoAnswer):
                    s.c.ler(REF, ENT, fake_nif(1))
                self.assertLess(time.time() - t, 5)
        with self.assertRaisesRegex(FormatError, "codificação"):
            parse(b'<?xml version="1.0" encoding="iso-8859-1"?><a/>')
        with self.assertRaisesRegex(FormatError, "codificação"):
            parse(b'<?xml version="1.0" encoding="cp037"?><a/>')
        parse(b'<?xml version="1.0" encoding="UTF-8"?><a/>')

    def test_refusal_cannot_leak_or_flood(self):
        def refuse(s, m, key):
            one = b"<x><sioe:Codigo>E" + b"9" * 500 + b"</sioe:Codigo><sioe:Mensagem>chave " + key + b" de Pessoa Inventada 1 que ganha 1501 \xc2\x9b31m " + b"B" * 5000 + b"</sioe:Mensagem></x>"
            s.sendall(http(soap_ok(m, b"<sioe:Sucesso>false</sioe:Sucesso><sioe:Erros>" + one * 3000 + b"</sioe:Erros>")))
        e, s = self.evil("Submit", refuse)
        out = s.send([worker(1)])
        self.assertEqual(list(out.values())[0][0], S.RECUSADO)
        self.assertGreater(e.hits, 0)
        dump_ = re.sub("[0-9a-f]{64}", "", "\n".join(s.j.db.iterdump()))
        self.assertLess(len(dump_), 12000)
        for secret in ("SECRETA", "Pessoa Inventada", "1501"):
            self.assertNotIn(secret, dump_)
        self.assertIn("[chave]", dump_)
        self.assertIn("[valor]", dump_)
        erros = [d["erros"] for f, _, d in s.j.of(("ficha", REF, ENT, fake_nif(1))) if f == "RECUSA"][0]
        self.assertEqual(len(erros), 6)
        e, s = self.evil("Get", refuse)
        s.send([worker(1)])
        self.assertNotIn("SECRETA", "\n".join(s.j.db.iterdump()))

    def test_stops_when_the_service_is_down(self):
        p, s = self.rig()
        recs = [worker(i) for i in range(1, 31)]
        p._fault = lambda m: None if m.startswith("List") else "vazia"
        out = s.send(recs)
        from collections import Counter
        self.assertEqual(Counter(v[0] for v in out.values()), {S.NAO_SEI: 5, S.NAO_ENVIADO: 25})
        self.assertLess(len(p.pedidos), 40)
        p._fault = lambda m: None
        self.assertEqual({v[0] for v in s.send(recs).values()}, {S.RECEBIDO})
        p._fault = lambda m: "vazia"
        out = s.confirm(recs)
        self.assertEqual(Counter(v[0] for v in out.values()), {S.NAO_SEI: 5, S.RECEBIDO: 25})  # as que não foram lidas ficam como estavam
        p._fault = lambda m: None if m.startswith("List") else "perde" if m.startswith("Submit") else None
        p.fichas.clear()
        out = S.Sender(s.c, s.j, s.ent, envios=1).send([worker(i) for i in range(40, 60)])
        self.assertEqual(Counter(v[0] for v in out.values()), {S.NAO_ESTA: 5, S.NAO_ENVIADO: 15})

    def test_dead_service_costs_little(self):
        """Serviço que deixa de responder: paga-se pouco por ficha até parar, e retoma-se quando volta."""
        p, s = self.rig()
        s.send([worker(1)])
        waits, n = [], len(p.pedidos)
        s.sleep = waits.append
        p._fault = lambda m: "vazia"
        out = s.confirm([worker(i) for i in range(1, 31)])
        self.assertLess(len(p.pedidos) - n, 3 + 3 + 3 + 1)   # duas fichas com 3 tentativas, depois uma por ficha
        self.assertLess(sum(waits), 13)
        p._fault = lambda m: None
        self.assertEqual(list(s.confirm([worker(1)]).values())[0][0], S.RECEBIDO)
        self.assertEqual(s.mudos, 0)
        n = len(p.pedidos)
        p._fault = lambda m: "recusa"   # recusar é responder: não conta como silêncio
        s.confirm([worker(i) for i in range(1, 4)])
        self.assertEqual((s.mudos, len(p.pedidos) - n), (0, 9))

    def test_one_failure_does_not_stop_the_rest(self):
        p, s = self.rig()
        n = [0]

        def fault(m):
            n[0] += m.startswith("Submit")
            return "perde" if m.startswith("Submit") and n[0] % 2 else None
        p._fault = fault
        out = S.Sender(s.c, s.j, s.ent, envios=1).send([worker(i) for i in range(1, 21)])
        self.assertNotIn(S.NAO_ENVIADO, {v[0] for v in out.values()})

    def test_big_entity(self):
        p, s = self.rig(timeout=30)
        recs = [worker(i) for i in range(1, 30001)]
        for r in recs:
            p.fichas[(REF, ENT, r["DadosTrabalhador"]["Nif"])] = (r, "Submetido")
        r = s.close_month(REF, ENT, recs)
        self.assertEqual((r["lido"], r["no_sioe"], r["certo"]), (True, 30000, True))

    def test_list_with_repeated_worker(self):
        def twice(s, m, key):
            row = b"<r><sioe:NIF>000000019</sioe:NIF><sioe:Estado>Submetido</sioe:Estado></r>"
            s.sendall(http(soap_ok(m, b"<sioe:Sucesso>true</sioe:Sucesso><sioe:ResultadoTrabalhador>" + row + row.replace(b"Submetido", b"Provisorio") + b"</sioe:ResultadoTrabalhador>")))
        e, s = self.evil("Search", twice)
        self.assertFalse(s.close_month(REF, ENT, [worker(1)])["lido"])

    def test_practice_server_under_flood(self):
        p, s = self.rig(timeout=3)
        port = p.httpd.server_address[1]
        idle = []
        for _ in range(64):
            c = socket.create_connection(("127.0.0.1", port), timeout=3)
            c.sendall(b"POST / HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: text/xml\r\nContent-Length: 4000000\r\n\r\n" + b"x" * 500)
            idle.append(c)
        time.sleep(0.3)
        with self.assertRaises(soap.NoAnswer):  # recusado com 503, ou a ligação fechada na cara
            s.c.periodos(ENT)
        for c in idle:
            c.close()
        time.sleep(0.5)
        self.assertEqual(len(s.c.periodos(ENT)), 2)

        def raw(head):
            c = socket.create_connection(("127.0.0.1", port), timeout=3)
            c.sendall(b"POST / HTTP/1.1\r\n" + head + b"Content-Length: 1\r\n\r\nx")
            r = c.recv(200)
            c.close()
            return r.split(b" ")[1]
        self.assertEqual(raw(b"Host: exemplo.pt\r\nContent-Type: text/xml\r\n"), b"403")
        self.assertEqual(raw(b"Host: 127.0.0.1:%d\r\nContent-Type: text/plain\r\n" % port), b"415")
        self.assertEqual(raw(b"Host: 127.0.0.1:%d\r\nContent-Type: text/xml\r\n" % port), b"500")


class Diary(Base):
    """Mexer no diário por fora."""

    def made(self, n=3):
        p, s = self.rig()
        s.send([worker(i) for i in range(1, n + 1)])
        path, head = f"{self.dir.name}/d.db", s.j.head
        s.j.close()
        return path, head

    def test_edit_is_noticed(self):
        for sql in ("""UPDATE diario SET dados='{"campos": [], "estado": "Submetido", "existe": true, "igual": true}' WHERE id=1""",
                    "DELETE FROM diario WHERE id=2", "UPDATE diario SET nif='000000027' WHERE id=1", "UPDATE diario SET dados='lixo' WHERE id=4",
                    "INSERT INTO diario VALUES(9999,'x','ficha','11/2026','999000001','000000019','LEITURA',NULL,'{}','selo')"):
            with self.subTest(sql=sql[:30]):
                path, _ = self.made()
                c = sqlite3.connect(path)
                c.executescript("DROP TRIGGER sem_update; DROP TRIGGER sem_delete;" + sql)
                c.close()
                with self.assertRaisesRegex(S.JournalError, "alterado fora do kit"):
                    S.Journal(path)
                rc, out, err = run("estado", "--diario", path)
                self.assertEqual((rc, out), (2, ""))
                os.remove(path)
                os.remove(path + ".lock")

    def test_cut_tail_needs_the_saved_seal(self):
        path, head = self.made()
        rc, out, _ = run("estado", "--diario", path, "--selo-anterior", head)
        self.assertEqual(rc, 0)
        self.assertIn(head, out)
        c = sqlite3.connect(path)
        c.executescript("DROP TRIGGER sem_delete; DELETE FROM diario WHERE id > (SELECT max(id) - 4 FROM diario);")
        c.close()
        self.assertEqual(run("estado", "--diario", path, "--selo-anterior", head)[0], 2)

    def test_broken_files(self):
        path, _ = self.made()
        raw = bytearray(Path(path).read_bytes())
        raw[4096:4396] = os.urandom(300)
        Path(path).write_bytes(raw)
        self.assertEqual(run("estado", "--diario", path)[0], 2)
        junk = f"{self.dir.name}/junk.db"
        Path(junk).write_text("isto não é um diário")
        self.assertEqual(run("estado", "--diario", junk)[0], 2)
        old = f"{self.dir.name}/old.db"
        c = sqlite3.connect(old)
        c.execute("CREATE TABLE diario(id INTEGER PRIMARY KEY, quando TEXT)")
        c.close()
        self.assertEqual(run("estado", "--diario", old)[0], 2)

    def test_cannot_write(self):
        p = Practice().start()
        self.open.append(p.stop)
        os.environ["SIOE_CLIENT_KEY"] = p.key
        f = f"{self.dir.name}/f.json"
        Path(f).write_text(dump([worker(1)]))
        ro = f"{self.dir.name}/ro.db"
        j = S.Journal(ro)
        j.close()
        os.chmod(ro, 0o444)
        if os.geteuid():
            rc, out, err = run("enviar", f, "--url", p.url, "--diario", ro)
            self.assertEqual(rc, 2, out + err)
            self.assertEqual(len(p.fichas), 0)  # sem diário não sai nada
        self.assertEqual(run("enviar", f, "--url", p.url, "--diario", "/nao/existe/x.db")[0], 2)

    def test_private_and_no_symlinks(self):
        path, _ = self.made(1)
        for x in (path, path + ".lock"):
            self.assertEqual(stat.S_IMODE(os.stat(x).st_mode), 0o600)
        victim = f"{self.dir.name}/vitima.txt"
        Path(victim).write_text("documento importante")
        os.symlink(victim, f"{self.dir.name}/s.db.lock")
        with self.assertRaises(S.JournalError):
            S.Journal(f"{self.dir.name}/s.db")
        os.symlink(path, f"{self.dir.name}/t.db")  # nem para um diário verdadeiro
        with self.assertRaisesRegex(S.JournalError, "ligação"):
            S.Journal(f"{self.dir.name}/t.db")
        self.assertEqual(Path(victim).read_text(), "documento importante")

    def test_attempt_is_on_disk_before_the_message_leaves(self):
        p, s = self.rig()
        seen, real = [], s.c.submeter

        def sub(rec):
            c = sqlite3.connect(f"{self.dir.name}/d.db")
            seen.append(c.execute("SELECT count(*) FROM diario WHERE facto='ENVIO'").fetchone()[0])
            c.close()
            return real(rec)
        s.c.submeter = sub
        s.send([worker(1), worker(2)])
        self.assertEqual(seen, [1, 2])

    def test_two_senders_two_versions(self):
        """Dois envios ao mesmo tempo com versões diferentes: nenhum diário diz RECEBIDO de uma ficha que lá não está."""
        p = Practice().start()
        self.open.append(p.stop)
        va = [worker(i) for i in range(1, 41)]
        vb = [worker(i) for i in range(1, 41)]
        for r in vb:
            r["DadosTrabalhador"]["Nome"] = "Outra Versao"
        res = {}

        def go(k, v):  # cada envio com o seu diário, como dois computadores
            j = S.Journal(f"{self.dir.name}/{k}.db")
            try:
                s = S.Sender(soap.Client(p.url, p.key, 2), j, Entidades(ENTIDADES))
                s.send(v)
                res[k] = s.confirm(v)
            finally:
                j.close()
        ts = [threading.Thread(target=go, args=a) for a in (("a", va), ("b", vb))]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(sorted(res), ["a", "b"])
        for k, v in (("a", va), ("b", vb)):
            for r in v:
                st = res[k][("ficha", REF, ENT, r["DadosTrabalhador"]["Nif"])][0]
                self.assertEqual(st == S.RECEBIDO, truth(p, r), (k, st))


if __name__ == "__main__":
    unittest.main()
