# Postos do Vale

Preços de combustível em postos do Vale do Paraíba e Litoral Norte (SP), com dados da
[pesquisa semanal da ANP](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis).
Site independente, sem vínculo com a ANP ou com o governo.

- `modelo.html`: a página. Edite aqui, nunca em `index.html`.
- `atualizar.py`: baixa os preços e o cadastro de postos autorizados e gera `index.html`. Só usa a biblioteca padrão do Python.
- `historico.json`: médias semanais por cidade; cresce sozinho a cada atualização (até 52 semanas).
- `receber.py` e `recebidos.json`: preços enviados por foto, lançados pelo formulário **Atualizar preço de um posto** (só o dono). Saem do site depois de 30 dias ou quando a ANP tiver um mais novo.
- `admin.html` e `admin.js`: painel do dono. Usa uma chave do GitHub só com permissão de Issues, cifrada no aparelho pela senha.
- `posicoes.json`: posição de cada posto por CNPJ (IBGE, Censo 2022, e © colaboradores do OpenStreetMap, ODbL). `1` no fim = aproximada.
- `leaflet/`: biblioteca do mapa, versão 1.9.4.
- `fontes/`: National Park, a fonte do site e do cartaz, com a licença (OFL). Hospedada aqui, sem serviço externo.
- `.github/workflows/publicar.yml`: atualiza aos sábados e segundas e publica no GitHub Pages.

Para atualizar na hora: aba **Actions** > **Atualizar e publicar** > **Run workflow**.
Se a ANP falhar ou devolver dados estranhos, a atualização para e o site anterior continua no ar.
