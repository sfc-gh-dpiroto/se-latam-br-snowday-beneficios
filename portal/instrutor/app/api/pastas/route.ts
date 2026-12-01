import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { NextResponse } from "next/server";
import { erro, protegida } from "@/lib/api";

// Navegação de pastas para escolher o diretório local do gerador.
// Só lista subpastas (nunca arquivos nem conteúdo) e nunca sai do diretório home do usuário.
const RAIZ = fs.realpathSync(os.homedir());

function dentroDoHome(p: string) {
  return p === RAIZ || p.startsWith(RAIZ + path.sep);
}

export const GET = protegida("pastas", async (req: Request) => {
  const pedido = new URL(req.url).searchParams.get("caminho") || RAIZ;
  let atual: string;
  try {
    atual = fs.realpathSync(/*turbopackIgnore: true*/ path.resolve(pedido));
  } catch {
    return erro("Pasta não encontrada.", 404);
  }
  if (!dentroDoHome(atual)) return erro("Só é possível navegar dentro do seu diretório home.", 403);
  let pastas: string[];
  try {
    pastas = fs
      .readdirSync(/*turbopackIgnore: true*/ atual, { withFileTypes: true })
      .filter((d) => d.isDirectory() && !d.name.startsWith("."))
      .map((d) => d.name)
      .sort((a, b) => a.localeCompare(b, "pt-BR"));
  } catch {
    return erro("Sem permissão para ler esta pasta.", 403);
  }
  const pai = atual === RAIZ ? null : path.dirname(atual);
  return NextResponse.json({ atual, pai, raiz: RAIZ, pastas });
});

// Cria uma subpasta (nome simples) dentro da pasta atual.
export const POST = protegida("criar pasta", async (req: Request) => {
  const { caminho, nome } = (await req.json().catch(() => ({}))) as { caminho?: string; nome?: string };
  if (!caminho || !nome || !/^[\w .\-]{1,100}$/.test(nome) || nome.startsWith(".")) return erro("Nome de pasta inválido.");
  let base: string;
  try {
    base = fs.realpathSync(/*turbopackIgnore: true*/ path.resolve(caminho));
  } catch {
    return erro("Pasta não encontrada.", 404);
  }
  if (!dentroDoHome(base)) return erro("Só é possível criar pastas dentro do seu diretório home.", 403);
  const nova = path.join(base, nome);
  fs.mkdirSync(/*turbopackIgnore: true*/ nova, { recursive: true });
  return NextResponse.json({ ok: "Pasta criada.", caminho: nova });
});
