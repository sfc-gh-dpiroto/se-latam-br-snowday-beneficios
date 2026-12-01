import { NextResponse } from "next/server";
import { erro, protegida } from "@/lib/api";
import { ACOES, executar, iniciarLoop, lerConfig, pararLoop, ultimasLinhas, type Acao } from "@/lib/ingestao";

export const GET = protegida("log", async () => NextResponse.json({ log: ultimasLinhas() }));

export const POST = protegida("ação", async (req: Request) => {
  const { acao } = (await req.json().catch(() => ({}))) as { acao?: string };
  if (acao === "iniciar") {
    if ((await lerConfig()).loop_rodando) return erro("O loop já está rodando.");
    iniciarLoop();
    return NextResponse.json({ ok: "Loop iniciado. Acompanhe o log abaixo." });
  }
  if (acao === "parar") {
    const r = await pararLoop();
    return r.ok ? NextResponse.json({ ok: "Pedido de parada enviado: o loop termina após o lote atual." }) : erro(r.saida);
  }
  if (!ACOES.includes(acao as Acao)) return erro("Ação desconhecida.");
  const r = await executar(acao as Acao);
  return r.ok ? NextResponse.json({ ok: r.saida }) : erro(r.saida);
});
