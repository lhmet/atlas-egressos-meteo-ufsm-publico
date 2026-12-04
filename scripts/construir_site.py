"""Compila a página do Atlas a partir do cadastro público e dos mapas da edição."""
import argparse
import json
import math
import shutil
from functools import partial
from hashlib import sha256
from html import escape
from pathlib import Path
from string import Template

from PIL import Image

from gerar_atlas import (
    ATLAS_PUBLICO, CENTRO_GLOBO, LILAS, LIMITE_ESTADUAL, LIMITES_REGIONAIS, MAPA,
    METADADOS, OURO, ROOT, TERRA, VERDE, destinos_mapa, destinos_regionais,
    ler_geografia, malhas_regionais, no_brasil, nome_local, textos_metodologia_publica,
)
from preparar_atlas import CADASTRO, COORDENADAS, preparar

LARGURA, ALTURA = 720, 480


def ponto(x, y):
    return [round(x, 1), round(y, 1)]


def projecao_regional(lon, lat, *, limites):
    oeste, sul, leste, norte = limites
    escala = min((LARGURA - 46) / (leste - oeste), (ALTURA - 38) / (norte - sul))
    x = LARGURA / 2 + (lon - (leste + oeste) / 2) * escala
    y = ALTURA / 2 - (lat - (norte + sul) / 2) * escala
    return x, y


def cruza_quadro(linha):
    xs, ys = zip(*linha)
    return min(xs) <= LARGURA and max(xs) >= 0 and min(ys) <= ALTURA and max(ys) >= 0


def construir_mapa(estados, municipios, destinos, origem, regiao):
    projetar = partial(projecao_regional, limites=LIMITES_REGIONAIS[regiao])
    selecionados = destinos_regionais(destinos, regiao)
    malhas = {'estado': [], 'municipio': []}
    for tipo, aneis in malhas_regionais(estados, municipios, selecionados):
        projetados = [[ponto(*projetar(*coord)) for coord in anel] for anel in aneis]
        if projetados and projetados[0] and cruza_quadro(projetados[0]):
            malhas[tipo].append(projetados)

    return {
        'estados': malhas['estado'],
        'municipios': malhas['municipio'],
        'pontos': [[d['indice'], *ponto(*projetar(*d['coord']))]
                   for d in selecionados],
        'origem': ponto(*projetar(*origem)),
    }


def nome_exibido(destino):
    if destino.get('precisao') == 'estado':
        return destino['uf']
    return nome_local(destino)


def linha_indice(destino, maior):
    indice = escape(destino['indice'], quote=True)
    nome = escape(nome_exibido(destino))
    pais = escape(destino['pais'])
    pessoas = destino['pessoas']
    contagem = '1 pessoa' if pessoas == 1 else f'{pessoas} pessoas'
    regiao = 'brasil' if no_brasil(destino) else 'exterior'
    quota = pessoas / maior
    return (
        f'<li class="destino" data-id="{indice}" data-regiao="{regiao}">'
        f'<a class="destino-link" href="#mapa" aria-label="{nome}, {pais}, '
        f'{contagem}. Ver no mapa.">'
        f'<span><strong>{nome}</strong><small>{pais}</small></span>'
        f'<span class="destino-total">{pessoas}</span>'
        f'<span class="barra" aria-hidden="true" style="--quota:{quota:.5f}"></span>'
        '</a></li>'
    )


def ecos_radar(destinos, origem, estados):
    cidades = {'Porto Alegre', 'Florianópolis', 'Curitiba', 'Foz do Iguaçu',
               'São Paulo', 'Brasília', 'Cachoeira Paulista', 'Viçosa'}
    lon0, lat0 = origem
    fator = math.cos(math.radians(lat0))
    rs = next(poligonos for props, poligonos in estados if props['SIGLA_UF'] == 'RS')
    lons, lats = zip(*(coord for poligono in rs for coord in poligono[0]))
    escala = 188 / max((max(lons) - min(lons)) * fator, max(lats) - min(lats))
    ecos = []
    for d in destinos:
        if not no_brasil(d) or d['cidade'] not in cidades:
            continue
        lon, lat = d['coord']
        dx, dy = (lon - lon0) * fator * escala, -(lat - lat0) * escala
        x, y = 100 + dx, 100 + dy
        angulo = (math.degrees(math.atan2(dx, -dy)) + 24) % 360
        atraso = 7 * angulo / 360
        ecos.append(
            f'<g class="eco-radar" style="--eco-atraso:{atraso:.3f}s">'
            f'<title>{escape(nome_local(d))}</title>'
            f'<circle class="eco-halo" cx="{x:.2f}" cy="{y:.2f}" r="7"/>'
            f'<path class="eco-ponto eco-capelo" transform="translate({x:.2f} {y:.2f}) scale(1.3)" '
            'd="M-5 -1L0 -3.5L5 -1L0 1.5Z M-3 1L0 2.5L3 1V3Q0 5 -3 3Z M4 -.2H4.9V3.4H4Z"/>'
            '</g>'
        )
    return ''.join(ecos)


def construir_site(saida, edicao):
    camada, resumo = preparar(CADASTRO, COORDENADAS, somente_publico=True)
    destinos = destinos_mapa(camada)
    meta = json.loads(METADADOS.read_text(encoding='utf-8'))
    paises, estados, municipios = (
        list(ler_geografia(nome))
        for nome in ('natural_earth_paises', 'ibge_ufs_2022', 'ibge_municipios_2022')
    )
    origem = [meta['origem']['longitude'], meta['origem']['latitude']]
    mapas = {
        regiao: construir_mapa(estados, municipios, destinos, origem, regiao)
        for regiao in LIMITES_REGIONAIS
    }
    agregados = {
        d['indice']: {
            'nome': nome_exibido(d), 'pais': d['pais'], 'pessoas': d['pessoas'],
            'coord': d['coord'], 'brasil': no_brasil(d), 'estimativa': bool(d.get('precisao')),
        }
        for d in destinos
    }

    fonte_site = ROOT / 'site'
    saida.mkdir(parents=True, exist_ok=True)
    shutil.copytree(fonte_site / 'assets', saida / 'assets', dirs_exist_ok=True)
    shutil.copytree(ROOT / 'referencia/bandeiras', saida / 'assets/bandeiras', dirs_exist_ok=True)
    for nome in ('base.css', 'tokens.css', 'atlas.css', 'atlas.js', 'abertura.css',
                 'scrollcraft.css', 'scrollcraft.js'):
        shutil.copyfile(fonte_site / nome, saida / nome)
    shutil.copyfile(ROOT / 'referencia/marcas/meteorologia_ufsm.png', saida / 'assets/marcas.png')
    atlas_publico = saida / 'atlas.pdf'
    shutil.copyfile(edicao / f'{ATLAS_PUBLICO}.pdf', atlas_publico)
    versao = sha256(atlas_publico.read_bytes()).hexdigest()[:12]
    shutil.copyfile(edicao / f'{MAPA}.pdf', saida / 'mapa.pdf')
    shutil.copyfile(edicao / f'{MAPA}.png', saida / 'mapa.png')
    with Image.open(edicao / f'{MAPA}.png') as imagem:
        imagem.thumbnail((960, 640))
        imagem.save(saida / 'assets/mapa-referencia.webp', quality=83)

    globo = {
        'centro': CENTRO_GLOBO,
        'origem': origem,
        'paises': [
            {
                'type': 'MultiPolygon',
                'coordinates': poligonos,
                'brasil': props['iso_a2'] == 'BR',
            }
            for props, poligonos in paises if poligonos
        ],
    }
    dados = {'globo': globo, 'mapas': mapas, 'destinos': agregados}
    (saida / 'assets/cartografia.json').write_text(
        json.dumps(dados, ensure_ascii=False, separators=(',', ':')), encoding='utf-8',
    )
    maior = max((d['pessoas'] for d in destinos), default=1)
    textos = {}
    for chave, (titulo, texto) in textos_metodologia_publica(meta, resumo).items():
        textos[f'titulo_{chave}'] = escape(titulo)
        textos[f'texto_{chave}'] = escape(texto)
    creditos = meta['creditos']
    atualizacao = meta.get('atualizacao_cadastro')
    data_cadastro = (f'Dados atualizados em {atualizacao}.' if atualizacao
                     else f"Levantamento inicial em {meta['consulta']}.")
    html = Template((fonte_site / 'index.html').read_text(encoding='utf-8')).substitute(
        titulo=escape(meta['titulo']), data_cadastro=escape(data_cadastro), versao=versao,
        autor=escape(creditos['ideia_e_concepcao']), qualificacao=escape(creditos['qualificacao']),
        cor_brasil=VERDE, cor_exterior=LILAS, cor_origem=OURO,
        cor_terra_regional=TERRA, cor_limite_estadual=LIMITE_ESTADUAL,
        execucao=escape(creditos['pesquisa_organizacao_execucao']),
        revisao=escape(creditos['revisao_e_validacao']),
        registros=resumo['registros'], mapeados=resumo['mapeados'],
        cidades=resumo['cidades_mapeadas'], paises=resumo['paises_mapeados'],
        destinos=len(destinos), ecos_radar=ecos_radar(destinos, origem, estados),
        indice='\n'.join(linha_indice(d, maior) for d in destinos),
        **textos,
    )
    (saida / 'index.html').write_text(html, encoding='utf-8')
    print(f'Site gerado em {saida}. {resumo["mapeados"]} pessoas em {len(destinos)} destinos.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--saida', type=Path, default=ROOT / 'gerados' / 'site')
    parser.add_argument('--edicao', type=Path, default=ROOT / 'gerados')
    args = parser.parse_args()
    construir_site(args.saida, args.edicao)
