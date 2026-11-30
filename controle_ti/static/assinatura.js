// Página pública de assinatura do termo: quadro para desenhar a assinatura e envio do código por e-mail.
(function () {
  "use strict";

  document.querySelectorAll("[data-imprimir]").forEach((b) =>
    b.addEventListener("click", () => window.print()));

  const canvas = document.getElementById("quadro");
  const form = document.getElementById("form-assinar");
  if (!canvas || !form) return;

  const ctx = canvas.getContext("2d");
  let desenhando = false, tracos = 0, ultimo = null;

  function ajustar() {
    const r = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const antes = tracos ? canvas.toDataURL() : null;
    canvas.width = Math.round(r.width * dpr);
    canvas.height = Math.round(r.height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.lineWidth = 2.4; ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.strokeStyle = "#1a2a5a";
    if (antes) { const img = new Image(); img.onload = () => ctx.drawImage(img, 0, 0, r.width, r.height); img.src = antes; }
  }
  ajustar();
  let rt; window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(ajustar, 150); });

  function ponto(ev) { const r = canvas.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; }
  canvas.addEventListener("pointerdown", (ev) => {
    ev.preventDefault(); canvas.setPointerCapture(ev.pointerId);
    desenhando = true; ultimo = ponto(ev);
    ctx.beginPath(); ctx.arc(ultimo.x, ultimo.y, 1.1, 0, Math.PI * 2); ctx.fillStyle = ctx.strokeStyle; ctx.fill();
  });
  canvas.addEventListener("pointermove", (ev) => {
    if (!desenhando) return;
    ev.preventDefault();
    const p = ponto(ev);
    ctx.beginPath(); ctx.moveTo(ultimo.x, ultimo.y); ctx.lineTo(p.x, p.y); ctx.stroke();
    ultimo = p; tracos++;
  });
  ["pointerup", "pointercancel", "pointerleave"].forEach((t) => canvas.addEventListener(t, () => { desenhando = false; }));

  document.getElementById("limpar").addEventListener("click", () => {
    ctx.clearRect(0, 0, canvas.width, canvas.height); tracos = 0;
  });

  const cpf = document.getElementById("cpf");
  cpf.addEventListener("input", () => {
    const d = cpf.value.replace(/\D/g, "").slice(0, 11);
    cpf.value = d.replace(/^(\d{3})(\d)/, "$1.$2").replace(/^(\d{3})\.(\d{3})(\d)/, "$1.$2.$3")
      .replace(/\.(\d{3})(\d{1,2})$/, ".$1-$2");
  });

  form.addEventListener("submit", (ev) => {
    if (tracos < 8) {
      ev.preventDefault();
      alert("Desenhe a sua assinatura no quadro antes de assinar.");
      return;
    }
    document.getElementById("imagem").value = canvas.toDataURL("image/png");
    const b = form.querySelector(".btn-assinar");
    b.textContent = "Assinando…"; b.disabled = true;
  });

  const enviar = document.getElementById("enviar-codigo");
  if (enviar) {
    const msg = document.getElementById("codigo-msg");
    enviar.addEventListener("click", async () => {
      enviar.disabled = true;
      try {
        const resp = await fetch(enviar.dataset.url, { method: "POST", headers: { "X-CSRF-Token": enviar.dataset.csrf } });
        const j = await resp.json().catch(() => ({}));
        msg.textContent = j.msg || j.erro || "Não foi possível enviar o código.";
        msg.className = resp.ok ? "ok" : "erro";
        if (resp.ok) { enviar.textContent = "Reenviar código"; document.getElementById("codigo").focus(); }
      } catch (e) {
        msg.textContent = "Sem conexão. Tente de novo."; msg.className = "erro";
      }
      setTimeout(() => { enviar.disabled = false; }, 15000);
    });
  }
})();
