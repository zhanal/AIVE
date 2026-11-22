"""Stage 1: a small API that proves the backend is reachable."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="AI Video Editor API", version="0.1.0")

# The browser page and API use different ports, so they have different origins.
# Permit only the local frontend while this is a single-user development app.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_methods=["GET"],
    allow_headers=[],
)


@app.get("/health", tags=["System"])
def health() -> dict[str, str]:
    """Report API availability, not the readiness of future editing services."""
    return {"status": "ok", "service": "ai-video-editor-api"}
