"""Baixa os preços e o cadastro da ANP e gera index.html com os postos do Vale do Paraíba.

Uso:  python atualizar.py            (baixa da ANP)
      python atualizar.py PASTA      (usa gasolina-etanol.csv, diesel-gnv.csv, glp.csv e cadastro.csv já baixados)
"""
import csv
import hashlib
import io
import json
import re
import sys
import time
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/"
ARQUIVOS = ["gasolina-etanol", "diesel-gnv", "glp"]  # preços
GAS = "GLP"  # botijão de 13 kg, vendido em revendas próprias
SEMANAS_GUARDADAS, SEMANAS_NO_SITE = 52, 12
CADASTRO = "cadastro"  # todos os postos autorizados
URLS = {nome: f"{BASE}shpc/qus/ultimas-4-semanas-{nome}.csv" for nome in ARQUIVOS}
URLS[CADASTRO] = (BASE + "arquivos-dados-cadastrais-dos-revendedores-varejistas-de-combustiveis-automotivos/"
                  "dados-cadastrais-revendedores-varejistas-combustiveis-automoveis.csv")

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
DIAS_RECEBIDO = 30  # depois disso, o preço enviado por foto sai do site
MINUSCULAS = {"de", "da", "do", "das", "dos", "e"}


def baixar(nome):
    pedido = urllib.request.Request(URLS[nome], headers={"User-Agent": "Mozilla/5.0"})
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


def so_digitos(cnpj):
    return re.sub(r"\D", "", cnpj).zfill(14)


def codigo(cnpj):
    """Código curto do posto, usado nos links no lugar do CNPJ."""
    return hashlib.sha1(cnpj.encode()).hexdigest()[:10]


def aplicar_recebidos(postos, hoje=None):
    """Põe por cima os preços de recebidos.json que forem tão novos quanto os da ANP.

    Entram como [preço, data, 1]; os da ANP são [preço, data]. O da ANP que ficou por baixo
    vai para p["anp"], para voltar quando o recebido vencer ou for removido.
    """
    arquivo = AQUI / "recebidos.json"
    recebidos = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
    limite = ((hoje or datetime.now()) - timedelta(days=DIAS_RECEBIDO)).strftime("%Y-%m-%d")
    for p in postos:
        base = p.pop("anp", {})
        p["precos"] = {**{k: v for k, v in p["precos"].items() if len(v) == 2}, **base}
        for produto, (preco, data) in recebidos.get(p["id"], {}).items():
            atual = p["precos"].get(produto)
            if data >= limite and (atual is None or data >= atual[1]):
                if atual:
                    p.setdefault("anp", {})[produto] = atual
                p["precos"][produto] = [preco, data, 1]


def gravar(dados):
    embutido = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    modelo = (AQUI / "modelo.html").read_text(encoding="utf-8")
    (AQUI / "index.html").write_text(modelo.replace("__DADOS__", embutido), encoding="utf-8", newline="\n")


def chave_cidade(nome):
    """'São Luiz do Paraitinga' -> 'SAO LUIS DO PARAITINGA', como na pesquisa de preços."""
    sem_acento = unicodedata.normalize("NFD", nome).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.upper().split()).replace("SAO LUIZ DO", "SAO LUIS DO")


def bonito(texto):
    palavras = " ".join(texto.split()).lower().split(" ")
    return " ".join(p if i and p in MINUSCULAS else p[:1].upper() + p[1:]
                    for i, p in enumerate(palavras))


def nome_posto(texto):
    texto = re.sub(r"\d{11,}", "", texto)  # a ANP às vezes publica o CPF junto ao nome
    limpo = re.sub(r"[\s,.-]+(LTDA|EIRELI|EPP|ME|S/?A)\b\.?", "", texto.strip(), flags=re.I)
    return bonito(limpo.strip(" .-,"))


def nome_revenda(texto):
    """Muitas revendas de gás são pessoas físicas: só mostra o nome quando é de uma empresa."""
    empresa = re.search(r"\b(LTDA|EIRELI|S/?A)\b", texto, flags=re.I)
    return nome_posto(texto) if empresa else "Revenda de gás"


def montar(linhas, cadastro):
    posicoes = json.loads((AQUI / "posicoes.json").read_text(encoding="utf-8"))
    postos = {}
    for r in linhas:
        cidade = r["Municipio"].strip()
        if r["Estado - Sigla"] != "SP" or cidade not in CIDADES:
            continue
        cnpj = so_digitos(r["CNPJ da Revenda"])
        data = datetime.strptime(r["Data da Coleta"].strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
        preco = float(r["Valor de Venda"].replace(",", "."))
        produto = r["Produto"].strip()
        p = postos.setdefault(cnpj, {
            "id": codigo(cnpj),
            "nome": (nome_revenda if produto == GAS else nome_posto)(r["Revenda"]),
            "cidade": CIDADES[cidade],
            "rua": bonito(r["Nome da Rua"]) + (f", {r['Numero Rua'].strip()}" if r["Numero Rua"].strip() else ""),
            "bairro": bonito(r["Bairro"]),
            "bandeira": bonito(r["Bandeira"]),
            "pos": posicoes.get(cnpj),  # [lat, lon, aproximada]
            "precos": {},
        })
        if produto == GAS:
            p["gas"] = bonito(r["Bandeira"])  # marca do botijão
        atual = p["precos"].get(produto)
        if atual is None or data > atual[1]:
            p["precos"][produto] = [preco, data]  # fica só a coleta mais recente
    for r in cadastro:
        cidade = chave_cidade(r["MUNICIPIO"])
        if r["UF"] != "SP" or cidade not in CIDADES:
            continue
        cnpj = so_digitos(r["CNPJ"])
        rua, _, numero = (" ".join(parte.split()) for parte in r["ENDERECO"].partition(","))
        km = " ".join(r["COMPLEMENTO"].split())
        p = postos.setdefault(cnpj, {
            "id": codigo(cnpj),
            "nome": nome_posto(r["RAZAOSOCIAL"]),
            "cidade": CIDADES[cidade],
            "rua": bonito(rua) + (f", {numero}" if numero else "") + (f", {km.lower()}" if "KM" in km.upper() else ""),
            "bairro": bonito(r["BAIRRO"]),
            "bandeira": bonito(r["BANDEIRA"].replace("BANDEIRA ", "")),
            "pos": posicoes.get(cnpj),
            "precos": {},
        })
        p["aut"] = r["AUTORIZACAO"].strip()
    return list(postos.values())


def semanas(linhas):
    """Médias por cidade, produto e semana (domingo a sábado, como na ANP).

    {cidade: {produto: {domingo: [média, postos, variação, postos comparados]}}}
    A variação só usa os postos pesquisados nas duas semanas: se a ANP troca os postos
    visitados, a média muda sem que nenhum preço tenha mudado.
    """
    precos = {}
    for r in linhas:
        cidade = r["Municipio"].strip()
        if r["Estado - Sigla"] != "SP" or cidade not in CIDADES:
            continue
        dia = datetime.strptime(r["Data da Coleta"].strip(), "%d/%m/%Y")
        domingo = (dia - timedelta(days=(dia.weekday() + 1) % 7)).strftime("%Y-%m-%d")
        serie = precos.setdefault(CIDADES[cidade], {}).setdefault(r["Produto"].strip(), {})
        serie.setdefault(domingo, {})[so_digitos(r["CNPJ da Revenda"])] = float(r["Valor de Venda"].replace(",", "."))
    saida = {}
    for cidade, produtos in precos.items():
        for produto, serie in produtos.items():
            anterior = None
            for domingo in sorted(serie):
                agora = serie[domingo]
                difs = [agora[c] - anterior[c] for c in agora if c in anterior] if anterior else []
                saida.setdefault(cidade, {}).setdefault(produto, {})[domingo] = [
                    round(sum(agora.values()) / len(agora), 3), len(agora),
                    round(sum(difs) / len(difs), 3) if difs else None, len(difs)]
                anterior = agora
    return saida


def juntar(antigo, novo):
    """Acrescenta as semanas novas; numa semana repetida, vale a que tem mais postos."""
    for cidade, produtos in novo.items():
        for produto, serie in produtos.items():
            guardada = antigo.setdefault(cidade, {}).setdefault(produto, {})
            for domingo, valor in serie.items():
                velho = guardada.get(domingo)
                if velho and velho[1] > valor[1]:
                    continue
                if velho and valor[2] is None:  # primeira semana do arquivo: não há com o que comparar
                    valor = valor[:2] + velho[2:]
                guardada[domingo] = valor
            antigo[cidade][produto] = dict(sorted(guardada.items())[-SEMANAS_GUARDADAS:])
    return antigo


def main():
    pasta = sys.argv[1] if len(sys.argv) > 1 else None
    with ThreadPoolExecutor() as ex:
        *partes, cadastro = ex.map(lambda n: ler(n, pasta), [*ARQUIVOS, CADASTRO])
    for nome, parte in zip(ARQUIVOS, partes):
        if not any(r["Estado - Sigla"] == "SP" and r["Municipio"].strip() in CIDADES for r in parte):
            sys.exit(f"O arquivo {nome} da ANP veio sem preços da região. index.html não foi alterado.")
    linhas = [r for parte in partes for r in parte]
    postos = montar(linhas, cadastro)
    com_preco = [p for p in postos if p["precos"]]
    if not com_preco:
        sys.exit("Nenhum preço encontrado: o formato da ANP pode ter mudado. index.html não foi alterado.")
    com_dados = {p["cidade"] for p in com_preco if set(p["precos"]) - {GAS}}
    arquivo = AQUI / "historico.json"
    historico = juntar(json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}, semanas(linhas))
    recentes = sorted({d for c in historico.values() for s in c.values() for d in s})[-SEMANAS_NO_SITE:]
    dados = {
        "postos": postos,
        "ultima": max(d for p in postos for _, d in p["precos"].values()),
        "semanas": recentes,
        "historico": {c: {p: {d: v for d, v in s.items() if d >= recentes[0]} for p, s in ps.items()}
                      for c, ps in historico.items()},
        "semDados": [c for c in CIDADES.values() if c not in com_dados],
    }
    antes = dados_atuais()
    if antes and dados["ultima"] < antes["ultima"]:
        sys.exit(f"A ANP devolveu dados mais antigos ({dados['ultima']}). index.html não foi alterado.")
    if antes:
        antes_preco = sum("anp" in p or any(len(v) == 2 for v in p["precos"].values()) for p in antes["postos"])  # só ANP
        for tipo, agora, era in [("com preço", len(com_preco), antes_preco),
                                 ("no total", len(postos), len(antes["postos"]))]:
            if agora < era / 2:
                sys.exit(f"Só {agora} postos {tipo}, contra {era} antes: confira o arquivo da ANP. "
                         "index.html não foi alterado.")
    arquivo.write_text(json.dumps(historico, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    aplicar_recebidos(postos)
    gravar(dados)
    print(f"{len(postos)} postos e revendas, {len(com_preco)} com preço em {len(com_dados)} cidades; {len(recentes)} semanas; "
          f"{sum(not p['pos'] for p in postos)} sem posição no mapa; coleta mais recente: {dados['ultima']}")


if __name__ == "__main__":
    main()
