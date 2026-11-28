"""Schemas of the health-check endpoints."""

from typing import Literal

from pydantic import BaseModel


class LivenessResponse(BaseModel):
    """The process is running and able to answer HTTP requests."""

    status: Literal["ok"] = "ok"


class ReadinessResponse(BaseModel):
    """The process can serve real traffic: its dependencies are reachable."""

    status: Literal["ok"] = "ok"
    database: Literal["ok"] = "ok"
    storage: Literal["ok"] = "ok"
