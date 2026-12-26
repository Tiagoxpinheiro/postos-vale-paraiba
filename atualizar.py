"""Baixa os preços da ANP e gera index.html com os postos do Vale do Paraíba.

Uso:  python atualizar.py            (baixa da ANP)
      python atualizar.py PASTA      (usa gasolina-etanol.csv e diesel-gnv.csv já baixados)
"""
import csv
import io
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = ("https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/"
        "arquivos/shpc/qus/ultimas-4-semanas-{}.csv")
ARQUIVOS = ["gasolina-etanol", "diesel-gnv"]

# Os 39 municípios da Região Metropolitana do Vale do Paraíba e Litoral Norte.
CIDADES = {
    "APARECIDA": "Aparecida", "ARAPEI": "Arapeí", "AREIAS": "Areias", "BANANAL": "Bananal",
    "CACAPAVA": "Caçapava", "CACHOEIRA PAULISTA": "Cachoeira Paulista",
    "CAMPOS DO JORDAO": "Campos do Jordão", "CANAS": "Canas", "CARAGUATATUBA": "Caraguatatuba",
    "CRUZEIRO": "Cruzeiro", "CUNHA": "Cunha", "GUARATINGUETA": "Guaratinguetá",
    "IGARATA": "Igaratá", "ILHABELA": "Ilhabela", "JACAREI": "Jacareí", "JAMBEIRO": "Jambeiro",
    "LAGOINHA": "Lagoinha", "LAVRINHAS": "Lavrinhas", "LORENA": "Lorena",
    "MONTEIRO LOBATO": "Monteiro Lobato", "NATIVIDADE DA SERRA": "Natividade da Serra",
    "PARAIBUNA": "Paraibuna", "PINDAMONHANGABA": "Pindamonhangaba", "PIQUETE": "Piquete",
    "POTIM": "Potim", "QUELUZ": "Queluz", "REDENCAO DA SERRA": "Redenção da Serra",
    "ROSEIRA": "Roseira", "SANTA BRANCA": "Santa Branca",
    "SANTO ANTONIO DO PINHAL": "Santo Antônio do Pinhal",
    "SAO BENTO DO SAPUCAI": "São Bento do Sapucaí", "SAO JOSE DO BARREIRO": "São José do Barreiro",
    "SAO JOSE DOS CAMPOS": "São José dos Campos",
    "SAO LUIS DO PARAITINGA": "São Luiz do Paraitinga", "SAO SEBASTIAO": "São Sebastião",
    "SILVEIRAS": "Silveiras", "TAUBATE": "Taubaté", "TREMEMBE": "Tremembé", "UBATUBA": "Ubatuba",
}
MINUSCULAS = {"de", "da", "do", "das", "dos", "e"}


def baixar(nome):
    pedido = urllib.request.Request(BASE.format(nome), headers={"User-Agent": "Mozilla/5.0"})
    for tentativa in range(3):
        try:
            with urllib.request.urlopen(pedido, timeout=60) as resposta:
                return resposta.read()
        except OSError as erro:
            print(f"{nome}: tentativa {tentativa + 1} falhou ({erro})", file=sys.stderr)
            if tentativa == 2:
                sys.exit("A ANP não respondeu. index.html não foi alterado.")
            time.sleep(5)


def dados_atuais():
    """Dados do index.html existente, ou None na primeira geração."""
    arquivo = AQUI / "index.html"
    if not arquivo.exists():
        return None
    achado = re.search(r'<script id="dados" type="application/json">(.*?)</script>',
                       arquivo.read_text(encoding="utf-8"), re.S)
    return json.loads(achado[1]) if achado else None


def ler(nome, pasta):
    if pasta:
        bruto = (Path(pasta) / f"{nome}.csv").read_bytes()
    else:
        bruto = baixar(nome)
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252")
    return list(csv.DictReader(io.StringIO(texto, newline=""), delimiter=";"))


def bonito(texto):
    palavras = " ".join(texto.split()).lower().split(" ")
    return " ".join(p if i and p in MINUSCULAS else p[:1].upper() + p[1:]
                    for i, p in enumerate(palavras))


def nome_posto(texto):
    limpo = re.sub(r"[\s,.-]+(LTDA|EIRELI|EPP|ME|S/?A)\b\.?", "", texto.strip(), flags=re.I)
    return bonito(limpo.strip(" .-,"))


def montar(linhas):
    posicoes = json.loads((AQUI / "posicoes.json").read_text(encoding="utf-8"))
    postos = {}
    for r in linhas:
        cidade = r["Municipio"].strip()
        if r["Estado - Sigla"] != "SP" or cidade not in CIDADES:
            continue
        cnpj = r["CNPJ da Revenda"].strip()
        data = datetime.strptime(r["Data da Coleta"].strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
        preco = float(r["Valor de Venda"].replace(",", "."))
        p = postos.setdefault(cnpj, {
            "nome": nome_posto(r["Revenda"]),
            "cidade": CIDADES[cidade],
            "rua": bonito(r["Nome da Rua"]) + (f", {r['Numero Rua'].strip()}" if r["Numero Rua"].strip() else ""),
            "bairro": bonito(r["Bairro"]),
            "bandeira": bonito(r["Bandeira"]),
            "pos": posicoes.get(re.sub(r"\D", "", cnpj).zfill(14)),  # [lat, lon, aproximada]
            "precos": {},
        })
        atual = p["precos"].get(r["Produto"].strip())
        if atual is None or data > atual[1]:
            p["precos"][r["Produto"].strip()] = [preco, data]  # fica só a coleta mais recente
    return list(postos.values())


def main():
    pasta = sys.argv[1] if len(sys.argv) > 1 else None
    with ThreadPoolExecutor() as ex:
        linhas = [r for parte in ex.map(lambda n: ler(n, pasta), ARQUIVOS) for r in parte]
    postos = montar(linhas)
    if not postos:
        sys.exit("Nenhum posto encontrado: o formato da ANP pode ter mudado. index.html não foi alterado.")
    com_dados = {p["cidade"] for p in postos}
    dados = {
        "postos": postos,
        "ultima": max(d for p in postos for _, d in p["precos"].values()),
        "semDados": [c for c in CIDADES.values() if c not in com_dados],
    }
    antes = dados_atuais()
    if antes and dados["ultima"] < antes["ultima"]:
        sys.exit(f"A ANP devolveu dados mais antigos ({dados['ultima']}). index.html não foi alterado.")
    if antes and len(postos) < len(antes["postos"]) / 2:
        sys.exit(f"Só {len(postos)} postos, contra {len(antes['postos'])} antes: confira o arquivo da ANP. "
                 "index.html não foi alterado.")
    embutido = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    modelo = (AQUI / "modelo.html").read_text(encoding="utf-8")
    (AQUI / "index.html").write_text(modelo.replace("__DADOS__", embutido), encoding="utf-8")
    print(f"{len(postos)} postos em {len(com_dados)} cidades; coleta mais recente: {dados['ultima']}")


if __name__ == "__main__":
    main()
