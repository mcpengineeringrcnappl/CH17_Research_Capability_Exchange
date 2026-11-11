"""Typed, entitlement-scoped research discovery over synthetic fixtures."""

from pydantic import BaseModel, ConfigDict, ValidationError

from companion.policy import DomainError


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StudyData(Contract):
    study: str
    assay: str
    compound: str
    entitlements: list[str]


class CapabilityResult(Contract):
    source: str
    observed_at: str
    limitation: str = "Synthetic pharmaceutical research metadata; no external research registry or clinical system is queried."


class DiscoveredCapability(Contract):
    name: str
    required_entitlement: str
    input_schema: dict


class CapabilityCatalogueResult(CapabilityResult):
    allowed: bool
    summary: str
    required_entitlement: str
    capabilities: list[DiscoveredCapability]


class SchemaIntrospectionResult(CapabilityResult):
    allowed: bool
    summary: str
    capability: str
    input_schema: dict | None


class AssaySearchResult(CapabilityResult):
    allowed: bool
    summary: str
    query: str
    study: str
    assay: str | None


class CompoundMetadataResult(CapabilityResult):
    allowed: bool
    summary: str
    study: str
    compound: str
    schema_version: str


CAPABILITY_REQUIREMENTS = {
    "schema_introspection": "assay.read",
    "assay_search": "assay.read",
    "compound_metadata": "compound.read",
}
CAPABILITY_SCHEMAS = {
    "assay_search": {"type": "object", "properties": {"query": {"type": "string", "default": "ASSAY-DEMO", "minLength": 1, "maxLength": 128}}, "required": ["query"], "additionalProperties": False},
    "compound_metadata": {"type": "object", "properties": {}, "additionalProperties": False},
}
REGISTRY = (
    {"name": "schema_introspection", "required_entitlement": "assay.read", "input_schema": {"type": "object", "properties": {"capability": {"type": "string", "enum": ["assay_search", "compound_metadata"]}}, "required": ["capability"], "additionalProperties": False}},
    {"name": "assay_search", "required_entitlement": "assay.read", "input_schema": CAPABILITY_SCHEMAS["assay_search"]},
    {"name": "compound_metadata", "required_entitlement": "compound.read", "input_schema": CAPABILITY_SCHEMAS["compound_metadata"]},
)


def validated_data(record):
    try:
        return StudyData.model_validate(record["data"])
    except (KeyError, ValidationError) as error:
        raise DomainError("invalid_research_context", "Research context failed its typed contract.", 502) from error


def capability_catalogue(record, parameters):
    data = validated_data(record)
    required = parameters.get("required_entitlement", "assay.read")
    granted = set(data.entitlements)
    capabilities = [DiscoveredCapability.model_validate(item) for item in REGISTRY
                    if item["required_entitlement"] in granted
                    and (required in granted or required == "all")]
    return CapabilityCatalogueResult(
        allowed=required == "all" or required in granted,
        summary=f"Discovered {len(capabilities)} entitlement-compatible synthetic capabilities.",
        required_entitlement=required, capabilities=capabilities,
        source=record["source"], observed_at=record["observed_at"])


def schema_introspection(record, parameters):
    data = validated_data(record)
    capability = parameters["capability"]
    if capability not in CAPABILITY_SCHEMAS:
        raise DomainError("unknown_capability", "No published schema exists for that research capability.", 404)
    required = CAPABILITY_REQUIREMENTS[capability]
    allowed = required in data.entitlements
    return SchemaIntrospectionResult(
        allowed=allowed,
        summary="Schema is available for this entitlement." if allowed else "Schema withheld because the required entitlement is absent.",
        capability=capability, input_schema=CAPABILITY_SCHEMAS[capability] if allowed else None,
        source=record["source"], observed_at=record["observed_at"])


def assay_search(record, parameters):
    data = validated_data(record)
    allowed = "assay.read" in data.entitlements
    query = parameters.get("query", "ASSAY-DEMO").strip().casefold()
    matched = allowed and query in data.assay.casefold()
    return AssaySearchResult(
        allowed=allowed, summary="Assay search completed within the authorized synthetic study." if allowed else "Assay search denied by study entitlement.",
        query=query, study=data.study, assay=data.assay if matched else None,
        source=record["source"], observed_at=record["observed_at"])


def compound_metadata(record, parameters):
    data = validated_data(record)
    allowed = "compound.read" in data.entitlements
    return CompoundMetadataResult(
        allowed=allowed, summary="Compound metadata retrieved from the authorized synthetic study." if allowed else "Compound metadata denied by study entitlement.",
        study=data.study, compound=data.compound if allowed else "", schema_version="1.0",
        source=record["source"], observed_at=record["observed_at"])


CAPABILITIES = {
    "capability_catalogue": (capability_catalogue, CapabilityCatalogueResult),
    "schema_introspection": (schema_introspection, SchemaIntrospectionResult),
    "assay_search": (assay_search, AssaySearchResult),
    "compound_metadata": (compound_metadata, CompoundMetadataResult),
}


def evaluate_capability(record, capability, parameters):
    if capability not in CAPABILITIES:
        raise DomainError("unknown_capability", "Unknown research exchange capability.", 404)
    handler, _ = CAPABILITIES[capability]
    output = handler(record, parameters)
    return {"allowed": output.allowed, "summary": output.summary,
            "facts": output.model_dump(mode="json"), "proposed_patch": {}}


def evaluate(record, parameters):
    return evaluate_capability(record, "capability_catalogue", parameters)
