"""Compila a página do Atlas a partir do cadastro público e dos mapas da edição."""
import argparse
import json
import shutil
from functools import partial
from html import escape
from pathlib import Path
from string import Template

from PIL import Image

from gerar_atlas import (
    ATLAS_PUBLICO, CENTRO_GLOBO, MAPA, METADADOS, ROOT, destinos_mapa,
    ler_geografia, no_brasil, nome_local, projecao_globo,
)
from preparar_atlas import CADASTRO, COORDENADAS, preparar

LARGURA, ALTURA = 720, 480
CIRCULO = (360, 239, 218)
LIMITES = {
    'brasil': (-75.4, -34.5, -33.6, 6.7),
    'sul': (-56.9, -33.8, -41.0, -19.1),
}
UF_SUL_SUDESTE = {'PR', 'RS', 'SC', 'SP', 'RJ', 'ES', 'MG'}


def ponto(x, y):
    return [round(x, 1), round(y, 1)]


def linhas_visiveis(anel, projetar):
    partes = []
    atual = []
    for lon, lat in anel:
        x, y, visivel = projetar(lon, lat)
        if visivel:
            atual.append(ponto(x, y))
        else:
            if len(atual) > 1:
                partes.append(atual)
            atual = []
    if len(atual) > 1:
        partes.append(atual)
    return partes


def projecao_regional(lon, lat, *, limites):
    oeste, sul, leste, norte = limites
    escala = min((LARGURA - 46) / (leste - oeste), (ALTURA - 38) / (norte - sul))
    x = LARGURA / 2 + (lon - (leste + oeste) / 2) * escala
    y = ALTURA / 2 - (lat - (norte + sul) / 2) * escala
    return x, y, True


def cruza_quadro(linha):
    xs, ys = zip(*linha)
    return min(xs) <= LARGURA and max(xs) >= 0 and min(ys) <= ALTURA and max(ys) >= 0


def no_recorte(destino, regiao):
    oeste, sul, leste, norte = LIMITES[regiao]
    lon, lat = destino['coord']
    return (no_brasil(destino) and oeste <= lon <= leste and sul <= lat <= norte
            and (regiao == 'brasil' or destino['uf'].upper() in UF_SUL_SUDESTE))


def construir_mapa(paises, estados, municipios, destinos, origem, regiao):
    globo = regiao not in LIMITES
    grade = []
    if globo:
        centro = CENTRO_GLOBO if regiao == 'mundo' else (148, -10)
        projetar = partial(projecao_globo, centro=centro, x=CIRCULO[0], y=CIRCULO[1], raio=CIRCULO[2])
        for lat in range(-60, 61, 20):
            grade.extend(linhas_visiveis(((lon, lat) for lon in range(-180, 181, 2)), projetar))
        for lon in range(-180, 180, 20):
            grade.extend(linhas_visiveis(((lon, lat) for lat in range(-90, 91, 2)), projetar))
    else:
        projetar = partial(projecao_regional, limites=LIMITES[regiao])
        destinos = [d for d in destinos if no_recorte(d, regiao)]

    areas = []
    contornos = []
    # Os anéis inteiros recebem preenchimento. Na borda do hemisfério,
    # só os trechos visíveis da costa são traçados.
    for props, poligonos in paises:
        tipo = 'brasil' if props['iso_a2'] == 'BR' else 'terra'
        for aneis in poligonos:
            inteiros = []
            for anel in aneis:
                for parte in linhas_visiveis(anel, projetar):
                    if parte[0] == parte[-1] and len(parte) > 3:
                        if globo or cruza_quadro(parte):
                            inteiros.append(parte)
                    elif globo:
                        contornos.append(['costa', parte])
            if inteiros:
                areas.append([tipo, inteiros])

    if not globo:
        for camada, tipo in [(estados, 'estado'), (municipios, 'municipio')]:
            for _, poligonos in camada:
                for aneis in poligonos:
                    for anel in aneis:
                        linha = linhas_visiveis(anel, projetar)
                        if linha and cruza_quadro(linha[0]):
                            contornos.append([tipo, linha[0]])

    pontos = []
    for d in destinos:
        x, y, visivel = projetar(*d['coord'])
        if visivel:
            pontos.append([d['indice'], *ponto(x, y)])
    x, y, visivel = projetar(origem['longitude'], origem['latitude'])
    return {
        'globo': CIRCULO if globo else None,
        'grade': grade,
        'areas': areas,
        'contornos': contornos,
        'pontos': pontos,
        'origem': ponto(x, y) if visivel else None,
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
    mapas = {
        regiao: construir_mapa(paises, estados, municipios, destinos, meta['origem'], regiao)
        for regiao in ('mundo', 'oposto', *LIMITES)
    }
    agregados = {
        d['indice']: {
            'nome': nome_local(d), 'pais': d['pais'], 'pessoas': d['pessoas'],
            'brasil': no_brasil(d), 'estimativa': bool(d.get('precisao')),
        }
        for d in destinos
    }

    fonte_site = ROOT / 'site'
    saida.mkdir(parents=True, exist_ok=True)
    shutil.copytree(fonte_site / 'assets', saida / 'assets', dirs_exist_ok=True)
    for nome in ('base.css', 'tokens.css', 'atlas.css', 'atlas.js'):
        shutil.copyfile(fonte_site / nome, saida / nome)
    shutil.copyfile(ROOT / 'referencia/marcas/meteorologia_ufsm.png', saida / 'assets/marcas.png')
    shutil.copyfile(edicao / f'{ATLAS_PUBLICO}.pdf', saida / 'atlas.pdf')
    shutil.copyfile(edicao / f'{MAPA}.pdf', saida / 'mapa.pdf')
    shutil.copyfile(edicao / f'{MAPA}.png', saida / 'mapa.png')
    with Image.open(edicao / f'{MAPA}.png') as imagem:
        imagem.thumbnail((960, 640))
        imagem.save(saida / 'assets/mapa-referencia.webp', quality=83)

    dados = {'mapas': mapas, 'destinos': agregados}
    (saida / 'assets/mapas.json').write_text(
        json.dumps(dados, ensure_ascii=False, separators=(',', ':')), encoding='utf-8',
    )
    maior = max((d['pessoas'] for d in destinos), default=1)
    estimativas = resumo['localizacoes_estimadas']
    nota_estimativas = ''
    if estimativas == 1:
        nota_estimativas = ' Nesta edição, uma localização foi estimada.'
    elif estimativas > 1:
        nota_estimativas = f' Nesta edição, {estimativas} localizações foram estimadas.'
    creditos = meta['creditos']
    qualificacao = creditos['qualificacao'].replace('Professor Doutor ', 'Prof. Dr. ', 1)
    html = Template((fonte_site / 'index.html').read_text(encoding='utf-8')).substitute(
        titulo=escape(meta['titulo']), consulta=escape(meta['consulta']),
        autor=escape(creditos['ideia_e_concepcao']), qualificacao=escape(qualificacao),
        execucao=escape(creditos['pesquisa_organizacao_execucao']),
        revisao=escape(creditos['revisao_e_validacao'].removesuffix('.')),
        registros=resumo['registros'], mapeados=resumo['mapeados'],
        cidades=resumo['cidades_mapeadas'], paises=resumo['paises_mapeados'],
        nota_estimativas=nota_estimativas,
        destinos=len(destinos),
        indice='\n'.join(linha_indice(d, maior) for d in destinos),
    )
    (saida / 'index.html').write_text(html, encoding='utf-8')
    print(f'Site gerado em {saida}. {resumo["mapeados"]} pessoas em {len(destinos)} destinos.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--saida', type=Path, default=ROOT / 'gerados' / 'site')
    parser.add_argument('--edicao', type=Path, default=ROOT / 'gerados')
    args = parser.parse_args()
    construir_site(args.saida, args.edicao)
