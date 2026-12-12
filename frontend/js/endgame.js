const $ = (id) => document.getElementById(id);

const RANKS = { Minion: "Comum", MinionLv2: "Comum", Elite: "Elite", LittleBoss: "Chefe", BigBoss: "Chefe" };
const isBoss = (rank) => rank === "LittleBoss" || rank === "BigBoss";

function elementList(elements) {
  return elements.map((el) => `<li class="el-chip el-${escapeHtml(el)}">${elementIcon(el)}${escapeHtml(el)}</li>`).join("");
}

function enemyHtml(enemy) {
  // resistências acima do padrão (20%) e fraquezas são o que importa para montar a equipe
  const strong = Object.entries(enemy.resistances)
    .filter(([el, value]) => value > 0.2 && !enemy.weaknesses.includes(el))
    .map(([el, value]) => `${escapeHtml(el)} ${Math.round(value * 100)}%`);
  const image = iconSrc(enemy.icon);
  return `
    <li class="enemy${isBoss(enemy.rank) ? " boss" : ""}">
      <div class="enemy-art">${image ? `<img class="ico enemy-img" src="${escapeHtml(image)}" alt="" loading="lazy" decoding="async">` : ""}</div>
      <div class="enemy-body">
        <span class="enemy-rank">${escapeHtml(RANKS[enemy.rank] || enemy.rank)}</span>
        <h4 class="enemy-name">${escapeHtml(enemy.name)}</h4>
        ${enemy.hp ? `<p class="enemy-hp"><strong>${formatNumber(enemy.hp)}</strong> HP</p>` : ""}
        ${enemy.speed || enemy.toughness
          ? `<p class="enemy-stats">${enemy.speed ? `Velocidade ${Number(enemy.speed)}` : ""}${enemy.speed && enemy.toughness ? " · " : ""}${enemy.toughness ? `Toughness ${Number(enemy.toughness)}` : ""}</p>`
          : ""}
        <span class="label">Fraquezas</span>
        ${enemy.weaknesses.length
          ? `<ul class="el-chips">${elementList(enemy.weaknesses)}</ul>`
          : `<p class="none">Nenhuma fixa (muda durante a luta)</p>`}
        ${strong.length ? `<p class="enemy-res"><span class="label">Resiste mais a</span> ${strong.join(", ")}</p>` : ""}
      </div>
    </li>`;
}

// Efeitos do desafio: "fixed" valem sempre; "choice" são opções de buff (o jogador escolhe 1)
function effectList(effects) {
  return `<ul class="effects">${effects
    .map((e) => `<li><strong>${escapeHtml(e.name)}</strong><span>${escapeHtml(e.desc)}</span></li>`)
    .join("")}</ul>`;
}

function effectsHtml(e) {
  const effects = e.effects || [];
  const fixed = effects.filter((x) => x.kind === "fixed");
  const shared = effects.filter((x) => x.kind === "choice" && x.side === null);
  let html = "";
  if (fixed.length) {
    html += `<section class="block rules-box" aria-labelledby="h-fixed"><h2 id="h-fixed">Efeitos do desafio</h2>${effectList(fixed)}</section>`;
  } else if (e.rules) {
    // endgames cadastrados à mão só têm o texto
    html += `<section class="block rules-box" aria-labelledby="h-fixed"><h2 id="h-fixed">Efeito do desafio</h2><p class="rules-text">${escapeHtml(e.rules)}</p></section>`;
  }
  if (shared.length) {
    html += `<section class="block rules-box choice" aria-labelledby="h-choice"><h2 id="h-choice">Opções de buff <span class="hint">escolha 1</span></h2>${effectList(shared)}</section>`;
  }
  return html;
}

function nodeHtml(node, effects) {
  const options = (effects || []).filter((x) => x.kind === "choice" && x.side === node.side);
  const title = node.side === 3 ? "Node 3 · Starward Mode" : `Node ${node.side}`;
  const waves = node.waves
    .map(
      (wave, i) => `
      <div class="wave">
        <h3>Onda ${i + 1}</h3>
        <ul class="enemies">${wave.map(enemyHtml).join("")}</ul>
      </div>`
    )
    .join("");
  return `
    <section class="block node" aria-labelledby="h-node-${node.side}">
      <div class="node-head">
        <h2 id="h-node-${node.side}">${title}</h2>
        ${node.level ? `<span class="m-tag">Nível ${Number(node.level)}</span>` : ""}
        ${node.recommended_elements.length
          ? `<div class="node-rec"><span class="label">Elementos sugeridos</span><ul class="el-chips">${elementList(node.recommended_elements)}</ul></div>`
          : ""}
      </div>
      ${options.length
        ? `<div class="rules-box choice node-buffs"><h3>Opções de buff deste node <span class="hint">escolha 1</span></h3>${effectList(options)}</div>`
        : ""}
      ${waves}
    </section>`;
}

async function init() {
  const id = new URLSearchParams(location.search).get("id");
  const status = $("status");
  if (!/^\d+$/.test(id || "")) {
    status.textContent = "Endgame não informado.";
    return;
  }
  try {
    const response = await fetch(`${API_URL}/endgames/${id}`);
    if (response.status === 404) {
      status.textContent = "Endgame não encontrado.";
      return;
    }
    if (!response.ok) throw new Error(`Erro ${response.status}`);
    const e = await response.json();

    document.title = `${e.mode} (${e.season}) | ProjectTavern`;
    document.body.classList.add(`mode-${modeKey(e.mode)}`); // cor do modo no cabeçalho e nos buffs
    $("eg-mode").textContent = e.mode;
    $("eg-title").textContent = e.theme || e.season;
    const state = { current: "Em andamento", upcoming: "Ainda não começou", past: "Encerrado" }[endgameStatus(e)];
    $("eg-meta").textContent = [e.theme ? e.season : "", endgamePeriod(e), state].filter(Boolean).join(" · ");
    $("eg-actions").innerHTML =
      endgameStatus(e) === "upcoming"
        ? ""
        : `<a class="button" href="clears.html?endgame=${Number(e.id)}">Ver clears</a>
           <a href="clears.html?endgame=${Number(e.id)}&sort=best">Ranking</a>`;

    $("effects").innerHTML = effectsHtml(e);
    if (e.nodes.length) {
      $("nodes").innerHTML = e.nodes.map((node) => nodeHtml(node, e.effects)).join("");
      status.hidden = true;
    } else {
      status.textContent = "Os inimigos deste endgame ainda não foram cadastrados.";
    }
  } catch (error) {
    console.error(error);
    status.classList.add("error");
    status.textContent = `Não foi possível carregar o endgame. Verifique se a API está rodando em ${API_URL}.`;
  }
}

init();
