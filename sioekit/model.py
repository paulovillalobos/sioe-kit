"""Estrutura da ficha: leitura, escrita em XML e comparação campo a campo."""
import json
import re
import hashlib
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree import ElementTree as ET

DATA = Path(__file__).parent / "data"
CONTRACT = json.loads((DATA / "contract.json").read_text("utf-8"))
TIPOS = CONTRACT["tipos"]
NS = CONTRACT["namespace"]
SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
MAX_BYTES = 5_000_000       # uma mensagem enviada
MAX_RESPOSTA = 64_000_000   # uma resposta lida (listas de entidades grandes)
NUM = re.compile(r"-?\d{1,30}(\.\d{1,12})?$")
BAD_CHARS = re.compile("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")

ET.register_namespace("soapenv", SOAP)
ET.register_namespace("sioe", NS)


class FormatError(ValueError):
    pass


def load_json(text):
    def no_dup(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise FormatError(f"campo repetido no ficheiro: {k}")
            d[k] = v
        return d

    def bad(c):
        raise FormatError(f"valor não permitido: {c}")

    def num(s):
        if len(s) > 45:
            raise FormatError("número fora dos limites")
        d = Decimal(s)
        if abs(d.adjusted()) > 30:
            raise FormatError("número fora dos limites")
        return d

    def inteiro(s):
        if len(s) > 31:
            raise FormatError("número fora dos limites")
        return int(s)
    try:
        return json.loads(text, parse_float=num, parse_int=inteiro, parse_constant=bad, object_pairs_hook=no_dup)
    except RecursionError:
        raise FormatError("ficheiro com demasiados níveis")
    except json.JSONDecodeError as e:
        raise FormatError(f"o ficheiro não é JSON válido (linha {e.lineno})")


def dec(v):
    """Número com limites: 1e999999999 não entra."""
    d = Decimal(str(v))
    if not d.is_finite() or (d and abs(d.adjusted()) > 40):
        raise InvalidOperation
    return d


def keytext(v, n=None):
    """Texto seguro para identificar uma ficha no diário."""
    if isinstance(v, str) and v:
        return BAD_CHARS.sub("?", v)[:64]
    return "" if n is None or empty(v) else f"(inválido na ficha {n})"


def empty(v):
    return v is None or v == "" or v == [] or v == {}


def get(rec, path):
    for p in path.split("."):
        if not isinstance(rec, dict):
            return None
        rec = rec.get(p)
    return None if empty(rec) else rec


def local(tag):
    return tag.rsplit("}", 1)[-1]


def scalar_text(v, tipo):
    if tipo == "bool":
        return "true" if v else "false"
    if tipo == "decimal":
        try:
            return format(dec(v), "f")
        except InvalidOperation:
            raise FormatError("número fora dos limites")
    return str(v)


def to_xml(parent, name, value, tipo):
    """Campo vazio não é enviado. Zero e false são valores e são enviados."""
    if empty(value):
        return
    el = ET.SubElement(parent, f"{{{NS}}}{name}")
    if tipo.endswith("[]"):
        inner = tipo[:-2]
        for item in value:
            to_xml(el, inner, item, inner)
    elif tipo in TIPOS:
        known = {n for n, _ in TIPOS[tipo]}
        extra = set(value) - known
        if extra:
            raise FormatError(f"campo desconhecido em {tipo}: {', '.join(sorted(extra))}")
        for n, t in TIPOS[tipo]:
            to_xml(el, n, value.get(n), t)
    else:
        text = scalar_text(value, tipo)
        if BAD_CHARS.search(text):
            raise FormatError(f"carácter inválido em {name}")
        el.text = text


def from_xml(el, tipo):
    if el is None or el.get(f"{{{XSI}}}nil") in ("true", "1"):
        return None
    if tipo.endswith("[]"):
        return [v for v in (from_xml(c, tipo[:-2]) for c in el) if not empty(v)]
    if tipo in TIPOS:
        campos = dict(TIPOS[tipo])
        out = {}
        for c in el:
            n = local(c.tag)
            if n not in campos:
                raise FormatError(f"campo inesperado na resposta: {tipo}.{n}")
            if n in out:
                raise FormatError(f"campo repetido na resposta: {tipo}.{n}")
            out[n] = from_xml(c, campos[n])
        return {k: v for k, v in out.items() if not empty(v)}
    text = el.text or ""
    if text == "":
        return None
    if tipo == "bool":
        if text.strip() not in ("true", "false", "1", "0"):
            raise FormatError(f"booleano inválido em {local(el.tag)}")
        return text.strip() in ("true", "1")
    if tipo in ("decimal", "int"):
        if not NUM.match(text.strip()):
            raise FormatError(f"número inválido em {local(el.tag)[:60]}")
        d = Decimal(text.strip())
        return int(d) if tipo == "int" and d == int(d) else d
    return text


def parse(data, limite=MAX_BYTES):
    if len(data) > limite:
        raise FormatError("mensagem demasiado grande")
    head = data[:3] == b"\xef\xbb\xbf" and data[3:200] or data[:200]
    enc = re.match(rb"\s*<\?xml[^>]*encoding\s*=\s*[\"']([^\"']*)", head)
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or (enc and enc.group(1).lower() not in (b"utf-8", b"utf8")):
        raise FormatError("codificação não permitida")
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data or b"\x00" in data:
        raise FormatError("mensagem com conteúdo não permitido")
    try:
        return ET.fromstring(data)
    except ET.ParseError as e:
        raise FormatError(f"XML inválido: {e}")


def canon(v, tipo):
    """Forma única de um valor: 1500 = 1500.00; lista não depende da ordem; vazio = ausente."""
    if empty(v):
        return None
    if tipo.endswith("[]"):
        items = [canon(i, tipo[:-2]) for i in v]
        return sorted((i for i in items if i is not None), key=lambda i: json.dumps(i, sort_keys=True)) or None
    if tipo in TIPOS:
        t = dict(TIPOS[tipo])
        out = {k: canon(x, t.get(k, "string")) for k, x in v.items()}
        return {k: x for k, x in out.items() if x is not None} or None
    if tipo in ("decimal", "int"):
        try:
            n = format(dec(v).normalize(), "f")
        except InvalidOperation:
            return "inválido:" + str(v)[:50]
        return "0" if n in ("-0", "0") else n
    if tipo == "bool":
        return v if isinstance(v, bool) else "inválido:" + str(v)
    return str(v)


def fingerprint(rec, tipo="FichaTrabalhador"):
    raw = json.dumps(canon(rec, tipo), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def diff(a, b, tipo="FichaTrabalhador"):
    """Caminhos dos campos diferentes. Nunca devolve os valores."""
    out = []

    def walk(x, y, path):
        if x == y:
            return
        if isinstance(x, dict) or isinstance(y, dict):
            x, y = x or {}, y or {}
            if isinstance(x, dict) and isinstance(y, dict):
                for k in sorted(set(x) | set(y)):
                    walk(x.get(k), y.get(k), f"{path}.{k}" if path else k)
                return
        out.append(path)
    walk(canon(a, tipo), canon(b, tipo), "")
    return out
