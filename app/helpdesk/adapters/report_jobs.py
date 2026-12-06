"""Tarefas do relatório de temas em memória do processo.

Sobreviver a um reinício da aplicação está fora do escopo do desafio; trocar por um banco ou fila
é trocar este adapter, sem mexer na feature (ela depende de ports.ReportJobs).
"""

import threading

from ..schemas import ReportJob


class InMemoryReportJobs:
    def __init__(self):
        self._jobs: dict[str, ReportJob] = {}
        self._lock = threading.Lock()

    def create(self, job: ReportJob) -> None:
        with self._lock:
            self._jobs[job.id] = job

    def get(self, job_id: str) -> ReportJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.model_copy() if job else None

    def update(self, job_id: str, **changes) -> None:
        with self._lock:
            job = self._jobs[job_id]
            self._jobs[job_id] = job.model_copy(update=changes)
