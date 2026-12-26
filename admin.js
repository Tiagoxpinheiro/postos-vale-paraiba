'use strict';
// Painel do dono. O site é público e estático: não há senha no código nem servidor de login.
// A chave do GitHub (só com permissão de Issues neste repositório) fica no aparelho, cifrada
// com a senha (PBKDF2 + AES-GCM). Sem a senha, o que está guardado não serve para nada.
const REPO = 'Tiagoxpinheiro/postos-vale-paraiba', API = 'https://api.github.com';
const COFRE = 'cofre-postos', ITERACOES = 600000, OCIOSO = 15 * 60e3;
const CAMPOS = [['GASOLINA', 'Gasolina'], ['ETANOL', 'Etanol'], ['GASOLINA ADITIVADA', 'Gasolina aditivada'],
  ['DIESEL S10', 'Diesel S10'], ['DIESEL', 'Diesel S500'], ['GNV', 'GNV'], ['GLP', 'Botijão 13 kg']];
const MARCA = { Raizen: 'Shell', Vibra: 'Petrobras BR' };
const $ = id => document.getElementById(id);
const el = (tag, txt, cls) => { const e = document.createElement(tag); if (txt != null) e.textContent = txt; if (cls) e.className = cls; return e; };
const rs = v => v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const br = d => d.split('-').reverse().join('/');
const norm = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const hoje = (n = 0) => { const d = new Date(Date.now() - n * 864e5); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
const b64 = b => btoa(String.fromCharCode(...new Uint8Array(b)));
const bin = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
let chave = null, dados = null, posto = null, relogio;

async function derivar(senha, sal, it) {
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(senha.normalize('NFC')), 'PBKDF2', false, ['deriveKey']);
  return crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt: sal, iterations: it }, base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
}
async function guardar(token, senha) {
  const sal = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
  const c = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, await derivar(senha, sal, ITERACOES), new TextEncoder().encode(token));
  localStorage.setItem(COFRE, JSON.stringify({ sal: b64(sal), iv: b64(iv), c: b64(c), it: ITERACOES }));
}
async function abrirCofre(senha) {
  const v = JSON.parse(localStorage.getItem(COFRE));
  return new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: bin(v.iv) }, await derivar(senha, bin(v.sal), v.it), bin(v.c)));
}

async function api(caminho, corpo, token = chave) {
  let r;
  try {
    r = await fetch(API + caminho, {
      method: corpo ? 'POST' : 'GET', cache: 'no-store',
      headers: { Accept: 'application/vnd.github+json', Authorization: 'Bearer ' + token },
      body: corpo && JSON.stringify(corpo),
    });
  } catch { throw new Error('Sem conexão com o GitHub. Tente de novo.'); }
  if (r.status === 401) throw new Error('A chave do GitHub venceu ou foi apagada. Saia e use "Esqueci a senha ou troquei a chave".');
  if (r.status === 403 || r.status === 404) throw new Error('A chave não tem permissão. Ela precisa de Issues (Read and write) neste repositório.');
  if (!r.ok) throw new Error('O GitHub respondeu com erro ' + r.status + '. Tente de novo.');
  return r.json();
}

function tela() {
  const tem = !!localStorage.getItem(COFRE);
  $('criar').hidden = !!chave || tem;
  $('entrar').hidden = !!chave || !tem;
  $('painel').hidden = $('sair').hidden = !chave;
}
function sair() {
  chave = posto = null; $('precos').hidden = true; $('precos').reset(); $('aviso').hidden = true; $('erro').textContent = '';
  tela(); if (!$('entrar').hidden) $('senha').focus();
}
function ativo() { clearTimeout(relogio); if (chave) relogio = setTimeout(sair, OCIOSO); }
for (const e of ['pointerdown', 'keydown']) addEventListener(e, ativo);

async function ocupado(botao, texto, f) {
  const antes = botao.textContent; botao.disabled = true; botao.textContent = texto; $('erro').textContent = '';
  try { await f(); } catch (e) { $('erro').textContent = e.message; $('erro').scrollIntoView({ block: 'nearest' }); }
  finally { botao.disabled = false; botao.textContent = antes; }
}

$('criar').onsubmit = ev => {
  ev.preventDefault();
  ocupado(ev.submitter || $('criar').querySelector('.bt'), 'Verificando…', async () => {
    const t = $('chave').value.trim();
    if ($('s1').value !== $('s2').value) throw new Error('As duas senhas estão diferentes.');
    if (!t.startsWith('github_pat_')) throw new Error('A chave deve começar com github_pat_. Crie uma do tipo Fine-grained.');
    const u = await api('/user', null, t);
    if (u.login.toLowerCase() !== REPO.split('/')[0].toLowerCase()) throw new Error('Esta chave é da conta ' + u.login + ', que não é a dona do site.');
    await guardar(t, $('s1').value);
    $('criar').reset(); await iniciar(t);
  });
};
$('entrar').onsubmit = ev => {
  ev.preventDefault();
  ocupado($('entrar').querySelector('.bt'), 'Entrando…', async () => {
    let t;
    try { t = await abrirCofre($('senha').value); } catch { throw new Error('Senha incorreta.'); } finally { $('senha').value = ''; }
    await iniciar(t);
  });
};
$('esqueci').onclick = () => {
  if (!confirm('Apagar a chave guardada neste aparelho? Você vai precisar criar outra no GitHub e escolher uma nova senha.')) return;
  localStorage.removeItem(COFRE); $('erro').textContent = ''; tela();
};
$('sair').onclick = sair;

async function iniciar(token) {
  await carregar();
  chave = token; localStorage.setItem('dono', '1'); tela(); ativo();
  const p = dados.postos.find(p => p.id === new URLSearchParams(location.search).get('posto'));
  if (p) escolher(p); else $('q').focus();
}
async function carregar() {
  const r = await fetch('./index.html?' + Date.now(), { cache: 'no-store' });
  if (!r.ok) throw new Error('Não foi possível ler o site. Tente de novo.');
  dados = JSON.parse(new DOMParser().parseFromString(await r.text(), 'text/html').getElementById('dados').textContent);
  vigor(); situacao();
}
const local = p => [p.rua, p.bairro, p.cidade].filter(Boolean).join(' · ');

$('q').oninput = () => {
  const q = norm($('q').value).split(/\s+/).filter(Boolean);
  const r = q.join('').length < 3 ? [] : dados.postos.filter(p => { const t = norm([p.nome, local(p), p.bandeira, MARCA[p.bandeira]].join(' ')); return q.every(w => t.includes(w)); });
  $('achados').replaceChildren(...r.slice(0, 8).map(p => {
    const b = el('button', p.nome); b.type = 'button'; b.append(el('small', local(p))); b.onclick = () => escolher(p); return b;
  }), ...(r.length > 8 ? [el('p', 'Mais ' + (r.length - 8) + '. Digite mais detalhes.', 'mute')] : q.join('').length >= 3 && !r.length ? [el('p', 'Nenhum posto encontrado.', 'mute')] : []));
};
function escolher(p) {
  posto = p; $('q').value = ''; $('achados').replaceChildren(); $('aviso').hidden = true;
  $('pnome').textContent = p.nome; $('plocal').textContent = local(p);
  $('campos').replaceChildren(...CAMPOS.map(([v, t]) => {
    const d = el('div'), l = el('label', t), i = el('input');
    i.id = l.htmlFor = 'c-' + v.replace(/ /g, '-'); i.inputMode = 'decimal'; i.autocomplete = 'off'; i.dataset.campo = t;
    i.placeholder = p.precos[v] ? p.precos[v][0].toFixed(2).replace('.', ',') : '';
    d.append(l, i); return d;
  }));
  $('data').value = $('data').max = hoje(); $('data').min = hoje(29);
  $('precos').hidden = false; $('campos').querySelector('input').focus();
}
const corpo = (id, valores, data) => [['Código do posto', id], ...valores, ['Data da foto', data || '']].filter(x => x[1]).map(([t, v]) => '### ' + t + '\n\n' + v).join('\n\n');

$('precos').onsubmit = ev => {
  ev.preventDefault();
  ocupado($('publicar'), 'Publicando…', async () => {
    const v = [...$('campos').querySelectorAll('input')].map(i => [i.dataset.campo, i.value.trim()]).filter(x => x[1]);
    if (!v.length) throw new Error('Preencha pelo menos um preço.');
    const ruim = v.find(x => !/^\d{1,3}([.,]\d{1,3})?$/.test(x[1]));
    if (ruim) throw new Error(ruim[0] + ': use um valor como 5,79.');
    if (await enviar(posto, corpo(posto.id, v, br($('data').value)))) { $('precos').hidden = true; $('precos').reset(); }
  });
};
function avisar(t) { $('aviso').textContent = t; $('aviso').hidden = false; $('aviso').scrollIntoView({ block: 'nearest' }); }
const espera = ms => new Promise(r => setTimeout(r, ms));
// Envia o pedido e acompanha até o GitHub responder. Devolve true se foi publicado.
async function enviar(p, texto) {
  const i = await api('/repos/' + REPO + '/issues', { title: 'Preço: ' + p.nome + ', ' + p.cidade, body: texto });
  avisar('Pedido enviado. O site leva cerca de 1 minuto para atualizar.');
  for (let n = 0; n < 40; n++) {
    await espera(6000);
    if (!chave) return false;
    ativo();
    let e; try { e = await api('/repos/' + REPO + '/issues/' + i.number); } catch { continue; }
    if (e.state !== 'closed') continue;
    const c = await api('/repos/' + REPO + '/issues/' + i.number + '/comments');
    const r = c.length ? c[c.length - 1].body : 'Pedido concluído.';
    avisar(r);
    try { await carregar(); } catch { /* o pedido já foi concluído; só a tela ficou desatualizada */ }
    return !r.startsWith('Não publicado');
  }
  avisar('Está demorando mais que o normal. O pedido ficou guardado e será tratado na próxima atualização.');
  return true;
}

function vigor() {
  const l = dados.postos.flatMap(p => CAMPOS.filter(([v]) => p.precos[v] && p.precos[v][2]).map(([v, t]) => ({ p, t, v: p.precos[v] })));
  l.sort((a, b) => b.v[1].localeCompare(a.v[1]) || a.p.nome.localeCompare(b.p.nome, 'pt-BR'));
  $('vigor').replaceChildren(...l.length ? l.map(x => {
    const d = el('div', null, 'linha'), m = el('div', x.t + ': ' + rs(x.v[0])), b = el('button', 'Remover', 'tx');
    m.append(el('small', x.p.nome + ', ' + x.p.cidade + ' · foto de ' + br(x.v[1]))); b.type = 'button';
    b.setAttribute('aria-label', 'Remover ' + x.t + ' de ' + x.p.nome);
    b.onclick = () => confirm('Remover ' + x.t + ' de ' + x.p.nome + '? Volta o preço da ANP, se houver.') && ocupado(b, 'Removendo…', () => enviar(x.p, corpo(x.p.id, [[x.t, 'remover']])));
    d.append(m, b); return d;
  }) : [el('p', 'Nenhum preço enviado por foto no momento.', 'mute')]);
}
function situacao() {
  const anp = dados.postos.filter(p => Object.values(p.precos).some(v => !v[2])).length;
  $('situacao').textContent = 'Última coleta da ANP: ' + br(dados.ultima) + '. ' + dados.postos.length + ' postos e revendas, ' + anp + ' com preço da ANP.';
}
if (!window.crypto || !crypto.subtle) $('erro').textContent = 'Abra o painel pelo endereço https do site.';
else tela();
