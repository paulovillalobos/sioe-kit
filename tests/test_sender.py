"""A pergunta de todos estes testes: alguma vez o kit diz RECEBIDO sem ser verdade?

A verdade lê-se diretamente na memória da cópia de treino, não através do kit.
"""
import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from decimal import Decimal
from pathlib import Path

from sioekit import sender as S
from sioekit.model import FormatError, canon, diff, fingerprint, from_xml, load_json, parse
from sioekit.practice import ESCRITA, FALHAS, LEITURA, Practice
from sioekit.rules import Entidades
from sioekit.sample import ENT, ENTIDADES, OUTRA, fake_nif, worker
from sioekit.soap import Client, NoAnswer

REF = "11/2026"
RUIDO, SEMENTE = int(os.environ.get("RONDAS", "12")), int(os.environ.get("SEMENTE", "0"))


def truth(p, rec):
    hit = p.fichas.get((rec["DataReferencia"], rec["CodigoSIOE"], rec["DadosTrabalhador"]["Nif"]))
    return bool(hit) and hit[1] == "Submetido" and canon(hit[0], "FichaTrabalhador") == canon(rec, "FichaTrabalhador")


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.open = []

    def tearDown(self):
        for x in self.open:
            x()
        self.dir.cleanup()

    def rig(self, name="d", timeout=0.15, **k):
        p = Practice(hang=0.3, **k).start()
        j = S.Journal(f"{self.dir.name}/{name}.db")
        self.open += [j.close, p.stop]
        return p, S.Sender(Client(p.url, p.key, timeout), j, Entidades(ENTIDADES))

    def one(self, s, rec, **k):
        return list(s.send([rec], **k).values())[0][0]


class Send(Base):
    def test_good(self):
        p, s = self.rig()
        recs = [worker(i) for i in range(1, 11)]
        self.assertEqual({v[0] for v in s.send(recs).values()}, {S.RECEBIDO})
        self.assertTrue(all(truth(p, r) for r in recs))
        n = p.pedidos.count("SubmitFichaTrabalhador")
        s.send(recs)
        self.assertEqual(p.pedidos.count("SubmitFichaTrabalhador"), n, "repetir não pode reenviar")

    def test_each_write_fault(self):
        # esperado quando a falha acontece uma vez, e quando acontece sempre
        once = {"provisorio": S.PROVISORIO, "perde_campo": None, "corta_valor": None}
        for f in ESCRITA:
            with self.subTest(f):
                p, s = self.rig(f)
                r = worker(1)
                s.c.periodos(ENT)
                orig = p._fault
                left = [1]

                def fault(m, orig=orig, left=left, f=f, p=p):
                    if m == "SubmitFichaTrabalhador" and left[0]:
                        left[0] -= 1
                        p.injetadas.append((m, f))
                        return f
                p._fault = fault
                st = self.one(s, r)
                self.assertEqual(p.injetadas, [("SubmitFichaTrabalhador", f)])
                if f in once:
                    self.assertNotEqual(st, S.RECEBIDO)
                    self.assertFalse(truth(p, r))
                    if once[f]:
                        self.assertEqual(st, once[f])
                else:
                    self.assertEqual(st, S.RECEBIDO)
                    self.assertTrue(truth(p, r))

                p, s = self.rig(f + "_sempre")
                p._fault = lambda m, f=f: f if m == "SubmitFichaTrabalhador" else None
                st = self.one(s, r)
                self.assertEqual(st == S.RECEBIDO, truth(p, r), st)
                if f == "recusa":
                    self.assertEqual(st, S.RECUSADO)
                if f == "perde":
                    self.assertEqual(st, S.NAO_ESTA)

    def test_each_read_fault(self):
        for f in LEITURA:
            with self.subTest(f):
                p, s = self.rig(f)
                s.send([worker(1, "10/2026"), worker(2)])
                r = worker(1)
                r["Remuneracoes"]["RemuneracaoMesReferencia"]["Suplementos"][0]["Valor"] = Decimal("99.00")
                p._fault = lambda m, f=f: f if m == "GetDetalheFichaTrabalhador" else None
                st = self.one(s, r)
                if f == "antiga":  # depois de reenviar, a versão anterior já é a nossa
                    self.assertEqual(st == S.RECEBIDO, truth(p, r))
                else:
                    self.assertEqual(st, S.NAO_SEI)

    def test_stale_read_is_not_confirmation(self):
        p, s = self.rig()
        s.send([worker(1)])
        r = worker(1)
        r["DadosTrabalhador"]["Nome"] = "Versao Nova"
        s.envios = 1
        p._fault = lambda m: {"SubmitFichaTrabalhador": "perde", "GetDetalheFichaTrabalhador": None}.get(m)
        self.assertEqual(self.one(s, r), S.DIFERENTE)
        self.assertFalse(truth(p, r))

    def test_one_good_read_is_not_enough(self):
        """O caso encontrado na tempestade: lá está um valor errado e uma leitura antiga parece perfeita."""
        for leituras, esperado in ((["errada", "boa", "errada"], S.DIFERENTE), (["errada", "boa", "boa", "boa"], S.RECEBIDO),
                                   (["errada", "boa", "boa", "nada"], S.NAO_SEI), (["boa", "errada"], S.DIFERENTE), (["boa", "nada"], S.NAO_SEI), (["boa", "boa"], S.RECEBIDO)):
            with self.subTest(leituras):
                p, s = self.rig("-".join(leituras) + esperado[:3])
                r, bad = worker(1), worker(1)
                bad["Remuneracoes"]["RemuneracaoMesReferencia"]["RemuneracaoBaseDevida"] = Decimal("150")
                fila, vistas = list(leituras), [0]

                def ler(*a):
                    vistas[0] += 1
                    if vistas[0] == 1:
                        return [], None
                    x = fila.pop(0) if len(fila) > 1 else fila[0]
                    if x == "nada":
                        raise NoAnswer("x")
                    return [r if x == "boa" else bad], "Submetido"
                s.c.ler = ler
                self.assertEqual(self.one(s, r), esperado)

    def test_confirmed_then_unreadable(self):
        p, s = self.rig()
        self.assertEqual(self.one(s, worker(1)), S.RECEBIDO)
        p._fault = lambda m: "vazia"
        self.assertEqual(list(s.confirm([worker(1)]).values())[0][0], S.NAO_SEI)

    def test_portal_edit_seen_by_confirm_is_still_not_ours(self):
        p, s = self.rig()
        s.send([worker(1)])
        other = worker(1)
        other["DadosTrabalhador"]["Nome"] = "Corrigido no Portal"
        p._store(other, None)
        self.assertEqual(list(s.confirm([worker(1)]).values())[0][0], S.DIFERENTE)
        self.assertEqual(self.one(s, worker(1)), S.ALTERADO)
        self.assertEqual(p.fichas[(REF, ENT, fake_nif(1))][0], other)

    def test_http_202_is_not_an_answer(self):
        """202 quer dizer que alguém no caminho aceitou a mensagem, não que o SIOE+ a tratou."""
        p, s = self.rig()
        real = p.handle
        p.handle = lambda raw: (202, real(raw)[1])
        with self.assertRaises(NoAnswer):
            s.c.submeter(worker(1))

    def test_period(self):
        p, s = self.rig()
        self.assertEqual(self.one(s, worker(1, "09/2026")), S.RETIDO)
        p._fault = lambda m: "vazia" if m.startswith("ListPeriodos") else None
        self.assertEqual(self.one(s, worker(1)), S.NAO_SEI)
        self.assertEqual(p.pedidos.count("SubmitFichaTrabalhador"), 0)

    def test_order_of_months(self):
        p, s = self.rig()
        seen, orig = [], p._store
        p._store = lambda rec, f: (seen.append(rec["DataReferencia"]), orig(rec, f))
        s.send([worker(1, "11/2026"), worker(2, "10/2026"), worker(1, "10/2026")])
        self.assertEqual(seen, ["10/2026", "10/2026", "11/2026"])

    def test_bad_never_leaves(self):
        p, s = self.rig()
        a, b, c = worker(1), worker(2), worker(3)
        a["DadosTrabalhador"]["Sexo"] = "01"
        b["Remuneracoes"]["RemuneracaoMesReferencia"]["Suplementos"] = []
        out = s.send([a, b, c, dict(c)])
        self.assertEqual({v[0] for v in out.values()}, {S.RETIDO})
        self.assertNotIn("SubmitFichaTrabalhador", p.pedidos)
        self.assertEqual(self.one(s, b, incompletas=True), S.PROVISORIO)
        self.assertEqual(self.one(s, a, incompletas=True), S.RETIDO)

    def test_portal_edit_is_not_overwritten(self):
        p, s = self.rig()
        r = worker(1)
        s.send([r])
        k = (REF, ENT, r["DadosTrabalhador"]["Nif"])
        fixed = worker(1)
        fixed["DadosTrabalhador"]["Nome"] = "Nome Corrigido no Portal"
        p.fichas[k] = (fixed, "Submetido")
        self.assertEqual(self.one(s, r), S.ALTERADO)
        self.assertEqual(p.fichas[k][0], fixed)
        r2 = worker(1)
        r2["DadosTrabalhador"]["Nome"] = "Nova Versao Nossa"
        self.assertEqual(self.one(s, r2), S.ALTERADO)
        self.assertEqual(self.one(s, r2, substituir=[k[2]]), S.RECEBIDO)
        self.assertTrue(truth(p, r2))

    def test_portal_edit_not_ours_first_time(self):
        p, s = self.rig()
        other = worker(1)
        other["DadosTrabalhador"]["Nome"] = "Registo Feito a Mao"
        p._store(other, None)
        self.assertEqual(self.one(s, worker(1)), S.ALTERADO)

    def test_our_own_update_goes_through(self):
        p, s = self.rig()
        s.send([worker(1)])
        r = worker(1)
        r["DadosTrabalhador"]["Nome"] = "Nome Novo"
        self.assertEqual(self.one(s, r), S.RECEBIDO)
        self.assertTrue(truth(p, r))

    def test_late_old_message_is_caught(self):
        """Uma mensagem antiga, presa no caminho, chega depois da nova."""
        p, s = self.rig()
        old, new = worker(1), worker(1)
        new["DadosTrabalhador"]["Nome"] = "Versao Nova"
        s.send([old])
        self.assertEqual(self.one(s, new), S.RECEBIDO)
        p._store(old, None)
        self.assertEqual(list(s.confirm([new]).values())[0][0], S.DIFERENTE)

    def test_zero_is_not_missing(self):
        p, s = self.rig()
        r = worker(1)
        r["Remuneracoes"]["RemuneracaoMesReferencia"]["Suplementos"][0]["Valor"] = 0
        self.assertEqual(self.one(s, r), S.RECEBIDO)
        stored = p.fichas[(REF, ENT, r["DadosTrabalhador"]["Nif"])][0]
        self.assertEqual(stored["Remuneracoes"]["RemuneracaoMesReferencia"]["Suplementos"][0]["Valor"], 0)
        del stored["Remuneracoes"]["RemuneracaoMesReferencia"]["Suplementos"][0]["Valor"]
        self.assertNotEqual(list(s.confirm([r]).values())[0][0], S.RECEBIDO)

    def test_exits(self):
        p, s = self.rig()
        x = {"NIF": fake_nif(1), "DataSaida": "2026-11-15", "MotivoSaida": "2", "SubmotivoSaida": "207"}
        go = lambda y: list(s.send_exits(REF, ENT, [y]).values())[0][0]
        self.assertEqual(go(x), S.RETIDO)
        s.send([worker(1)])
        self.assertEqual(go({**x, "SubmotivoSaida": "101"}), S.RETIDO)
        self.assertEqual(go(x), S.RECEBIDO)
        self.assertEqual(p.saidas[(REF, ENT, x["NIF"])], x)
        s.send([worker(2)])
        p._fault = lambda m: "perde" if m == "SubmitSaidaTrabalhador" else None
        self.assertEqual(go({**x, "NIF": fake_nif(2)}), S.NAO_ESTA)

    def test_close_month(self):
        p, s = self.rig()
        recs = [worker(i) for i in range(1, 5)]
        s.send(recs)
        self.assertTrue(s.close_month(REF, ENT, recs, recs)["certo"])
        p._store(worker(9), "provisorio")
        r = s.close_month(REF, ENT, recs[:3] + [worker(8)], recs + [worker(7), worker(6)], [{"NIF": fake_nif(6)}])
        self.assertEqual((r["em_falta"], r["a_mais"], r["por_completar"], r["do_mes_anterior_em_falta"], r["certo"]),
                         ([fake_nif(8)], [fake_nif(4), fake_nif(9)], [fake_nif(9)], [fake_nif(7)], False))
        p._fault = lambda m: "vazia"
        self.assertFalse(s.close_month(REF, ENT, recs)["certo"])


class Storm(Base):
    def test_storm(self):
        said = true = false = naive = 0
        for seed in range(SEMENTE, SEMENTE + RUIDO):
            p, s = self.rig(f"t{seed}", seed=seed, taxa=0.35, timeout=0.08)
            recs = [worker(i) for i in range(1, 5)]
            for r in recs:  # como faz hoje quem confia na resposta: Sucesso = entregue
                try:
                    s.c.submeter(worker(int(r["DadosTrabalhador"]["Nif"][:8]) + 100))
                    r100 = worker(int(r["DadosTrabalhador"]["Nif"][:8]) + 100)
                    naive += not truth(p, r100)
                except Exception:
                    pass
            for _ in range(2):
                out = s.send(recs)
            p.taxa = 0
            for r in recs:
                st = out[("ficha", REF, ENT, r["DadosTrabalhador"]["Nif"])][0]
                ok = truth(p, r)
                said += st == S.RECEBIDO
                false += st == S.RECEBIDO and not ok
                true += ok
                if st == S.RECEBIDO and not ok:
                    k = (REF, ENT, r["DadosTrabalhador"]["Nif"])
                    print("\nFALSO", seed, k, "\nlá:", p.fichas[k][1], diff(r, p.fichas[k][0]), "\nfalhas:", p.injetadas, "\ndiário:")
                    print("\n".join(map(str, s.j.of(("ficha", *k)))))
            p.stop()
            s.j.close()
            self.open = self.open[:-2]
        print(f"\n[tempestade] {RUIDO * 4} fichas, 35% de falhas: {said} RECEBIDO, {false} falsos; de facto lá: {true}; "
              f"quem confia só na resposta teria {naive} falsos em {RUIDO * 4}")
        self.assertEqual(false, 0)
        self.assertGreater(said, RUIDO * 2)
        self.assertGreater(naive, 0)


class Diary(Base):
    def test_only_adds_and_holds_no_values(self):
        p, s = self.rig()
        r = worker(1)
        p.falhar("vazia")
        s.send([r])
        p.fichas[(REF, ENT, r["DadosTrabalhador"]["Nif"])][0]["DadosTrabalhador"]["Nome"] = "Outro Nome"
        s.confirm([r])
        for q in ("UPDATE diario SET facto='LEITURA'", "DELETE FROM diario"):
            with self.assertRaises(sqlite3.DatabaseError):
                s.j.db.execute(q)
        dump = re.sub("[0-9a-f]{64}", "", "\n".join(s.j.db.iterdump()))  # sem os selos: um selo pode ter «1501» por acaso
        for secret in (p.key, "Pessoa Inventada", "Outro Nome", "1501", "1966-06"):
            self.assertNotIn(secret, dump)

    def test_one_at_a_time(self):
        self.rig("x")
        with self.assertRaises(RuntimeError):
            S.Journal(f"{self.dir.name}/x.db")

    def test_killed_midway(self):
        """kill -9 a meio, em momentos diferentes; depois repete-se o comando."""
        p = Practice(hang=0.1).start()
        self.open.append(p.stop)
        root = Path(__file__).resolve().parent.parent
        f, e = Path(self.dir.name, "f.json"), Path(self.dir.name, "e.json")
        run = lambda *a: [sys.executable, "-m", "sioekit", *a]
        env = {**os.environ, "SIOE_CLIENT_KEY": p.key}
        f.write_text(subprocess.run(run("exemplo", "--quantos", "40"), cwd=root, capture_output=True, text=True).stdout)
        e.write_text(json.dumps(ENTIDADES))
        killed = 0
        for t in (0.15, 0.2, 0.25, 0.3, 0.4):
            db = f"{self.dir.name}/k{t}.db"
            p.fichas.clear()
            cmd = run("enviar", str(f), "--url", p.url, "--diario", db, "--entidades", str(e))
            proc = subprocess.Popen(cmd, cwd=root, env=env, stdout=subprocess.PIPE)
            time.sleep(t)
            proc.send_signal(signal.SIGKILL)
            killed += proc.wait() == -signal.SIGKILL
            proc.stdout.close()
            r = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("40  RECEBIDO", r.stdout)
            self.assertEqual(len(p.fichas), 40)
        self.assertGreater(killed, 0)


class Edges(unittest.TestCase):
    def test_only_this_machine(self):
        for u in ("https://127.0.0.1/x", "http://exemplo.pt/", "http://127.0.0.1.exemplo.pt/", "http://127.0.0.1@exemplo.pt/", "http://10.0.0.1/", "file:///etc/passwd"):
            with self.assertRaises(ValueError):
                Client(u, "k")
        with self.assertRaises(ValueError):
            Client("http://127.0.0.1:1/", None)

    def test_no_official_address_inside(self):
        root = Path(__file__).resolve().parent.parent
        for f in root.rglob("*"):
            if f.suffix in (".py", ".json", ".md") and f.name != "test_sender.py":
                for bad in ("ql-wfs", "pp-wfs", ".svc", "SyncProxy"):
                    self.assertNotIn(bad, f.read_text("utf-8"), f)

    def test_parser(self):
        for bad in (b"", b"<a>", b"<!DOCTYPE a><a/>", b"<!DOCTYPE a [<!ENTITY x 'y'>]><a>&x;</a>", b"\x00", "<!DOCTYPE a><a/>".encode("utf-16")):
            with self.assertRaises(FormatError):
                parse(bad)
        with self.assertRaises(FormatError):
            load_json('{"a":1,"a":2}')
        with self.assertRaises(FormatError):
            load_json('{"a":NaN}')

    def test_compare(self):
        a, b = worker(1), worker(1)
        b["Remuneracoes"]["RemuneracaoMesReferencia"]["RemuneracaoBaseDevida"] = Decimal("1501.0")
        self.assertEqual(diff(a, b), [])
        self.assertEqual(fingerprint(a), fingerprint(b))
        b["DadosTrabalhador"]["Morada"]["Freguesia"] = "110602"
        self.assertEqual(diff(a, b), ["DadosTrabalhador.Morada.Freguesia"])
        b = worker(1)
        a["DadosTrabalhador"]["ProtecaoSocial"][0]["DeficienciaDoencaCronica"] = None
        self.assertEqual(diff(a, b), ["DadosTrabalhador.ProtecaoSocial"])

    def test_bad_key_and_wrong_server(self):
        p = Practice().start()
        try:
            from sioekit.soap import Refused
            with self.assertRaises(Refused):
                Client(p.url, "errada").periodos(ENT)
        finally:
            p.stop()
        with self.assertRaises(NoAnswer):
            Client(p.url, "k", 0.2).periodos(ENT)


if __name__ == "__main__":
    unittest.main()
