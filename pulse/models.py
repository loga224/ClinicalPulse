from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Severity = Literal["informational", "warning", "high", "critical"]
Protocol = Literal["HL7", "FHIR", "DICOM", "HTTP", "Claim", "Auth"]
Role = Literal["administrator", "engineer", "viewer"]
IncidentState = Literal["open", "investigating", "monitoring", "resolved"]
Condition = Literal["unavailable", "connectivity", "failure_rate", "latency", "queue",
                    "missing_ack", "authorization", "retries", "inactive", "stale"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Event(Input):
    id: Identifier
    correlation: Identifier
    interface: Identifier
    source: Identifier
    destination: Identifier
    protocol: Protocol
    operation: Identifier
    stage: Literal["received", "validated", "transformed", "delivered", "acknowledged", "queued", "processed"]
    ts: AwareDatetime
    status: Literal["success", "failure", "pending"]
    duration: float | None = Field(None, ge=0, le=3600000)
    failure: Literal["transport", "validation", "authentication", "authorization", "rate_limit",
                     "server", "ack_error", "ack_rejection", "association", "transformation", "processing"] | None = None
    attempt: int = Field(0, ge=0, le=100)
    control_id: Identifier | None = None
    ack: Literal["AA", "AE", "AR", "CA", "CE", "CR"] | None = None
    resource: Literal["Patient", "Encounter", "Observation", "DiagnosticReport", "ServiceRequest",
                      "Claim", "ImagingStudy", "Bundle", "CapabilityStatement"] | None = None
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] | None = None
    code: int | None = Field(None, ge=100, le=599)
    response_bytes: int | None = Field(None, ge=0, le=100000000)
    outcome: Literal["invalid", "structure", "required", "forbidden", "processing", "timeout"] | None = None
    modality: Literal["CT", "MR", "DX", "US", "CR", "OT"] | None = None
    study_uid: Annotated[str, StringConstraints(pattern=r"^[0-9]+(\.[0-9]+)+$", max_length=64)] | None = None
    calling_ae: Identifier | None = None
    called_ae: Identifier | None = None
    association: Literal["accepted", "rejected", "timeout"] | None = None

    @model_validator(mode="after")
    def consistent(self):
        if (self.status == "failure") != bool(self.failure):
            raise ValueError("failure status requires a failure category")
        if self.stage == "acknowledged" and self.protocol == "HL7" and self.ack is None:
            raise ValueError("missing HL7 acknowledgment")
        expected = {"AA": "success", "CA": "success", "AE": "failure", "AR": "failure",
                    "CE": "failure", "CR": "failure"}
        if self.ack and expected[self.ack] != self.status:
            raise ValueError("acknowledgment conflicts with status")
        if self.code and self.code >= 400 and self.status != "failure":
            raise ValueError("HTTP status conflicts with transaction status")
        if self.ts.timestamp() > datetime.now(self.ts.tzinfo).timestamp() + 300:
            raise ValueError("timestamp is more than five minutes ahead")
        return self


class Interface(Input):
    id: Identifier
    name: Label
    source: Identifier
    destination: Identifier
    description: str = Field("", max_length=300)
    owner: Label = "Integration Operations"
    kind: Literal["http", "fhir", "tcp", "mllp", "dicom"]
    endpoint: str = Field(min_length=8, max_length=200)
    ae_title: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_ -]{1,16}$")] = "IMAGEFLOW_PACS"
    interval: int = Field(30, ge=2, le=3600)
    timeout: float = Field(3, ge=0.2, le=10)
    enabled: bool = False


class Rule(Input):
    id: Identifier
    interface: Identifier
    condition: Condition
    severity: Severity = "warning"
    threshold: float = Field(1, ge=0, le=1000000)
    window: int = Field(300, ge=5, le=604800)
    minimum: int = Field(1, ge=0, le=100000)
    consecutive: int = Field(1, ge=1, le=100)
    cooldown: int = Field(60, ge=0, le=86400)
    enabled: bool = True


class Login(Input):
    name: Identifier
    password: str = Field(min_length=1, max_length=256)


class Account(Login):
    password: str = Field(min_length=14, max_length=256)
    role: Role


class Key(Input):
    name: Identifier
    source: Identifier


class Incident(Input):
    title: Label
    interface: Identifier
    severity: Severity
    engineer: Label
    alert: int | None = None


class UpdateIncident(Input):
    state: IncidentState
    note: str = Field(min_length=1, max_length=1000)
    summary: str = Field("", max_length=1000)
    root: str = Field("", max_length=100)

    @model_validator(mode="after")
    def resolution(self):
        if self.state == "resolved" and not (self.summary.strip() and self.root.strip()):
            raise ValueError("resolution requires summary and root cause")
        return self


class Simulation(Input):
    scenario: Literal["normal", "ack_rejection", "validation", "timeout", "401", "403", "429",
                      "500", "503", "association", "outage", "slow", "duplicate", "retry",
                      "backlog", "delayed", "out_of_order", "recovery"]
    rate: int = Field(2, ge=1, le=25)
    seed: int = Field(42, ge=0, le=2147483647)
    enabled: bool = True
