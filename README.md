# Atlas de trajetórias de pessoas formadas em Meteorologia na UFSM

O Atlas apresenta a distribuição geográfica dos vínculos profissionais e acadêmicos identificados para pessoas formadas em Meteorologia na UFSM. O levantamento partiu da lista fornecida pela Coordenação do Curso de Graduação em Meteorologia da UFSM. A conferência das informações é contínua.

O mapa interativo permite girar o globo, ampliar os recortes e localizar destinos por cidade, sigla da UF ou país. [Atlas no GitHub Pages](https://lhmet.github.io/atlas-egressos-meteo-ufsm-publico/)

A planilha privada é a fonte de edição. A geração local usa o retrato público em `dados/Egressos_Meteorologia_UFSM.csv`, que contém IDs pseudonimizados, campos de localização e o indicador de inclusão no mapa. A combinação de destinos raros com informações externas pode permitir inferências sobre pessoas.

## Geração local

Em Linux, a geração usa Python 3.12, Poppler (`pdftoppm`) e as fontes DejaVu.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/gerar_atlas.py --somente-publico
```

O diretório `gerados/` recebe o Atlas público em PDF e o mapa em PDF e PNG. Cada execução deriva os totais do CSV. Com cidade desconhecida, a localização é estimada pelo centro do estado ou, na ausência de UF, pelo centro do país.

O globo usa a cartografia do Natural Earth. Os recortes de Brasil e de Sul e Sudeste usam as mesmas malhas do IBGE no site e no PDF. Os limites dos municípios com vínculos aparecem em dourado. [Natural Earth](https://www.naturalearthdata.com/) · [Malhas territoriais do IBGE](https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/15774-malhas.html)

As coordenadas adicionais são consultadas no GeoNames via Open-Meteo, sob a licença CC BY 4.0. [GeoNames via Open-Meteo](https://open-meteo.com/en/docs/geocoding-api) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Sugestões de correção podem ser encaminhadas ao LHMET (`lhmet [at] ufsm.br`), à Coordenação do Curso (`meteorologia [at] ufsm.br`) ou por uma issue. [Issues do repositório](https://github.com/lhmet/atlas-egressos-meteo-ufsm-publico/issues)

## Site do Atlas

O site e o PDF usam os mesmos totais, créditos e textos de metodologia. [Metadados da edição](referencia/Egressos_Meteorologia_UFSM.json)

O GitHub Actions atualiza o site e os arquivos para download a cada nova edição pública. A prévia local é gerada depois dos PDFs e do PNG.

```bash
.venv/bin/python scripts/construir_site.py
.venv/bin/python -m http.server 8763 --bind 127.0.0.1 --directory gerados/site
```

[Prévia local](http://127.0.0.1:8763)
