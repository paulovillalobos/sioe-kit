"""Mensagens SOAP e cliente. Nesta versão o cliente só fala com esta máquina (cópia de treino)."""
import http.client
import socket
import threading
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from .model import CONTRACT, MAX_BYTES, MAX_RESPOSTA, NS, SOAP, FormatError, from_xml, local, parse, to_xml


class NoAnswer(Exception):
    """Não há resposta utilizável. Não se sabe se a mensagem foi tratada."""


class Refused(Exception):
    def __init__(self, erros):
        super().__init__("; ".join(f"{c}: {m}" for c, m in erros) or "recusado sem motivo")
        self.erros = erros


def envelope():
    env = ET.Element(f"{{{SOAP}}}Envelope")
    ET.SubElement(env, f"{{{SOAP}}}Header")
    return env, ET.SubElement(env, f"{{{SOAP}}}Body")


def request(metodo, key, campos):
    env, body = envelope()
    req = ET.SubElement(ET.SubElement(body, f"{{{NS}}}{metodo}"), f"{{{NS}}}request")
    to_xml(req, "ClientKey", key, "string")
    to_xml(req, "Version", CONTRACT["versao"], "string")
    for nome, valor, tipo in campos:
        to_xml(req, nome, valor, tipo)
    return ET.tostring(env, encoding="utf-8", xml_declaration=True)


def child(el, name):
    if el is None:
        return None
    found = [c for c in el if local(c.tag) == name]
    if len(found) > 1:
        raise FormatError(f"elemento repetido: {name}")
    return found[0] if found else None


class Client:
    def __init__(self, url, key, timeout=20, prazo=None):
        u = urlsplit(url)
        if u.scheme != "http" or u.hostname not in ("127.0.0.1", "localhost", "::1") or u.username:
            raise ValueError("Esta versão só liga à cópia de treino nesta máquina. A ligação ao SIOE+ real "
                             "depende do WSDL oficial e das credenciais dadas pela DGAEP.")
        if not key:
            raise ValueError("Falta a chave de cliente (variável SIOE_CLIENT_KEY).")
        if not timeout > 0:
            raise ValueError("A espera tem de ser maior do que zero.")
        self.url, self.key, self.timeout = url, key, timeout
        self.prazo = prazo or 4 * timeout  # tempo total de um pedido, por mais devagar que a resposta venha
        self.host = "::1" if u.hostname == "::1" else "127.0.0.1"  # nunca se pergunta o nome a ninguém
        self.port, self.path = u.port or 80, (u.path or "/") + ("?" + u.query if u.query else "")

    def _limpa(self, texto, n=300):
        return str(texto).replace(self.key, "[chave]")[:n]

    def _http(self, data, metodo):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
        corta = threading.Timer(self.prazo, lambda: conn.sock and conn.sock.shutdown(socket.SHUT_RDWR))
        corta.daemon = True
        try:
            conn.connect()
            corta.start()
            conn.request("POST", self.path, body=data, headers={
                "Content-Type": "text/xml; charset=utf-8", "Connection": "close",
                "SOAPAction": '"%s"' % CONTRACT["soap_action"].format(metodo=metodo)})
            r = conn.getresponse()
            return r.status, r.read(MAX_RESPOSTA + 1)
        except (OSError, http.client.HTTPException) as e:
            raise NoAnswer(type(e).__name__)
        finally:
            corta.cancel()
            conn.close()

    def call(self, metodo, campos):
        data = request(metodo, self.key, campos)
        if len(data) > MAX_BYTES:
            raise FormatError("a ficha é demasiado grande para uma mensagem")
        status, raw = self._http(data, metodo)
        if status != 200:
            raise NoAnswer(f"HTTP {status}")
        try:
            root = parse(raw, MAX_RESPOSTA)
            if local(root.tag) != "Envelope":
                raise FormatError("a resposta não é uma mensagem SOAP")
            res = child(child(child(root, "Body"), metodo + "Response"), metodo + "Result")
            ok = child(res, "Sucesso")
            if ok is None or (ok.text or "").strip() not in ("true", "false", "1", "0"):
                raise FormatError("a resposta não diz se houve sucesso")
        except FormatError as e:
            raise NoAnswer(self._limpa(e))
        if ok.text.strip() in ("false", "0"):
            erros = child(res, "Erros")
            lista = list(erros) if erros is not None else []
            out = [(self._limpa(getattr(child(e, "Codigo"), "text", "") or "?", 40), self._limpa(getattr(child(e, "Mensagem"), "text", "") or "?"))
                   for e in lista[:5]]
            if len(lista) > 5:
                out.append(("...", f"e mais {len(lista) - 5} erros"))
            raise Refused(out)
        return res

    # métodos usados pelo kit
    def periodos(self, ent, abertos=True):
        res = self.call("ListPeriodosReferenciaFichaTrabalhador", [("ApenasAbertos", abertos, "bool"), ("CodigoSIOE", ent, "string")])
        out = []
        for p in child(res, "PeriodosReferencia") if child(res, "PeriodosReferencia") is not None else []:
            d = (getattr(child(p, "DataReferencia"), "text", "") or "")[:10]
            if len(d) == 10:
                out.append(f"{d[5:7]}/{d[:4]}")
        return out

    def submeter(self, rec):
        self.call("SubmitFichaTrabalhador", [("FichaTrabalhador", rec, "FichaTrabalhador")])

    def ler(self, ref, ent, nif):
        """Devolve (fichas, estado)."""
        res = self.call("GetDetalheFichaTrabalhador", [("DataReferencia", ref, "string"), ("CodigoSIOE", ent, "string"), ("NIF", nif, "string")])
        try:
            f = from_xml(child(res, "FichaTrabalhador"), "FichaTrabalhador[]") or []
        except FormatError as e:
            raise NoAnswer(self._limpa(e))
        return f, getattr(child(res, "Estado"), "text", None)

    def listar(self, ref, ent):
        res = self.call("SearchFichaTrabalhador", [("CodigoPeriodoReferencia", ref, "string"), ("CodigoSIOE", ent, "string")])
        out = {}
        lst = child(res, "ResultadoTrabalhador")
        if lst is None:
            raise NoAnswer("a resposta não traz a lista")
        try:
            for r in lst:
                nif, est = (getattr(child(r, k), "text", None) for k in ("NIF", "Estado"))
                if not nif or nif in out:
                    raise NoAnswer("a lista traz um trabalhador repetido ou sem NIF")
                out[nif] = est
        except FormatError as e:
            raise NoAnswer(self._limpa(e))
        return out

    def submeter_saida(self, ref, ent, s):
        self.call("SubmitSaidaTrabalhador", [("DataReferencia", ref, "string"), ("CodigoSIOE", ent, "string"), ("SaidaTrabalhador", s, "SaidaTrabalhador")])

    def saidas(self, ref, ent):
        res = self.call("SearchSaidasTrabalhador", [("DataReferencia", ref, "string"), ("CodigoSIOE", ent, "string")])
        try:
            out = from_xml(child(res, "SaidaTrabalhador"), "SaidaTrabalhador[]") or []
        except FormatError as e:
            raise NoAnswer(self._limpa(e))
        for s in out:  # a documentação dá DateTime na leitura
            for k in ("DataSaida", "DataEntradaEntidadeDestino"):
                if s.get(k):
                    s[k] = s[k][:10]
        return out
