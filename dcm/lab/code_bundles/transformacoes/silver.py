# Gerado de mapa/lab-map.yml: o mesmo código do notebook 03, executado pelo task graph.
from snowflake.snowpark import Session


def run():
    session = Session.builder.getOrCreate()

    # Silver com Snowpark
    # Snowpark: DataFrames em Python executados como SQL no seu warehouse.
    from snowflake.snowpark import functions as F
    from snowflake.snowpark import Window
    from snowflake.snowpark.types import DecimalType

    db = "VR_LAB"

    # 1. Limpeza: valor vira NUMBER(18,2) (nunca FLOAT), datas tipadas, inválidos fora.
    bronze = session.table(f"{db}.BRONZE.TRANSACOES")
    limpa = (bronze
             .with_column("VALOR_NUM", F.sql_expr("TRY_TO_NUMBER(valor, 18, 2)"))
             .filter(F.col("VALOR_NUM").is_not_null())
             .select("TRANSACAO_ID", "CARTAO_ID", "BENEFICIARIO_ID", "EMPRESA_ID", "ESTABELECIMENTO_ID", "PRODUTO",
                     F.col("VALOR_NUM").alias("VALOR"), "MCC",
                     F.sql_expr("TRY_TO_TIMESTAMP_NTZ(ts)").alias("TS"),
                     F.sql_expr("TRY_TO_DATE(dt)").alias("DT")))

    # 2. Duplicados: fica a versão mais recente de cada transação.
    ultima = Window.partition_by("TRANSACAO_ID").order_by(F.col("TS").desc())
    limpa = limpa.with_column("RN", F.row_number().over(ultima)).filter(F.col("RN") == 1).drop("RN")

    # TRUNCATE + append: a tabela declarada no DCM não é recriada, então grants e políticas continuam.
    session.sql(f"TRUNCATE TABLE {db}.SILVER.TRANSACOES").collect()
    limpa.write.mode("append").save_as_table(f"{db}.SILVER.TRANSACOES", column_order="name")

    # 3. Enriquecimento: estabelecimento, categoria do MCC e gasto acumulado do beneficiário no mês.
    trx = session.table(f"{db}.SILVER.TRANSACOES")
    estab = session.table(f"{db}.BRONZE.ESTABELECIMENTOS").select("ESTABELECIMENTO_ID", "NOME_FANTASIA", "CIDADE", "UF")
    mcc = session.table("VR_LAB.RAW.MCC_CATEGORIAS").select("MCC", "CATEGORIA")
    mes = Window.partition_by("BENEFICIARIO_ID", F.date_trunc("month", F.col("DT"))) \
                .order_by("TS", "TRANSACAO_ID") \
                .rows_between(Window.UNBOUNDED_PRECEDING, Window.CURRENT_ROW)
    enriq = (trx.join(estab, on="ESTABELECIMENTO_ID", how="left")
                .join(mcc, on="MCC", how="left")
                .with_column("GASTO_ACUMULADO_MES", F.sum("VALOR").over(mes).cast(DecimalType(18, 2))))

    session.sql(f"TRUNCATE TABLE {db}.SILVER.TRANSACOES_ENRIQ").collect()
    enriq.write.mode("append").save_as_table(f"{db}.SILVER.TRANSACOES_ENRIQ", column_order="name")
    print("silver:", session.table(f"{db}.SILVER.TRANSACOES").count(), "transações,",
          session.table(f"{db}.SILVER.TRANSACOES_ENRIQ").count(), "enriquecidas")
    return "ok"
