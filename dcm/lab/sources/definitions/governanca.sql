-- Governança do seu banco: a carteira do analista. As políticas (tag, masking e row access)
-- você cria no bloco de governança, no schema GOVERNANCA, e elas leem esta carteira.
-- O seu analista (LAB_ANALISTA) atende as empresas com MOD(empresa, 4) = 1 (10 das 40).
DEFINE VIEW VR_LAB.GOVERNANCA.CARTEIRA
  COMMENT = 'Empresas atendidas pelo analista deste banco'
AS
  SELECT 'E' || LPAD(e::STRING, 3, '0') AS empresa_id
    FROM (SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS e FROM TABLE(GENERATOR(ROWCOUNT => 40)))
   WHERE MOD(e, 4) = 1;
