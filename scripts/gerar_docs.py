#!/usr/bin/env python3
"""Gera os PDFs sintéticos de dados/docs/ (regras do PAT e contrato), sem dependências externas.
Uso: python scripts/gerar_docs.py"""
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "dados" / "docs"

TEXTOS = {
    "regras_pat.pdf": ("Programa de Alimentação do Trabalhador (PAT) - resumo para o lab", [
        "1. O benefício de refeição só pode ser usado em restaurantes, lanchonetes e similares.",
        "2. O benefício de alimentação só pode ser usado em supermercados, mercearias e padarias.",
        "3. É proibido trocar o benefício por dinheiro ou usá-lo em produtos fora da alimentação.",
        "4. O empregador não pode cobrar taxa negativa nem receber desconto da operadora do cartão.",
        "5. O saldo não utilizado permanece no cartão do trabalhador enquanto o vínculo existir.",
        "6. A portabilidade permite ao trabalhador transferir o saldo para outra operadora.",
        "Texto sintético, criado para o Snowday. Não substitui a legislação vigente.",
    ]),
    "contrato_vr_empresa.pdf": ("Contrato de prestação de serviços VR - modelo do lab", [
        "Cláusula 1. A VR fornece cartões de refeição, alimentação, mobilidade e multibenefícios.",
        "Cláusula 2. A recarga mensal é creditada até o primeiro dia útil de cada mês.",
        "Cláusula 3. O prazo de entrega da segunda via do cartão é de até 10 dias úteis.",
        "Cláusula 4. Reclamações de recusa indevida são analisadas em até 48 horas.",
        "Cláusula 5. O cliente pode cancelar o contrato com 30 dias de aviso prévio.",
        "Texto sintético, criado para o Snowday.",
    ]),
}


def _esc(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def pdf(titulo, linhas):
    # Texto em WinAnsiEncoding (latin-1) para os acentos saírem corretos.
    corpo = ["BT", "/F1 15 Tf", "56 780 Td", f"({_esc(titulo)}) Tj", "/F1 11 Tf", "0 -30 Td"]
    for ln in linhas:
        corpo += [f"({_esc(ln)}) Tj", "0 -20 Td"]
    corpo.append("ET")
    stream = "\n".join(corpo).encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out, ofs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        ofs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in ofs).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


if __name__ == "__main__":
    DOCS.mkdir(parents=True, exist_ok=True)
    for nome, (titulo, linhas) in TEXTOS.items():
        (DOCS / nome).write_bytes(pdf(titulo, linhas))
        print("ok", DOCS / nome)
