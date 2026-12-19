/* Item da barra lateral do Home Assistant: a página do dash dentro de um iframe, com o login de quem já está no HA. */
customElements.get("homelauncher-painel") || customElements.define("homelauncher-painel", class extends HTMLElement {
  set hass(h) { this._hass = h; }
  set narrow(n) { this._narrow = n; if (this._barra) this._barra.hidden = !n; }
  connectedCallback() {
    if (this._barra) return;
    this.style.cssText = "display:flex;flex-direction:column;height:100vh;height:100dvh;background:#0f1216";
    // No celular a barra lateral fica escondida: sem este botão não haveria como sair do dash.
    this._barra = document.createElement("button");
    this._barra.textContent = "☰ Home Assistant";
    this._barra.style.cssText = "flex:none;height:40px;padding:0 16px;border:0;background:none;color:#aab3c0;font:500 14px system-ui;text-align:left";
    this._barra.onclick = () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }));
    this._barra.hidden = !this._narrow;
    const q = document.createElement("iframe");
    q.title = "HomeLauncher";
    q.style.cssText = "flex:1;width:100%;min-height:0;border:0;display:block";
    q.chaveHA = async renovar => {
      const a = this._hass.auth;
      if (renovar || a.expired) await a.refreshAccessToken();
      return a.accessToken;
    };
    q.src = "/homelauncher/" + new URL(import.meta.url).search;
    this.append(this._barra, q);
  }
});
