import "server-only";
import { NextResponse } from "next/server";
import { professorLogado } from "./sessao";

export function erro(mensagem: string, status = 400) {
  return NextResponse.json({ erro: mensagem }, { status });
}

/** Garante o login do professor e converte falhas inesperadas em mensagem genérica (detalhe só no terminal). */
export function protegida<A extends unknown[]>(rota: string, fn: (...args: A) => Promise<Response>) {
  return async (...args: A): Promise<Response> => {
    if (!(await professorLogado())) return erro("Sessão expirada. Entre de novo.", 401);
    try {
      return await fn(...args);
    } catch (e) {
      console.error(`[portal] ${rota}`, e);
      return erro("A operação falhou. Veja o terminal do portal.", 500);
    }
  };
}
