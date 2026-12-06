"""Único componente que fala com o AI Gateway (LiteLLM Proxy, formato OpenAI).

Cada instância representa uma capacidade lógica (ex.: ticket-classification). O modelo físico,
o provider, a credencial do provider, os retries e o fallback ficam no gateway; aqui só há o nome
lógico, a chave virtual e um timeout explícito que limita a espera da aplicação.
"""

from collections.abc import Iterator

import openai
from openai import OpenAI

from .. import config
from ..ports import GenerationInterrupted, ModelUnavailable


class GatewayModel:
    def __init__(self, client: OpenAI, capability: str, timeout: float):
        self._client = client.with_options(timeout=timeout)
        self._capability = capability

    def _request(self, task: str, content: str, stream: bool):
        return self._client.chat.completions.create(
            model=self._capability,
            max_tokens=config.MAX_OUTPUT_TOKENS,
            messages=[{"role": "user", "content": f"TASK: {task}\n{content}"}],
            stream=stream,
        )

    def complete(self, task: str, content: str) -> str:
        try:
            response = self._request(task, content, stream=False)
        except openai.APIError as error:
            raise ModelUnavailable(f"{self._capability}: {type(error).__name__}") from error
        return response.choices[0].message.content

    def stream(self, task: str, content: str) -> Iterator[str]:
        # Antes do primeiro trecho, uma falha significa que nenhum destino respondeu (o gateway já
        # tentou o fallback): ModelUnavailable. Depois dele, a geração foi interrompida no meio.
        delivered = False
        try:
            for chunk in self._request(task, content, stream=True):
                if not chunk.choices:
                    continue
                text = chunk.choices[0].delta.content
                if text:
                    delivered = True
                    yield text
        except Exception as error:  # noqa: BLE001 - erro do SDK ou do transporte no meio da leitura
            if delivered:
                raise GenerationInterrupted(f"{self._capability}: {type(error).__name__}") from error
            raise ModelUnavailable(f"{self._capability}: {type(error).__name__}") from error


def gateway_client() -> OpenAI:
    # max_retries=0: retry é responsabilidade do gateway. Retries no SDK e no gateway se multiplicam
    # (medido no piloto: 3 tentativas do SDK x 3 do gateway = 9 chamadas ao provider).
    return OpenAI(base_url=f"{config.GATEWAY_URL}/v1", api_key=config.GATEWAY_KEY, max_retries=0)
