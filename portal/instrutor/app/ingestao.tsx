"use client";

import { useCallback, useEffect, useState } from "react";

type Config = {
  conexao: string; destino: "s3" | "local"; storage_integration: string; bucket: string; diretorio_local: string;
  database: string; warehouse: string;
  frequencia_segundos: number; max_lotes: number; transacoes_por_lote: number; seed_transacoes: number;
  tabelas_lote: string[]; tabelas_seed: string[];
};
type Estado = { lotes?: number; erros?: number; ultimo_lote?: string; ultimo_lote_em?: string; ultimo_erro?: string | null; iniciado_em?: string };
type Leitura = { config: Config; estado: Estado; loop_rodando: boolean; tabelas_disponiveis: string[] };
type Aviso = { tipo: "ok" | "erro"; texto: string } | null;
type Pastas = { atual: string; pai: string | null; raiz: string; pastas: string[] };

async function api<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, { ...init, headers: { "content-type": "application/json" }, cache: "no-store" });
  if (r.status === 401) { window.location.href = "/login"; throw new Error("sessão expirada"); }
  const corpo = (await r.json().catch(() => ({}))) as T & { erro?: string };
  if (!r.ok) throw new Error(corpo.erro ?? "Falha inesperada.");
  return corpo;
}

const TEXTOS: Record<string, string> = {
  conexao: "Conexão (connections.toml)", storage_integration: "Storage integration", bucket: "Bucket (s3://.../)",
  database: "Banco do gerador", warehouse: "Warehouse",
};

export default function Ingestao() {
  const [dados, setDados] = useState<Leitura | null>(null);
  const [cfg, setCfg] = useState<Config | null>(null);
  const [log, setLog] = useState<string[]>([]);
  const [aviso, setAviso] = useState<Aviso>(null);
  const [ocupado, setOcupado] = useState<string | null>(null);
  const [nav, setNav] = useState<Pastas | null>(null);
  const [novaPasta, setNovaPasta] = useState("");

  async function navegar(caminho?: string) {
    try {
      setNav(await api<Pastas>("/api/pastas" + (caminho ? `?caminho=${encodeURIComponent(caminho)}` : "")));
    } catch (e) {
      setAviso({ tipo: "erro", texto: (e as Error).message });
    }
  }
  async function criarPasta() {
    if (!nav || !novaPasta.trim()) return;
    try {
      const r = await api<{ caminho: string }>("/api/pastas", { method: "POST", body: JSON.stringify({ caminho: nav.atual, nome: novaPasta.trim() }) });
      setNovaPasta("");
      await navegar(r.caminho);
    } catch (e) {
      setAviso({ tipo: "erro", texto: (e as Error).message });
    }
  }

  const recarregar = useCallback(async (comCfg = false) => {
    try {
      const d = await api<Leitura>("/api/ingestao/config");
      setDados(d);
      if (comCfg) setCfg(d.config);
      setLog((await api<{ log: string[] }>("/api/ingestao/acao")).log);
    } catch (e) {
      setAviso({ tipo: "erro", texto: (e as Error).message });
    }
  }, []);

  useEffect(() => { void recarregar(true); }, [recarregar]);
  // Enquanto o loop roda, atualiza estado e log a cada 5 s.
  useEffect(() => {
    if (!dados?.loop_rodando) return;
    const t = setInterval(() => void recarregar(), 5000);
    return () => clearInterval(t);
  }, [dados?.loop_rodando, recarregar]);

  async function acao(nome: string, fn: () => Promise<{ ok: string }>) {
    setOcupado(nome); setAviso(null);
    try { setAviso({ tipo: "ok", texto: (await fn()).ok }); } catch (e) { setAviso({ tipo: "erro", texto: (e as Error).message }); }
    setOcupado(null);
    await recarregar();
  }
  const post = (acaoNome: string) => () => api<{ ok: string }>("/api/ingestao/acao", { method: "POST", body: JSON.stringify({ acao: acaoNome }) });

  const salvar = (e: React.FormEvent) => {
    e.preventDefault();
    void acao("salvar", () => api<{ ok: string }>("/api/ingestao/config", { method: "POST", body: JSON.stringify(cfg) }));
  };
  const alternar = (campo: "tabelas_lote" | "tabelas_seed", t: string) =>
    setCfg((c) => c && { ...c, [campo]: c[campo].includes(t) ? c[campo].filter((x) => x !== t) : [...c[campo], t] });

  const sair = async () => { await fetch("/api/logout", { method: "POST" }); window.location.href = "/login"; };
  const rodando = !!dados?.loop_rodando;
  const est = dados?.estado ?? {};

  return (
    <main>
      <header className="topo">
        <img src="/vr-logo.png" alt="VR Benefícios" />
        <img src="/snowflake-logo.png" alt="Snowflake" />
        <span className="marca">Snowday · portal do professor</span>
        <button className="discreto sair" onClick={sair}>Sair</button>
      </header>

      <h1>Ingestão de dados sintéticos</h1>
      <p className="lead">
        Gera transações, eventos e reclamações sintéticos no Snowflake e grava em <code>tabela/AAAA-MM-DD/HH-MI-SS/</code>,
        no bucket S3 (pela storage integration) ou num diretório desta máquina (baixado do Snowflake). A máquina só precisa da conexão.
      </p>

      <section className="contadores" aria-label="Estado da ingestão">
        <div><b>{rodando ? "Rodando" : "Parado"}</b><span>Loop</span></div>
        <div><b>{dados?.config.destino === "local" ? "Local" : "S3"}</b><span>Destino</span></div>
        <div><b>{est.lotes ?? 0}</b><span>Lotes nesta execução</span></div>
        <div><b>{est.erros ?? 0}</b><span>Erros</span></div>
      </section>

      {aviso && <div className={`aviso ${aviso.tipo}`} role={aviso.tipo === "erro" ? "alert" : "status"}>{aviso.texto}</div>}

      <section className="cartao">
        <h2>Ações</h2>
        <div className="acoes-linha">
          <button disabled={ocupado !== null} onClick={() => acao("setup", post("setup"))}>{ocupado === "setup" ? "Criando..." : "1. Setup"}</button>
          <button disabled={ocupado !== null} onClick={() => acao("seed", post("seed"))}>{ocupado === "seed" ? "Gravando histórico..." : "2. Seed (histórico)"}</button>
          <button disabled={ocupado !== null} onClick={() => acao("lote", post("lote"))}>{ocupado === "lote" ? "Gravando..." : "Um lote agora"}</button>
          {rodando
            ? <button className="primario" disabled={ocupado !== null} onClick={() => acao("parar", post("parar"))}>Parar loop</button>
            : <button className="primario" disabled={ocupado !== null} onClick={() => acao("iniciar", post("iniciar"))}>Iniciar loop</button>}
        </div>
        {est.ultimo_lote && <p className="vazio">Último lote: {est.ultimo_lote}</p>}
        {est.ultimo_erro && <div className="aviso erro">Último erro: {est.ultimo_erro}</div>}
      </section>

      {cfg && (
        <section className="cartao">
          <h2>Configuração</h2>
          <form onSubmit={salvar} className="config">
            <fieldset>
              <legend>Destino dos dados</legend>
              <label className="check"><input type="radio" name="destino" checked={cfg.destino === "s3"} onChange={() => setCfg({ ...cfg, destino: "s3" })} />Snowflake → bucket S3</label>
              <label className="check"><input type="radio" name="destino" checked={cfg.destino === "local"} onChange={() => setCfg({ ...cfg, destino: "local" })} />Snowflake → diretório local</label>
            </fieldset>
            {(cfg.destino === "s3" ? (["conexao", "storage_integration", "bucket", "database", "warehouse"] as const) : (["conexao", "database", "warehouse"] as const)).map((k) => (
              <label key={k}>{TEXTOS[k]}
                <input type="text" value={cfg[k]} required onChange={(e) => setCfg({ ...cfg, [k]: e.target.value })} />
              </label>
            ))}
            {cfg.destino === "local" && (
              <fieldset className="navegador">
                <legend>Diretório local</legend>
                <div className="acoes-linha">
                  <input type="text" value={cfg.diretorio_local} required placeholder="/Users/voce/dados" onChange={(e) => setCfg({ ...cfg, diretorio_local: e.target.value })} />
                  <button type="button" onClick={() => navegar(cfg.diretorio_local || undefined)}>Procurar...</button>
                </div>
                {nav && (
                  <div className="pastas">
                    <p className="vazio"><b>{nav.atual}</b></p>
                    <ul>
                      {nav.pai && <li><button type="button" className="discreto" onClick={() => navegar(nav.pai!)}>.. (pasta acima)</button></li>}
                      {nav.pastas.map((p) => (
                        <li key={p}><button type="button" className="discreto" onClick={() => navegar(`${nav.atual}/${p}`)}>{p}/</button></li>
                      ))}
                      {!nav.pastas.length && <li className="vazio">Sem subpastas.</li>}
                    </ul>
                    <div className="acoes-linha">
                      <input type="text" value={novaPasta} placeholder="Nova pasta" onChange={(e) => setNovaPasta(e.target.value)} />
                      <button type="button" onClick={criarPasta}>Criar pasta</button>
                      <button type="button" className="primario" onClick={() => { setCfg({ ...cfg, diretorio_local: nav.atual }); setNav(null); }}>Usar esta pasta</button>
                      <button type="button" className="discreto" onClick={() => setNav(null)}>Fechar</button>
                    </div>
                  </div>
                )}
              </fieldset>
            )}
            <label>Frequência do loop (segundos, mínimo 10)
              <input type="number" min={10} value={cfg.frequencia_segundos} onChange={(e) => setCfg({ ...cfg, frequencia_segundos: Number(e.target.value) })} />
            </label>
            <label>Máximo de lotes (0 = sem limite)
              <input type="number" min={0} value={cfg.max_lotes} onChange={(e) => setCfg({ ...cfg, max_lotes: Number(e.target.value) })} />
            </label>
            <label>Transações por lote
              <input type="number" min={1} max={20000000} value={cfg.transacoes_por_lote} onChange={(e) => setCfg({ ...cfg, transacoes_por_lote: Number(e.target.value) })} />
            </label>
            <label>Transações no seed
              <input type="number" min={1} max={20000000} value={cfg.seed_transacoes} onChange={(e) => setCfg({ ...cfg, seed_transacoes: Number(e.target.value) })} />
            </label>
            {(["tabelas_lote", "tabelas_seed"] as const).map((campo) => (
              <fieldset key={campo}>
                <legend>{campo === "tabelas_lote" ? "Tabelas em cada lote" : "Tabelas no seed"}</legend>
                {dados?.tabelas_disponiveis.map((t) => (
                  <label key={t} className="check"><input type="checkbox" checked={cfg[campo].includes(t)} onChange={() => alternar(campo, t)} />{t}</label>
                ))}
              </fieldset>
            ))}
            <div className="acoes-linha">
              <button className="primario" disabled={ocupado !== null}>{ocupado === "salvar" ? "Salvando..." : "Salvar configuração"}</button>
              <span className="vazio">O loop em execução lê a nova frequência no próximo ciclo; os demais campos valem no próximo início.</span>
            </div>
          </form>
        </section>
      )}

      <section className="cartao">
        <h2>Log do loop</h2>
        {log.length ? <pre className="log">{log.join("\n")}</pre> : <p className="vazio">Sem execuções ainda.</p>}
      </section>
    </main>
  );
}
