from __future__ import annotations

from pydantic import BaseModel, Field


class LLMStopChoice(BaseModel):
    poi_id: int = Field(..., description="Identifiant exact du POI fourni dans la liste des candidats")
    ai_story: str = Field(..., min_length=1, max_length=600, description="Court récit captivant en français (1-3 phrases)")
    suggested_duration_minutes: int = Field(default=30, ge=10, le=180)


class LLMTripOutput(BaseModel):
    title: str = Field(..., min_length=1, max_length=180)
    summary: str = Field(..., min_length=1, max_length=800)
    stops: list[LLMStopChoice] = Field(..., min_length=1, max_length=8)


class LLMAlternativeStopOutput(BaseModel):
    poi_id: int = Field(..., description="Identifiant exact du POI de remplacement parmi les candidats")
    ai_story: str = Field(..., min_length=1, max_length=600)
    suggested_duration_minutes: int = Field(default=30, ge=10, le=180)
