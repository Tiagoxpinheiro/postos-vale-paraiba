# Postos do Vale

Preços de combustível em postos do Vale do Paraíba e Litoral Norte (SP), com dados da
[pesquisa semanal da ANP](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis).
Site independente, sem vínculo com a ANP ou com o governo.

- `modelo.html`: a página. Edite aqui, nunca em `index.html`.
- `atualizar.py`: baixa os preços e o cadastro de postos autorizados e gera `index.html`. Só usa a biblioteca padrão do Python.
- `posicoes.json`: posição de cada posto por CNPJ (IBGE, Censo 2022, e © colaboradores do OpenStreetMap, ODbL). `1` no fim = aproximada.
- `leaflet/`: biblioteca do mapa, versão 1.9.4.
- `.github/workflows/publicar.yml`: atualiza aos sábados e segundas e publica no GitHub Pages.

Para atualizar na hora: aba **Actions** > **Atualizar e publicar** > **Run workflow**.
Se a ANP falhar ou devolver dados estranhos, a atualização para e o site anterior continua no ar.
