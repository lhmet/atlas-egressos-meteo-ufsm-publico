const largura = 720;
const altura = 480;
const centroX = largura / 2;
const centroY = altura / 2;
const raioGlobo = 218;
const zoomMaximo = 3.2;
const inicial = "mundo";
const limiteIndice = 8;

function limitar(valor, minimo, maximo) {
  return Math.max(minimo, Math.min(maximo, valor));
}

function iniciarMapa({ globo, mapas, destinos }) {
  const canvas = document.getElementById("cartograma");
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const quadro = document.getElementById("mapa");
  const legenda = document.getElementById("legenda-estimativa");
  const vistas = [...document.querySelectorAll("[data-vista]")];
  const hemisferio = document.getElementById("hemisferio");
  const instrucoes = document.getElementById("instrucoes-mapa");
  const reduzir = document.getElementById("reduzir-mapa");
  const ampliar = document.getElementById("ampliar-mapa");
  const restaurar = document.getElementById("restaurar-mapa");
  const foco = document.getElementById("foco-mapa");
  const recorte = document.getElementById("recorte");
  const resultado = document.getElementById("resultado");
  const expandir = document.getElementById("mostrar-destinos");
  const itens = [...document.querySelectorAll("#lista-destinos > li")];

  const tokens = getComputedStyle(quadro);
  const cores = Object.fromEntries([
    "fundo", "oceano", "terra", "terra-brasil", "grade", "limite", "terra-regional", "limite-estadual",
    "brasil", "exterior", "origem",
  ].map((nome) => [nome, tokens.getPropertyValue("--mapa-" + nome).trim()]));
  const rotulos = {
    mundo: "Mapa-múndi dos vínculos identificados",
    oposto: "Hemisfério oposto do mapa-múndi",
    brasil: "Mapa dos vínculos identificados no Brasil",
    sul: "Mapa dos vínculos identificados no Sul e Sudeste",
  };

  const projecao = d3.geoOrthographic().translate([centroX, centroY]).clipAngle(90);
  const caminhoGlobo = d3.geoPath(projecao, ctx);
  const gradeGlobo = d3.geoGraticule().step([20, 20])();
  // A orientação esférica distingue o território do seu complemento no globo.
  for (const pais of globo.paises) {
    for (const poligono of pais.coordinates) {
      for (const [indice, anel] of poligono.entries()) {
        const maiorQueHemisferio = d3.geoArea({ type: "Polygon", coordinates: [anel] }) > 2 * Math.PI;
        if (maiorQueHemisferio !== (indice > 0)) anel.reverse();
      }
    }
  }
  const destinosOrdenados = Object.entries(destinos).sort(
    ([idA, a], [idB, b]) => b.pessoas - a.pessoas || idA.localeCompare(idB),
  );
  const haDestinosNoOutroHemisferio = destinosOrdenados.some(
    ([, destino]) => d3.geoDistance(globo.centro, destino.coord) > Math.PI / 2,
  );
  const seloMapa = document.querySelector(".radar-marca").cloneNode(true);
  seloMapa.classList.add("selo-mapa");
  seloMapa.hidden = true;
  canvas.parentElement.append(seloMapa);

  let vista = inicial;
  let selecionado = null;
  let emRealce = null;
  let expandido = false;
  let centro = globo.centro.slice();
  let zoom = 1;
  let deslocamentoX = 0;
  let deslocamentoY = 0;
  let cena = null;
  let quadroVisivel = [0, 0, largura, altura];
  let pixelsPorUnidade = 1;
  let redesenho = 0;
  const movimentoReduzido = matchMedia("(prefers-reduced-motion: reduce)");
  let exploracaoManual = false;
  let longitudeAnterior;
  const capitulo = quadro.closest(".capitulo-mapa");
  function girarAoRolar() {
    if (!capitulo || movimentoReduzido.matches || exploracaoManual || vista !== "mundo") return;
    const topo = capitulo.getBoundingClientRect().top;
    const progresso = limitar(0.78 - topo / window.innerHeight, 0, 1);
    const suavizado = progresso * progresso * (3 - 2 * progresso);
    const longitude = globo.centro[0] - 28 * (1 - suavizado);
    if (longitude === longitudeAnterior) return;
    longitudeAnterior = longitude;
    centro = [longitude, globo.centro[1]];
    agendarDesenho();
  }
  function assumirMapa() {
    exploracaoManual = true;
    window.removeEventListener("scroll", girarAoRolar);
  }
  if (capitulo) {
    window.addEventListener("scroll", girarAoRolar, { passive: true });
    quadro.addEventListener("pointerdown", assumirMapa);
    quadro.addEventListener("focusin", assumirMapa);
    document.getElementById("destinos").addEventListener("click", (evento) => {
      if (evento.target.closest("#lista-destinos a")) assumirMapa();
    }, true);
  }
  const ponteiros = new Map();
  let inicioArraste;
  let houveMovimento = false;

  function vistaGlobal() {
    return vista === "mundo" || vista === "oposto";
  }

  function trilha(linha, fechar = false) {
    if (!linha.length) return;
    ctx.moveTo(...linha[0]);
    for (const [x, y] of linha.slice(1)) ctx.lineTo(x, y);
    if (fechar) ctx.closePath();
  }

  function desenharRegiao(mapa) {
    ctx.fillStyle = cores.oceano;
    ctx.fillRect(...quadroVisivel.slice(0, 2),
      quadroVisivel[2] - quadroVisivel[0], quadroVisivel[3] - quadroVisivel[1]);
    ctx.save();
    ctx.translate(centroX + deslocamentoX, centroY + deslocamentoY);
    ctx.scale(zoom, zoom);
    ctx.translate(-centroX, -centroY);

    for (const aneis of mapa.estados) {
      ctx.beginPath();
      for (const anel of aneis) trilha(anel, true);
      ctx.fillStyle = cores["terra-regional"];
      ctx.strokeStyle = cores["limite-estadual"];
      ctx.lineWidth = 0.68 / zoom;
      ctx.fill("evenodd");
      ctx.stroke();
    }

    for (const aneis of mapa.municipios) {
      ctx.beginPath();
      for (const anel of aneis) trilha(anel, true);
      ctx.strokeStyle = cores.origem;
      ctx.lineWidth = 0.85 / zoom;
      ctx.stroke();
    }

    ctx.restore();
  }

  function desenharGlobo(circulo) {
    ctx.beginPath();
    ctx.arc(...circulo, 0, 2 * Math.PI);
    ctx.fillStyle = cores.oceano;
    ctx.fill();
    for (const pais of globo.paises) {
      ctx.beginPath();
      caminhoGlobo(pais);
      ctx.fillStyle = pais.brasil ? cores["terra-brasil"] : cores.terra;
      ctx.strokeStyle = cores.limite;
      ctx.lineWidth = 0.6;
      ctx.fill();
      ctx.stroke();
    }
    ctx.beginPath();
    caminhoGlobo(gradeGlobo);
    ctx.strokeStyle = cores.grade;
    ctx.lineWidth = 0.75;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(...circulo, 0, 2 * Math.PI);
    ctx.strokeStyle = cores.limite;
    ctx.lineWidth = 1.3;
    ctx.stroke();

    if (zoom === 1) {
      ctx.strokeStyle = cores.brasil;
      ctx.globalAlpha = 0.47;
      for (const distancia of [5, 9]) {
        ctx.beginPath();
        ctx.arc(centroX, centroY, circulo[2] + distancia, 0, 2 * Math.PI);
        ctx.lineWidth = 0.7;
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }
  }

  function calcularPontos() {
    if (vistaGlobal()) {
      const raio = raioGlobo * zoom;
      projecao.rotate([-centro[0], -centro[1]]).scale(raio);
      const visivel = (coord) => d3.geoDistance(centro, coord) <= Math.PI / 2;
      return {
        circulo: [centroX, centroY, raio],
        origem: visivel(globo.origem) ? projecao(globo.origem) : null,
        pontos: destinosOrdenados.filter(([, d]) => visivel(d.coord))
          .map(([id, d]) => [id, ...projecao(d.coord)]),
      };
    }
    const mapa = mapas[vista];
    const mover = (x, y) => [centroX + (x - centroX) * zoom + deslocamentoX,
      centroY + (y - centroY) * zoom + deslocamentoY];
    return {
      origem: mover(...mapa.origem),
      pontos: mapa.pontos.map(([id, x, y]) => [id, ...mover(x, y)]),
    };
  }

  function nivel(id) {
    if (id === selecionado) return 2;
    if (id === emRealce) return 1;
    return 0;
  }

  function desenharRotas({ origem, pontos }) {
    if (vistaGlobal()) {
      for (const [id, d] of destinosOrdenados) {
        if (d3.geoDistance(globo.origem, d.coord) < 1e-9) continue;
        const realce = nivel(id);
        ctx.beginPath();
        caminhoGlobo({ type: "LineString", coordinates: [globo.origem, d.coord] });
        ctx.strokeStyle = d.brasil ? cores.brasil : cores.exterior;
        ctx.globalAlpha = realce ? 0.97 : (selecionado ? 0.19 : 0.66);
        ctx.lineWidth = realce ? 2.4 : 0.8 + Math.sqrt(d.pessoas) * 0.25;
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
      return;
    }
    if (!origem) return;
    const [ox, oy] = origem;
    for (const [id, x, y] of pontos) {
      const dx = x - ox;
      const dy = y - oy;
      if (Math.hypot(dx, dy) < 7) continue;
      const d = destinos[id];
      const realce = nivel(id);
      ctx.beginPath();
      ctx.moveTo(ox, oy);
      ctx.quadraticCurveTo(ox + dx / 2 + dy * 0.27, oy + dy / 2 - dx * 0.27, x, y);
      ctx.strokeStyle = d.brasil ? cores.brasil : cores.exterior;
      ctx.globalAlpha = realce ? 0.97 : (selecionado ? 0.19 : 0.66);
      ctx.lineWidth = realce ? 2.4 : 0.8 + Math.sqrt(d.pessoas) * 0.25;
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  const capelo = new Path2D("M-5 -1L0 -3.5L5 -1L0 1.5Z M-3 1L0 2.5L3 1V3L0 4L-3 3Z M4 -.2H4.9V3.4H4Z");

  const bandeiras = Object.fromEntries(Object.entries({
    Alemanha: "de", Canadá: "ca", China: "cn", França: "fr",
    Irlanda: "ie", Itália: "it", Tchéquia: "cz",
  }).map(([pais, codigo]) => {
    const imagem = new Image();
    imagem.addEventListener("load", agendarDesenho);
    imagem.src = `assets/bandeiras/${codigo}.png`;
    return [pais, imagem];
  }));

  function acrescentarBandeira(elemento, pais) {
    const bandeira = bandeiras[pais];
    if (!bandeira) return;
    const miniatura = bandeira.cloneNode();
    miniatura.alt = "";
    miniatura.className = "bandeira-destino";
    elemento.append(" ", miniatura);
  }

  for (const item of itens) {
    acrescentarBandeira(item.querySelector("strong"), destinos[item.dataset.id].pais);
  }

  function desenharPontos({ origem, pontos }) {
    for (const [id, x, y] of pontos) {
      const d = destinos[id];
      const cor = d.brasil ? cores.brasil : cores.exterior;
      const realce = nivel(id);
      const raio = 4 + Math.sqrt(d.pessoas) * 0.95;
      if (realce || d.estimativa) {
        ctx.beginPath();
        ctx.arc(x, y, raio + (realce ? 3 : 1.5), 0, 2 * Math.PI);
        ctx.setLineDash(d.estimativa ? [2, 2] : []);
        ctx.lineWidth = realce ? 1.6 : 0.8;
        ctx.strokeStyle = cor;
        ctx.stroke();
        ctx.setLineDash([]);
      }
      ctx.save();
      ctx.translate(x, y);
      ctx.scale(raio / 5, raio / 5);
      ctx.fillStyle = cor;
      ctx.fill(capelo);
      ctx.restore();
    }
    if (origem) {
      const [x, y] = origem;
      ctx.beginPath();
      ctx.arc(x, y, 3, 0, 2 * Math.PI);
      ctx.fillStyle = cores.origem;
      ctx.fill();
      ctx.beginPath();
      ctx.arc(x, y, 8.5, 0, 2 * Math.PI);
      ctx.strokeStyle = cores.origem;
      ctx.lineWidth = 1;
      ctx.stroke();
    }
  }

  function noQuadro(ponto, margem = 0) {
    if (!ponto) return false;
    const [x, y] = ponto;
    const [esquerda, topo, direita, base] = quadroVisivel;
    return x >= esquerda + margem && x <= direita - margem
      && y >= topo + margem && y <= base - margem;
  }

  function posicionarMarca(origem) {
    if (!noQuadro(origem)) return null;
    const [esquerda, , direita, base] = quadroVisivel;
    const margem = 12 / pixelsPorUnidade;
    const recuo = 8 / pixelsPorUnidade;
    const diametro = parseFloat(getComputedStyle(seloMapa).width) / pixelsPorUnidade;
    const raio = diametro / 2;
    const lado = origem[0] - esquerda >= diametro + margem + recuo ? -1 : 1;
    const cx = lado < 0 ? esquerda + margem + raio : direita - margem - raio;
    const cy = base - margem - raio;
    return { lado, y: cy - raio, cx, cy, raio };
  }

  function desenharMarca(origem, caixa) {
    seloMapa.hidden = !caixa;
    if (!caixa) return;
    const { cx, cy, raio } = caixa;
    const [esquerda, topo] = quadroVisivel;
    seloMapa.style.left = `${(cx - esquerda) * pixelsPorUnidade}px`;
    seloMapa.style.top = `${(cy - topo) * pixelsPorUnidade}px`;
    const angulo = Math.atan2(origem[1] - cy, origem[0] - cx);

    ctx.strokeStyle = cores.origem;
    ctx.lineWidth = 1.1;
    ctx.beginPath();
    ctx.moveTo(...origem);
    ctx.lineTo(cx + raio * Math.cos(angulo), cy + raio * Math.sin(angulo));
    ctx.stroke();

  }

  function desenharRotulos({ pontos, origem }, caixaMarca) {
    if (canvas.clientWidth < 610 || zoom !== 1) return;
    const colunas = [-1, 1];
    ctx.font = "600 12px Epilogue, sans-serif";
    ctx.textBaseline = "middle";
    for (const lado of colunas) {
      const borda = centroX + lado * (raioGlobo + 20);
      const textoX = borda + lado * 6;
      const maximo = lado < 0 ? textoX - quadroVisivel[0] - 10 : quadroVisivel[2] - textoX - 10;
      const linhas = pontos.filter(([id, x, y]) => {
        const d = destinos[id];
        const texto = `${d.nome.split(" / ")[0]} (${d.pessoas})`;
        return (lado < 0 ? x < centroX : x >= centroX) && ctx.measureText(texto).width + (bandeiras[d.pais] ? 19 : 0) <= maximo
          && (!origem || Math.hypot(x - origem[0], y - origem[1]) > 12);
      }).sort(([a], [b]) => Number(b === selecionado) - Number(a === selecionado)
        || Number(!destinos[b].brasil) - Number(!destinos[a].brasil))
        .slice(0, 4).sort((a, b) => a[2] - b[2]);
      let anterior = 30;
      const baseRotulos = caixaMarca?.lado === lado ? caixaMarca.y - 14 : altura - 28;
      for (const [i, [id, x, y]] of linhas.entries()) {
        const d = destinos[id];
        const ultimoY = baseRotulos - (linhas.length - 1 - i) * 22;
        const linhaY = limitar(y, anterior + 22, ultimoY);
        anterior = linhaY;
        ctx.strokeStyle = d.brasil ? cores.brasil : cores.exterior;
        ctx.lineWidth = 0.7;
        ctx.globalAlpha = 0.59;
        ctx.beginPath();
        ctx.moveTo(x, y);
        ctx.lineTo(borda, linhaY);
        ctx.stroke();
        ctx.globalAlpha = 1;
        ctx.fillStyle = d.brasil ? cores.brasil : cores.exterior;
        ctx.textAlign = lado < 0 ? "right" : "left";
        const nome = `${d.nome.split(" / ")[0]} (${d.pessoas})`;
        ctx.fillText(nome, textoX, linhaY);
        const bandeira = bandeiras[d.pais];
        if (bandeira?.naturalWidth) {
          const largura = 14;
          const altura = largura * bandeira.naturalHeight / bandeira.naturalWidth;
          const xBandeira = textoX + lado * (ctx.measureText(nome).width + 5)
            - (lado < 0 ? largura : 0);
          ctx.drawImage(bandeira, xBandeira, linhaY - altura / 2, largura, altura);
        }
      }
    }
  }

  function desenharBandeiraSelecionada(pontos) {
    const ponto = pontos.find(([id]) => id === selecionado);
    if (!ponto || !noQuadro(ponto.slice(1))) return;
    const [id, x, y] = ponto;
    const destino = destinos[id];
    const imagem = bandeiras[destino.pais];
    if (!imagem?.naturalWidth) return;

    const [esquerda, topo, direita, base] = quadroVisivel;
    const larguraBandeira = 18;
    const alturaBandeira = larguraBandeira * imagem.naturalHeight / imagem.naturalWidth;
    ctx.save();
    ctx.font = "600 13px Epilogue, sans-serif";
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    const larguraNome = ctx.measureText(destino.nome).width;
    const largura = larguraNome + larguraBandeira + 24;
    const esquerdaRotulo = limitar(x + 12, esquerda + 4, direita - largura - 4);
    const meio = limitar(y - 18, topo + 14, base - 14);
    ctx.fillStyle = cores.fundo;
    ctx.fillRect(esquerdaRotulo, meio - 11, largura, 22);
    ctx.fillStyle = cores.exterior;
    ctx.fillText(destino.nome, esquerdaRotulo + 8, meio);
    ctx.drawImage(imagem, esquerdaRotulo + larguraNome + 14, meio - alturaBandeira / 2,
                  larguraBandeira, alturaBandeira);
    ctx.restore();
  }

  function desenhar() {
    const medida = canvas.getBoundingClientRect();
    if (!medida.width || !medida.height) return;
    const densidade = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(medida.width * densidade));
    const h = Math.max(1, Math.round(medida.height * densidade));
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== h) canvas.height = h;
    const escala = Math.max(canvas.width / largura, canvas.height / altura);
    const esquerda = (largura - canvas.width / escala) / 2;
    const topo = (altura - canvas.height / escala) / 2;
    pixelsPorUnidade = escala * medida.width / canvas.width;
    quadroVisivel = [esquerda, topo, largura - esquerda, altura - topo];
    ctx.setTransform(escala, 0, 0, escala, -esquerda * escala, -topo * escala);
    ctx.fillStyle = cores.fundo;
    ctx.fillRect(0, 0, largura, altura);
    cena = calcularPontos();
    if (cena.circulo) desenharGlobo(cena.circulo);
    else desenharRegiao(mapas[vista]);
    ctx.save();
    if (cena.circulo) {
      ctx.beginPath();
      ctx.arc(...cena.circulo, 0, 2 * Math.PI);
      ctx.clip();
    }
    desenharRotas(cena);
    ctx.restore();
    const caixaMarca = posicionarMarca(cena.origem);
    if (cena.circulo) desenharRotulos(cena, caixaMarca);
    desenharPontos(cena);
    desenharMarca(cena.origem, caixaMarca);
    desenharBandeiraSelecionada(cena.pontos);
  }

  function agendarDesenho() {
    if (redesenho) return;
    redesenho = requestAnimationFrame(() => {
      redesenho = 0;
      desenhar();
    });
  }

  function atualizarFoco() {
    if (selecionado) {
      const d = destinos[selecionado];
      foco.children[0].textContent = d.nome;
      acrescentarBandeira(foco.children[0], d.pais);
      const legenda = d.pessoas === 1 ? "1 pessoa" : d.pessoas + " pessoas";
      foco.children[1].textContent = d.pais + " / " + legenda + (d.estimativa ? " / posição estimada" : "");
    } else if (noQuadro(cena?.origem)) {
      foco.children[0].textContent = "Santa Maria, RS";
      foco.children[1].textContent = "Campus Camobi";
    } else {
      const quantidade = cena?.pontos.filter(([, x, y]) => noQuadro([x, y])).length ?? 0;
      foco.children[0].textContent = "Vista do mapa";
      foco.children[1].textContent = quantidade === 0 ? "Sem destinos neste recorte"
        : quantidade + (quantidade === 1 ? " destino visível" : " destinos visíveis");
    }
  }

  function atualizarSelecao() {
    for (const item of itens) {
      const link = item.querySelector("a");
      if (item.dataset.id === selecionado) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    }
    desenhar();
    atualizarFoco();
  }

  function atualizarLimitesZoom() {
    reduzir.disabled = zoom <= 1;
    ampliar.disabled = zoom >= zoomMaximo;
  }

  function reporPosicao() {
    const [lon, lat] = globo.centro;
    centro = vista === "oposto" ? [((lon + 360) % 360) - 180, -lat] : [lon, lat];
    zoom = 1;
    deslocamentoX = 0;
    deslocamentoY = 0;
    emRealce = null;
    if (!calcularPontos().pontos.some(([id]) => id === selecionado)) selecionado = null;
    atualizarLimitesZoom();
    atualizarSelecao();
  }

  function mudarVista(nova) {
    const mudou = nova !== vista;
    vista = nova;
    for (const botao of vistas) {
      botao.setAttribute("aria-pressed", String(botao.dataset.vista === (vista === "oposto" ? "mundo" : vista)));
    }
    hemisferio.hidden = !vistaGlobal() || !haDestinosNoOutroHemisferio;
    hemisferio.setAttribute("aria-pressed", String(vista === "oposto"));
    hemisferio.textContent = vista === "oposto" ? "Voltar ao Atlântico" : "Outro hemisfério";
    instrucoes.textContent = vistaGlobal() ? "Arraste o globo para girar." : "Arraste para deslocar o mapa.";
    canvas.setAttribute("aria-label", rotulos[vista]);
    reporPosicao();
    if (mudou && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      canvas.animate([{ opacity: 0.6 }, { opacity: 1 }], { duration: 200, easing: "ease-out" });
    }
  }

  function selecionar(id) {
    if (!vistaGlobal() && !mapas[vista].pontos.some(([ponto]) => ponto === id)) mudarVista("mundo");
    selecionado = id;
    const ponto = cena?.pontos.find(([item]) => item === id);
    if (!noQuadro(ponto?.slice(1), 10)) {
      if (vistaGlobal()) {
        centro = destinos[id].coord.slice();
      } else if (ponto) {
        deslocamentoX += centroX - ponto[1];
        deslocamentoY += centroY - ponto[2];
      }
    }
    atualizarSelecao();
  }

  function vizinho(evento) {
    const caixa = canvas.getBoundingClientRect();
    const { a: escala, e: deslocaX, f: deslocaY } = ctx.getTransform();
    const densidade = canvas.width / caixa.width;
    const x = ((evento.clientX - caixa.left) * densidade - deslocaX) / escala;
    const y = ((evento.clientY - caixa.top) * canvas.height / caixa.height - deslocaY) / escala;
    let distancia = 13 * densidade / escala;
    let proximo = null;
    for (const [id, px, py] of cena?.pontos ?? []) {
      const atual = Math.hypot(px - x, py - y);
      if (atual < distancia) {
        distancia = atual;
        proximo = id;
      }
    }
    return proximo;
  }

  function filtrar() {
    const regiao = recorte.value;
    const filtra = Boolean(regiao);
    let encontrados = 0;
    for (const item of itens) {
      const corresponde = !regiao || item.dataset.regiao === regiao;
      if (corresponde) encontrados++;
      item.hidden = !corresponde || (!filtra && !expandido && encontrados > limiteIndice);
    }
    const contagem = encontrados === 1 ? "1 destino" : `${encontrados} destinos`;
    resultado.textContent = encontrados === 0 ? "Nenhum destino neste recorte."
      : (filtra ? `${contagem}.` : `${contagem}, ordenados pelo número de pessoas.`);
    expandir.hidden = filtra || encontrados <= limiteIndice;
    expandir.setAttribute("aria-expanded", String(expandido));
    expandir.textContent = expandido ? "Mostrar principais destinos" : "Mostrar todos os " + encontrados + " destinos";
  }

  for (const botao of vistas) botao.addEventListener("click", () => mudarVista(botao.dataset.vista));
  hemisferio.addEventListener("click", () => mudarVista(vista === "oposto" ? "mundo" : "oposto"));
  restaurar.addEventListener("click", reporPosicao);

  function ajustarZoom(fator) {
    const novoZoom = limitar(zoom * fator, 1, zoomMaximo);
    deslocamentoX *= novoZoom / zoom;
    deslocamentoY *= novoZoom / zoom;
    zoom = novoZoom;
    atualizarLimitesZoom();
    agendarDesenho();
  }

  ampliar.addEventListener("click", () => ajustarZoom(1.25));
  reduzir.addEventListener("click", () => ajustarZoom(0.8));

  function deslocar(dx, dy) {
    if (vistaGlobal()) {
      const ganho = 75 / (raioGlobo * zoom * pixelsPorUnidade);
      const [lon, lat] = centro;
      centro = [((lon - dx * ganho + 540) % 360 + 360) % 360 - 180,
        limitar(lat + dy * ganho, -89, 89)];
    } else {
      const limiteX = largura * zoom * 0.45;
      const limiteY = altura * zoom * 0.45;
      deslocamentoX = limitar(deslocamentoX + dx / pixelsPorUnidade, -limiteX, limiteX);
      deslocamentoY = limitar(deslocamentoY + dy / pixelsPorUnidade, -limiteY, limiteY);
    }
    agendarDesenho();
  }

  canvas.addEventListener("pointerdown", (evento) => {
    if (evento.button !== 0) return;
    const posicao = [evento.clientX, evento.clientY];
    if (ponteiros.size === 0) {
      inicioArraste = posicao;
      houveMovimento = false;
    } else {
      houveMovimento = true;
    }
    ponteiros.set(evento.pointerId, posicao);
    canvas.setPointerCapture(evento.pointerId);
  });

  canvas.addEventListener("pointermove", (evento) => {
    const anterior = ponteiros.get(evento.pointerId);
    if (anterior) {
      const x = evento.clientX;
      const y = evento.clientY;
      ponteiros.set(evento.pointerId, [x, y]);
      houveMovimento ||= Math.hypot(x - inicioArraste[0], y - inicioArraste[1]) > 4;
      if (!houveMovimento) return;
      canvas.classList.add("arrastando");
      canvas.style.cursor = "";
      emRealce = null;
      if (ponteiros.size === 2) {
        const [, outro] = [...ponteiros].find(([id]) => id !== evento.pointerId);
        const antes = Math.hypot(anterior[0] - outro[0], anterior[1] - outro[1]);
        const depois = Math.hypot(x - outro[0], y - outro[1]);
        if (antes > 0) ajustarZoom(depois / antes);
      } else if (ponteiros.size === 1) {
        deslocar(x - anterior[0], y - anterior[1]);
      }
      return;
    }

    const id = vizinho(evento);
    if (id === emRealce) return;
    emRealce = id;
    canvas.style.cursor = id ? "pointer" : "";
    agendarDesenho();
  });
  canvas.addEventListener("pointerleave", () => {
    if (!emRealce) return;
    emRealce = null;
    canvas.style.cursor = "";
    agendarDesenho();
  });

  function terminarPonteiro(evento) {
    if (!ponteiros.delete(evento.pointerId) || ponteiros.size) return;
    canvas.classList.remove("arrastando");
    if (houveMovimento) {
      desenhar();
      atualizarFoco();
      return;
    }
    const id = evento.type === "pointerup" ? vizinho(evento) : null;
    if (id) selecionar(id);
  }

  canvas.addEventListener("pointerup", terminarPonteiro);
  canvas.addEventListener("pointercancel", terminarPonteiro);
  canvas.addEventListener("lostpointercapture", terminarPonteiro);

  canvas.addEventListener("wheel", (evento) => {
    if (document.activeElement !== canvas || evento.ctrlKey || evento.metaKey) return;
    evento.preventDefault();
    ajustarZoom(evento.deltaY < 0 ? 1.15 : 1 / 1.15);
  }, { passive: false });

  const setas = { ArrowLeft: [-36, 0], ArrowRight: [36, 0], ArrowUp: [0, -36], ArrowDown: [0, 36] };
  canvas.addEventListener("keydown", (evento) => {
    const tecla = evento.key;
    if (evento.ctrlKey || evento.metaKey || evento.altKey) return;
    if (setas[tecla]) deslocar(...setas[tecla]);
    else if (tecla === "+" || tecla === "=") ajustarZoom(1.25);
    else if (tecla === "-") ajustarZoom(0.8);
    else if (tecla === "0") reporPosicao();
    else return;
    evento.preventDefault();
  });
  recorte.addEventListener("change", filtrar);
  expandir.addEventListener("click", () => {
    expandido = !expandido;
    filtrar();
  });
  for (const item of itens) {
    item.querySelector("a").addEventListener("click", (evento) => {
      if (evento.ctrlKey || evento.metaKey || evento.shiftKey || evento.altKey) return;
      selecionar(item.dataset.id);
      quadro.focus({ preventScroll: true });
    });
  }

  canvas.hidden = false;
  document.getElementById("mapa-referencia").hidden = true;
  document.getElementById("mapa-interativo").hidden = false;
  document.getElementById("vistas").hidden = false;
  document.getElementById("filtros").hidden = false;
  legenda.hidden = !Object.values(destinos).some((d) => d.estimativa);
  mudarVista(inicial);
  filtrar();
  new ResizeObserver(desenhar).observe(canvas.parentElement);
}

fetch(document.currentScript.dataset.cartografia)
  .then((resposta) => {
    if (!resposta.ok) throw new Error("Cartografia indisponível.");
    return resposta.json();
  })
  .then(iniciarMapa)
  .catch(() => {
    // O mapa de referência e o índice completo são servidos no HTML.
  });
