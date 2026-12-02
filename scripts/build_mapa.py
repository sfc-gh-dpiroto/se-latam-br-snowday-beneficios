#!/usr/bin/env python3
"""Gera, a partir de mapa/lab-map.yml:
  - mapa/diagramas/<bloco>.svg   (e .png, quando há Chrome disponível)
  - notebooks/<NN>_<bloco>.ipynb  um notebook por bloco, com o diagrama na primeira célula
  - mapa/index.html               o mapa interativo, autocontido (progresso salvo no navegador)

Uso:
  python scripts/build_mapa.py                # valida + gera
  python scripts/build_mapa.py --check-links  # também verifica HTTP dos links de docs
"""
import argparse, base64, datetime, hashlib, html, json, os, re, shutil, subprocess, sys, tempfile, textwrap, urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
MAPA = ROOT / "mapa"
NOTEBOOKS = ROOT / "notebooks"
DIAGRAMAS = MAPA / "diagramas"
VENDOR = ["cytoscape.min.js", "dagre.min.js", "cytoscape-dagre.js"]
REQ = ["id", "modulo", "trilha", "titulo", "feature", "objetivo", "dica", "vantagem"]
CHROME = [os.environ.get("CHROME_PATH", ""), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
          "google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]


# ---------------------------------------------------------------- validação
def validar(d, check_links):
    erros, avisos = [], []
    mods = {m["id"] for m in d["modulos"]}
    ids = [n["id"] for n in d["nos"]]
    for i in {i for i in ids if ids.count(i) > 1}:
        erros.append(f"id duplicado: {i}")
    idset = set(ids)
    for m in d["modulos"]:
        for c in ("id", "nome", "cor", "notebook", "descricao"):
            if not m.get(c):
                erros.append(f"bloco {m.get('id')}: campo '{c}' ausente")
    arquivos = {x["arquivo"] for m in d["modulos"] for x in m.get("notebooks", [])} | {m["notebook"] for m in d["modulos"]}
    for x in d.get("desafios", []):
        for c in ("notebook", "titulo", "enunciado", "resposta"):
            if not x.get(c):
                erros.append(f"desafio {x.get('notebook')}: campo '{c}' ausente")
        if x.get("notebook") not in arquivos:
            erros.append(f"desafio: notebook '{x.get('notebook')}' não existe no mapa")
    for n in d["nos"]:
        for c in REQ:
            if not n.get(c):
                erros.append(f"{n.get('id')}: campo obrigatório '{c}' ausente")
        if n.get("modulo") not in mods:
            erros.append(f"{n['id']}: bloco '{n.get('modulo')}' inexistente")
        if n.get("trilha") != "aluno":
            erros.append(f"{n['id']}: trilha inválida")
        for dep in n.get("depende_de", []):
            if dep not in idset:
                erros.append(f"{n['id']}: depende de '{dep}', que não existe")
        if n.get("trilha") == "aluno" and not n.get("gabarito") and not (n.get("sql") or n.get("python") or n.get("consultas") or n.get("roteiro")):
            avisos.append(f"{n['id']}: passo do aluno sem código (fica só como leitura no notebook)")
        for a in n.get("arquivos", []):
            if a.startswith("/") or ".." in a:
                erros.append(f"{n['id']}: caminho '{a}' deve ser relativo à raiz do repositório")
        m = next((x for x in d["modulos"] if x["id"] == n.get("modulo")), None)
        if m and n.get("notebook"):
            validos = {x["arquivo"] for x in m.get("notebooks", [])} | {m["notebook"]}
            if n["notebook"] not in validos:
                erros.append(f"{n['id']}: notebook '{n['notebook']}' não está nos notebooks do bloco {m['id']}")
        for c in ("verifica", "script", "arquivo"):
            if n.get(c):
                erros.append(f"{n['id']}: campo '{c}' não existe mais (lab de usuário único)")
        if check_links:
            for doc in n.get("docs", []):
                try:
                    req = urllib.request.Request(doc["url"], method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
                    code = urllib.request.urlopen(req, timeout=15).status
                except Exception as e:  # noqa: BLE001
                    code = getattr(e, "code", str(e))
                if code != 200:
                    avisos.append(f"{n['id']}: link {doc['url']} -> {code}")
    graph = {n["id"]: n.get("depende_de", []) for n in d["nos"]}
    estado = {}

    def dfs(v):
        if estado.get(v) == 1:
            erros.append(f"ciclo de dependência envolvendo '{v}'")
            return
        if estado.get(v) == 2:
            return
        estado[v] = 1
        for w in graph.get(v, []):
            dfs(w)
        estado[v] = 2

    for v in graph:
        dfs(v)
    return erros, avisos


# ---------------------------------------------------------------- diagrama SVG
def _linhas(txt, largura):
    return textwrap.wrap(txt, largura) or [""]


def svg_bloco(passos, cores, titulo):
    """Desenha os passos em camadas (esquerda para a direita) pelas dependências internas."""
    ids = [p["id"] for p in passos]
    idx = {i: k for k, i in enumerate(ids)}
    rank = {}

    def r(i):
        if i not in rank:
            ds = [x for x in nodes_by_id[i].get("depende_de", []) if x in idx]
            rank[i] = 1 + max((r(x) for x in ds), default=-1)
        return rank[i]

    for i in ids:
        r(i)
    colunas = {}
    for i in ids:
        colunas.setdefault(rank[i], []).append(i)
    W, H, GX, GY, PAD, TOP = 230, 86, 64, 22, 28, 64
    ncol = max(colunas) + 1 if colunas else 1
    nlin = max(len(v) for v in colunas.values()) if colunas else 1
    largura = PAD * 2 + ncol * W + (ncol - 1) * GX
    altura = TOP + PAD + nlin * H + (nlin - 1) * GY
    pos = {}
    for c, lista in colunas.items():
        off = (nlin - len(lista)) * (H + GY) / 2
        for k, i in enumerate(lista):
            pos[i] = (PAD + c * (W + GX), TOP + off + k * (H + GY))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largura:.0f} {altura:.0f}" width="{largura:.0f}" height="{altura:.0f}" '
           f'font-family="Avenir Next, Seravek, Gill Sans, Segoe UI, sans-serif">',
           f'<rect width="100%" height="100%" rx="16" fill="#F6F8F3"/>',
           f'<text x="{PAD}" y="38" font-size="19" font-weight="600" fill="#1F3A2E">{html.escape(titulo)}</text>']
    for p in passos:
        x2, y2 = pos[p["id"]]
        for dep in p.get("depende_de", []):
            if dep in pos:
                x1, y1 = pos[dep]
                a, b = x1 + W, y1 + H / 2
                c, e = x2, y2 + H / 2
                m = (a + c) / 2
                out.append(f'<path d="M{a:.0f} {b:.0f} C{m:.0f} {b:.0f}, {m:.0f} {e:.0f}, {c - 6:.0f} {e:.0f}" fill="none" stroke="#7E9487" stroke-width="1.6"/>'
                           f'<path d="M{c - 7:.0f} {e - 4:.0f} L{c:.0f} {e:.0f} L{c - 7:.0f} {e + 4:.0f}" fill="none" stroke="#7E9487" stroke-width="1.6"/>')
    for k, p in enumerate(passos, 1):
        x, y = pos[p["id"]]
        cor = cores[p["modulo"]]
        instr = False  # só passos opcionais têm borda tracejada
        opc = p.get("opcional")
        fill, fg = ("#F6F8F3", cor) if (instr or opc) else (cor, "#FFFFFF")
        dash = ' stroke-dasharray="5 4"' if (instr or opc) else ""
        out.append(f'<rect x="{x}" y="{y:.0f}" width="{W}" height="{H}" rx="14" fill="{fill}" stroke="{cor}" stroke-width="1.8"{dash}/>')
        out.append(f'<circle cx="{x + 22}" cy="{y + 22:.0f}" r="12" fill="{fg}" fill-opacity=".22"/>'
                   f'<text x="{x + 22}" y="{y + 26.5:.0f}" font-size="12" font-weight="600" fill="{fg}" text-anchor="middle">{k}</text>')
        ty = y + 26
        for ln in _linhas(p["titulo"], 23)[:2]:
            out.append(f'<text x="{x + 42}" y="{ty:.0f}" font-size="13.5" font-weight="600" fill="{fg}">{html.escape(ln)}</text>')
            ty += 17
        for ln in _linhas(p["feature"], 29)[:2]:
            out.append(f'<text x="{x + 42}" y="{ty + 2:.0f}" font-size="11" fill="{fg}" fill-opacity=".85">{html.escape(ln)}</text>')
            ty += 14
    out.append("</svg>")
    return "\n".join(out)


def svg_para_png(svg, destino):
    chrome = next((c for c in CHROME if c and (Path(c).exists() or shutil.which(c))), None)
    if not chrome:
        return False
    m = re.search(r'width="(\d+)" height="(\d+)"', svg)
    w, h = int(m.group(1)), int(m.group(2))
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "d.html"
        page.write_text(f"<html><body style='margin:0;background:#E9EEE6'>{svg}</body></html>", encoding="utf-8")
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                        f"--window-size={w},{h}", f"--screenshot={destino}", page.as_uri()],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    return Path(destino).exists()


# ---------------------------------------------------------------- notebooks
def dividir_sql(sql):
    """Separa statements por ';' no fim da linha, respeitando blocos $$...$$ e BEGIN...END.
    Os comentários que antecedem um statement ficam na mesma célula."""
    stmts, atual, dolar, prof, declare = [], [], False, 0, False
    for linha in sql.strip().splitlines():
        atual.append(linha)
        dolar ^= linha.count("$$") % 2 == 1
        s = linha.strip().upper()
        # DECLARE abre o bloco; o BEGIN que vem depois dele continua o mesmo bloco.
        if not dolar and re.fullmatch(r"DECLARE", s):
            prof += 1
            declare = True
        elif not dolar and re.fullmatch(r"BEGIN", s):
            if declare:
                declare = False
            else:
                prof += 1
        if not dolar and prof and re.fullmatch(r"END;?", s):
            prof -= 1
            if prof == 0:
                stmts.append("\n".join(atual)); atual = []
            continue
        if not dolar and prof == 0 and linha.rstrip().endswith(";"):
            stmts.append("\n".join(atual)); atual = []
    if "\n".join(atual).strip():
        stmts.append("\n".join(atual))
    return stmts


# Marcador de célula no SQL do passo: "-- ## Título: descrição" abre uma célula nova com cabeçalho próprio.
MARCADOR = re.compile(r"^\s*-- ## (?P<titulo>[^:]+?)(?::\s*(?P<desc>.*))?\s*$")
# Statements cujo resultado o participante precisa ver: a célula fecha logo depois deles.
COM_RESULTADO = re.compile(r"^\s*(SELECT|WITH|SHOW|DESC|DESCRIBE|LIST|LS|CALL|EXECUTE|EXPLAIN)\b", re.I)
# Arremates sem resultado próprio (REFRESH, RESUME, FETCH): logo depois de um CALL/EXECUTE, entram na mesma célula.
# Nunca depois de SELECT/SHOW: a célula mostra só o último resultado, e o da consulta se perderia.
ARREMATE = re.compile(r"^\s*ALTER\s+(STAGE|DYNAMIC TABLE|TASK|GIT REPOSITORY)\s+\S+\s+(REFRESH|RESUME|FETCH)\b", re.I)
ACAO = re.compile(r"^\s*(CALL|EXECUTE)\b", re.I)
SCRIPTING = re.compile(r"^\s*(DECLARE|BEGIN)\s*$", re.I | re.M)


def _primeiro_comando(st):
    """Primeira linha que não é comentário nem vazia (o statement em si)."""
    return next((l for l in st.splitlines() if l.strip() and not l.strip().startswith("--")), "")


def agrupar_sql(sql):
    """Junta os statements de um passo em células de atividade.
    - "-- ## Título: descrição" abre uma célula nova (o marcador vira o cabeçalho markdown, não fica no SQL);
    - sem marcador, statements seguidos ficam juntos (CREATE, GRANT, USE...);
    - a célula fecha depois de um statement com resultado a mostrar (SELECT, SHOW, DESC, LIST, CALL, EXECUTE),
      porque a célula SQL só exibe o resultado do último statement.
    Devolve [(titulo, descricao, sql_da_celula)]."""
    grupos, titulo, desc, atual = [], None, None, []

    def fechar():
        nonlocal atual, titulo, desc
        corpo = "\n".join(atual).strip("\n")
        if corpo.strip():
            grupos.append((titulo, desc, corpo))
        atual, titulo, desc = [], None, None

    for st in dividir_sql(sql):
        linhas, resto = st.splitlines(), []
        for l in linhas:
            m = MARCADOR.match(l)
            if m:
                fechar()
                titulo, desc = m.group("titulo").strip(), (m.group("desc") or "").strip()
            else:
                resto.append(l)
        st = "\n".join(resto)
        if not st.strip():
            continue
        # Bloco de scripting (DECLARE/BEGIN ... END fora de $$) fica sozinho na célula: o separador de
        # statements do cliente corta esses blocos no primeiro ';' interno.
        if SCRIPTING.search(st) and "$$" not in st:
            if atual:  # o que veio antes fica na célula anterior, com o título dela
                fechar()
            atual.append(st)
            fechar()
            continue
        # Arremate logo depois de uma célula que terminou num CALL/EXECUTE: volta para ela.
        if (not atual and grupos and ARREMATE.match(_primeiro_comando(st))
                and ACAO.match(_primeiro_comando(dividir_sql(grupos[-1][2])[-1]))):
            t, dsc, corpo = grupos.pop()
            atual, titulo, desc = [corpo], t, dsc
            atual.append(st)
            fechar()
            continue
        atual.append(st)
        if COM_RESULTADO.match(_primeiro_comando(st)):
            fechar()
    fechar()
    return grupos


def _cid(*partes):
    return hashlib.sha1("|".join(partes).encode()).hexdigest()[:8]


def _md(cid, texto, anexos=None):
    c = {"cell_type": "markdown", "id": cid, "metadata": {}, "source": texto.splitlines(keepends=True)}
    if anexos:
        c["attachments"] = anexos
    return c


def _sql(cid, nome, codigo):
    src = f"%%sql -r {nome}\n" + codigo
    return {"cell_type": "code", "id": cid, "execution_count": None, "outputs": [],
            "metadata": {"language": "sql", "name": nome, "resultVariableName": nome, "codeCollapsed": False},
            "source": src.splitlines(keepends=True)}


def _py(cid, codigo):
    return {"cell_type": "code", "id": cid, "execution_count": None, "outputs": [], "metadata": {"language": "python"},
            "source": codigo.rstrip("\n").splitlines(keepends=True)}


def arquivos_de(passos):
    """Arquivos do repositório que os passos usam ou geram (campo arquivos), sem repetir."""
    vistos = []
    for p in passos:
        for a in p.get("arquivos", []):
            if a not in vistos:
                vistos.append(a)
    return vistos


def notebooks_do_bloco(m, passos):
    """Notebooks do bloco, na ordem: [(arquivo, titulo, descricao, passos)].
    Sem o campo "notebooks" no bloco, é um só (o campo "notebook"); o campo "notebook" do passo escolhe o arquivo."""
    if not m.get("notebooks"):
        return [(m["notebook"], m["nome"], m["descricao"], passos)]
    return [(nb["arquivo"], nb["titulo"], nb["descricao"], [p for p in passos if p.get("notebook", m["notebook"]) == nb["arquivo"]])
            for nb in m["notebooks"]]


def notebook(chave, titulo, descricao, passos, imagem, cores, d, proximo=None, sem_role=False, desafio=None):
    nid = chave
    if imagem["png"]:
        anexos = {"diagrama.png": {"image/png": imagem["png"]}}
    else:
        anexos = {"diagrama.svg": {"image/svg+xml": imagem["svg"]}}
    nome_img = next(iter(anexos))
    tabela = "| Passo | O que você faz | Recurso | Arquivos | Tempo |\n|---|---|---|---|---|\n" + "\n".join(
        f"| {k} | {p['titulo']}{' (opcional)' if p.get('opcional') else ''} | {p['feature']} | "
        + ("<br>".join(f"`{a}`" for a in arquivos_de([p])) or "—")
        + f" | ~{p.get('tempo_min', '?')} min |" for k, p in enumerate(passos, 1))
    cells = [_md(_cid(nid, "capa"),
                 f"# {titulo}\n\n![Diagrama do bloco](attachment:{nome_img})\n\n{descricao}\n\n{tabela}\n\n"
                 f"O mesmo diagrama aparece no mapa do lab. Marque cada passo como concluído por lá.\n", anexos)]
    # O bloco 0 cria o WH_LAB e as roles; os demais abrem com o contexto do lab.
    # O notebook do pipeline roda também como code bundle, que não troca de role: sem USE ROLE.
    if nid != "conta":
        papel = "" if sem_role else "USE ROLE ACCOUNTADMIN;\nUSE SECONDARY ROLES NONE;\n"
        cells.append(_md(_cid(nid, "ctx-md"), "### Contexto de trabalho\n\nO warehouse e o banco do lab"
                         + ("" if sem_role else ", com o ACCOUNTADMIN como única role ativa")
                         + ", numa célula só. Rode antes dos passos deste notebook.\n"))
        cells.append(_sql(_cid(nid, "ctx-sql"), f"{nid}_contexto",
                          "-- Contexto de trabalho do lab.\n" + papel + "USE WAREHOUSE WH_LAB;\nUSE DATABASE VR_LAB;"))
    nomes = {x["id"]: x["titulo"] for x in d["nos"]}

    def codigo(dono, fonte, com_titulo):
        """Células de SQL e Python de um passo. `dono` isola ids e nomes quando o passo é reaproveitado."""
        out = []
        if com_titulo:
            out.append(_md(_cid(nid, dono, fonte["id"], "inc"), f"### {fonte['titulo']}\n\n{fonte['objetivo']}\n"))
        pre = fonte["id"] if dono == fonte["id"] else f"{dono}_{fonte['id']}"
        for j, (titulo_g, desc_g, st) in enumerate(agrupar_sql(fonte["sql"]) if fonte.get("sql") else [], 1):
            if titulo_g:
                out.append(_md(_cid(nid, dono, fonte["id"], "gmd", str(j)), f"### {titulo_g}\n\n{desc_g}\n" if desc_g else f"### {titulo_g}\n"))
            out.append(_sql(_cid(nid, dono, fonte["id"], "sql", str(j)), f"{pre}_{j}", st))
        if fonte.get("python"):
            out.append(_py(_cid(nid, dono, fonte["id"], "py"), fonte["python"]))
        return out

    for k, p in enumerate(passos, 1):
        deps = [nomes[x] for x in p.get("depende_de", [])]
        docs = "\n".join(f"- [{x['titulo']}]({x['url']})" for x in p.get("docs", []))
        roteiro = "\n".join(f"{i}. {t}" for i, t in enumerate(p.get("roteiro", []), 1))
        cells.append(_md(_cid(nid, p["id"], "md"),
                         f"## {k}. {p['titulo']}\n\n"
                         + ("*Passo opcional. Pode ficar para depois do lab.*\n\n" if p.get("opcional") else "")
                         + ("*Requer funções de IA liberadas na conta. Em trial self-service sem cartão cadastrado, este passo falha com \"not available for trial accounts\".*\n\n" if p.get("requer_ia") else "")
                         + f"{p['objetivo']}\n\n"
                         + (f"{roteiro}\n\n" if roteiro else "")
                         + f"**Recurso:** {p['feature']}  \n**Por que vale a pena:** {p['vantagem']}\n\n"
                         f"> **Dica.** {p['dica']}\n"
                         + (f"\nVem depois de: {', '.join(deps)}.\n" if deps else "")
                         + ("\n**Arquivos:** " + ", ".join(f"`{a}`" for a in arquivos_de([p])) + "\n" if arquivos_de([p]) else "")
                         + (f"\nPara ler depois:\n{docs}\n" if docs else "")))
        cells += codigo(p["id"], p, False)
        if p.get("consultas"):
            # Consultas para colar fora do notebook (ex.: blocos de dashboard com {{ filter() }}): só leitura.
            cells.append(_md(_cid(nid, p["id"], "cons"),
                             p.get("consultas_titulo", "Consultas para colar nos blocos (não são executadas neste notebook):") + "\n\n```sql\n"
                             + p["consultas"].strip() + "\n```\n"))
        if p.get("checkpoint"):
            cells.append(_sql(_cid(nid, p["id"], "chk"), f"{p['id']}_conferir", "-- Confira o resultado deste passo.\n" + p["checkpoint"]))
    if desafio:
        cells.append(_md(_cid(nid, "desafio-md"),
                         f"## Desafio: {desafio['titulo']}\n\n{desafio['enunciado']}\n\n"
                         "Escreva a sua consulta na célula abaixo. A resposta está no notebook `99_resultado.ipynb`.\n"))
        cells.append(_sql(_cid(nid, "desafio-sql"), f"desafio_{nid}",
                          "-- Escreva aqui a sua consulta e rode a célula.\nSELECT 'escreva a sua consulta aqui' AS resposta;"))
    fim = f"## Fim do bloco\n\nVolte ao mapa e marque os passos como concluídos." + (f" Próximo notebook: `{proximo}`." if proximo else "")
    cells.append(_md(_cid(nid, "fim"), fim + "\n"))
    return {"nbformat": 4, "nbformat_minor": 5, "cells": cells,
            "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                         "language_info": {"name": "python"}}}


# ---------------------------------------------------------------- versão estática do mapa
def nbs_est(m):
    arqs = [x["arquivo"] for x in m["notebooks"]] if m.get("notebooks") else [m["notebook"]]
    return ", ".join(f"notebooks/{html.escape(a)}" for a in arqs)


def estatico(d):
    """Todo o conteúdo do lab em HTML puro: aparece quando o JavaScript não roda
    (modo "No JavaScript" do Workspace, CSP restrita) e some quando o mapa interativo sobe."""
    e = html.escape

    def passo(k, n):
        partes = [f'<li id="p-{n["id"]}"><h4>{k}. {e(n["titulo"])}'
                  + (' <small>opcional</small>' if n.get("opcional") else "")
                  + (' <small>requer IA</small>' if n.get("requer_ia") else "") + "</h4>",
                  f'<p class="feature">Recurso: <b>{e(n["feature"])}</b></p>',
                  f'<p>{e(n["objetivo"])}</p>',
                  ('<ol class="roteiro">' + "".join(f"<li>{e(t)}</li>" for t in n["roteiro"]) + "</ol>") if n.get("roteiro") else "",
                  f'<p><strong>Por que vale a pena.</strong> {e(n["vantagem"])}</p>',
                  f'<div class="nota"><strong>Dica.</strong> {e(n["dica"])}</div>']
        for rot, campo in (("Comando", "sql"), ("Python", "python"), (n.get("consultas_titulo", "Consultas para os blocos do dashboard").rstrip(":"), "consultas"), ("Como conferir", "checkpoint")):
            if n.get(campo):
                partes.append(f'<h5>{rot}</h5><pre><code>{e(n[campo].strip())}</code></pre>')
        if arquivos_de([n]):
            partes.append('<p class="feature">Arquivos: ' + ", ".join(f"<code>{e(a)}</code>" for a in arquivos_de([n])) + "</p>")
        return "".join(partes) + "</li>"

    out = ['<h2>O lab, bloco a bloco</h2><p class="intro">Versão completa sem JavaScript.</p>']
    for m in d["modulos"]:
        ns = [n for n in d["nos"] if n["modulo"] == m["id"] and n["trilha"] == "aluno"]
        arqs = "".join(f"<li><code>{e(a)}</code></li>" for a in arquivos_de(ns))
        out.append(f'<section class="bloco-est" id="b-{m["id"]}" style="--c:{m["cor"]}"><h3>{e(m["nome"])}</h3>'
                   f'<p>{e(m["descricao"])}</p><p class="feature">Notebook: <b>{nbs_est(m)}</b></p>'
                   + (f'<p class="feature">Arquivos do bloco:</p><ul class="arquivos">{arqs}</ul>' if arqs else "")
                   + f'<figure class="diagrama">{m["svg"]}</figure><ol class="passos-est">'
                   + "".join(passo(k, n) for k, n in enumerate(ns, 1)) + "</ol></section>")
    return "\n".join(out)


def proximos_html(d):
    """Cartões de "Próximos passos": documentação e vídeos verificados de cada tema."""
    e = html.escape
    rot = {"doc": "Documentação", "video": "Vídeo"}
    out = []
    for c in d["meta"]["proximos"]:
        links = "".join(
            f'<li><span class="tipo">{rot[l["tipo"]]}</span> <a href="{e(l["url"])}" target="_blank" rel="noopener">{e(l["titulo"])}</a></li>'
            for l in c["links"])
        out.append(f'<li style="--c:{c["cor"]}"><h3>{e(c["titulo"])}</h3><p>{e(c["descricao"])}</p><ul class="links">{links}</ul></li>')
    return "\n".join(out)


def material_html(d):
    """Lista "Material deste lab" gerada dos blocos: um notebook por capítulo."""
    e = html.escape
    nbs = "".join(f"<li><code>{e(m['notebook'])}</code>: {e(m['nome'].split('. ', 1)[1])}</li>" for m in d["modulos"])
    return f'<dt>Notebooks</dt><dd>Um notebook por capítulo, em <code>notebooks/</code>, na ordem da história. Cada um abre com o mesmo diagrama do mapa e traz, passo a passo, o comando comentado e a consulta para conferir.<ul class="nbs">{nbs}</ul></dd>'


# ---------------------------------------------------------------- README (tabela bloco -> notebook -> arquivos)
README_INI, README_FIM = "<!-- blocos:inicio (gerado por scripts/build_mapa.py) -->", "<!-- blocos:fim -->"


def tabela_readme(d):
    linhas = ["| Bloco | Notebook | Arquivos |", "|---|---|---|"]
    blocos = []
    for m in d["modulos"]:
        ps = [n for n in d["nos"] if n["modulo"] == m["id"] and n["trilha"] == "aluno"]
        for arq, tit, _, sub in notebooks_do_bloco(m, ps):
            blocos.append((tit if m.get("notebooks") else m["nome"], arq, sub))
    for nome, nb, passos in blocos:
        arqs = "<br>".join(f"`{a}`" for a in arquivos_de(passos)) or "—"
        linhas.append(f"| {nome} | `notebooks/{nb}` | {arqs} |")
    return "\n".join(linhas)


def atualizar_readme(d):
    """Reescreve só o trecho entre os marcadores; o resto do README é escrito à mão."""
    p = ROOT / "README.md"
    if not p.exists():
        return False
    s = p.read_text(encoding="utf-8")
    i, f = s.find(README_INI), s.find(README_FIM)
    if i < 0 or f < i:
        sys.exit("ERRO: README.md sem os marcadores da tabela de blocos")
    p.write_text(s[:i + len(README_INI)] + "\n" + tabela_readme(d) + "\n" + s[f:], encoding="utf-8")
    return True


# ---------------------------------------------------------------- main
nodes_by_id = {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-links", action="store_true")
    args = ap.parse_args()

    d = yaml.safe_load((MAPA / "lab-map.yml").read_text(encoding="utf-8"))
    erros, avisos = validar(d, args.check_links)
    for a in avisos:
        print("AVISO:", a)
    if erros:
        for e in erros:
            print("ERRO:", e)
        sys.exit(1)
    # O gabarito é gerado dos desafios, na ordem dos capítulos: um bloco de resposta por desafio.
    for n in d["nos"]:
        if n.get("gabarito"):
            n["sql"] = "\n".join(f"-- ## {x['titulo']}: {x['enunciado']}\n{x['resposta'].rstrip()}" for x in d.get("desafios", []))
    nodes_by_id.update({n["id"]: n for n in d["nos"]})
    cores = {m["id"]: m["cor"] for m in d["modulos"]}
    DIAGRAMAS.mkdir(parents=True, exist_ok=True)
    NOTEBOOKS.mkdir(parents=True, exist_ok=True)

    def imagem(chave, passos, titulo):
        svg = svg_bloco(passos, cores, titulo)
        (DIAGRAMAS / f"{chave}.svg").write_text(svg, encoding="utf-8")
        png = DIAGRAMAS / f"{chave}.png"
        ok = svg_para_png(svg, png)
        return {"svg": base64.b64encode(svg.encode()).decode(), "png": base64.b64encode(png.read_bytes()).decode() if ok else None, "raw": svg}

    gerados = []
    ordem = [x for m in d["modulos"] for x in ([nb["arquivo"] for nb in m["notebooks"]] if m.get("notebooks") else [m["notebook"]])]
    sem_role = set(d["meta"].get("notebooks_do_pipeline", []))
    for m in d["modulos"]:
        passos = [n for n in d["nos"] if n["modulo"] == m["id"] and n["trilha"] == "aluno"]
        img = imagem(m["id"], passos, m["nome"])
        m["svg"] = img["raw"]
        for arq, tit, desc, sub in notebooks_do_bloco(m, passos):
            k = ordem.index(arq)
            prox = ordem[k + 1] if k + 1 < len(ordem) else None
            chave = m["id"] if arq == m["notebook"] else re.sub(r"^\d+[a-z]?_", "", Path(arq).stem)  # nome de célula não começa com dígito
            desafio = next((x for x in d.get("desafios", []) if x["notebook"] == arq), None)
            nb = notebook(chave, tit, desc, sub, img, cores, d, prox, sem_role=arq in sem_role, desafio=desafio)
            (NOTEBOOKS / arq).write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
            gerados.append(arq)
    for velho in NOTEBOOKS.glob("*.ipynb"):  # notebook que o mapa não gera mais
        if velho.name not in gerados:
            velho.unlink()
    # Todo arquivo citado no mapa tem de existir (depois de gerado).
    faltando = [(n["id"], a) for n in d["nos"] for a in n.get("arquivos", [])
                if not (ROOT / a).exists()]
    if faltando:
        for i, a in faltando:
            print(f"ERRO: {i}: arquivo '{a}' não existe no repositório")
        sys.exit(1)
    if atualizar_readme(d):
        gerados.append("README.md (tabela de blocos)")

    vendor = "\n;\n".join((MAPA / "vendor" / f).read_text(encoding="utf-8") for f in VENDOR)
    data = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    meta = d["meta"]
    logo = lambda f: "data:image/png;base64," + base64.b64encode((MAPA / "assets" / f).read_bytes()).decode()
    page = (MAPA / "template.html").read_text(encoding="utf-8")
    page = page.replace("__VR_LOGO__", logo("vr-logo.png")).replace("__SF_LOGO__", logo("snowflake-logo.png"))
    page = (page.replace("/*__DATA__*/null", data)
                .replace("__ESTATICO__", estatico(d))
                .replace("__PROXIMOS__", proximos_html(d)).replace("__MATERIAL__", material_html(d))
                .replace("__TITULO__", meta["titulo"]).replace("__SUBTITULO__", meta["subtitulo"])
                .replace("__VERSAO__", str(meta["versao"])).replace("__GERADO__", datetime.date.today().isoformat())
                .replace("/*__VENDOR__*/", vendor))
    out = MAPA / "index.html"
    out.write_text(page, encoding="utf-8")
    print(f"OK: {out.relative_to(ROOT)} ({len(d['nos'])} passos, {out.stat().st_size // 1024} KB)")
    print("Notebooks:", ", ".join(gerados))


if __name__ == "__main__":
    main()
