"""O comparador é testado com um WSDL inventado, porque o oficial não é público."""
import tempfile
import unittest
from pathlib import Path

from sioekit.model import CONTRACT, TIPOS
from sioekit.wsdl import compare

XS = {"string": "string", "bool": "boolean", "decimal": "decimal", "int": "int"}
MET = ["SubmitFichaTrabalhador", "GetDetalheFichaTrabalhador", "SearchFichaTrabalhador", "ListPeriodosReferenciaFichaTrabalhador", "SubmitSaidaTrabalhador", "SearchSaidasTrabalhador"]


def wsdl(tipos=TIPOS):
    t = "".join(f'<xs:complexType name="{n}"><xs:sequence>' + "".join(f'<xs:element name="{f}" type="xs:{XS.get(k, "anyType") if k in XS else k.replace("[]", "")}" nillable="true"/>' for f, k in fs)
                + "</xs:sequence></xs:complexType>" for n, fs in tipos.items())
    ops = "".join(f'<w:operation name="{m}"><s:operation soapAction="{CONTRACT["soap_action"].format(metodo=m)}"/></w:operation>' for m in MET)
    return (f'<w:definitions xmlns:w="http://schemas.xmlsoap.org/wsdl/" xmlns:s="http://schemas.xmlsoap.org/wsdl/soap/" xmlns:xs="http://www.w3.org/2001/XMLSchema" '
            f'targetNamespace="{CONTRACT["namespace"]}"><w:types><xs:schema>{t}</xs:schema></w:types><w:binding name="b">{ops}</w:binding></w:definitions>')


class Wsdl(unittest.TestCase):
    def run_on(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "x.wsdl")
            p.write_text(text, "utf-8")
            return compare([p])

    def test_same(self):
        self.assertEqual(self.run_on(wsdl()), [])

    def test_differences(self):
        t = {k: [list(x) for x in v] for k, v in TIPOS.items()}
        t["Morada"] = sorted(t["Morada"])
        t["Seniority"][0][1] = "string"
        t["DadosTrabalhador"][0][0] = "NIF"
        del t["Suplemento"]
        out = "\n".join(self.run_on(wsdl(t)))
        for want in ("Morada: a ordem", "Seniority.Anos: o kit envia int", "DadosTrabalhador.Nif: está no kit", "DadosTrabalhador.NIF: está no WSDL", "tipo Suplemento"):
            self.assertIn(want, out)
        self.assertEqual(len(out.splitlines()), 5)
        self.assertIn("SOAPAction", "\n".join(self.run_on(wsdl().replace("ISIOEService", "Outro"))))
        self.assertIn("Não há tipos", self.run_on("<a/>")[0])


if __name__ == "__main__":
    unittest.main()
