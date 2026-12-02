#!/usr/bin/env python3
"""Ingestor local do Snowday VR: grava dados sintéticos no bucket via storage integration.

Comandos:
  python ingestao/ingestor.py setup    cria stage, tabela de auditoria e a procedure GERAR_LOTE
  python ingestao/ingestor.py seed     grava o histórico (12 meses fechados + mês corrente)
  python ingestao/ingestor.py lote     grava um lote agora
  python ingestao/ingestor.py loop     grava um lote a cada frequencia_segundos até Ctrl+C (ou max_lotes)
  python ingestao/ingestor.py status   mostra as últimas pastas gravadas e o estado do loop
  python ingestao/ingestor.py parar    pede ao loop em execução que pare

Tudo roda no Snowflake (COPY INTO @stage): a máquina só precisa da conexão Snowflake, nenhuma credencial AWS.
Destino (config.yml): s3 grava no bucket pela storage integration; local gera no mesmo GERAR_LOTE, num stage
interno, e baixa cada lote com GET para diretorio_local, na mesma estrutura <tabela>/<AAAA-MM-DD>/<HH-MI-SS>/.
"""
from __future__ import annotations

import argparse, datetime as dt, json, os, re, signal, sys, time
from pathlib import Path

import snowflake.connector
import yaml

AQUI = Path(__file__).resolve().parent
CONFIG = AQUI / "config.yml"
MODELO = AQUI / "config.example.yml"
ESTADO = AQUI / "estado.json"
TABELAS = {"transacoes", "eventos_app", "reclamacoes", "empresas", "estabelecimentos", "beneficiarios", "recargas"}
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]{0,254}$")
BUCKET = re.compile(r"^s3://[a-z0-9][a-z0-9.\-]{1,61}[a-z0-9](/[A-Za-z0-9._\-]+)*/$")
DESTINOS = {"s3", "local"}
# Diretório local: absoluto, sem caracteres que quebrem o caminho do GET.
DIR_LOCAL = re.compile(r"^/[^'\"\\\x00-\x1f]*$")


def validar(cfg: dict) -> list[str]:
    erros = []
    for k in ("storage_integration", "database", "warehouse"):
        if not IDENT.match(str(cfg.get(k, ""))):
            erros.append(f"{k}: identificador inválido")
    if not IDENT.match(str(cfg.get("conexao", ""))):
        erros.append("conexao: nome inválido")
    if not BUCKET.match(str(cfg.get("bucket", ""))):
        erros.append("bucket: use s3://<bucket>/<prefixo>/ (terminando em /)")
    if int(cfg.get("frequencia_segundos", 0)) < 10:
        erros.append("frequencia_segundos: mínimo 10")
    for k in ("transacoes_por_lote", "seed_transacoes"):
        if not 1 <= int(cfg.get(k, 0)) <= 20_000_000:
            erros.append(f"{k}: entre 1 e 20.000.000")
    if not 1 <= int(cfg.get("anos_historico", 1)) <= 10:
        erros.append("anos_historico: entre 1 e 10")
    if int(cfg.get("max_lotes", 0)) < 0:
        erros.append("max_lotes: 0 ou mais")
    for k in ("tabelas_lote", "tabelas_seed"):
        if not cfg.get(k) or set(cfg[k]) - TABELAS:
            erros.append(f"{k}: tabelas válidas são {', '.join(sorted(TABELAS))}")
    if cfg.get("destino", "s3") not in DESTINOS:
        erros.append("destino: s3 ou local")
    if cfg.get("destino") == "local" and not DIR_LOCAL.match(str(cfg.get("diretorio_local", ""))):
        erros.append("diretorio_local: caminho absoluto (ex.: /Users/voce/dados)")
    return erros


def carregar_config(caminho: Path = CONFIG) -> dict:
    if caminho == CONFIG and not CONFIG.exists():  # config.yml fica fora do git: nasce do modelo
        CONFIG.write_text(MODELO.read_text(encoding="utf-8"), encoding="utf-8")
    cfg = yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}
    erros = validar(cfg)
    if erros:
        raise SystemExit("config.yml inválido:\n  " + "\n  ".join(erros))
    return cfg


CAMPOS = ["conexao", "destino", "storage_integration", "bucket", "diretorio_local", "database", "warehouse",
          "frequencia_segundos", "max_lotes", "transacoes_por_lote", "seed_transacoes", "anos_historico", "tabelas_lote", "tabelas_seed"]
INTEIROS = {"anos_historico", "frequencia_segundos", "max_lotes", "transacoes_por_lote", "seed_transacoes"}


def salvar_config(novo: dict, caminho: Path = CONFIG) -> dict:
    """Grava só os campos conhecidos, depois de validar. Mantém o cabeçalho de comentários do arquivo."""
    try:
        cfg = {k: (int(novo[k]) if k in INTEIROS else novo[k]) for k in CAMPOS if k in novo}
        cfg.setdefault("destino", "s3")
        cfg.setdefault("diretorio_local", "")
        cfg.setdefault("anos_historico", 1)
        cfg = {k: cfg[k] for k in CAMPOS}
    except (KeyError, TypeError, ValueError) as e:
        raise SystemExit(f"config inválido: campo {e}")
    erros = validar(cfg)
    if erros:
        raise SystemExit("config inválido:\n  " + "\n  ".join(erros))
    cabecalho = "# Configuração do gerador de dados sintéticos do Snowday VR.\n# Editada à mão ou pela tela do professor (portal/instrutor, página Ingestão).\n\n"
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(cabecalho + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False, default_flow_style=None), encoding="utf-8")
    tmp.replace(caminho)
    return cfg


def conectar(cfg: dict, com_banco: bool = True):
    # As tabelas temporárias de GERAR_LOTE precisam de banco e schema na sessão (no setup o banco ainda não existe).
    extra = {"database": cfg["database"], "schema": "ADMIN"} if com_banco else {}
    return snowflake.connector.connect(connection_name=cfg["conexao"], warehouse=cfg["warehouse"], **extra,
                                       session_parameters={"QUERY_TAG": "snowday-vr-ingestor"})


def gravar_estado(**kv) -> None:
    atual = ler_estado()
    atual.update(kv, atualizado_em=dt.datetime.now().isoformat(timespec="seconds"))
    tmp = ESTADO.with_suffix(".tmp")
    tmp.write_text(json.dumps(atual, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ESTADO)


def ler_estado() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def setup(cfg: dict) -> None:
    # Valores já validados por carregar_config (identificadores e bucket por regex): seguro substituir no template.
    valores = {"database": cfg["database"], "integracao": cfg["storage_integration"], "bucket": cfg["bucket"],
               "schema": f"{cfg['database']}.ADMIN", "stage": f"{cfg['database']}.ADMIN.STG_VR"}
    anos = int(cfg.get("anos_historico", 1))
    valores.update({"anos": str(anos), "meses": str(12 * anos), "dias": str(365 * anos + 35),
                    "dias_ano": str(365 * anos), "segundos": str(31536000 * anos - 1)})
    def render(arquivo, vals):
        sql = (AQUI / "sql" / arquivo).read_text(encoding="utf-8")
        for k, v in vals.items():
            sql = sql.replace("{{" + k + "}}", v)
        return sql + "\n"

    sql = render("gerador.sql", valores) + render("gerar_lote.sql", valores)
    # Destino local: a mesma procedure, gravando num stage interno de onde o ingestor baixa com GET.
    local = {**valores, "schema": f"{cfg['database']}.LOCAL", "stage": f"{cfg['database']}.LOCAL.STG_LOCAL"}
    sql += (f"CREATE SCHEMA IF NOT EXISTS {local['schema']} COMMENT = 'Snowday VR: geração para diretório local';\n"
            f"CREATE STAGE IF NOT EXISTS {local['stage']} ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE') "
            f"COMMENT = 'Snowday VR: lotes a baixar para o diretório local';\n")
    sql += render("gerar_lote.sql", local)
    with conectar(cfg, com_banco=False) as conn:
        for cur in conn.execute_string(sql, remove_comments=True):
            pass
    print(f"OK: setup em {cfg['database']} (S3: ADMIN.STG_VR -> {cfg['bucket']} via {cfg['storage_integration']}; "
          f"local: LOCAL.STG_LOCAL)")


def gerar(cfg: dict, modo: str, conn=None) -> str:
    tabelas = cfg["tabelas_seed"] if modo == "seed" else cfg["tabelas_lote"]
    qtd = cfg["seed_transacoes"] if modo == "seed" else cfg["transacoes_por_lote"]
    local = cfg.get("destino") == "local"
    schema = "LOCAL" if local else "ADMIN"
    sql = (f"CALL {cfg['database']}.{schema}.GERAR_LOTE(CURRENT_TIMESTAMP()::TIMESTAMP_NTZ, %s, %s, "
           f"PARSE_JSON(%s)::ARRAY)")
    proprio = conn is None
    conn = conn or conectar(cfg)
    try:
        cur = conn.cursor()
        res = cur.execute(sql, (modo, int(qtd), json.dumps(list(tabelas)))).fetchone()[0]
        if str(res).startswith("ERRO"):
            raise RuntimeError(res)
        if local:
            res += f" -> {baixar(cfg, cur)} arquivos em {cfg['diretorio_local']}"
    finally:
        if proprio:
            conn.close()
    return res


def baixar(cfg: dict, cur) -> int:
    """Baixa o lote do stage interno para <diretorio_local>/<tabela>/<data>/<hora>/ e limpa o stage."""
    stage = f"{cfg['database']}.LOCAL.STG_LOCAL"
    base = Path(cfg["diretorio_local"]).expanduser().resolve()
    arquivos = [r[0].split("/", 1)[1] for r in cur.execute(f"LIST @{stage}").fetchall()]
    for rel in arquivos:
        destino = (base / rel).parent
        if base not in destino.parents and destino != base:  # caminho do stage nunca sai do diretório escolhido
            raise RuntimeError(f"caminho inesperado no stage: {rel}")
        destino.mkdir(parents=True, exist_ok=True)
        cur.execute(f"GET '@{stage}/{rel}' 'file://{destino}/'")
        cur.execute(f"REMOVE '@{stage}/{rel}'")
    return len(arquivos)


def loop(cfg: dict, caminho: Path = CONFIG) -> None:
    parar = {"sinal": False}

    def ao_sinal(*_):
        parar["sinal"] = True
        print("\nParando depois do lote atual...")

    signal.signal(signal.SIGINT, ao_sinal)
    signal.signal(signal.SIGTERM, ao_sinal)
    gravar_estado(rodando=True, pid=os.getpid(), lotes=0, erros=0, ultimo_erro=None, pedido_parar=False,
                  frequencia_segundos=cfg["frequencia_segundos"], iniciado_em=dt.datetime.now().isoformat(timespec="seconds"))
    lotes = erros_seguidos = erros = 0
    conn = conectar(cfg)
    try:
        while not parar["sinal"] and not ler_estado().get("pedido_parar"):
            inicio = time.monotonic()
            try:
                res = gerar(cfg, "lote", conn)
                lotes += 1
                erros_seguidos = 0
                print(f"[{dt.datetime.now():%H:%M:%S}] {res}", flush=True)
                gravar_estado(lotes=lotes, ultimo_lote=res, ultimo_lote_em=dt.datetime.now().isoformat(timespec="seconds"))
            except Exception as e:  # noqa: BLE001 - um lote falho não derruba o loop
                erros += 1
                erros_seguidos += 1
                print(f"[{dt.datetime.now():%H:%M:%S}] ERRO: {e}", file=sys.stderr, flush=True)
                gravar_estado(erros=erros, ultimo_erro=str(e)[:500])
                if erros_seguidos >= 5:
                    raise SystemExit("5 falhas seguidas: loop encerrado.")
                try:  # a sessão pode ter caído: reconecta
                    conn.close()
                    conn = conectar(cfg)
                except Exception:  # noqa: BLE001
                    pass
            if cfg["max_lotes"] and lotes >= cfg["max_lotes"]:
                break
            # Espera em fatias de 1 s para responder rápido ao Parar; relê a frequência do mesmo config (a tela pode mudá-la).
            try:
                freq = int(carregar_config(caminho)["frequencia_segundos"])
            except SystemExit:  # config editado para um valor inválido: mantém a frequência anterior
                freq = int(cfg["frequencia_segundos"])
            espera = max(0.0, freq - (time.monotonic() - inicio))
            fim = time.monotonic() + espera
            while time.monotonic() < fim and not parar["sinal"] and not ler_estado().get("pedido_parar"):
                time.sleep(min(1.0, fim - time.monotonic()))
    finally:
        conn.close()
        gravar_estado(rodando=False, pid=None, pedido_parar=False, encerrado_em=dt.datetime.now().isoformat(timespec="seconds"))
        print(f"Loop encerrado: {lotes} lotes, {erros} erros.")


def status(cfg: dict) -> None:
    est = ler_estado()
    vivo = bool(est.get("pid")) and _pid_vivo(est["pid"])
    schema = "LOCAL" if cfg.get("destino") == "local" else "ADMIN"
    with conectar(cfg) as conn:
        linhas = conn.cursor(snowflake.connector.DictCursor).execute(
            f"SELECT tabela, COUNT(*) AS lotes, SUM(linhas) AS linhas, MAX(ingerido_em) AS ultimo, MAX_BY(pasta, ingerido_em) AS ultima_pasta "
            f"FROM {cfg['database']}.{schema}.LOTES GROUP BY tabela ORDER BY tabela").fetchall()
    print(json.dumps({"loop_rodando": vivo, "estado": est,
                      "tabelas": [{k.lower(): (str(v) if isinstance(v, (dt.datetime, dt.date)) else v) for k, v in r.items()} for r in linhas]},
                     ensure_ascii=False, indent=1, default=str))


def _pid_vivo(pid: int) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("comando", choices=["setup", "seed", "lote", "loop", "status", "parar", "config", "salvar-config"])
    ap.add_argument("--config", type=Path, default=CONFIG)
    a = ap.parse_args()
    if a.comando == "parar":
        gravar_estado(pedido_parar=True)
        print("Pedido de parada enviado.")
        return
    if a.comando == "salvar-config":  # JSON no stdin, usado pela tela do professor
        print(json.dumps(salvar_config(json.load(sys.stdin), a.config), ensure_ascii=False))
        return
    cfg = carregar_config(a.config)
    if a.comando == "config":
        est = ler_estado()
        print(json.dumps({"config": cfg, "estado": est, "loop_rodando": bool(est.get("pid")) and _pid_vivo(est["pid"]),
                          "tabelas_disponiveis": sorted(TABELAS)}, ensure_ascii=False, default=str))
        return
    if a.comando == "setup":
        setup(cfg)
    elif a.comando in ("seed", "lote"):
        print(gerar(cfg, a.comando))
    elif a.comando == "loop":
        est = ler_estado()
        if est.get("rodando") and est.get("pid") and _pid_vivo(est["pid"]):
            raise SystemExit(f"Já existe um loop rodando (pid {est['pid']}).")
        loop(cfg, a.config)
    else:
        status(cfg)


if __name__ == "__main__":
    main()
