from datetime import datetime, timezone

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class EchoRequest(BaseModel):
    message: str


@router.get("/")
def root():
    return {"message": "Welcome to the Shape Manager API."}


@router.get("/health")
def health_check():
    return {"status": "ok"}


@router.get("/time")
def server_time():
    return {"utc_time": datetime.now(timezone.utc).isoformat()}


@router.get("/info")
def app_info():
    return {
        "service": "shape-manager-api",
        "version": "1.0.0",
        "description": "General-purpose demo endpoints.",
    }


@router.post("/echo")
def echo(payload: EchoRequest):
    return {"echo": payload.message}
