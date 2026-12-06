"""F3 Relatório de temas: Asynchronous Request-Reply.

Ninguém fica esperando olhando para o painel, o mês inteiro não cabe no orçamento de latência
da borda e o painel não expõe callback (ADR 0005). O pedido é aceito na hora (202) e a tarefa
roda em segundo plano; o painel consulta o status até ser redirecionado ao resultado.
"""

import json
import uuid
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

from fastapi import HTTPException

from .ports import LanguageModel, ModelUnavailable, ReportJobs, TicketSource
from .schemas import PeriodInput, ReportJob, Topic, TopicsReport


def validate(period: PeriodInput) -> None:
    if period.start > period.end:
        raise HTTPException(status_code=422, detail="A data inicial é posterior à data final")


def new_job(period: PeriodInput, jobs: ReportJobs) -> ReportJob:
    validate(period)
    job = ReportJob(id=uuid.uuid4().hex[:12], period=period)
    jobs.create(job)
    return job


def run_job(job_id: str, model: LanguageModel, source: TicketSource, jobs: ReportJobs,
            batch_size: int, parallel_batches: int) -> None:
    """Executa a tarefa até done ou failed. Nunca termina deixando a tarefa em running."""
    job = jobs.get(job_id)
    try:
        selected = source.in_period(job.period.start, job.period.end)
        jobs.update(job_id, state="running", total=len(selected))
        report = _build(job.period, selected, model, batch_size, parallel_batches,
                        on_batch_done=lambda processed: jobs.update(job_id, processed=processed))
        jobs.update(job_id, state="done", processed=len(selected), result=report)
    except ModelUnavailable:
        jobs.update(job_id, state="failed",
                    reason="Nenhum modelo disponível para gerar o relatório (primário, fallback e modelo fraco falharam)")
    except Exception as error:  # noqa: BLE001 - qualquer falha precisa chegar ao cliente como failed
        jobs.update(job_id, state="failed", reason=f"Falha ao gerar o relatório: {type(error).__name__}")


def _build(period: PeriodInput, selected: list[dict], model: LanguageModel, batch_size: int,
           parallel_batches: int, on_batch_done) -> TopicsReport:
    # O mês inteiro não cabe numa chamada: processa em lotes, agora em paralelo.
    batches = [selected[first:first + batch_size] for first in range(0, len(selected), batch_size)]

    def summarize(batch: list[dict]) -> tuple[int, dict]:
        content = "\n".join(f"[{t['id']}] {t['text']}" for t in batch)
        return len(batch), json.loads(model.complete("topics", content))

    answers: list[dict | None] = [None] * len(batches)
    processed = 0
    pool = ThreadPoolExecutor(max_workers=parallel_batches)
    try:
        futures = {pool.submit(summarize, batch): index for index, batch in enumerate(batches)}
        pending = set(futures)
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                if future.exception():
                    raise future.exception()
                size, answers[futures[future]] = future.result()
                processed += size
                on_batch_done(processed)
    finally:
        # Em caso de falha, um lote sem resposta inviabiliza o relatório: os lotes que ainda não
        # começaram são cancelados (não gastam tokens) e a tarefa vai para failed sem esperar os em curso.
        pool.shutdown(wait=False, cancel_futures=True)

    # A soma é feita na ordem dos lotes, como na versão síncrona, para o resultado ser o mesmo.
    totals: dict[str, dict] = {}
    for answer in answers:
        for item in answer["topics"]:
            current = totals.setdefault(item["topic"], {"count": 0, "examples": []})
            current["count"] += item["count"]
            current["examples"] = (current["examples"] + item["examples"])[:3]

    items = [Topic(topic=name, **data) for name, data in totals.items()]
    items.sort(key=lambda t: (-t.count, t.topic))
    return TopicsReport(start=period.start, end=period.end, total_tickets=len(selected), topics=items)
