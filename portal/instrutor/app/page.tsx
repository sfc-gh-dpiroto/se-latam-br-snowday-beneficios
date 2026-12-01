import { redirect } from "next/navigation";
import { professorLogado } from "@/lib/sessao";
import Ingestao from "./ingestao";

export const dynamic = "force-dynamic";

export default async function Pagina() {
  if (!(await professorLogado())) redirect("/login");
  return <Ingestao />;
}
