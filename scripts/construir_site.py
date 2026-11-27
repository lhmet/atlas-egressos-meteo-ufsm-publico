"""Compila a página do Atlas a partir do cadastro público e dos mapas da edição."""
import argparse
import json
import shutil
from functools import partial
from hashlib import sha256
from html import escape
from pathlib import Path
from string import Template

from PIL import Image

from gerar_atlas import (
    ATLAS_PUBLICO, CENTRO_GLOBO, LILAS, MAPA, METADADOS, OURO, ROOT, VERDE, destinos_mapa,
    ler_geografia, no_brasil, nome_local, textos_metodologia_publica,
)
from preparar_atlas import CADASTRO, COORDENADAS, chave_destino, preparar

LARGURA, ALTURA = 720, 480
LIMITES = {
    'brasil': (-75.4, -34.5, -33.6, 6.7),
    'sul': (-56.9, -33.8, -41.0, -19.1),
}
UF_SUL_SUDESTE = {'PR', 'RS', 'SC', 'SP', 'RJ', 'ES', 'MG'}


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


def no_recorte(destino, regiao):
    oeste, sul, leste, norte = LIMITES[regiao]
    lon, lat = destino['coord']
    return (no_brasil(destino) and oeste <= lon <= leste and sul <= lat <= norte
            and (regiao == 'brasil' or destino['uf'].upper() in UF_SUL_SUDESTE))


def construir_mapa(paises, estados, municipios, destinos, origem, regiao):
    projetar = partial(projecao_regional, limites=LIMITES[regiao])
    selecionados = [d for d in destinos if no_recorte(d, regiao)]
    chaves = {chave_destino(d) for d in selecionados}
    areas = []
    contornos = []
    for props, poligonos in paises:
        tipo = 'brasil' if props['iso_a2'] == 'BR' else 'terra'
        for aneis in poligonos:
            aneis_projetados = [[ponto(*projetar(*coord)) for coord in anel] for anel in aneis]
            if aneis_projetados and cruza_quadro(aneis_projetados[0]):
                areas.append([tipo, aneis_projetados])

    for camada, tipo in [(estados, 'estado'), (municipios, 'municipio')]:
        for props, poligonos in camada:
            if tipo == 'municipio':
                local = dict(cidade=props['NM_MUN'], uf=props['SIGLA_UF'], pais='Brasil')
                if chave_destino(local) not in chaves:
                    continue
            for aneis in poligonos:
                for anel in aneis:
                    linha = [ponto(*projetar(*coord)) for coord in anel]
                    if linha and cruza_quadro(linha):
                        contornos.append([tipo, linha])

    return {
        'areas': areas,
        'contornos': contornos,
        'pontos': [[d['indice'], *ponto(*projetar(*d['coord']))]
                   for d in selecionados],
        'origem': ponto(*projetar(*origem)),
    }


def linha_indice(destino, maior):
    indice = escape(destino['indice'], quote=True)
    nome = escape(nome_local(destino))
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
        regiao: construir_mapa(paises, estados, municipios, destinos, origem, regiao)
        for regiao in LIMITES
    }
    agregados = {
        d['indice']: {
            'nome': nome_local(d), 'pais': d['pais'], 'pessoas': d['pessoas'],
            'coord': d['coord'], 'brasil': no_brasil(d), 'estimativa': bool(d.get('precisao')),
        }
        for d in destinos
    }

    fonte_site = ROOT / 'site'
    saida.mkdir(parents=True, exist_ok=True)
    shutil.copytree(fonte_site / 'assets', saida / 'assets', dirs_exist_ok=True)
    for nome in ('base.css', 'tokens.css', 'atlas.css', 'atlas.js'):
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
    html = Template((fonte_site / 'index.html').read_text(encoding='utf-8')).substitute(
        titulo=escape(meta['titulo']), consulta=escape(meta['consulta']), versao=versao,
        autor=escape(creditos['ideia_e_concepcao']), qualificacao=escape(creditos['qualificacao']),
        cor_brasil=VERDE, cor_exterior=LILAS, cor_origem=OURO,
        execucao=escape(creditos['pesquisa_organizacao_execucao']),
        revisao=escape(creditos['revisao_e_validacao']),
        registros=resumo['registros'], mapeados=resumo['mapeados'],
        cidades=resumo['cidades_mapeadas'], paises=resumo['paises_mapeados'],
        destinos=len(destinos),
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
