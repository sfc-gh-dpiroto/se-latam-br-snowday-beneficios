/**
 * Ponte do portal com o ingestor local (ingestao/ingestor.py). O portal não fala com o Snowflake:
 * só chama o script com argumentos fixos (sem shell) e lê o estado que ele grava.
 */
import "server-only";
import { execFile, spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const RAIZ = path.resolve(process.cwd(), "..", "..");
const PASTA = path.join(RAIZ, "ingestao");
const SCRIPT = path.join(PASTA, "ingestor.py");
const LOG = path.join(PASTA, "ingestor.log");
const PYTHON = process.env.INGESTAO_PYTHON || "python3";

export const ACOES = ["setup", "seed", "lote", "status"] as const;
export type Acao = (typeof ACOES)[number];

function rodar(args: string[], entrada?: string, timeoutMs = 600_000): Promise<{ ok: boolean; saida: string }> {
  return new Promise((resolve) => {
    const p = execFile(/*turbopackIgnore: true*/ PYTHON, [SCRIPT, ...args], { cwd: RAIZ, timeout: timeoutMs, maxBuffer: 4 * 1024 * 1024 }, (err, stdout, stderr) => {
      // Avisos do conector (keyring, login no navegador) vão para stderr: mostramos só a última linha útil.
      const ultimo = String(stderr).split("\n").map((l) => l.trim()).filter((l) => l && !/keyring|pip install|browser|Initiating/i.test(l)).pop();
      resolve({ ok: !err, saida: err ? (ultimo || String(err.message)) : String(stdout).trim() });
    });
    if (entrada !== undefined) {
      p.stdin?.write(entrada);
      p.stdin?.end();
    }
  });
}

export async function lerConfig() {
  const r = await rodar(["config"], undefined, 30_000);
  if (!r.ok) throw new Error(r.saida);
  return JSON.parse(r.saida) as { config: Record<string, unknown>; estado: Record<string, unknown>; loop_rodando: boolean; tabelas_disponiveis: string[] };
}

export async function salvarConfig(cfg: unknown) {
  return rodar(["salvar-config"], JSON.stringify(cfg), 30_000);
}

export function executar(acao: Acao) {
  return rodar([acao]);
}

/** Sobe o loop em segundo plano, desacoplado do portal (continua se o portal reiniciar). */
export function iniciarLoop(): void {
  const log = fs.openSync(/*turbopackIgnore: true*/ LOG, "a");
  const p = spawn(/*turbopackIgnore: true*/ PYTHON, [SCRIPT, "loop"], { cwd: RAIZ, detached: true, stdio: ["ignore", log, log] });
  p.unref();
}

export function pararLoop() {
  return rodar(["parar"], undefined, 30_000);
}

/** Últimas linhas do log do loop. */
export function ultimasLinhas(n = 30): string[] {
  try {
    return fs.readFileSync(/*turbopackIgnore: true*/ LOG, "utf8").split("\n").filter((l) => l && !/keyring|pip install|Initiating|browser/i.test(l)).slice(-n);
  } catch {
    return [];
  }
}
