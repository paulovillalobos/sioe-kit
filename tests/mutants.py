"""Estraga o código de propósito, uma linha de cada vez, e confirma que os testes dão por isso."""
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
M = [
    ("sender.py", 'if d.get("estado") != "Submetido":', "if False:"),
    ("sender.py", "2 if all(good) else 3", "2"),
    ("sender.py", "2 if all(good) else 3", "1 if all(good) else 3"),
    ("sender.py", "tem == 0 or tem >= precisa", "True"),
    ("sender.py", 'if d.get("existe") and d.get("igual"):', 'if d.get("existe"):'),
    ("sender.py", 'if facto in ("ENVIO", "SEM_LEITURA"):', 'if facto == "ENVIO":'),
    ("sender.py", "elif there and fingerprint(there, tipo) != self.j.ours(key) and not substituir:", "elif False:"),
    ("sender.py", 'if f == "LEITURA" and d.get("igual")', 'if f == "LEITURA"'),
    ("sender.py", 'if len(recs) > 1:', "if False:"),
    ("sender.py", "elif ref not in abertos[ent]:", "elif False:"),
    ("sender.py", "if abertos[ent] is None:", "if False:"),
    ("sender.py", "!= (nif, ref, ent):", "== 1:"),
    ("sender.py", "retido = None if r.criavel and (r.completa or incompletas) else", "retido = None if True else"),
    ("sender.py", "retido = None if r.criavel and (r.completa or incompletas) else", "retido = None if r.criavel else"),
    ("sender.py", "calado = self.mudos >= 2 * self.leituras", "calado = False"),
    ("sender.py", "self.mudos = self.mudos + 1 if isinstance(e, NoAnswer) else 0", "self.mudos += 1"),
    ("sender.py", "if agora not in (antes, mine):", "if False:"),
    ("sender.py", 'elif not got[0] or got[1] != "Submetido":', "elif False:"),
    ("sender.py", "fcntl.LOCK_EX | fcntl.LOCK_NB", "fcntl.LOCK_SH | fcntl.LOCK_NB"),
    ("sender.py", "BEFORE UPDATE ON diario BEGIN SELECT RAISE(ABORT, 'o diário só acrescenta')", "BEFORE UPDATE ON diario BEGIN SELECT 1"),
    ("sender.py", "- set(got)), \"a_mais\"", ") , \"a_mais\""),
    ("sender.py", 'if got[n] != "Submetido"', "if False"),
    ("sender.py", "range(self.envios)", "range(1)"),
    ("sender.py", "sorted(keyed, key=lambda k: (pmonth(k[1], True) or (0, 0), k))", "list(keyed)"),
    ("soap.py", 'if ok.text.strip() in ("false", "0"):', "if False:"),
    ("soap.py", 'u.hostname not in ("127.0.0.1", "localhost", "::1")', "False"),
    ("soap.py", "if status != 200:", "if False:"),
    ("model.py", 'return v is None or v == "" or v == [] or v == {}', "return not v and v is not False"),
    ("model.py", 'if b"<!DOCTYPE" in data', "if False and data"),
    ("model.py", 'if x == y:', "if x == y or path.endswith('Freguesia'):"),
    ("model.py", 'raise FormatError(f"campo repetido no ficheiro: {k}")', "pass"),
    ("sender.py", 'if facto == "ENVIO":\n            self.commit()', 'if False:\n            self.commit()'),
    ("sender.py", "ok = row[0] == n and row[9] == seal(prev, row[1:9]) and", "ok = row[0] == n and"),
    ("sender.py", "if seguidas >= self.parar:\n                self.j.add(key, \"PARADO\", motivo=f\"o serviço falhou", "if False:\n                self.j.add(key, \"PARADO\", motivo=f\"o serviço falhou"),
    ("sender.py", "elif seguidas >= self.parar:", "elif False:"),
    ("sender.py", "seguidas = seguidas + 1 if self._falhou(key) else 0", "seguidas = seguidas + 1"),
    ("sender.py", 'path + ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600', 'path + ".lock", os.O_RDWR | os.O_CREAT, 0o600'),
    ("sender.py", 'path + ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600', 'path + ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644'),
    ("sender.py", "if os.path.islink(path):", "if False:"),
    ("sender.py", 'texto = texto.replace(s, "[valor]")', "pass"),
    ("sender.py", "parado = parado or d\n            continue", "return NAO_ENVIADO, d"),
    ("soap.py", 'str(texto).replace(self.key, "[chave]")[:n]', "str(texto)[:n]"),
    ("soap.py", "for e in lista[:5]]", "for e in lista]"),
    ("soap.py", "corta.start()", "pass"),
    ("soap.py", "if len(data) > MAX_BYTES:", "if False:"),
    ("soap.py", "if not nif or nif in out:", "if False:"),
    ("soap.py", "if not timeout > 0:", "if False:"),
    ("model.py", "if not NUM.match(text.strip()):", "if False:"),
    ("model.py", "        if abs(d.adjusted()) > 30:\n            raise FormatError", "        if False:\n            raise FormatError"),
    ("model.py", '(enc and enc.group(1).lower() not in (b"utf-8", b"utf8"))', "False"),
    ("model.py", 'return BAD_CHARS.sub("?", v)[:64]', "return v"),
    ("model.py", 'return "" if n is None or empty(v) else f"(inválido na ficha {n})"', "return v"),
    ("practice.py", "if not self.vagas.acquire(blocking=False):", "if False:"),
    ("practice.py", 'if host not in ("127.0.0.1", "localhost", "::1"):', "if False:"),
    ("practice.py", 'if "xml" not in (self.headers.get("Content-Type") or ""):', "if False:"),
    ("__main__.py", 'print("".join(c if c in "\\n\\t" or unicodedata.category(c)[0] != "C" else "?" for c in str(text)))', "print(str(text))"),
    ("__main__.py", "if a.selo_anterior and not j.has_seal(a.selo_anterior):", "if False:"),
    ("__main__.py", "if not 0 <= a.taxa <= 1 or", "if"),
    ("excel.py", "if len(hits) > 1:", "if False:"),
    ("excel.py", "campo = next((c for k, c in CTX.get(t, ()) if k in ctx), None)", "campo = next((c for k, c in CTX.get(t, ())), None)"),
    ("excel.py", "if campo is None and t not in CTX:", "if campo is None:"),
    ("excel.py", "if all(i not in rows[n - j][1] for j in range(k)):", "if False:"),
    ("excel.py", 'norm(cells[i]).startswith("preencher")', "False"),
    ("excel.py", "da_ps.update(item)  # no modelo", "pass  # no modelo"),
    ("excel.py", 'if INFO[c][1] == "lista":  # vários', "if False:  # vários"),
    ("excel.py", 's = s.replace(".", "").replace(",", ".")', 's = s.replace(",", ".")'),
    ("excel.py", "if len(grupos) > 1 and item in lst:", "if item in lst:"),
    ("excel.py", "if len(grupos) > 1 and item in lst:", "if False:"),
    ("excel.py", "if c in de and _get(rec, c) != v:", "if False:"),
    ("excel.py", "if len(cand) > 1:", "if False:"),
    ("excel.py", "if NIF not in best.values():", "if False:"),
    ("excel.py", "if len(s) in (5, 6) and", "if False and"),
    ("excel.py", "d = QUINZE.plus(d).normalize()", "pass"),
    ("excel.py", "if not nif:\n                    lei.problema", "if False:\n                    lei.problema"),
    ("excel.py", "lidas_todas.sort(", "list("),
    ("excel.py", "if len(infos) > 5000 or sum(i.file_size for i in infos) > MAX_TOTAL:", "if False:"),
    ("__main__.py", 'if show_reading(lei, sys.stderr) and not getattr(a, "ignorar_leitura", False):', "if False:"),
    ("__main__.py", "if not lei.fichas:\n        n += 1", "if False:\n        n += 1"),
    ("rules.py", 'tf = "02.C" if ref >= (2025, 10)', 'tf = "02.C" if ref >= (2025, 9)'),
    ("rules.py", "(d - p).days > 180", "(d - p).days > 200"),
    ("rules.py", "if pago < dev and not 1 <= len(mot) <= 3:", "if pago < dev and not 1 <= len(mot) <= 4:"),
    ("rules.py", "(hn > 0) != (pago > 0)", "(hn > 0) and not (pago > 0)"),
    ("rules.py", "< 100 * 12:", "<= 100 * 12:"),
    ("rules.py", 'if area and int(grau) < 6:', 'if area and int(grau) < 5:'),
    ("rules.py", "elif pnt > 42:", "elif pnt >= 42:"),
]


def run(m):
    f, a, b = m
    with tempfile.TemporaryDirectory() as d:
        shutil.copytree(ROOT, Path(d, "k"), ignore=shutil.ignore_patterns("__pycache__"))
        p = Path(d, "k", "sioekit", f)
        s = p.read_text("utf-8")
        if s.count(a) < 1:
            return m, "NÃO ENCONTRADO"
        p.write_text(s.replace(a, b, 1), "utf-8")
        SENDER = ["tests.test_sender.Edges", "tests.test_sender.Send", "tests.test_sender.Diary.test_only_adds_and_holds_no_values", "tests.test_sender.Diary.test_one_at_a_time"]
        grupos = {"excel.py": [["tests.test_excel"]], "__main__.py": [["tests.test_excel"], ["tests.test_attacks"]], "rules.py": [["tests.test_rules"], SENDER],
                  "model.py": [["tests.test_rules"], ["tests.test_attacks"], SENDER, ["tests.test_excel"]]}.get(f, [["tests.test_attacks"], SENDER])
        for t in grupos:
            try:
                bad = subprocess.run([sys.executable, "-m", "unittest", "-f", *t], cwd=Path(d, "k"), capture_output=True, timeout=45).returncode
            except subprocess.TimeoutExpired:
                bad = True  # ficou preso: também se dá por isso
            if bad:
                return m, "apanhado"
        return m, "ESCAPOU"


if __name__ == "__main__":
    with ThreadPoolExecutor(16) as ex:
        res = list(ex.map(run, M))
    for m, r in res:
        if r != "apanhado":
            print(r, m[0], m[1])
    ok = sum(r == "apanhado" for _, r in res)
    print(f"{ok} de {len(M)} estragos apanhados")
    sys.exit(ok != len(M))
