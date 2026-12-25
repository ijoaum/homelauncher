/* Liga a página do dash direto no Home Assistant. Só existe na integração: no servidor avulso a página usa api/eventos.
 * Login: dentro do painel, o de quem está no HA; em tela cheia, o que o HA guardou neste navegador ou a tela de login dele. */
(() => {
  const RAIZ = location.origin + "/", AQUI = RAIZ + "homelauncher/", GUARDA = "homelauncher.login";
  const VERSAO = new URL(document.currentScript.src).searchParams.get("v");
  const le = (onde, k) => { try { return JSON.parse(onde.getItem(k)); } catch { return null; } };
  const painel = () => { try { return window.frameElement?.chaveHA; } catch { return null; } };
  let chave = null;                       // { access_token, vence }
  let saindo = false;                     // indo para a tela de login

  async function pede(dados) {
    const r = await fetch("/auth/token", { method: "POST", body: new URLSearchParams(dados) });
    if (r.status >= 400 && r.status < 500) return null;      // login revogado ou vencido
    if (!r.ok) throw new Error("offline");
    const t = await r.json();
    chave = { access_token: t.access_token, vence: Date.now() + (t.expires_in - 60) * 1000 };
    return t;
  }
  function entra() {
    if (saindo) return;
    saindo = true;
    const state = [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, "0")).join("");
    sessionStorage.setItem(GUARDA + ".state", state);
    location.replace("/auth/authorize?" + new URLSearchParams({ response_type: "code", client_id: RAIZ, redirect_uri: AQUI, state }));
  }
  // Volta da tela de login do HA com ?code=...
  async function volta() {
    const q = new URLSearchParams(location.search), code = q.get("code");
    if (!code) return;
    const certo = sessionStorage.getItem(GUARDA + ".state");
    sessionStorage.removeItem(GUARDA + ".state");
    history.replaceState(null, "", location.pathname);
    if (!certo || q.get("state") !== certo) return;          // código que não saiu deste navegador
    const t = await pede({ grant_type: "authorization_code", client_id: RAIZ, code });
    // "Manter-me conectado" desmarcado: vale só enquanto a aba estiver aberta.
    if (t) (q.get("storeToken") === "true" ? localStorage : sessionStorage).setItem(GUARDA, JSON.stringify({ refresh_token: t.refresh_token, clientId: RAIZ }));
  }
  let chegada = volta().catch(() => {});

  async function token(renovar) {
    const doPainel = painel();
    if (doPainel) return doPainel(renovar);
    await chegada;
    if (chave && !renovar && Date.now() < chave.vence) return chave.access_token;
    for (const [onde, k] of [[localStorage, GUARDA], [sessionStorage, GUARDA], [localStorage, "hassTokens"]]) {   // hassTokens é o login do próprio HA: só leitura
      const g = le(onde, k);
      if (!g?.refresh_token) continue;
      if (await pede({ grant_type: "refresh_token", client_id: g.clientId || RAIZ, refresh_token: g.refresh_token })) return chave.access_token;
      if (k === GUARDA) onde.removeItem(k);
    }
    entra();
    return null;
  }

  let atual = null;
  /* Mesma cara de um EventSource: onmessage, onerror, readyState e close(). */
  function eventos() {
    const pedidos = new Map();
    let ws, n = 0, vivo, recusado = false;
    const eu = { readyState: 0, close() { eu.readyState = 2; fim(); } };
    function fim() {
      clearInterval(vivo);
      for (const p of pedidos.values()) p.no(new Error("offline"));
      pedidos.clear();
      if (ws) { ws.onclose = ws.onmessage = null; ws.close(); }
    }
    function caiu() { if (eu.readyState === 2) return; eu.readyState = 2; fim(); if (!saindo) eu.onerror?.(); }
    eu.manda = corpo => new Promise((ok, no) => {
      if (eu.readyState !== 1) return no(new Error("offline"));
      const id = ++n, prazo = setTimeout(() => { pedidos.delete(id); no(new Error("offline")); }, 25000);
      pedidos.set(id, { ok: v => { clearTimeout(prazo); ok(v); }, no: e => { clearTimeout(prazo); no(e); } });
      ws.send(JSON.stringify({ id, ...corpo }));
    });
    async function abre(renovar) {
      let t;
      try { t = await token(renovar); } catch { return caiu(); }
      if (!t || eu.readyState === 2) return;
      ws = new WebSocket(RAIZ.replace(/^http/, "ws") + "api/websocket");
      ws.onclose = caiu;
      ws.onmessage = e => {
        const m = JSON.parse(e.data);
        if (m.type === "auth_required") ws.send(JSON.stringify({ type: "auth", access_token: t }));
        else if (m.type === "auth_invalid") {
          ws.onclose = null; ws.close();
          if (recusado) return caiu();
          recusado = true; abre(true);
        }
        else if (m.type === "auth_ok") {
          eu.readyState = 1;
          eu.manda({ type: "homelauncher/assina" }).catch(caiu);
          vivo = setInterval(() => eu.manda({ type: "ping" }).then(() => eu.onmessage?.({ data: { t: "vivo" } }), () => {}), 15000);
        }
        else if (m.type === "event") eu.onmessage?.({ data: m.event });
        else if (m.type === "pong") { pedidos.get(m.id)?.ok(); pedidos.delete(m.id); }
        else if (m.type === "result") {
          const p = pedidos.get(m.id); pedidos.delete(m.id);
          m.success ? p?.ok(m.result) : p?.no(new Error(m.error?.message || "erro"));
        }
      };
    }
    abre(false);
    return atual = eu;
  }
  window.PONTE = { versao: VERSAO, eventos, capa: id => atual ? atual.manda({ type: "homelauncher/capa", entidade: id }) : Promise.reject(new Error("offline")), comando: ({ id, ...resto }) => atual ? atual.manda({ type: "homelauncher/comando", entidade: id, ...resto }) : Promise.reject(new Error("offline")) };
})();
