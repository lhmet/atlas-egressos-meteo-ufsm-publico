# Atlas de trajetórias de pessoas formadas em Meteorologia na UFSM

O Atlas apresenta a distribuição geográfica dos vínculos profissionais e acadêmicos identificados para pessoas formadas em Meteorologia na UFSM. O levantamento partiu da lista fornecida pela Coordenação do Curso de Graduação em Meteorologia da UFSM. A conferência das informações é contínua.

O mapa interativo permite navegar no globo, ampliar os recortes e localizar destinos por cidade, sigla da UF ou país. [Mapa interativo](https://lhmet.github.io/atlas-egressos-meteo-ufsm-publico/#mapa) · [Atlas em PDF](https://lhmet.github.io/atlas-egressos-meteo-ufsm-publico/atlas.pdf)

A geração do Atlas usa o arquivo `dados/Egressos_Meteorologia_UFSM.csv`, que contém IDs pseudonimizados, campos de localização e o indicador de inclusão no mapa.

Este repositório público serve de ponto de partida para mapear os vínculos profissionais e acadêmicos de egressos de outros cursos de graduação e pós-graduação, na UFSM e em outras instituições. O código e o fluxo de geração do mapa, do site e do PDF podem ser adaptados à base de dados e à identidade visual de cada curso.

## Geração local

Em Linux, a geração usa Python 3.12, Poppler (`pdftoppm`) e as fontes DejaVu.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/gerar_atlas.py --somente-publico
```

O diretório `gerados/` recebe `Atlas_Egressos_Meteorologia_UFSM_Publico.pdf`, `Mapa_Egressos_Meteorologia_UFSM.pdf` e `Mapa_Egressos_Meteorologia_UFSM.png`. Cada execução deriva os totais do CSV. Com cidade desconhecida, a localização é estimada pelo centro do estado ou, na ausência de UF, pelo centro do país.

O globo usa a cartografia do Natural Earth. Os recortes de Brasil e de Sul e Sudeste usam as mesmas malhas do IBGE no site e no PDF. Os limites dos municípios com vínculos aparecem em dourado. [Natural Earth](https://www.naturalearthdata.com/) · [Malhas territoriais do IBGE](https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/15774-malhas.html)

As coordenadas adicionais são consultadas no GeoNames via Open-Meteo, sob a licença CC BY 4.0. [GeoNames via Open-Meteo](https://open-meteo.com/en/docs/geocoding-api) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Sugestões de correção podem ser encaminhadas ao LHMET (`lhmet [at] ufsm.br`), à Coordenação do Curso (`meteorologia [at] ufsm.br`) ou por uma issue. [Issues do repositório](https://github.com/lhmet/atlas-egressos-meteo-ufsm-publico/issues)

## Site do Atlas

O site e o PDF usam os mesmos totais, créditos e textos de metodologia. [Metadados da edição](referencia/Egressos_Meteorologia_UFSM.json)

O GitHub Actions atualiza o site e os arquivos para download a cada nova edição pública. A geração local do site usa os PDFs e o PNG da edição e grava os arquivos em `gerados/site/`.

```bash
.venv/bin/python scripts/construir_site.py
```
