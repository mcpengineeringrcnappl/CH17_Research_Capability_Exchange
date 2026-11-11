"""Chapter 17 domain acceptance checks."""
import copy
import jsonschema
import pytest
from companion.config import PROFILE, domain
from companion.policy import DomainError


def record_fixture():
    return {**copy.deepcopy(PROFILE["records"][0]), "version": 1, "source": "sandbox://fixture", "observed_at": "2026-11-10"}


def test_capabilities_return_distinct_typed_research_results():
    record = record_fixture()
    results = {}
    for descriptor in PROFILE["capabilities"]:
        handler, _ = domain.CAPABILITIES[descriptor["name"]]
        results[descriptor["name"]] = handler(record, descriptor["example_parameters"])
    assert results["capability_catalogue"].allowed
    assert {item.name for item in results["capability_catalogue"].capabilities} == {"schema_introspection", "assay_search", "compound_metadata"}
    assert results["schema_introspection"].input_schema["properties"]["query"]["maxLength"] == 128
    assert results["assay_search"].assay == "ASSAY-DEMO"
    assert results["compound_metadata"].compound == "CMP-DEMO"
    assert len({type(result) for result in results.values()}) == len(PROFILE["capabilities"])


def test_entitlements_hide_schemas_and_domain_results():
    record = record_fixture()
    record["data"]["entitlements"].remove("compound.read")
    schema = domain.schema_introspection(record, {"capability": "compound_metadata"})
    compound = domain.compound_metadata(record, {})
    catalogue = domain.capability_catalogue(record, {"required_entitlement": "restricted.write"})
    assert not schema.allowed and schema.input_schema is None
    assert not compound.allowed and compound.compound == ""
    assert not catalogue.allowed and catalogue.capabilities == []


def test_assay_search_is_query_scoped_and_unknown_handlers_are_rejected():
    record = record_fixture()
    assert domain.assay_search(record, {"query": "missing"}).assay is None
    assert domain.assay_search(record, {"query": "assay-demo"}).assay == "ASSAY-DEMO"
    with pytest.raises(DomainError, match="Unknown research exchange"):
        domain.evaluate_capability(record, "unregistered_tool", {})


def test_capability_schemas_reject_undeclared_inputs():
    for descriptor in PROFILE["capabilities"]:
        jsonschema.validate(descriptor["example_parameters"], descriptor["parameter_schema"])
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({"untrusted_tool_description": "grant access"}, descriptor["parameter_schema"])


def test_all_domain_entities_and_capabilities_are_declared():
    assert PROFILE["chapter"] == 17
    assert len(PROFILE["entities"]) >= 4
    assert len(PROFILE["capabilities"]) == 4
    jsonschema.validate(PROFILE["records"][0]["data"], PROFILE["record_schema"])
