# 0001. Aceitar providers de IA só atrás do gateway corporativo, com no mínimo dois providers

- Status: aceita
- Data: 2026-12-06
- Nível: corporativa

## Contexto

Na v1, cada feature escolheu o seu provider "porque funcionou melhor no teste" (F1/F4 na OpenAI, F2/F3 na Anthropic), e as chaves dos dois ficavam no ambiente da aplicação. Na última instabilidade de um provider, metade do helpdesk parou (diagnóstico da v1, dor 3: com a Anthropic em `error_500`, a F2 respondia 500 depois de 3 tentativas; com o provider travado, a requisição ficava pendurada até o 504 da borda). A decisão de quais providers a empresa aceita, e em que condições, não é de uma feature nem de um time: ela define contrato com fornecedor, risco de dependência e onde moram credenciais.

## Opções consideradas

1. Cada time escolhe o provider e guarda a credencial na própria aplicação (situação da v1).
2. Um único provider homologado para a empresa inteira.
3. Providers homologados (hoje OpenAI e Anthropic) consumidos só por um gateway self-hosted da empresa, com pelo menos dois providers capazes de atender cada capacidade.

## Decisão

Opção 3. Nenhuma aplicação chama provider diretamente nem guarda credencial de provider: ela usa uma chave do gateway. Toda capacidade de IA em produção precisa ter um destino equivalente em um segundo provider homologado. Gateways SaaS não são aceitos: credencial e tráfego ficam na infraestrutura da empresa (e o avaliador precisa subir tudo localmente).

## Consequências

- Uma queda de provider deixa de ser queda do helpdesk: o gateway desvia para o outro (ADR 0006).
- Trocar ou adicionar provider é decisão de plataforma, aplicada no gateway, sem deploy das aplicações.
- Passa a existir um componente central a operar (o gateway) e a obrigação de manter dois contratos de fornecedor.
- Um provider só entra na lista se for equivalente em qualidade nas tarefas que vai atender (os large simulados são; os mini não, ver ADR 0006).

## Evidência

- `grep -rE "FAKE_OPENAI_KEY|FAKE_ANTHROPIC_KEY|sk-fake-openai|sk-ant-fake" app/` não retorna nada; `docker compose exec app env` mostra só `GATEWAY_URL` e `GATEWAY_KEY`.
- `docker compose config` mostra o serviço `app` sem `env_file`; as chaves dos providers chegam só a `gateway` (e ao `provider-fake`).
- `tests/acceptance/test_resilience.py::test_sincrona_com_primario_em_500_usa_fallback_tecnico`: com o primário em `error_500`, `/admin/calls` mostra o sucesso no outro provider.
