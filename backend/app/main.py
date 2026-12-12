from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from app.llm import LLMError
from app.models import DisputeInput, PipelineResult
from app.pipeline.orchestrator import run_pipeline
from app.rules_loader import load_rules

app = FastAPI(title="Dispute Copilot")

_RULES = load_rules()
_STATIC = Path(__file__).resolve().parent / "static"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(_STATIC / "index.html")


@app.post("/analyze")
def analyze(dispute_input: DisputeInput) -> PipelineResult:
    """Run the full dispute pipeline and return the traced result."""
    try:
        return run_pipeline(dispute_input, _RULES)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
