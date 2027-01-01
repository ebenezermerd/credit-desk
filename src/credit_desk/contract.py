"""operator@1.0.0, as published in the tutors' contract guide.

Every answer is built through these models. A status outside the four allowed words made another
team's every case count as a wrong outcome, so a wrong word fails here and never reaches Sim Hours.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

EventStatus = Literal["handled", "deferred", "ignored", "accepted"]
AgentState = Literal["working", "idle", "stopped", "restarting"]


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    def out(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)  # a null is not a string: leave the field out


class Described(Answer):
    contract: Literal["operator"] = "operator"
    contract_version: Literal["1"] = "1"
    name: str
    version: str
    repo_url: str | None = None
    models: list[str] | None = None
    products: list[str] | None = None
    capabilities: list[str] | None = None


class Started(Answer):
    accepted: bool
    message: str | None = None


class Usage(Answer):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    # The market cannot store a decimal in a reply. It saves such a reply as empty and marks the case wrong. The cost stays in our own record.


class Delivered(Answer):
    event_id: str
    status: EventStatus
    ack: bool = True
    summary: str | None = Field(default=None, max_length=2000)
    usage: Usage | None = None


class Status(Answer):
    state: AgentState
    in_flight: list[str] = Field(default_factory=list)
    memory_version: str


class Stopped(Answer):
    stopped: bool
    open_actions: int = Field(default=0, ge=0)
