"use client";

import { useState } from "react";

export default function Login() {
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  async function entrar(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setEnviando(true);
    setErro(null);
    const senha = new FormData(e.currentTarget).get("senha");
    const r = await fetch("/api/login", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ senha }) });
    if (r.ok) window.location.href = "/";
    else {
      setErro(((await r.json().catch(() => ({}))) as { erro?: string }).erro ?? "Não foi possível entrar.");
      setEnviando(false);
    }
  }

  return (
    <main>
      <div className="cartao login">
        <h1>Portal do instrutor</h1>
        <p className="lead">Snowday VR Benefícios</p>
        <form onSubmit={entrar}>
          <label>
            Senha de acesso
            <input type="password" name="senha" autoComplete="current-password" required autoFocus />
          </label>
          {erro && <div className="aviso erro" role="alert">{erro}</div>}
          <button className="primario" disabled={enviando}>{enviando ? "Entrando..." : "Entrar"}</button>
        </form>
      </div>
    </main>
  );
}
