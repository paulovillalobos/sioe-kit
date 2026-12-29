"""Cópia de treino do SIOE+, feita a partir da documentação pública.

Só escuta nesta máquina e só guarda em memória. Não é o SIOE+ e não usa nenhum endereço dele.
Pode falhar de propósito, das maneiras que uma ligação real falha.
"""
import copy
import hmac
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.etree import ElementTree as ET

from .model import CONTRACT, MAX_BYTES, NS, TIPOS, FormatError, empty, from_xml, get, local, parse, to_xml
from .rules import R, Entidades, check, check_exit, month_end, pmonth
from .sample import ENTIDADES
from .soap import child, envelope

FALHAS = {
    "perde": "diz que correu bem e não guarda nada",
    "perde_campo": "diz que correu bem e guarda sem um dos campos",
    "corta_valor": "diz que correu bem e guarda um valor alterado",
    "ordem": "descarta em silêncio os elementos fora da ordem que espera (como faz o WCF)",
    "provisorio": "diz que correu bem e deixa a ficha no estado Provisório",
    "demora_guarda": "guarda, mas a resposta não chega a tempo",
    "demora_perde": "não guarda e a resposta não chega a tempo",
    "erro500_guarda": "guarda e responde HTTP 500",
    "erro500_perde": "não guarda e responde HTTP 500",
    "recusa": "responde HTTP 200 com Sucesso = false",
    "pagina": "responde HTTP 200 com uma página de manutenção",
    "vazia": "responde HTTP 200 sem conteúdo",
    "cortada": "responde com a mensagem cortada a meio",
    "tarde": "diz que não conseguiu, e grava mais tarde",
    "troca": "ao ler, devolve a ficha de outro trabalhador",
    "antiga": "ao ler, devolve a versão anterior",
}
ESCRITA = [f for f in FALHAS if f not in ("troca", "antiga")]
LEITURA = ["troca", "antiga", "demora_perde", "erro500_perde", "pagina", "vazia", "cortada", "recusa"]


class Practice:
    def __init__(self, key="chave-de-treino", abertos=("10/2026", "11/2026"), fechados=("09/2026",), hang=1.0, seed=None, taxa=0.0, entidades=None):
        self.key, self.abertos, self.fechados, self.hang = key, list(abertos), list(fechados), hang
        self.ent = Entidades(entidades or ENTIDADES)
        self.fichas, self.antes, self.saidas, self.pendentes = {}, {}, {}, []
        self.fila, self.lock, self.pedidos, self.injetadas = [], threading.RLock(), [], []
        self.rng, self.taxa, self.n = random.Random(seed), taxa, 0
        self.httpd = None

    # controlo
    def falhar(self, *nomes):
        self.fila.extend(nomes)

    def _fault(self, metodo):
        escrita = metodo.startswith("Submit")
        f = None
        if self.fila:
            f = self.fila.pop(0)
        elif self.taxa and self.rng.random() < self.taxa:
            f = self.rng.choice(ESCRITA if escrita else LEITURA)
        if f:
            self.injetadas.append((metodo, f))
        return f

    def start(self, port=0):
        me = self

        class H(BaseHTTPRequestHandler):
            timeout = 10

            def log_message(self, *a):
                pass

            def do_POST(self):
                host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
                if host not in ("127.0.0.1", "localhost", "::1"):
                    return self.send_error(403)  # uma página web noutra origem não fala com a cópia de treino
                if "xml" not in (self.headers.get("Content-Type") or ""):
                    return self.send_error(415)
                try:
                    n = int(self.headers.get("Content-Length", ""))
                except ValueError:
                    return self.send_error(411)
                if not 0 <= n <= MAX_BYTES:
                    return self.send_error(413)
                raw, limite = bytearray(), time.monotonic() + 15
                try:
                    while len(raw) < n:
                        part = self.rfile.read1(min(65536, n - len(raw)))
                        if not part or time.monotonic() > limite:
                            return  # mensagem que nunca mais acaba
                        raw += part
                except OSError:
                    return
                code, body = me.handle(bytes(raw))
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", "text/xml; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass  # o cliente já desistiu

        class Srv(ThreadingHTTPServer):
            daemon_threads = True
            request_queue_size = 128
            vagas = threading.BoundedSemaphore(64)

            def process_request(self, request, client_address):
                if not self.vagas.acquire(blocking=False):  # cheio: recusa já, em vez de acumular
                    try:
                        request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                    except OSError:
                        pass
                    return self.shutdown_request(request)
                super().process_request(request, client_address)

            def process_request_thread(self, request, client_address):
                try:
                    super().process_request_thread(request, client_address)
                finally:
                    self.vagas.release()

        self.httpd = Srv(("127.0.0.1", port), H)
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/SIOEService"
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    # serviço
    def handle(self, raw):
        try:
            body = child(parse(raw), "Body")
            call = body[0]
            metodo, req = local(call.tag), child(call, "request")
            fn = getattr(self, "m_" + metodo, None)
            if fn is None or req is None:
                raise FormatError("método desconhecido")
        except (FormatError, IndexError, TypeError) as e:
            return 500, self._fault_body(str(e))
        with self.lock:
            self.pedidos.append(metodo)
            self.n += 1
            for lst in (self.pedidos, self.injetadas):
                if len(lst) > 400_000:
                    del lst[:200_000]
            for p in [p for p in self.pendentes if self.n >= p[0]]:
                self.pendentes.remove(p)
                self._store(p[1], None)
            f = self._fault(metodo)
        if f in ("demora_perde", "erro500_perde", "recusa", "pagina", "vazia") or (f == "cortada" and metodo.startswith("Submit")):
            out = None
        else:
            with self.lock:
                out = self._run(metodo, fn, req, f)
        if f and f.startswith("demora"):
            time.sleep(self.hang)
        if f and f.startswith("erro500"):
            return 500, self._fault_body("erro interno")
        if f == "tarde":
            return 500, self._fault_body("tente mais tarde")
        if f == "recusa":
            return 200, self._reply(metodo, False, [("TREINO-99", "Serviço indisponível")])
        if f == "pagina":
            return 200, "<html><body>Em manutenção. Sucesso garantido em breve.</body></html>".encode()
        if f == "vazia":
            return 200, b""
        if f == "cortada":
            return 200, (out or self._reply(metodo, True))[:-60]
        return 200, out or self._reply(metodo, True)

    def _run(self, metodo, fn, req, f):
        txt = lambda n: getattr(child(req, n), "text", None)
        if not hmac.compare_digest((txt("ClientKey") or "").encode(), self.key.encode()):
            return self._reply(metodo, False, [("TREINO-01", "ClientKey inválida")])
        if txt("Version") != CONTRACT["versao"]:
            return self._reply(metodo, False, [("TREINO-02", "Version não corresponde ao contrato")])
        try:
            erros, extra = fn(req, txt, f)
        except FormatError as e:
            erros, extra = [("TREINO-03", str(e))], None
        return self._reply(metodo, not erros, erros, extra)

    def _reply(self, metodo, ok, erros=(), extra=None):
        env, body = envelope()
        res = ET.SubElement(ET.SubElement(body, f"{{{NS}}}{metodo}Response"), f"{{{NS}}}{metodo}Result")
        to_xml(res, "Sucesso", ok, "bool")
        e = ET.SubElement(res, f"{{{NS}}}Erros")
        for c, m in erros:
            x = ET.SubElement(e, f"{{{NS}}}SIOEServiceError")
            to_xml(x, "Codigo", c, "string")
            to_xml(x, "Mensagem", m, "string")
        if extra and ok:
            extra(res)
        return ET.tostring(env, encoding="utf-8", xml_declaration=True)

    def _fault_body(self, msg):
        env, body = envelope()
        f = ET.SubElement(body, "{http://schemas.xmlsoap.org/soap/envelope/}Fault")
        ET.SubElement(f, "faultcode").text = "Server"
        ET.SubElement(f, "faultstring").text = msg
        return ET.tostring(env)

    def _periodo(self, ref):
        if ref not in self.abertos:
            return [("TREINO-10", "O período de referência não está aberto")]
        return []

    def _store(self, rec, f):
        k = (rec["DataReferencia"], rec["CodigoSIOE"], rec["DadosTrabalhador"]["Nif"])
        estado = "Submetido" if check(rec, self.ent).completa else "Provisório"
        if f == "provisorio":
            estado = "Provisório"
        if k in self.fichas:
            self.antes[k] = self.fichas[k]
        self.fichas[k] = (rec, estado)

    def m_SubmitFichaTrabalhador(self, req, txt, f):
        el = child(req, "FichaTrabalhador")
        if f == "ordem":
            _strict_order(el, "FichaTrabalhador")
        rec = from_xml(el, "FichaTrabalhador")
        r = check(rec, self.ent)
        if not r.criavel:
            return [("TREINO-" + i, f"{p}: {R[i][2]}") for i, p in r.sev("M")], None
        e = self._periodo(rec["DataReferencia"])
        if e:
            return e, None
        rec = copy.deepcopy(rec)
        if f == "perde_campo":
            leaves = [(d, k) for d, k in _leaves(rec) if not (d is rec or k in ("Nif", "CodigoSIOE"))]
            d, k = self.rng.choice(leaves)
            del d[k]
        if f == "corta_valor":
            m = rec["Remuneracoes"]["RemuneracaoMesReferencia"]
            m["RemuneracaoBaseDevida"] = int(m["RemuneracaoBaseDevida"]) // 10
        if f == "tarde":
            self.pendentes.append((self.n + 3, rec))
        elif f != "perde":
            self._store(rec, f)
        return [], None

    def m_GetDetalheFichaTrabalhador(self, req, txt, f):
        k = (txt("DataReferencia"), txt("CodigoSIOE"), txt("NIF"))
        hit = self.fichas.get(k)
        if f == "troca":
            hit = next((v for kk, v in self.fichas.items() if kk != k), None)
        if f == "antiga":
            hit = self.antes.get(k)

        def extra(res):
            to_xml(res, "FichaTrabalhador", [hit[0]] if hit else [], "FichaTrabalhador[]")
            to_xml(res, "Estado", hit[1] if hit else None, "string")
        return [], extra

    def m_SearchFichaTrabalhador(self, req, txt, f):
        ref, ent = txt("CodigoPeriodoReferencia"), txt("CodigoSIOE")
        rows = [(k[2], v) for k, v in self.fichas.items() if k[:2] == (ref, ent)]

        def extra(res):
            lst = ET.SubElement(res, f"{{{NS}}}ResultadoTrabalhador")
            for nif, (rec, estado) in rows:
                r = ET.SubElement(lst, f"{{{NS}}}ResultadoTrabalhador")
                for n, v in (("Nome", rec["DadosTrabalhador"]["Nome"]), ("NIF", nif), ("CodigoEntidadePagadora", ent), ("Estado", estado)):
                    to_xml(r, n, v, "string")
        return [], extra

    def m_ListPeriodosReferenciaFichaTrabalhador(self, req, txt, f):
        refs = self.abertos + ([] if txt("ApenasAbertos") == "true" else self.fechados)

        def extra(res):
            lst = ET.SubElement(res, f"{{{NS}}}PeriodosReferencia")
            for ref in refs:
                p = ET.SubElement(lst, f"{{{NS}}}PeriodoReferencia")
                to_xml(p, "DataReferencia", month_end(pmonth(ref, True)).isoformat() + "T00:00:00", "string")
                to_xml(p, "Estado", "Aberto" if ref in self.abertos else "Encerrado", "string")
        return [], extra

    def m_SubmitSaidaTrabalhador(self, req, txt, f):
        ref, ent = txt("DataReferencia"), txt("CodigoSIOE")
        s = from_xml(child(req, "SaidaTrabalhador"), "SaidaTrabalhador")
        r = check_exit(s, ref)
        e = [("TREINO-" + i, f"{p}: {R[i][2]}") for i, p in r.sev("M")] or self._periodo(ref)
        if not e and self.fichas.get((ref, ent, s["NIF"]), (0, 0))[1] != "Submetido":
            e = [("TREINO-11", "Não há ficha submetida deste trabalhador no período")]
        if not e and f not in ("perde", "tarde"):
            self.saidas[(ref, ent, s["NIF"])] = s
        return e, None

    def m_SearchSaidasTrabalhador(self, req, txt, f):
        rows = [v for k, v in self.saidas.items() if k[:2] == (txt("DataReferencia"), txt("CodigoSIOE"))]
        return [], lambda res: to_xml(res, "SaidaTrabalhador", rows, "SaidaTrabalhador[]")


def _leaves(d):
    for k, v in d.items():
        if isinstance(v, dict):
            yield from _leaves(v)
        elif isinstance(v, list) and v and isinstance(v[0], dict):
            for i in v:
                yield from _leaves(i)
        else:
            yield d, k


def _strict_order(el, tipo):
    """O WCF lê os elementos por ordem alfabética quando o contrato não diz outra; o que vem fora dela perde-se."""
    campos, last = dict(TIPOS[tipo]), ""
    for c in list(el):
        n = local(c.tag)
        if n < last:
            el.remove(c)
            continue
        last = n
        t = campos.get(n, "string")
        for x in ([c] if t in TIPOS else list(c) if t.endswith("[]") and t[:-2] in TIPOS else []):
            _strict_order(x, t.replace("[]", ""))
