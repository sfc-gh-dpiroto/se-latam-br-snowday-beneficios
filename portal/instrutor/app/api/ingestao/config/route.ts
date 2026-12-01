import { NextResponse } from "next/server";
import { erro, protegida } from "@/lib/api";
import { lerConfig, salvarConfig } from "@/lib/ingestao";

export const GET = protegida("ler config", async () => NextResponse.json(await lerConfig()));

// A validação é a do próprio ingestor (salvar-config): uma regra só, no Python.
export const POST = protegida("salvar config", async (req: Request) => {
  const cfg = await req.json().catch(() => null);
  if (!cfg || typeof cfg !== "object") return erro("Configuração inválida.");
  const r = await salvarConfig(cfg);
  if (!r.ok) return erro(r.saida.replace(/^config inválido:\s*/i, ""));
  return NextResponse.json({ ok: "Configuração salva." });
});
