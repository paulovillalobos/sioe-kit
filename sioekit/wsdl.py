"""Compara o contrato do kit com o WSDL oficial, que só as entidades aderentes recebem. Lê ficheiros; não liga a nada."""
from pathlib import Path

from .model import CONTRACT, TIPOS, local, parse

BASE = {"string": {"string"}, "bool": {"boolean"}, "decimal": {"decimal", "double", "float"}, "int": {"int", "integer", "long", "short"}}


def compare(paths):
    roots = [parse(Path(p).read_bytes()) for p in paths]
    tipos, out, acoes = {}, [], set()
    for r in roots:
        for el in r.iter():
            if local(el.tag) == "complexType" and el.get("name"):
                tipos[el.get("name")] = [(x.get("name"), (x.get("type") or "").rsplit(":", 1)[-1]) for x in el.iter()
                                         if local(x.tag) == "element" and x.get("name")]
            if local(el.tag) == "operation" and el.get("soapAction"):
                acoes.add(el.get("soapAction"))
        ns = r.get("targetNamespace")
        if local(r.tag) == "definitions" and ns and ns.rstrip("/") != CONTRACT["namespace"]:
            out.append(f"namespace: o kit usa {CONTRACT['namespace']}, o WSDL usa {ns}")
    if not tipos:
        return ["Não há tipos nestes ficheiros. Juntar também os ficheiros XSD, ou usar o WSDL único."]
    for metodo in ("SubmitFichaTrabalhador", "GetDetalheFichaTrabalhador", "SearchFichaTrabalhador", "ListPeriodosReferenciaFichaTrabalhador",
                   "SubmitSaidaTrabalhador", "SearchSaidasTrabalhador"):
        nosso = CONTRACT["soap_action"].format(metodo=metodo)
        if nosso not in acoes:
            out.append(f"SOAPAction: o kit usa {nosso}, que não está no WSDL")
    for nome, campos in TIPOS.items():
        if nome not in tipos:
            out.append(f"tipo {nome}: não existe no WSDL com este nome")
            continue
        real = tipos[nome]
        rn, kn = [n for n, _ in real], [n for n, _ in campos]
        out += [f"{nome}.{n}: está no kit e não está no WSDL" for n in kn if n not in rn]
        out += [f"{nome}.{n}: está no WSDL e não está no kit" for n in rn if n not in kn]
        if [n for n in rn if n in kn] != [n for n in kn if n in rn]:
            out.append(f"{nome}: a ordem dos campos é diferente. O serviço pode perder campos sem avisar")
        rt = dict(real)
        out += [f"{nome}.{n}: o kit envia {t}, o WSDL pede {rt[n]}" for n, t in campos if n in rt and t in BASE and rt[n] and rt[n] not in BASE[t]]
    return out
