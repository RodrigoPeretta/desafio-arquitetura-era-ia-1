"""Único componente que fala com o AI Gateway (LiteLLM Proxy, formato OpenAI).

Cada instância representa uma capacidade lógica (ex.: ticket-classification). O modelo físico,
o provider e a credencial do provider ficam no gateway; aqui só há o nome lógico e a chave virtual.
"""

from openai import OpenAI

from .. import config


class GatewayModel:
    def __init__(self, client: OpenAI, capability: str):
        self._client = client
        self._capability = capability

    def complete(self, task: str, content: str) -> str:
        response = self._client.chat.completions.create(
            model=self._capability,
            max_tokens=config.MAX_OUTPUT_TOKENS,
            messages=[{"role": "user", "content": f"TASK: {task}\n{content}"}],
        )
        return response.choices[0].message.content


def gateway_client() -> OpenAI:
    # max_retries=0: retry é responsabilidade do gateway. Retries no SDK e no gateway se multiplicam
    # (medido no piloto: 3 tentativas do SDK x 3 do gateway = 9 chamadas ao provider).
    return OpenAI(base_url=f"{config.GATEWAY_URL}/v1", api_key=config.GATEWAY_KEY, max_retries=0)
