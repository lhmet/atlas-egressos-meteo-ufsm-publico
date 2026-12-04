#!/usr/bin/env python3
"""Gera o Atlas e os mapas locais a partir do cadastro validado."""
import argparse
import csv
import json
import math
import shutil
import subprocess
import sys
from collections import Counter
from functools import partial
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from preparar_atlas import (
    CADASTRO, COORDENADAS, ROOT, chave_destino, destinos_linha, ler_csv, localizacao_nao_aplicavel,
    preparar, valor_informado,
)

LARGURA, ALTURA = 1440, 960
FUNDO, PAINEL, TERRA = '#081221', '#0e2032', '#142e3d'
LINHA, TEXTO, SUAVE = '#325064', '#eff7fa', '#9bb4c5'
VERDE, LILAS, OURO = '#50e1d1', '#b69dff', '#e6bd7d'
LIMITE_ESTADUAL = '#385b6b'
METADADOS = ROOT / 'referencia' / 'Egressos_Meteorologia_UFSM.json'
URL_CURSO = 'https://www.ufsm.br/cursos/graduacao/santa-maria/meteorologia'
BANDEIRAS = {
    'Alemanha': 'de', 'Canadá': 'ca', 'China': 'cn', 'França': 'fr',
    'Irlanda': 'ie', 'Itália': 'it', 'Tchéquia': 'cz',
}
MARCAS = ROOT / 'referencia' / 'marcas' / 'meteorologia_ufsm.png'
MAPA = 'Mapa_Egressos_Meteorologia_UFSM'
ATLAS = 'Atlas_Egressos_Meteorologia_UFSM'
ATLAS_PUBLICO = 'Atlas_Egressos_Meteorologia_UFSM_Publico'
CAMPOS = (
    'id', 'nome', 'ano_listagem', 'instituicao', 'atuacao', 'cidade', 'uf',
    'pais', 'status_texto', 'data_evidencia', 'mapeado', 'nota', 'url', 'conferido',
)
CENTRO_GLOBO = (-32, 10)
LIMITES_REGIONAIS = {
    'brasil': (-75.4, -34.5, -33.6, 6.7),
    'sul': (-56.9, -33.8, -41.0, -19.1),
}
UFS_SUL_SUDESTE = {'PR', 'RS', 'SC', 'SP', 'RJ', 'ES', 'MG'}
SITUACOES = (
    ('Histórico ou pendente', 'Históricos / pendentes', OURO),
    ('Localização não resolvida', 'Localização pendente', SUAVE),
    ('Não exerce a profissão de meteorologista; localização NA',
     'Localização não se aplica', '#5bbdfa'),
    ('In memoriam', 'In memoriam', LILAS),
)


def texto(pdf, valor, x, y, tamanho=15, cor=TEXTO, fonte='Sans', direita=False):
    pdf.setFont(fonte, tamanho)
    pdf.setFillColor(HexColor(cor))
    desenhar = pdf.drawRightString if direita else pdf.drawString
    desenhar(x, ALTURA - y, str(valor))


def bloco_texto(html, tamanho, cor, fonte):
    estilo = ParagraphStyle('atlas', fontName=fonte, fontSize=tamanho,
                            leading=tamanho * 1.32, textColor=HexColor(cor))
    return Paragraph(html, estilo)


def paragrafo(pdf, html, x, y, largura, tamanho=14, cor=SUAVE, fonte='Sans'):
    bloco = bloco_texto(html, tamanho, cor, fonte)
    _, altura = bloco.wrap(largura, ALTURA)
    bloco.drawOn(pdf, x, ALTURA - y - altura)
    return altura


def caixa(pdf, x, y, largura, altura, cor=PAINEL, raio=0):
    pdf.setFillColor(HexColor(cor))
    if raio:
        pdf.roundRect(x, ALTURA - y - altura, largura, altura, raio, fill=1, stroke=0)
    else:
        pdf.rect(x, ALTURA - y - altura, largura, altura, fill=1, stroke=0)


def linha(pdf, x1, y1, x2, y2, cor=LINHA, largura=0.7):
    pdf.setStrokeColor(HexColor(cor))
    pdf.setLineWidth(largura)
    pdf.line(x1, ALTURA - y1, x2, ALTURA - y2)


def circulo(pdf, x, y, raio, cor, preenchimento=None, largura=1):
    pdf.setStrokeColor(HexColor(cor))
    pdf.setLineWidth(largura)
    if preenchimento:
        pdf.setFillColor(HexColor(preenchimento))
    pdf.circle(x, ALTURA - y, raio, stroke=1, fill=bool(preenchimento))


def iniciar(pdf):
    caixa(pdf, 0, 0, LARGURA, ALTURA, FUNDO)


def rodape(pdf, meta):
    linha(pdf, 60, 907, 1380, 907)
    texto(pdf, 'Ideia e concepção: ' + meta['creditos']['ideia_e_concepcao'],
          60, 927, 10)
    texto(pdf, f"LEVANTAMENTO INICIAL · {meta['consulta']}", 1310, 932, 10, SUAVE,
          'Mono', direita=True)
    texto(pdf, f'{pdf.getPageNumber():02}', 1380, 932, 12, VERDE, 'Mono', direita=True)
    pdf.showPage()


def cabecalho(pdf, secao, titulo, subtitulo):
    iniciar(pdf)
    texto(pdf, secao, 60, 60, 12, VERDE, 'Mono')
    texto(pdf, titulo, 60, 117, 40, TEXTO, 'Bold')
    paragrafo(pdf, escape(subtitulo), 60, 145, 1320)


def ler_geografia(nome):
    arquivo = ROOT / 'dados' / (nome + '.geojson')
    feicoes = json.loads(arquivo.read_text(encoding='utf-8'))['features']
    for feicao in feicoes:
        geometria = feicao['geometry']
        partes = (geometria['geometries'] if geometria['type'] == 'GeometryCollection'
                  else [geometria])
        poligonos = []
        for parte in partes:
            if parte['type'] == 'Polygon':
                poligonos.append(parte['coordinates'])
            elif parte['type'] == 'MultiPolygon':
                poligonos.extend(parte['coordinates'])
        yield feicao['properties'], poligonos


def projecao_globo(lon, lat, *, centro, x, y, raio):
    lon0, lat0 = map(math.radians, centro)
    lon, lat = math.radians(lon) - lon0, math.radians(lat)
    frente = math.sin(lat0) * math.sin(lat) + math.cos(lat0) * math.cos(lat) * math.cos(lon)
    px = math.cos(lat) * math.sin(lon)
    py = math.cos(lat0) * math.sin(lat) - math.sin(lat0) * math.cos(lat) * math.cos(lon)
    return x + raio * px, y - raio * py, frente >= 0


def trilha(pdf, pontos, cor=LINHA, largura=0.6):
    caminho = pdf.beginPath()
    anterior_visivel = False
    for x, y, visivel in pontos:
        if visivel:
            desenhar = caminho.lineTo if anterior_visivel else caminho.moveTo
            desenhar(x, ALTURA - y)
        anterior_visivel = visivel
    pdf.setStrokeColor(HexColor(cor))
    pdf.setLineWidth(largura)
    pdf.drawPath(caminho)


def poligono(pdf, aneis, projetar, cor, preenchimento, largura):
    caminho = pdf.beginPath()
    for anel in aneis:
        pontos = [projetar(*p) for p in anel]
        if not all(p[2] for p in pontos):
            trilha(pdf, pontos, cor, largura)
            continue
        x, y, _ = pontos[0]
        caminho.moveTo(x, ALTURA - y)
        for x, y, _ in pontos[1:]:
            caminho.lineTo(x, ALTURA - y)
        caminho.close()
    pdf.setStrokeColor(HexColor(cor))
    pdf.setLineWidth(largura)
    if preenchimento:
        pdf.setFillColor(HexColor(preenchimento))
    pdf.drawPath(caminho, fill=bool(preenchimento), stroke=1)


def rota(pdf, origem, destino, cor, curvatura):
    x1, y1 = origem[:2]
    x2, y2 = destino[:2]
    if math.hypot(x2 - x1, y2 - y1) < 8:
        return
    dx, dy = x2 - x1, y2 - y1
    caminho = pdf.beginPath()
    caminho.moveTo(x1, ALTURA - y1)
    caminho.curveTo(x1 + dx / 3 + dy * curvatura,
                    ALTURA - (y1 + dy / 3 - dx * curvatura),
                    x2 - dx / 3 + dy * curvatura,
                    ALTURA - (y2 - dy / 3 - dx * curvatura),
                    x2, ALTURA - y2)
    pdf.setStrokeColor(HexColor(cor))
    pdf.setLineWidth(0.7)
    pdf.drawPath(caminho)


def nome_local(d):
    if d.get('precisao') == 'estado':
        return d['uf'] + ' · centro do estado'
    if d.get('precisao') == 'pais':
        return d['pais'] + ' · centro do país'
    return d['cidade'] + (' / ' + d['uf'] if d['uf'] else '')


def no_brasil(destino):
    return chave_destino(destino)[2] in {'brasil', 'brazil', 'br'}


def destinos_mapa(camada):
    grupos = {}
    for feicao in camada['features']:
        local = feicao['properties']
        chave = chave_destino(local)
        grupo = grupos.setdefault(chave, dict(local, pessoas=0,
                                             coord=feicao['geometry']['coordinates']))
        grupo['pessoas'] += 1
    ordenados = sorted(grupos.values(), key=lambda d: (-d['pessoas'], nome_local(d).casefold(), d['pais']))
    for indice, destino in enumerate(ordenados, 1):
        destino['indice'] = f'{indice:02}'
    return ordenados


def arco_geografico(origem, destino):
    lon0, lat0 = map(math.radians, origem)
    lon1, lat1 = map(math.radians, destino)
    delta = lon1 - lon0
    leste = math.sin(delta) * math.cos(lat1)
    norte = math.cos(lat0) * math.sin(lat1) - math.sin(lat0) * math.cos(lat1) * math.cos(delta)
    distancia = math.atan2(math.hypot(leste, norte),
                           math.sin(lat0) * math.sin(lat1) + math.cos(lat0) * math.cos(lat1) * math.cos(delta))
    rumo = math.atan2(leste, norte)
    passos = max(1, math.ceil(math.degrees(distancia) * 2))
    for i in range(passos + 1):
        trecho = distancia * i / passos
        lat = math.asin(max(-1, min(1, math.sin(lat0) * math.cos(trecho)
                                    + math.cos(lat0) * math.sin(trecho) * math.cos(rumo))))
        lon = lon0 + math.atan2(math.sin(rumo) * math.sin(trecho) * math.cos(lat0),
                                math.cos(trecho) - math.sin(lat0) * math.sin(lat))
        yield math.degrees(lon), math.degrees(lat)


def capelo(pdf, x, y, raio, cor):
    caminho = pdf.beginPath()
    escala = raio / 5
    for forma in (
        ((-5, -1), (0, -3.5), (5, -1), (0, 1.5)),
        ((-3, 1), (0, 2.5), (3, 1), (3, 3), (0, 4), (-3, 3)),
        ((4, -0.2), (4.9, -0.2), (4.9, 3.4), (4, 3.4)),
    ):
        for i, (dx, dy) in enumerate(forma):
            (caminho.lineTo if i else caminho.moveTo)(x + dx * escala, ALTURA - y - dy * escala)
        caminho.close()
    pdf.setFillColor(HexColor(cor))
    pdf.drawPath(caminho, fill=1, stroke=0)


def pontos_e_rotas(pdf, destinos, projetar, origem, origem_globo=None):
    visiveis = [(d, projetar(*d['coord'])) for d in destinos]
    visiveis = [(d, ponto) for d, ponto in visiveis if ponto[2]]
    if origem_globo is not None:
        pdf.saveState()
        pdf.setStrokeAlpha(0.66)
        for d in destinos:
            if chave_destino(d) == ('santa maria', 'rs', 'brasil'):
                continue
            cor = VERDE if no_brasil(d) else LILAS
            pontos = (projetar(*coord) for coord in arco_geografico(origem_globo, d['coord']))
            trilha(pdf, pontos, cor, 0.65 + 0.18 * math.sqrt(d['pessoas']))
        pdf.restoreState()
    elif origem[2]:
        pdf.saveState()
        pdf.setStrokeAlpha(0.45)
        for d, ponto in visiveis:
            if chave_destino(d) == ('santa maria', 'rs', 'brasil'):
                continue
            for i in range(d['pessoas']):
                rota(pdf, origem, ponto, VERDE, 0.17 + (i - (d['pessoas'] - 1) / 2) * 0.012)
        pdf.restoreState()
    for d, (x, y, _) in visiveis:
        cor = VERDE if no_brasil(d) else LILAS
        raio = 4 + 0.95 * math.sqrt(d['pessoas'])
        if d.get('precisao'):
            pdf.saveState()
            pdf.setDash(1.3, 1.3)
            circulo(pdf, x, y, raio + 1.5, cor, largura=0.65)
            pdf.restoreState()
        capelo(pdf, x, y, raio, cor)
    if origem[2]:
        circulo(pdf, *origem[:2], 5, OURO, OURO)
    return visiveis


def marcas_origem(pdf, origem, raio):
    x, y, visivel = origem
    if not visivel:
        return None
    centro = x - raio - 19
    linha(pdf, centro + raio, y, x - 6, y, OURO, 1)
    circulo(pdf, centro, y, raio, OURO, '#e5e8e9', 0.85)
    largura = raio * 1.56
    altura = largura * 487 / 709
    pdf.drawImage(str(MARCAS), centro - largura / 2, ALTURA - y - altura / 2,
                  width=largura, height=altura, mask='auto')
    pdf.linkURL(URL_CURSO, (centro - raio, ALTURA - y - raio,
                            centro + raio, ALTURA - y + raio), relative=0)
    pdf.setFont('Mono', 8)
    pdf.setFillColor(HexColor(OURO))
    pdf.drawCentredString(centro, ALTURA - y - raio - 13, 'ORIGEM · CAMPUS CAMOBI')
    return centro, y, raio


def globo(pdf, meta, resumo, destinos, mundo, centro=CENTRO_GLOBO, abertura=True):
    iniciar(pdf)
    texto(pdf, 'Meteorologia UFSM', 60, 68, 16, VERDE, 'Bold')
    texto(pdf, meta['titulo'].upper(), 60, 96, 11, SUAVE, 'Mono')
    texto(pdf, 'Da UFSM,', 50, 190, 55, TEXTO, 'Bold')
    texto(pdf, 'para o mundo.', 50, 260, 55, TEXTO, 'Bold')
    chamada = ('Uma origem em Santa Maria.<br/>Uma rede de conhecimento que<br/>atravessa fronteiras.'
               if abertura else 'Destinos no hemisfério complementar.')
    paragrafo(pdf, chamada, 60, 302, 340, 19)
    texto(pdf, resumo['registros'], 60, 497, 72, TEXTO, 'Bold')
    texto(pdf, 'PESSOAS FORMADAS EM METEOROLOGIA', 60, 529, 11, SUAVE, 'Mono')
    linha(pdf, 60, 553, 337, 553)
    texto(pdf, resumo['mapeados'], 60, 621, 55, VERDE, 'Bold')
    texto(pdf, 'pessoas com vínculos georreferenciados', 60, 650, 14, SUAVE)
    texto(pdf, f"{resumo['cidades_mapeadas']} cidades   ·   {resumo['paises_mapeados']} países",
          60, 711, 22, TEXTO, 'Bold')

    x, y, raio = 800, 480, 350
    projetar = partial(projecao_globo, centro=centro, x=x, y=y, raio=raio)
    circulo(pdf, x, y, raio + 7, '#226b76', largura=0.7)
    circulo(pdf, x, y, raio, '#3696a0', '#0c2132')
    pdf.saveState()
    clip = pdf.beginPath()
    clip.circle(x, ALTURA - y, raio)
    pdf.clipPath(clip, stroke=0, fill=0)
    for lat in range(-60, 61, 20):
        trilha(pdf, (projetar(lon, lat) for lon in range(-180, 181, 2)), '#1b384b', 0.55)
    for lon in range(-180, 180, 20):
        trilha(pdf, (projetar(lon, lat) for lat in range(-90, 91, 2)), '#1b384b', 0.55)
    for props, poligonos in mundo:
        for aneis in poligonos:
            poligono(pdf, aneis, projetar, '#315364',
                     '#184751' if props['iso_a2'] == 'BR' else TERRA, 0.45)
    origem_globo = (meta['origem']['longitude'], meta['origem']['latitude'])
    origem = projetar(*origem_globo)
    visiveis = pontos_e_rotas(pdf, destinos, projetar, origem, origem_globo=origem_globo)
    pdf.restoreState()
    marcas_origem(pdf, origem, 44)

    rotulos = [(d, p) for d, p in visiveis if not no_brasil(d)][:18]
    brasileiros = [(d, p) for d, p in visiveis if no_brasil(d)]
    rotulos.extend(brasileiros[:max(0, 12 - len(rotulos))])
    rotulos.sort(key=lambda item: item[1][1])
    espacamento = 39
    y_anterior = 90
    for i, (d, (px, py, _)) in enumerate(rotulos):
        limite = 813 - (len(rotulos) - i - 1) * espacamento
        pos_y = min(limite, max(py, y_anterior + espacamento))
        y_anterior = pos_y
        cor = VERDE if no_brasil(d) else LILAS
        linha(pdf, px, py, 1166, pos_y - 4, cor, 0.45)
        rotulo = d['cidade'] or d['uf'] or d['pais']
        titulo = escape(f"{rotulo} ({d['pessoas']})")
        codigo = BANDEIRAS.get(d['pais'])
        if codigo:
            bandeira = ROOT / 'referencia' / 'bandeiras' / f'{codigo}.png'
            with Image.open(bandeira) as imagem:
                altura = 16 * imagem.height / imagem.width
            titulo += f'&nbsp; <img src="{escape(str(bandeira), quote=True)}" width="16" height="{altura:.2f}" valign="middle"/>'
        paragrafo(pdf, titulo, 1174, pos_y - 15, 205, 13, TEXTO, 'Bold')
        texto(pdf, d['pais'].upper(), 1174, pos_y + 15, 9, cor, 'Mono')

    if abertura:
        paises_fora_da_vista = sorted({d['pais'] for d in destinos if not projetar(*d['coord'])[2]})
        if paises_fora_da_vista:
            texto(pdf, 'TAMBÉM NO MAPA DA PÁGINA 2', 60, 752, 10, LILAS, 'Mono')
            paragrafo(pdf, escape(' · '.join(paises_fora_da_vista)), 60, 763, 330, 15, TEXTO)

    for lx, cor, legenda in [(60, VERDE, 'VÍNCULOS NO BRASIL'),
                            (295, LILAS, 'VÍNCULOS NO EXTERIOR'),
                            (555, OURO, 'ORIGEM · UFSM / CAMOBI')]:
        if cor == OURO:
            circulo(pdf, lx + 3, 869, 3, cor, cor)
        else:
            capelo(pdf, lx + 3, 869, 5, cor)
        texto(pdf, legenda, lx + 15, 873, 10, SUAVE, 'Mono')
    paragrafo(pdf, 'Rotas conceituais. Os destinos indicam vínculos profissionais ou acadêmicos.',
              895, 853, 485, 12)
    if resumo.get('localizacoes_estimadas'):
        texto(pdf, 'CONTORNO TRACEJADO · CENTRO DO ESTADO OU PAÍS', 60, 894, 10, SUAVE, 'Mono')
    rodape(pdf, meta)


def projecao_regional(lon, lat, *, limites):
    oeste, sul, leste, norte = limites
    fator = min(835 / (leste - oeste), 650 / (norte - sul))
    return (53 + (835 - (leste - oeste) * fator) / 2 + (lon - oeste) * fator,
            196 + (650 - (norte - sul) * fator) / 2 + (norte - lat) * fator, True)


def rotular_pontos(pdf, visiveis, origem, marcas):
    posicoes = []
    obstaculos = [p[:2] for _, p in visiveis] + [origem[:2]]
    for d, (x, y, _) in visiveis:
        for raio in (19, 30, 44, 60, 82, 110):
            candidatos = [(x + raio * math.cos(i * math.pi / 6),
                           y + raio * math.sin(i * math.pi / 6)) for i in range(12)]
            livre = next(((cx, cy) for cx, cy in candidatos
                          if 72 < cx < 866 and 242 < cy < 821
                          and (marcas is None or math.hypot(cx - marcas[0], cy - marcas[1]) > marcas[2] + 15)
                          and all(abs(cx - a) > 25 or abs(cy - b) > 16 for a, b in posicoes)
                          and all(abs(cx - a) > 17 or abs(cy - b) > 11 for a, b in obstaculos)), None)
            if livre:
                break
        if livre:
            cx, cy = livre
            posicoes.append(livre)
            linha(pdf, x, y, cx, cy, VERDE, 0.55)
            caixa(pdf, cx - 12, cy - 8, 24, 16, PAINEL, raio=4)
            texto(pdf, d['indice'], cx - 7, cy + 4, 10, VERDE, 'Mono')


def destinos_regionais(destinos, regiao):
    oeste, sul, leste, norte = LIMITES_REGIONAIS[regiao]
    return [d for d in destinos if no_brasil(d)
            and (regiao != 'sul' or d['uf'].upper() in UFS_SUL_SUDESTE)
            and oeste <= d['coord'][0] <= leste and sul <= d['coord'][1] <= norte]


def malhas_regionais(estados, municipios, destinos):
    for _, poligonos in estados:
        for aneis in poligonos:
            yield 'estado', aneis

    chaves = {chave_destino(d) for d in destinos}
    for props, poligonos in municipios:
        local = dict(cidade=props['NM_MUN'], uf=props['SIGLA_UF'], pais='Brasil')
        if chave_destino(local) in chaves:
            for aneis in poligonos:
                yield 'municipio', aneis


def regional(pdf, meta, destinos, estados, municipios, sul=False):
    if sul:
        secao, titulo = '02 / APROXIMAÇÃO', 'Onde as trajetórias se encontram.'
        subtitulo = 'Ampliação do Sul e Sudeste. Os identificadores ligam os pontos ao índice de destinos.'
    else:
        secao, titulo = '01 / CARTOGRAFIA DA REDE', 'Um país de conexões.'
        subtitulo = 'Os capelos agregam pessoas por cidade. As curvas individuais representam vínculos com a origem.'
    regiao = 'sul' if sul else 'brasil'
    selecionados = destinos_regionais(destinos, regiao)
    projetar = partial(projecao_regional, limites=LIMITES_REGIONAIS[regiao])
    malhas = list(malhas_regionais(estados, municipios, selecionados))
    for inicio in range(0, max(1, len(selecionados)), 26):
        cabecalho(pdf, secao, titulo, subtitulo)
        caixa(pdf, 50, 193, 841, 660, PAINEL, raio=16)
        pdf.saveState()
        clip = pdf.beginPath()
        clip.roundRect(50, ALTURA - 853, 841, 660, 16)
        pdf.clipPath(clip, stroke=0, fill=0)
        for tipo, aneis in malhas:
            if tipo == 'estado':
                poligono(pdf, aneis, projetar, LIMITE_ESTADUAL, TERRA, 0.68)
            else:
                poligono(pdf, aneis, projetar, OURO, None, 0.85)
        origem = projetar(meta['origem']['longitude'], meta['origem']['latitude'])
        visiveis = pontos_e_rotas(pdf, selecionados, projetar, origem)
        marcas = marcas_origem(pdf, origem, 37)
        rotular_pontos(pdf, visiveis, origem, marcas)
        pdf.restoreState()
        caixa(pdf, 64, 207, 347, 27, PAINEL, raio=6)
        texto(pdf, 'LIMITES ESTADUAIS · MUNICÍPIOS COM VÍNCULOS / DF', 74, 224, 10, OURO, 'Mono')
        texto(pdf, 'ÍNDICE DE DESTINOS', 946, 215, 12, VERDE, 'Mono')
        texto(pdf, 'Destino' if any(d.get('precisao') for d in selecionados) else 'Cidade / UF',
              946, 247, 14, TEXTO, 'Bold')
        texto(pdf, 'Pessoas', 1368, 247, 13, SUAVE, direita=True)
        for i, d in enumerate(selecionados[inicio:inicio + 26]):
            y = 271 + i * 21
            texto(pdf, d['indice'], 946, y, 11, VERDE, 'Mono')
            texto(pdf, nome_local(d), 980, y, 13)
            texto(pdf, d['pessoas'], 1368, y, 13, TEXTO, 'Bold', direita=True)
            linha(pdf, 946, y + 6, 1368, y + 6)
        if not selecionados:
            texto(pdf, 'Sem destinos nesta área.', 946, 277, 14, SUAVE)
        paragrafo(pdf, 'As estimativas por estado ou país usam o centro geométrico. '
                      'Santa Maria integra o núcleo de origem.',
                  946, 843, 420, 12)
        rodape(pdf, meta)


def textos_metodologia_publica(meta, resumo):
    secoes = {chave: (secao['titulo'], secao['texto'])
              for chave, secao in meta['metodologia_publica'].items()}
    total = resumo['localizacoes_estimadas']
    titulo, texto = secoes['estimativas']
    if total == 1:
        texto += ' Nesta edição, uma localização foi estimada.'
    elif total > 1:
        texto += f' Nesta edição, {total} localizações foram estimadas.'
    secoes['estimativas'] = titulo, texto
    return secoes


def metodologia(pdf, meta, resumo, registros, destinos):
    cabecalho(pdf, '03 / LEITURA RESPONSÁVEL', 'Como ler o Atlas.',
              f"{resumo['registros']} registros no cadastro. Levantamento público inicial em {meta['consulta']}.")
    indicadores = [(resumo['mapeados'], 'No mapa', VERDE)]
    if registros is None:
        indicadores += [
            (resumo['registros'], 'No cadastro', TEXTO),
            (resumo['cidades_mapeadas'], 'Cidades', SUAVE),
            (resumo['paises_mapeados'], 'Países', LILAS),
        ]
        if resumo['localizacoes_estimadas']:
            indicadores.append((resumo['localizacoes_estimadas'], 'Estimativas', OURO))
    else:
        situacoes = Counter(r['status_texto'].strip() for r in registros)
        indicadores.extend((situacoes[chave], rotulo, cor) for chave, rotulo, cor in SITUACOES)
    largura_card = (1320 - 15 * (len(indicadores) - 1)) / len(indicadores)
    for i, (numero, rotulo, cor) in enumerate(indicadores):
        x = 60 + i * (largura_card + 15)
        caixa(pdf, x, 205, largura_card, 130, raio=12)
        texto(pdf, numero, x + 18, 270, 42, cor, 'Bold')
        texto(pdf, rotulo.upper(), x + 18, 304, 11, cor, 'Mono')

    secoes = [
        ('O que significa “localização”',
         'Local do vínculo profissional ou acadêmico mais recente identificado no levantamento. '
         'A localização é uma referência do vínculo.'),
        ('Como ler as rotas',
         'As curvas representam vínculos entre o campus Camobi e os destinos. Os capelos agregam '
         'pessoas por destino. Cada pessoa entra uma vez no total geral, inclusive quando tem dois vínculos. Os vínculos em Santa Maria integram o núcleo de origem.'),
        ('Hierarquia de evidências',
         'Páginas institucionais, atos e produção científica recente orientam a verificação. '
         'Perfis, currículos públicos e confirmações na revisão complementam as fontes.'),
        ('Precisão e cartografia',
         'Globo em projeção ortográfica e ampliações em projeção cilíndrica simples. '
         'Sem cidade informada, o ponto é estimado pelo centro geométrico do estado ou país. '
         f"{resumo['localizacoes_estimadas']} registros foram localizados dessa forma. "
         'A contagem de cidades inclui somente destinos com cidade identificada.'),
        ('Inclusão e conferência',
         f"A seleção exige mapeado=True e um destino aplicável com coordenadas. "
         f"O cadastro registra {resumo['conferidos']} conferências afirmativas. "
         'Os cartões de situação contam registros do cadastro e podem se sobrepor à seleção do mapa.'),
        ('Escopo e limites',
         'NA indica um dado faltante ou não obtido. Casos históricos, localizações pendentes '
         'ou não aplicáveis e registros in memoriam são distinguidos pela situação no cadastro.'),
    ]
    if registros is None:
        secoes = textos_metodologia_publica(meta, resumo).values()
    for i, (titulo, corpo) in enumerate(secoes):
        x = 60 + (i % 2) * 687
        y = 396 + (i // 2) * 130
        texto(pdf, titulo, x, y, 22, TEXTO, 'Bold')
        paragrafo(pdf, escape(corpo), x, y + 20, 608, 16)
    exterior = [f"{nome_local(d)}, {d['pais']} ({d['pessoas']})"
                if d.get('precisao') != 'pais' else f"{nome_local(d)} ({d['pessoas']})"
                for d in destinos if not no_brasil(d)]
    if exterior:
        texto(pdf, 'DESTINOS INTERNACIONAIS', 60, 798, 11, LILAS, 'Mono')
        paragrafo(pdf, escape('  ·  '.join(exterior[:12])), 60, 811, 1300, 13)
    rodape(pdf, meta)


def creditos(pdf, meta, edicao_publica=False):
    cabecalho(pdf, 'AUTORIA / FICHA DE CRÉDITOS', 'Ideia, concepção e realização.',
              meta['titulo'])
    ficha = meta['creditos']
    campos = [
        ('Ideia, concepção e coordenação', escape(ficha['ideia_e_concepcao']) + '<br/>' + escape(ficha['qualificacao'])),
        ('Pesquisa, organização dos dados e execução gráfica', escape(ficha['pesquisa_organizacao_execucao'])),
        ('Revisão e validação', escape(ficha['revisao_e_validacao'])),
        ('Fonte primária da relação nominal', 'Listagem egressos.pdf, fornecida pela Coordenação do '
         'Curso de Graduação em Meteorologia da UFSM (impressão de 12/11/2026). '
         + ('Cartografia: Natural Earth e IBGE. Coordenadas adicionais: GeoNames via '
            '<link href="https://open-meteo.com/en/docs/geocoding-api">Open-Meteo</link> '
            '(<link href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</link>).'
            if edicao_publica else 'Evidências por registro na seção de fontes.')),
    ]
    for i, (rotulo, corpo) in enumerate(campos):
        y = 210 + i * 153
        caixa(pdf, 60, y, 1320, 131, raio=12)
        texto(pdf, rotulo.upper(), 83, y + 33, 12, VERDE, 'Mono')
        paragrafo(pdf, corpo, 83, y + 53, 1200, 19, TEXTO)
    rodape(pdf, meta)


def fontes_edicao(meta, registros):
    fontes = list(meta['sources'])
    por_link = {f['url']: f['id'] for f in fontes if f['url']}
    for r in registros:
        url = valor_informado(r['url'])
        if url and url not in por_link:
            ident = len(fontes) + 1
            fontes.append({'id': ident, 'title': 'Evidência registrada no cadastro', 'url': url})
            por_link[url] = ident
    return fontes, por_link


def celulas_cadastro(r, fontes):
    def campos(*valores):
        return '<br/>'.join(escape(valor) for valor in valores if valor_informado(valor)) or '—'

    local = ' · '.join(
        ', '.join(filter(None, destino.values())) for destino in destinos_linha(r)
    )
    if localizacao_nao_aplicavel(r):
        local = 'Localização não aplicável'
    fonte = fontes.get(valor_informado(r['url']))
    evidencia = f'Fonte S{fonte:02}' if fonte is not None else ''
    revisao = valor_informado(r['conferido'])
    return (
        escape(r['id']), campos(r['nome'], r['ano_listagem']),
        campos(r['atuacao'], r['instituicao']),
        campos(local or 'Sem localização registrada', r['status_texto'], r['data_evidencia'], evidencia),
        campos(r['nota'], 'Conferido: ' + revisao if revisao else ''),
    )


def cadastro(pdf, meta, registros, fontes):
    colunas = (60, 126, 370, 703, 1015)
    larguras = (54, 228, 315, 291, 362)
    titulos = ('ID', 'NOME / ANO DA LISTA', 'ATUAÇÃO / INSTITUIÇÃO', 'LOCAL / EVIDÊNCIA', 'OBSERVAÇÃO')
    estilos = [('Bold', TEXTO), ('Bold', TEXTO)] + [('Sans', SUAVE)] * 3
    tamanho = 12

    def montar(inicio, fim):
        cabecalho(pdf, '04 / CADASTRO COMPLETO', 'Pessoas por trás das conexões.',
                  f'Registros {inicio + 1:03}–{fim:03} de {len(registros):03} · edição de trabalho')
        caixa(pdf, 49, 189, 1342, 32, raio=6)
        for x, titulo in zip(colunas, titulos):
            texto(pdf, titulo, x, 210, 10, VERDE, 'Mono')

    inicio = 0
    while inicio < len(registros):
        linhas = []
        y = 231
        for r in registros[inicio:inicio + 8]:
            celulas = celulas_cadastro(r, fontes)
            blocos = [bloco_texto(c, tamanho, cor, fonte)
                      for c, (fonte, cor) in zip(celulas, estilos)]
            altura = max(72, max(b.wrap(w, ALTURA)[1] for b, w in zip(blocos, larguras)) + 12)
            if y + altura > 895:
                if not linhas:
                    raise ValueError(f"ID {r['id']}: o registro excede uma página do cadastro")
                break
            linhas.append((blocos, y, altura))
            y += altura
        fim = inicio + len(linhas)
        montar(inicio, fim)
        for i, (blocos, y, altura) in enumerate(linhas):
            if i % 2 == 0:
                caixa(pdf, 49, y - 4, 1342, altura, '#0b1929')
            for bloco, x in zip(blocos, colunas):
                bloco.drawOn(pdf, x, ALTURA - y - bloco.height)
            linha(pdf, 50, y + altura - 4, 1390, y + altura - 4, '#1b3549')
        rodape(pdf, meta)
        inicio = fim


def referencias(pdf, meta, fontes):
    cartografia = [
        ('Natural Earth · países, via spData 2.3.5', 'https://www.naturalearthdata.com/'),
        ('IBGE · malhas territoriais de 2022, estados, municípios e Distrito Federal',
         'https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais/15774-malhas.html'),
        ('GeoNames via Open-Meteo · coordenadas de novos destinos (CC BY 4.0)',
         'https://open-meteo.com/en/docs/geocoding-api'),
    ]
    entradas = [(f"S{f['id']:02}", f['title'], f['url']) for f in fontes]
    entradas.extend(('MAPA', titulo, url) for titulo, url in cartografia)
    for inicio in range(0, len(entradas), 16):
        cabecalho(pdf, '05 / REFERÊNCIAS E RASTREABILIDADE', 'As fontes que sustentam o Atlas.',
                  'As fontes identificadas no cadastro correspondem às entradas numeradas abaixo.')
        for i, (ident, titulo, url) in enumerate(entradas[inicio:inicio + 16]):
            x, y = 60 + (i // 8) * 690, 210 + (i % 8) * 83
            texto(pdf, ident, x, y + 14, 11, VERDE, 'Mono')
            h = paragrafo(pdf, escape(titulo), x + 58, y, 590, 13, TEXTO, 'Bold')
            if url and urlsplit(url).scheme in {'http', 'https'}:
                link = escape(url, quote=True)
                paragrafo(pdf, f'<link href="{link}">{link}</link>', x + 58, y + h + 6, 590, 11)
            elif url:
                paragrafo(pdf, escape(url), x + 58, y + h + 6, 590, 11)
            else:
                texto(pdf, 'Registro de revisão ou verificação.', x + 58, y + h + 18, 11, SUAVE)
            linha(pdf, x, y + 72, x + 643, y + 72, '#1b3549')
        rodape(pdf, meta)


def exportar_png(pasta, duas_paginas):
    mapa = pasta / MAPA
    argumentos = ['pdftoppm', '-scale-to', '3600', '-png']
    if not duas_paginas:
        argumentos.append('-singlefile')
    subprocess.run([*argumentos, str(mapa.with_suffix('.pdf')), str(mapa)], check=True)
    if duas_paginas:
        with Image.open(pasta / (MAPA + '-1.png')) as frente, Image.open(pasta / (MAPA + '-2.png')) as verso:
            png = Image.new('RGB', (frente.width, frente.height + verso.height))
            png.paste(frente, (0, 0))
            png.paste(verso, (0, frente.height))
            png.save(mapa.with_suffix('.png'))


def renderizar(pasta, camada, resumo, registros):
    meta = json.loads(METADADOS.read_text(encoding='utf-8'))
    mundo, estados, municipios = (list(ler_geografia(nome)) for nome in
                                  ('natural_earth_paises', 'ibge_ufs_2022', 'ibge_municipios_2022'))
    destinos = destinos_mapa(camada)
    duas_paginas = any(
        not projecao_globo(*d['coord'], centro=CENTRO_GLOBO, x=0, y=0, raio=1)[2]
        for d in destinos
    )
    fontes_dir = Path('/usr/share/fonts/truetype/dejavu')
    for nome, sufixo in [('Sans', ''), ('Bold', '-Bold'), ('Mono', 'Mono')]:
        pdfmetrics.registerFont(TTFont(nome, str(fontes_dir / f'DejaVuSans{sufixo}.ttf')))

    def novo_pdf(nome, titulo):
        pdf = Canvas(str(pasta / (nome + '.pdf')), pagesize=(LARGURA, ALTURA), invariant=True)
        pdf.setTitle(titulo)
        pdf.setAuthor(meta['creditos']['ideia_e_concepcao'])
        pdf.setSubject(f"{resumo['mapeados']} pessoas mapeadas em {resumo['cidades_mapeadas']} cidades")
        return pdf

    mapa = novo_pdf(MAPA, 'Mapa de vínculos · Meteorologia UFSM')
    atlas = novo_pdf(ATLAS, meta['titulo']) if registros is not None else None
    publico = novo_pdf(ATLAS_PUBLICO, meta['titulo'] + ' · Edição pública')
    edicoes = (atlas, publico) if atlas is not None else (publico,)
    for pdf in (mapa, *edicoes):
        globo(pdf, meta, resumo, destinos, mundo)
        if duas_paginas:
            globo(pdf, meta, resumo, destinos, mundo, centro=(148, -10), abertura=False)
    mapa.save()

    for pdf in edicoes:
        edicao_publica = pdf is publico
        regional(pdf, meta, destinos, estados, municipios)
        regional(pdf, meta, destinos, estados, municipios, sul=True)
        metodologia(pdf, meta, resumo, None if edicao_publica else registros, destinos)
        creditos(pdf, meta, edicao_publica=edicao_publica)
    publico.save()
    if atlas is not None:
        fontes, por_link = fontes_edicao(meta, registros)
        cadastro(atlas, meta, registros, por_link)
        referencias(atlas, meta, fontes)
        atlas.save()

    exportar_png(pasta, duas_paginas)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, default=CADASTRO)
    parser.add_argument('--coordenadas', type=Path, default=COORDENADAS)
    parser.add_argument('--saida', type=Path, default=ROOT / 'gerados')
    parser.add_argument('--somente-publico', action='store_true',
                        help='Gera mapas e Atlas público a partir do CSV sem nomes.')
    args = parser.parse_args()
    try:
        args.saida.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix='.atlas-', dir=args.saida) as temporario:
            pasta = Path(temporario)
            entrada = Path(shutil.copyfile(args.csv, pasta / CADASTRO.name))
            tabela = Path(shutil.copyfile(args.coordenadas, pasta / COORDENADAS.name))
            camada, resumo = preparar(entrada, tabela, somente_publico=args.somente_publico)
            registros = None if args.somente_publico else list(ler_csv(entrada, CAMPOS, ';'))
            renderizar(pasta, camada, resumo, registros)
            arquivos = [ATLAS_PUBLICO + '.pdf', MAPA + '.pdf', MAPA + '.png']
            if not args.somente_publico:
                for nome, conteudo in [('destinos.geojson', camada), ('resumo.json', resumo)]:
                    (pasta / nome).write_text(json.dumps(conteudo, ensure_ascii=False, indent=2) + '\n',
                                              encoding='utf-8')
                arquivos += [ATLAS + '.pdf', 'destinos.geojson', 'resumo.json']
            for nome in arquivos:
                (pasta / nome).replace(args.saida / nome)
    except (OSError, ValueError, csv.Error, subprocess.CalledProcessError) as erro:
        print(erro, file=sys.stderr)
        return 1
    print(f"{resumo['mapeados']} de {resumo['registros']} pessoas no mapa, "
          f"em {resumo['cidades_mapeadas']} cidades e {resumo['paises_mapeados']} países. "
          f"Saídas em {args.saida}.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
