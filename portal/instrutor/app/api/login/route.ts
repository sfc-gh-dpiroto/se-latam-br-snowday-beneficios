import { NextResponse } from "next/server";
import { COOKIE, novoToken, opcoesCookie, senhaConfere } from "@/lib/sessao";

export async function POST(req: Request) {
  const { senha } = (await req.json().catch(() => ({}))) as { senha?: unknown };
  if (typeof senha !== "string" || !senhaConfere(senha)) {
    await new Promise((r) => setTimeout(r, 600)); // freia tentativa e erro
    return NextResponse.json({ erro: "Senha incorreta." }, { status: 401 });
  }
  const res = NextResponse.json({ ok: true });
  res.cookies.set(COOKIE, novoToken(), opcoesCookie);
  return res;
}
