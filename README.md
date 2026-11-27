# Atlas de trajetórias de pessoas formadas em Meteorologia na UFSM

O Atlas apresenta a distribuição geográfica de vínculos profissionais e acadêmicos de pessoas formadas em Meteorologia na UFSM. Esta edição pode ser reproduzida a partir do retrato público do cadastro em `dados/Egressos_Meteorologia_UFSM.csv`.

A planilha privada é a fonte de edição. A exportação pública contém um ID pseudônimo, o indicador de inclusão e cidade, UF e país dos destinos exibidos no mapa. Os IDs públicos são gerados com uma chave privada e não correspondem aos IDs da planilha. A combinação de destinos raros com informações externas pode permitir inferências sobre pessoas.

[Atlas no GitHub Pages](https://lhmet.github.io/atlas-egressos-meteo-ufsm-publico/).

## Geração local

Em Linux, a geração usa Python 3.12, Poppler (`pdftoppm`) e as fontes DejaVu.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/gerar_atlas.py --somente-publico
```

O diretório `gerados/` recebe o Atlas público em PDF e o mapa em PDF e PNG. Cada execução deriva os totais do CSV. Com cidade desconhecida, a localização é estimada pelo centro do estado ou, na ausência de UF, pelo centro do país.

A cartografia utiliza [Natural Earth](https://www.naturalearthdata.com/) e as [malhas territoriais do IBGE](https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/15774-malhas.html). Coordenadas adicionais podem vir de [GeoNames via Open-Meteo](https://open-meteo.com/en/docs/geocoding-api), sob [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Sugestões e correções podem ser encaminhadas ao LHMET pelo endereço `lhmet [at] ufsm.br`.

## Site do Atlas

Os créditos e os textos de metodologia do site e do PDF são definidos em [metadados da edição](referencia/Egressos_Meteorologia_UFSM.json).

O GitHub Actions gera e publica o site na branch `main` usando o retrato público do cadastro. A página recebe a cartografia e os totais por destino da mesma edição do PDF. Para conferir localmente depois de gerar os PDFs e o PNG:

```bash
.venv/bin/python scripts/construir_site.py
.venv/bin/python -m http.server 8763 --bind 127.0.0.1 --directory gerados/site
```

A prévia fica em [http://127.0.0.1:8763](http://127.0.0.1:8763). A geração leva apenas as páginas, as bases cartográficas agregadas e os arquivos públicos para o diretório publicado.
