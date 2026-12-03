(function () {
  "use strict";
  const csrf = document.querySelector('meta[name="csrf"]')?.content || "";
  const SEGUNDOS_VISIVEL = 20;
  const SEGUNDOS_AREA_TRANSF = 30;

  // ---------- aviso rápido
  let toastEl, toastTimer;
  function toast(texto) {
    if (!toastEl) {
      toastEl = document.createElement("div");
      toastEl.className = "toast";
      toastEl.setAttribute("role", "status");
      document.body.appendChild(toastEl);
    }
    toastEl.textContent = texto;
    toastEl.classList.add("visivel");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("visivel"), 3200);
  }

  // ---------- busca a senha no servidor (cada acesso fica registrado na auditoria)
  async function buscarSenha(url, acao) {
    const resp = await fetch(url + (acao ? "?acao=" + acao : ""), {
      method: "POST",
      headers: { "X-CSRF-Token": csrf },
      credentials: "same-origin",
    });
    if (resp.status === 401) { location.href = "/login"; throw new Error("sessão"); }
    if (!resp.ok) throw new Error("Sem permissão para ver esta senha.");
    return (await resp.json()).senha;
  }

  async function copiarTexto(texto) {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(texto);
      return;
    }
    const ta = document.createElement("textarea");
    ta.value = texto; ta.setAttribute("readonly", "");
    ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    document.execCommand("copy"); ta.remove();
  }

  document.addEventListener("click", async (ev) => {
    const revelar = ev.target.closest("[data-revelar]");
    const copiar = ev.target.closest("[data-copiar]");
    const gerar = ev.target.closest("[data-gerar]");
    const mostrar = ev.target.closest("[data-mostrar]");

    if (revelar) {
      const campo = revelar.closest(".senha-campo");
      const valor = campo.querySelector(".texto");
      if (campo.classList.contains("revelada")) { esconder(campo); return; }
      try {
        const senha = await buscarSenha(revelar.dataset.revelar);
        valor.textContent = senha;
        valor.classList.remove("pontos");
        campo.style.setProperty("--dur", SEGUNDOS_VISIVEL + "s");
        campo.classList.add("revelada");
        revelar.setAttribute("aria-label", "Ocultar senha");
        clearTimeout(campo._timer);
        campo._timer = setTimeout(() => esconder(campo), SEGUNDOS_VISIVEL * 1000);
      } catch (e) { toast(e.message); }
    }

    if (copiar) {
      try {
        const senha = await buscarSenha(copiar.dataset.copiar, "copiar");
        await copiarTexto(senha);
        toast(`Senha copiada. Ela será apagada da área de transferência em ${SEGUNDOS_AREA_TRANSF} s.`);
        setTimeout(() => { copiarTexto(" ").catch(() => {}); }, SEGUNDOS_AREA_TRANSF * 1000);
      } catch (e) { toast(e.message); }
    }

    if (gerar) {
      const alvo = document.querySelector(gerar.dataset.gerar);
      alvo.value = gerarSenha(20);
      alvo.type = "text";
      alvo.dispatchEvent(new Event("input"));
      toast("Senha forte gerada. Salve o formulário para gravar.");
    }

    if (mostrar) {
      const alvo = document.querySelector(mostrar.dataset.mostrar);
      alvo.type = alvo.type === "password" ? "text" : "password";
    }
  });

  function esconder(campo) {
    clearTimeout(campo._timer);
    const valor = campo.querySelector(".texto");
    valor.textContent = "••••••••••";
    valor.classList.add("pontos");
    campo.classList.remove("revelada");
  }

  function gerarSenha(tam) {
    const grupos = ["ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnopqrstuvwxyz", "23456789", "!@#$%&*-_=+?"];
    const todos = grupos.join("");
    const rnd = (n) => { const a = new Uint32Array(1); crypto.getRandomValues(a); return a[0] % n; };
    const out = grupos.map((g) => g[rnd(g.length)]);
    while (out.length < tam) out.push(todos[rnd(todos.length)]);
    for (let i = out.length - 1; i > 0; i--) { const j = rnd(i + 1); [out[i], out[j]] = [out[j], out[i]]; }
    return out.join("");
  }

  // ---------- linhas clicáveis
  document.addEventListener("click", (ev) => {
    const tr = ev.target.closest("tr[data-href]");
    if (tr && !ev.target.closest("a, button, input, .senha-campo")) location.href = tr.dataset.href;
  });

  // ---------- confirmações
  document.addEventListener("submit", (ev) => {
    const msg = ev.target.dataset.confirmar;
    if (msg && !confirm(msg)) ev.preventDefault();
  });

  // ---------- filtros enviam ao mudar
  document.querySelectorAll("form.filtros select").forEach((s) =>
    s.addEventListener("change", () => s.form.submit()));

  // ---------- saída automática por inatividade
  const minutos = parseInt(document.body.dataset.timeout || "0", 10);
  if (minutos > 0) {
    let timer;
    const reiniciar = () => {
      clearTimeout(timer);
      timer = setTimeout(() => { location.href = "/logout"; }, minutos * 60 * 1000);
    };
    ["mousemove", "keydown", "click", "scroll", "touchstart"].forEach((e) =>
      document.addEventListener(e, reiniciar, { passive: true }));
    reiniciar();
  }

  // ---------- escolher o arquivo do msinfo32 já faz a leitura
  document.querySelectorAll("input[type=file][data-auto]:not([data-fotos])").forEach((inp) =>
    inp.addEventListener("change", () => {
      if (!inp.files.length) return;
      const alvo = document.querySelector(inp.dataset.auto);
      if (!alvo) return;
      if (inp.form.requestSubmit) inp.form.requestSubmit(alvo); else alvo.click();
    }));
  document.querySelectorAll("form[data-carregando]").forEach((f) =>
    f.addEventListener("submit", () => {
      const b = f.querySelector("[data-carregando-btn]");
      if (b) { b.textContent = f.dataset.carregando; b.setAttribute("aria-busy", "true"); }
    }));

  // ---------- fotos dos equipamentos: reduz no navegador antes de enviar
  // (lado maior com até 1600 px, JPEG). Se o navegador não conseguir ler a
  // imagem, o arquivo original segue como está e o servidor confere.
  const FOTO_LADO = 1600;
  async function reduzirFoto(arq) {
    if (!/^image\//.test(arq.type) || !window.createImageBitmap || !window.DataTransfer) return arq;
    try {
      const bmp = await createImageBitmap(arq, { imageOrientation: "from-image" });
      const esc = Math.min(1, FOTO_LADO / Math.max(bmp.width, bmp.height));
      if (esc === 1 && arq.size < 600 * 1024 && /jpeg|png|webp/.test(arq.type)) return arq;
      const cv = document.createElement("canvas");
      cv.width = Math.round(bmp.width * esc);
      cv.height = Math.round(bmp.height * esc);
      const ctx = cv.getContext("2d");
      ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, cv.width, cv.height);
      ctx.drawImage(bmp, 0, 0, cv.width, cv.height);
      const blob = await new Promise((ok) => cv.toBlob(ok, "image/jpeg", 0.85));
      if (!blob || blob.size >= arq.size) return arq;
      return new File([blob], arq.name.replace(/\.[^.]+$/, "") + ".jpg", { type: "image/jpeg" });
    } catch (e) { return arq; }
  }
  document.querySelectorAll("input[type=file][data-fotos]").forEach((inp) =>
    inp.addEventListener("change", async () => {
      if (!inp.files.length) return;
      const botoes = inp.form.querySelectorAll("button[type=submit]");
      botoes.forEach((b) => (b.disabled = true));
      try {
        const reduzidas = await Promise.all([...inp.files].map(reduzirFoto));
        if (window.DataTransfer) {
          const dt = new DataTransfer();
          reduzidas.forEach((f) => dt.items.add(f));
          inp.files = dt.files;
        }
        const previa = inp.dataset.fotos && document.querySelector(inp.dataset.fotos);
        if (previa) {
          previa.replaceChildren(...reduzidas.map((f) => {
            const img = document.createElement("img");
            img.alt = f.name;
            const leitor = new FileReader();  // data: URL (a política de segurança não aceita blob:)
            leitor.onload = () => { img.src = leitor.result; };
            leitor.readAsDataURL(f);
            const box = document.createElement("span"); box.className = "foto"; box.appendChild(img);
            return box;
          }));
        }
      } finally { botoes.forEach((b) => (b.disabled = false)); }
      const alvo = inp.dataset.auto && document.querySelector(inp.dataset.auto);
      if (alvo) {
        if (inp.form.requestSubmit) inp.form.requestSubmit(alvo); else alvo.click();
      }
    }));

  // ---------- termos de responsabilidade
  document.querySelectorAll("[data-imprimir]").forEach((b) =>
    b.addEventListener("click", () => window.print()));
  document.querySelectorAll("[data-copiar-link]").forEach((b) =>
    b.addEventListener("click", async () => {
      try { await copiarTexto(b.dataset.copiarLink); toast("Link copiado."); }
      catch (e) { toast("Não foi possível copiar. Selecione o link e copie."); }
    }));

  // ---------- perfil admin desativa a lista de unidades
  const perfil = document.querySelector("#perfil");
  const todas = document.querySelector("#todas_unidades");
  const lista = document.querySelector("#lista-unidades");
  function syncUnidades() {
    if (!lista) return;
    const livre = (perfil && perfil.value === "admin") || (todas && todas.checked);
    lista.querySelectorAll("input").forEach((i) => (i.disabled = livre));
    lista.style.opacity = livre ? 0.45 : 1;
  }
  perfil && perfil.addEventListener("change", syncUnidades);
  todas && todas.addEventListener("change", syncUnidades);
  syncUnidades();
})();
