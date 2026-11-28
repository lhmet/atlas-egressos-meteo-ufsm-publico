#!/usr/bin/env python3
"""Valida o cadastro e exporta a camada de pontos usada pelo Atlas."""
import argparse
import csv
import hashlib
import json
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CADASTRO = ROOT / "dados" / "Egressos_Meteorologia_UFSM.csv"
COORDENADAS = ROOT / "referencia" / "coordenadas_cidades.csv"
CENTROS_PAISES = ROOT / "dados" / "centros_paises.csv"
CENTROS_ESTADOS = ROOT / "dados" / "centros_estados.csv"


def ler_csv(path, colunas, delimitador):
    with path.open(encoding="utf-8-sig", newline="") as arquivo:
        reader = csv.DictReader(arquivo, delimiter=delimitador)
        cabecalho = reader.fieldnames or []
        faltantes = set(colunas) - set(cabecalho)
        if faltantes:
            raise ValueError(f"{path.name}: faltam {', '.join(sorted(faltantes))}")
        if len(cabecalho) != len(set(cabecalho)):
            raise ValueError(f"{path.name}: cabeçalhos duplicados")
        for linha in reader:
            if None in linha or None in linha.values():
                raise ValueError(f"{path.name}, linha {reader.line_num}: quantidade incorreta de campos")
            yield linha


def valor_informado(valor):
    valor = valor.strip()
    return "" if valor.casefold() == "na" else valor


def localizacao_nao_aplicavel(linha):
    return linha.get("status_texto", "").strip().casefold() == (
        "não exerce a profissão de meteorologista; localização na"
    )


CAMPOS_DESTINO = ("cidade", "uf", "pais")


def destinos_linha(linha):
    partes = [linha[campo].split("|") for campo in CAMPOS_DESTINO]
    if len({len(valores) for valores in partes}) != 1:
        raise ValueError(f"ID {linha['id']}: cidade, UF e país devem ter o mesmo número de destinos")
    return [
        dict(zip(CAMPOS_DESTINO, map(valor_informado, valores)))
        for valores in zip(*partes)
    ]


def chave_destino(linha):
    return tuple(
        unicodedata.normalize("NFC", valor_informado(linha[c])).casefold()
        for c in ("cidade", "uf", "pais")
    )


def chave_nome(texto):
    return "".join(
        c for c in unicodedata.normalize("NFD", texto.strip().casefold())
        if not unicodedata.combining(c)
    )


def precisao_destino(chave):
    cidade, uf, pais = chave
    if not cidade and pais:
        return "estado" if uf else "pais"
    return None


def ler_centros():
    paises = defaultdict(dict)
    estados = defaultdict(dict)
    aliases = {"US": ("EUA", "Estados Unidos da América"), "GB": ("UK",)}
    for r in ler_csv(CENTROS_PAISES, ("iso_a2", "nome_pt", "nome_en", "latitude", "longitude"), ","):
        iso = r["iso_a2"]
        ponto = [float(r["longitude"]), float(r["latitude"])]
        for nome in (iso, r["nome_pt"], r["nome_en"], *aliases.get(iso, ())):
            paises[chave_nome(nome)][iso] = ponto
    campos = ("iso_a2", "iso_3166_2", "name", "name_pt", "name_en", "postal", "latitude", "longitude")
    for r in ler_csv(CENTROS_ESTADOS, campos, ","):
        iso = r["iso_3166_2"]
        ponto = (float(r["longitude"]), float(r["latitude"]))
        for nome in (iso, iso.partition("-")[2], r["name"], r["name_pt"], r["name_en"], r["postal"]):
            if nome:
                estados[(r["iso_a2"], chave_nome(nome))][(iso, ponto)] = list(ponto)
    return paises, estados


def ler_coordenadas(path):
    pontos = {}
    for linha in ler_csv(path, ("cidade", "uf", "pais", "latitude", "longitude"), ","):
        chave = chave_destino(linha)
        if chave in pontos or not chave[0] or not chave[2]:
            raise ValueError(f"Destino ausente ou duplicado na tabela de coordenadas: {chave}")
        lat, lon = float(linha["latitude"]), float(linha["longitude"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"Coordenadas fora dos limites: {chave}")
        pontos[chave] = [lon, lat]
    return pontos


CAMPOS_PUBLICOS = ("id", "cidade", "uf", "pais", "mapeado")


def preparar(cadastro, tabela, *, somente_publico=False):
    pontos = ler_coordenadas(tabela)
    ids, feicoes = set(), []
    erros = []
    contagens = Counter()
    locais = {}
    centros = None
    campos = CAMPOS_PUBLICOS if somente_publico else (*CAMPOS_PUBLICOS, "nome", "conferido")
    for linha in ler_csv(cadastro, campos, ";"):
        ident = valor_informado(linha["id"])
        if not ident or ident in ids:
            erros.append(f"ID ausente ou duplicado: {ident!r}")
        if not somente_publico and not valor_informado(linha["nome"]):
            erros.append(f"ID {ident}: nome ausente")
        ids.add(ident)
        mapeado = linha["mapeado"].strip().casefold()
        conferido = valor_informado(linha.get("conferido", "")).casefold()
        if mapeado not in {"true", "false", "na"}:
            erros.append(f"ID {ident}: valor de mapeado inválido ({linha['mapeado']!r})")
        if conferido not in {"", "sim", "não", "nao"}:
            erros.append(f"ID {ident}: valor de conferido inválido ({linha['conferido']!r})")
        contagens["registros"] += 1
        contagens["conferidos"] += conferido == "sim"
        if mapeado != "true":
            continue
        if localizacao_nao_aplicavel(linha):
            erros.append(f"ID {ident}: destino marcado para o mapa, mas localização não se aplica")
            continue
        vistos = set()
        for local in destinos_linha(linha):
            destino = chave_destino(local)
            if destino in vistos:
                continue
            vistos.add(destino)
            precisao = precisao_destino(destino)
            ponto = pontos.get(destino)
            if precisao:
                if centros is None:
                    centros = ler_centros()
                paises, estados = centros
                codigos = paises.get(chave_nome(destino[2]), {})
                candidatos = codigos
                if precisao == "estado" and len(codigos) == 1:
                    candidatos = estados.get((next(iter(codigos)), chave_nome(destino[1])), {})
                if len(codigos) != 1 or len(candidatos) != 1:
                    erros.append(f"ID {ident}: centro de {precisao} ausente ou ambíguo: "
                                 f"{local['uf']!r} / {local['pais']!r}")
                    continue
                ponto = next(iter(candidatos.values()))
            if ponto is None:
                cidade = valor_informado(local["cidade"]) or "(cidade pendente)"
                erros.append(f"ID {ident}: destino mapeado sem coordenadas: {cidade!r} / {local['uf']!r} / {local['pais']!r}")
                continue
            if precisao:
                local["precisao"] = precisao
                contagens["estimadas"] += 1
            grupo = locais.setdefault(destino, dict(local, pessoas=0))
            grupo["pessoas"] += 1
            feicoes.append({
                "type": "Feature",
                "id": ident,
                "geometry": {"type": "Point", "coordinates": ponto},
                "properties": local,
            })
    if erros:
        raise ValueError("\n".join(erros))
    if not ids:
        raise ValueError("Cadastro vazio")
    resumo = {
        "registros": contagens["registros"],
        "conferidos": contagens["conferidos"],
        "mapeados": len({f["id"] for f in feicoes}),
        "cidades_mapeadas": sum(bool(chave[0]) for chave in locais),
        "paises_mapeados": len({d[2] for d in locais}),
        "localizacoes_estimadas": contagens["estimadas"],
        "por_destino": [local for _, local in sorted(locais.items())],
        "sha256_entradas": {
            "cadastro": hashlib.sha256(cadastro.read_bytes()).hexdigest(),
            "coordenadas": hashlib.sha256(tabela.read_bytes()).hexdigest(),
        },
    }
    return {"type": "FeatureCollection", "features": feicoes}, resumo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=CADASTRO)
    parser.add_argument("--coordenadas", type=Path, default=COORDENADAS)
    parser.add_argument("--saida", type=Path, default=ROOT / "gerados")
    args = parser.parse_args()
    try:
        camada, resumo = preparar(args.csv, args.coordenadas)
        args.saida.mkdir(parents=True, exist_ok=True)
        for nome, conteudo in [("destinos.geojson", camada), ("resumo.json", resumo)]:
            (args.saida / nome).write_text(json.dumps(conteudo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError, csv.Error) as erro:
        print(erro, file=sys.stderr)
        return 1
    print(f"{resumo['mapeados']} de {resumo['registros']} pessoas no mapa. Saídas em {args.saida}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
