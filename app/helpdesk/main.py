from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse

from . import classification, config, extraction, report, suggestion
from .adapters.gateway import GatewayModel, gateway_client
from .adapters.report_jobs import InMemoryReportJobs
from .adapters.tickets import JsonlTicketSource
from .ports import ModelUnavailable
from .schemas import Classification, OrderData, PeriodInput, ReportStatus, TicketInput, TopicsReport

app = FastAPI(title="Helpdesk")

# Ponto de composição: cria os adapters e entrega a cada feature a sua capacidade lógica.
_gateway = gateway_client()
classification_model = GatewayModel(_gateway, config.CLASSIFICATION_CAPABILITY, config.CLASSIFICATION_TIMEOUT)
suggestion_model = GatewayModel(_gateway, config.SUGGESTION_CAPABILITY, config.SUGGESTION_TIMEOUT)
report_model = GatewayModel(_gateway, config.REPORT_CAPABILITY, config.REPORT_TIMEOUT)
extraction_model = GatewayModel(_gateway, config.EXTRACTION_CAPABILITY, config.EXTRACTION_TIMEOUT)
ticket_source = JsonlTicketSource()
report_jobs = InMemoryReportJobs()
report_runner = ThreadPoolExecutor(max_workers=4, thread_name_prefix="report")

# Streaming só funciona se nada no caminho acumular a resposta: X-Accel-Buffering desliga o buffer
# do nginx da borda para esta resposta (a borda não pode ser alterada).
SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tickets/classification")
def classify_ticket(ticket: TicketInput) -> Classification:
    return classification.classify(ticket, classification_model)


@app.post("/tickets/reply-suggestion")
def suggest_reply(ticket: TicketInput):
    try:
        events = suggestion.suggest_stream(ticket, suggestion_model)
    except ModelUnavailable:
        raise HTTPException(status_code=503, detail="Sugestão indisponível: nenhum modelo respondeu")
    return StreamingResponse(events, media_type="text/event-stream", headers=SSE_HEADERS)


@app.post("/tickets/extraction")
def extract_order_data(ticket: TicketInput) -> OrderData:
    return extraction.extract(ticket, extraction_model)


@app.post("/reports/topics", status_code=202)
def request_topics_report(period: PeriodInput):
    job = report.new_job(period, report_jobs)
    report_runner.submit(report.run_job, job.id, report_model, ticket_source, report_jobs,
                         config.TICKETS_PER_CALL, config.REPORT_PARALLEL_BATCHES)
    return JSONResponse(status_code=202, content={"id": job.id, "state": job.state},
                        headers={"Location": f"/reports/topics/status/{job.id}",
                                 "Retry-After": str(config.REPORT_RETRY_AFTER_SECONDS)})


@app.get("/reports/topics/status/{job_id}", response_model=ReportStatus, response_model_exclude_none=True)
def topics_report_status(job_id: str):
    job = report_jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")
    if job.state == "done":
        return RedirectResponse(f"/reports/topics/{job_id}", status_code=303)
    progress = f"{job.processed}/{job.total}" if job.state == "running" else None
    headers = {} if job.state == "failed" else {"Retry-After": str(config.REPORT_RETRY_AFTER_SECONDS)}
    body = ReportStatus(state=job.state, progress=progress, reason=job.reason)
    return JSONResponse(body.model_dump(exclude_none=True), headers=headers)


@app.get("/reports/topics/{job_id}")
def topics_report_result(job_id: str) -> TopicsReport:
    job = report_jobs.get(job_id)
    if job is None or job.state != "done":
        raise HTTPException(status_code=404, detail="Relatório não encontrado ou ainda não concluído")
    return job.result
