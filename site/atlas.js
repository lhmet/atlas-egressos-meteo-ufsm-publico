const largura = 720;
const altura = 480;
const inicial = "mundo";
const limiteIndice = 8;

function normalizar(texto) {
  return texto.toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "").trim();
}

function iniciarMapa({ mapas, destinos }) {
  const canvas = document.getElementById("cartograma");
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const quadro = document.getElementById("mapa");
  const legenda = document.getElementById("legenda-estimativa");
  const vistas = [...document.querySelectorAll("[data-vista]")];
  const hemisferio = document.getElementById("hemisferio");
  const projecao = document.getElementById("projecao");
  const foco = document.getElementById("foco-mapa");
  const busca = document.getElementById("busca");
  const recorte = document.getElementById("recorte");
  const resultado = document.getElementById("resultado");
  const expandir = document.getElementById("mostrar-destinos");
  const itens = [...document.querySelectorAll("#lista-destinos > li")];

  const tokens = getComputedStyle(document.documentElement);
  const cores = Object.fromEntries([
    "fundo", "oceano", "terra", "terra-brasil", "grade", "limite", "municipio",
    "brasil", "exterior", "origem",
  ].map((nome) => [nome, tokens.getPropertyValue("--mapa-" + nome).trim()]));
  const rotulos = {
    mundo: "Mapa-múndi dos vínculos identificados",
    oposto: "Hemisfério oposto do mapa-múndi",
    brasil: "Mapa dos vínculos identificados no Brasil",
    sul: "Mapa dos vínculos identificados no Sul e Sudeste",
  };

  let vista = inicial;
  let selecionado = null;
  let emRealce = null;
  let expandido = false;

  function trilha(linha, fechar = false) {
    if (!linha.length) return;
    ctx.moveTo(...linha[0]);
    for (const [x, y] of linha.slice(1)) ctx.lineTo(x, y);
    if (fechar) ctx.closePath();
  }

  function desenharBase(mapa) {
    ctx.beginPath();
    if (mapa.globo) ctx.arc(...mapa.globo, 0, 2 * Math.PI);
    else ctx.rect(0, 0, largura, altura);
    ctx.fillStyle = cores.oceano;
    ctx.fill();

    for (const [tipo, aneis] of mapa.areas) {
      ctx.beginPath();
      for (const anel of aneis) trilha(anel, true);
      ctx.fillStyle = tipo === "brasil" ? cores["terra-brasil"] : cores.terra;
      ctx.strokeStyle = cores.limite;
      ctx.lineWidth = 0.5;
      ctx.fill("evenodd");
      ctx.stroke();
    }

    ctx.beginPath();
    for (const linha of mapa.grade) trilha(linha);
    ctx.strokeStyle = cores.grade;
    ctx.lineWidth = 0.8;
    ctx.stroke();

    for (const [tipo, linha] of mapa.contornos) {
      ctx.beginPath();
      trilha(linha);
      ctx.strokeStyle = tipo === "municipio" ? cores.municipio : cores.limite;
      ctx.lineWidth = tipo === "municipio" ? 0.7 : 0.6;
      ctx.stroke();
    }

    if (mapa.globo) {
      ctx.beginPath();
      ctx.arc(...mapa.globo, 0, 2 * Math.PI);
      ctx.strokeStyle = cores.limite;
      ctx.lineWidth = 1.2;
      ctx.stroke();
    }
  }

  function nivel(id) {
    if (id === selecionado) return 2;
    if (id === emRealce) return 1;
    return 0;
  }

  function desenharRotas({ origem, pontos }) {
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

  function desenharPontos({ origem, pontos }) {
    for (const [id, x, y] of pontos) {
      const d = destinos[id];
      const cor = d.brasil ? cores.brasil : cores.exterior;
      const realce = nivel(id);
      const raio = Math.min(7.8, 2.6 + Math.sqrt(d.pessoas) * 0.9);
      ctx.beginPath();
      ctx.arc(x, y, raio + (realce ? 4 : 0), 0, 2 * Math.PI);
      ctx.setLineDash(d.estimativa ? [2, 2] : []);
      ctx.lineWidth = realce ? 2.2 : 1.35;
      ctx.strokeStyle = cor;
      ctx.fillStyle = cores.fundo;
      ctx.fill();
      ctx.stroke();
      ctx.setLineDash([]);
      if (realce) {
        ctx.beginPath();
        ctx.arc(x, y, 2.7, 0, 2 * Math.PI);
        ctx.fillStyle = cor;
        ctx.fill();
      }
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

  function desenhar() {
    const medida = canvas.getBoundingClientRect();
    const densidade = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, Math.round(medida.width * densidade));
    canvas.height = Math.max(1, Math.round(medida.height * densidade));
    const escala = Math.max(canvas.width / largura, canvas.height / altura);
    ctx.setTransform(escala, 0, 0, escala,
      (canvas.width - largura * escala) / 2, (canvas.height - altura * escala) / 2);
    ctx.fillStyle = cores.fundo;
    ctx.fillRect(0, 0, largura, altura);
    const mapa = mapas[vista];
    desenharBase(mapa);
    ctx.save();
    if (mapa.globo) {
      ctx.beginPath();
      ctx.arc(...mapa.globo, 0, 2 * Math.PI);
      ctx.clip();
    }
    desenharRotas(mapa);
    ctx.restore();
    desenharPontos(mapa);
  }

  function atualizarFoco() {
    if (selecionado) {
      const d = destinos[selecionado];
      foco.children[0].textContent = d.nome;
      const legenda = d.pessoas === 1 ? "1 pessoa" : d.pessoas + " pessoas";
      foco.children[1].textContent = d.pais + " / " + legenda + (d.estimativa ? " / posição estimada" : "");
    } else if (mapas[vista].origem) {
      foco.children[0].textContent = "Santa Maria, RS";
      foco.children[1].textContent = "Campus Camobi";
    } else {
      const quantidade = mapas[vista].pontos.length;
      foco.children[0].textContent = "Hemisfério oposto";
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
    atualizarFoco();
    desenhar();
  }

  function mudarVista(nova) {
    const mudou = nova !== vista;
    vista = nova;
    emRealce = null;
    if (!mapas[vista].pontos.some(([id]) => id === selecionado)) selecionado = null;
    for (const botao of vistas) {
      botao.setAttribute("aria-pressed", String(botao.dataset.vista === (vista === "oposto" ? "mundo" : vista)));
    }
    hemisferio.hidden = !mapas[vista].globo;
    hemisferio.setAttribute("aria-pressed", String(vista === "oposto"));
    hemisferio.textContent = vista === "oposto" ? "Voltar ao Atlântico" : "Outro hemisfério";
    projecao.textContent = mapas[vista].globo ? "Projeção ortográfica" : "Projeção cilíndrica";
    canvas.setAttribute("aria-label", rotulos[vista] + ". A seleção por teclado está no índice de destinos.");
    atualizarSelecao();
    if (mudou && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      canvas.animate([{ opacity: 0.6 }, { opacity: 1 }], { duration: 200, easing: "ease-out" });
    }
  }

  function selecionar(id) {
    selecionado = id;
    if (mapas[vista].pontos.some(([ponto]) => ponto === id)) atualizarSelecao();
    else mudarVista(mapas.mundo.pontos.some(([ponto]) => ponto === id) ? "mundo" : "oposto");
  }

  function vizinho(evento) {
    const caixa = canvas.getBoundingClientRect();
    const { a: escala, e: deslocaX, f: deslocaY } = ctx.getTransform();
    const densidade = canvas.width / caixa.width;
    const x = ((evento.clientX - caixa.left) * densidade - deslocaX) / escala;
    const y = ((evento.clientY - caixa.top) * canvas.height / caixa.height - deslocaY) / escala;
    let distancia = 13 * densidade / escala;
    let proximo = null;
    for (const [id, px, py] of mapas[vista].pontos) {
      const atual = Math.hypot(px - x, py - y);
      if (atual < distancia) {
        distancia = atual;
        proximo = id;
      }
    }
    return proximo;
  }

  function filtrar() {
    const consulta = normalizar(busca.value);
    const regiao = recorte.value;
    const filtra = Boolean(consulta || regiao);
    let encontrados = 0;
    for (const item of itens) {
      const d = destinos[item.dataset.id];
      const corresponde = (!regiao || item.dataset.regiao === regiao)
        && normalizar(d.nome + " " + d.pais).includes(consulta);
      if (corresponde) encontrados++;
      item.hidden = !corresponde || (!filtra && !expandido && encontrados > limiteIndice);
    }
    resultado.textContent = encontrados === 0 ? "Nenhum destino encontrado. Tente outra busca."
      : (encontrados === 1 ? "1 destino" : encontrados + " destinos")
        + (filtra ? " encontrados." : ", em ordem de número de pessoas.");
    expandir.hidden = filtra || encontrados <= limiteIndice;
    expandir.setAttribute("aria-expanded", String(expandido));
    expandir.textContent = expandido ? "Mostrar principais destinos" : "Mostrar todos os " + encontrados + " destinos";
  }

  for (const botao of vistas) botao.addEventListener("click", () => mudarVista(botao.dataset.vista));
  hemisferio.addEventListener("click", () => mudarVista(vista === "oposto" ? "mundo" : "oposto"));
  canvas.addEventListener("pointermove", (evento) => {
    const id = vizinho(evento);
    if (id === emRealce) return;
    emRealce = id;
    canvas.style.cursor = id ? "pointer" : "";
    desenhar();
  });
  canvas.addEventListener("pointerleave", () => {
    if (!emRealce) return;
    emRealce = null;
    desenhar();
  });
  canvas.addEventListener("click", (evento) => {
    const id = vizinho(evento);
    if (id) selecionar(id);
  });
  busca.addEventListener("input", filtrar);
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

fetch("assets/mapas.json")
  .then((resposta) => {
    if (!resposta.ok) throw new Error("Cartografia indisponível.");
    return resposta.json();
  })
  .then(iniciarMapa)
  .catch(() => {
    // O mapa de referência e o índice completo são servidos no HTML.
  });
