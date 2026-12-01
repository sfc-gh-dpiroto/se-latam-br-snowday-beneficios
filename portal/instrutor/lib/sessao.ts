/**
 * Acesso do professor: senha única do portal (PORTAL_SENHA) e cookie httpOnly assinado com HMAC.
 * Nenhum estado no servidor; o cookie só prova que a senha foi digitada nas últimas 12 horas.
 */
import "server-only";
import crypto from "node:crypto";
import { cookies } from "next/headers";

export const COOKIE = "portal_instrutor";
const VALIDADE_MS = 12 * 60 * 60 * 1000;

function segredo(): Buffer {
  const s = process.env.PORTAL_SEGREDO;
  if (!s || s.length < 32) throw new Error("PORTAL_SEGREDO ausente ou curto em .env.local (use openssl rand -hex 32)");
  return Buffer.from(s);
}

function assinar(valor: string): string {
  return crypto.createHmac("sha256", segredo()).update(valor).digest("base64url");
}

function iguais(a: string, b: string): boolean {
  const ba = Buffer.from(a), bb = Buffer.from(b);
  return ba.length === bb.length && crypto.timingSafeEqual(ba, bb);
}

export function senhaConfere(digitada: string): boolean {
  const esperada = process.env.PORTAL_SENHA;
  if (!esperada) return false;
  // Compara os HMACs: mesmo tamanho sempre, sem vazar o tamanho da senha.
  return iguais(assinar(`senha:${digitada}`), assinar(`senha:${esperada}`));
}

export function novoToken(): string {
  const expira = String(Date.now() + VALIDADE_MS);
  return `${expira}.${assinar(expira)}`;
}

export function tokenValido(token: string | undefined): boolean {
  if (!token) return false;
  const [expira, assinatura] = token.split(".");
  if (!expira || !assinatura || !iguais(assinatura, assinar(expira))) return false;
  return Number(expira) > Date.now();
}

export async function professorLogado(): Promise<boolean> {
  return tokenValido((await cookies()).get(COOKIE)?.value);
}

export const opcoesCookie = {
  httpOnly: true,
  sameSite: "strict" as const,
  secure: process.env.NODE_ENV === "production",
  path: "/",
  maxAge: VALIDADE_MS / 1000,
};
