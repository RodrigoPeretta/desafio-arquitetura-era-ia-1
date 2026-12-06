# 0007. Adicionar um Postgres dedicado ao gateway (serviço gateway-db)

- Status: aceita
- Data: 2026-12-06
- Nível: software

## Contexto

O requisito 5 exige uma chave do próprio gateway para a aplicação (virtual key), pelo menos uma chave com orçamento e uma com limite de requisições, com recusa antes do provider. No LiteLLM Proxy, chaves virtuais, gasto acumulado por chave e orçamento só existem com um banco Postgres (`DATABASE_URL`); sem ele, uma requisição com chave virtual falha com "No connected db". As chaves também não podem ser declaradas no `config.yaml`. A restrição do desafio exige um ADR para cada serviço além de `app` e `gateway`.

## Opções consideradas

1. Usar só a master key do LiteLLM, sem banco: não há chave virtual, orçamento nem limite por chave; a aplicação usaria a chave de administração.
2. Implementar orçamento e limite na aplicação: duplica o que o gateway oferece e não protege outros consumidores.
3. Postgres dedicado ao gateway, no compose, sem porta exposta ao host.

## Decisão

Opção 3: serviço `gateway-db` (`postgres:16-alpine`), usado só pelo `gateway`, com healthcheck `pg_isready`; o `gateway` depende dele `service_healthy`. As chaves são criadas no boot por `gateway/bootstrap_keys.py` (ADR 0008).

## Consequências

- Uma peça a mais para operar (backup, versão, disco), justificada pelo requisito de governança.
- O gasto acumulado fica no volume do banco: sobrevive a `docker compose restart gateway` (troca de modelo), e é zerado por `docker compose down -v`, que apaga o volume do banco e recomeça com o orçamento limpo.
- As credenciais do banco são locais e não são segredos (só valem dentro do compose).

## Evidência

- `docker compose ps` mostra `gateway-db` saudável; `docker compose logs gateway | grep bootstrap` mostra as três chaves criadas.
- Sem o banco, o roteiro de governança do README não teria como recusar por orçamento.
