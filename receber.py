"""Lê os formulários de preço abertos pelo dono do site e atualiza recebidos.json e index.html.

Uso:  python receber.py formularios.json
      (lista de {"number", "title", "body"}, como em: gh issue list --json number,title,body)

Grava resultado.json com a resposta de cada formulário. Não consulta a ANP, por isso é rápido.
"""
import json
import re
import statistics
import sys
from datetime import datetime, timedelta, timezone

import atualizar as A

CAMPOS = {"Gasolina": "GASOLINA", "Gasolina aditivada": "GASOLINA ADITIVADA", "Etanol": "ETANOL",
          "Diesel S10": "DIESEL S10", "Diesel S500": "DIESEL", "GNV": "GNV", "Botijão 13 kg": "GLP"}
HOJE = datetime.now(timezone(timedelta(hours=-3))).replace(tzinfo=None)  # horário de Brasília


def respostas(corpo):
    partes = re.split(r"^### (.+?)\s*$", corpo.replace("\r", ""), flags=re.M)[1:]
    valores = {t.strip(): v.strip() for t, v in zip(partes[::2], partes[1::2])}
    return {t: "" if v == "_No response_" else v for t, v in valores.items()}


def ler_data(texto):
    if not texto:
        return HOJE.strftime("%Y-%m-%d")
    achado = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", texto)
    try:
        dia, mes, ano = achado.groups()
        data = datetime(int(ano or HOJE.year), int(mes), int(dia))
    except (AttributeError, ValueError):
        raise ValueError(f"Data inválida: {texto}. Use dia/mês, como 05/03.") from None
    if not ano and data > HOJE:  # foto de dezembro lançada em janeiro
        data = data.replace(year=data.year - 1)
    if data > HOJE or (HOJE - data).days > A.DIAS_RECEBIDO:
        raise ValueError(f"A data {texto} precisa estar nos últimos {A.DIAS_RECEBIDO} dias.")
    return data.strftime("%Y-%m-%d")


def ler_preco(nome, texto, comum):
    if texto.lower() == "remover":
        return None
    achado = re.fullmatch(r"(?:R\$)?\s*(\d{1,3})(?:[.,](\d{1,3}))?", texto)
    if not achado:
        raise ValueError(f"{nome}: não entendi o preço {texto}. Use, por exemplo, 5,79.")
    preco = float(f"{achado[1]}.{(achado[2] or '0')[:2]}")  # 5,799 na placa vira 5,79
    if comum and not comum * .6 <= preco <= comum * 1.5:
        raise ValueError(f"{nome}: {texto} está muito longe do comum na região "
                         f"({comum:.2f}). Confira a foto.".replace(".", ",", 1))
    return preco


def processar(formulario, postos, comum):
    r = respostas(formulario["body"] or "")
    posto = postos.get(r.get("Código do posto", ""))
    if not posto:
        raise ValueError("Código do posto não encontrado. Abra o posto no site e toque em Atualizar preço.")
    data = ler_data(r.get("Data da foto", ""))
    precos = {p: [ler_preco(n, r[n], comum.get(p)), data] for n, p in CAMPOS.items() if r.get(n)}
    if not precos:
        raise ValueError("Nenhum preço preenchido.")
    return posto, precos


def main():
    formularios = json.loads(open(sys.argv[1], encoding="utf-8").read())
    dados = A.dados_atuais()
    postos = {p["id"]: p for p in dados["postos"]}
    valores = {}
    for p in dados["postos"]:
        for produto, v in p["precos"].items():
            valores.setdefault(produto, []).append(v[0])
    comum = {produto: statistics.median(v) for produto, v in valores.items()}
    arquivo = A.AQUI / "recebidos.json"
    recebidos = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
    saida = []
    for f in sorted(formularios, key=lambda f: f["number"]):
        if not f["title"].startswith("Preço"):
            continue
        try:
            posto, precos = processar(f, postos, comum)
        except ValueError as erro:
            saida.append({"number": f["number"], "texto": f"Não publicado. {erro} Abra um novo formulário."})
            continue
        remover = [p for p, v in precos.items() if v[0] is None]
        precos = {p: v for p, v in precos.items() if p not in remover}
        guardado = recebidos.setdefault(posto["id"], {})
        velhos = [p for p, v in precos.items() if v[1] < max([x[p][1] for x in (guardado, posto["precos"]) if p in x] or [""])]
        for p in remover:
            guardado.pop(p, None)
        guardado.update({p: v for p, v in precos.items() if p not in velhos})
        texto = f"{'Publicado' if precos else 'Removido'}: {posto['nome']}, {posto['cidade']}."
        if velhos:
            texto = f"{posto['nome']}: o site já tem preço mais novo que a foto para {', '.join(velhos)}. O restante, se houver, foi publicado."
        saida.append({"number": f["number"], "texto": texto})
    limite = (HOJE - timedelta(days=A.DIAS_RECEBIDO)).strftime("%Y-%m-%d")
    recebidos = {i: {p: v for p, v in ps.items() if v[1] >= limite} for i, ps in recebidos.items()}
    recebidos = {i: ps for i, ps in recebidos.items() if ps}
    arquivo.write_text(json.dumps(recebidos, indent=0, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    A.aplicar_recebidos(dados["postos"], HOJE)
    A.gravar(dados)
    (A.AQUI / "resultado.json").write_text(json.dumps(saida, ensure_ascii=False), encoding="utf-8")
    for s in saida:
        print(s["number"], s["texto"])


if __name__ == "__main__":
    main()
