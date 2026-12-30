from app.prompt import Findings
from app.review import flatten, score


def verdict(status="PASS"):
    return {"status": status, "detail": "d"}


def findings(address=None, documents=None, other=None):
    base = {
        "addressChecked": "12 MG Road, Pune 411001, IN",
        **{k: verdict() for k in (
            "postalCodeExists", "postalCodeMatchesCity", "postalCodeMatchesState",
            "cityStateCountryConsistent", "streetAddressComplete", "matchesAddressProof")},
        "summary": "s",
    }
    return Findings.model_validate({
        "address": base | (address or {}),
        "documents": documents or [],
        "otherChecks": other or [],
        "overallSummary": "o", "strengths": [], "concerns": [], "questionsForApplicant": [],
    })


def document(name="cert.pdf", **overrides):
    return {
        "fileName": name, "uploadedAs": "BUSINESS_REGISTRATION", "detectedType": "Certificate",
        **{k: verdict() for k in (
            "rightDocumentType", "legible", "notExpired", "noSignsOfTampering", "detailsMatchApplication")},
        "extractedFields": [], "summary": "s",
    } | overrides


def test_everything_confirmed_approves():
    assert score(flatten(findings(documents=[document()]), ["cert.pdf"])) == (100, "APPROVE")


def test_postal_code_doubt_blocks_approval():
    f = findings(address={"postalCodeMatchesCity": verdict("WARN")}, documents=[document()])
    value, recommendation = score(flatten(f, ["cert.pdf"]))
    assert value >= 90 and recommendation == "MANUAL_REVIEW"


def test_unchecked_core_address_counts_as_doubt():
    f = findings(address={"postalCodeExists": verdict("NOT_APPLICABLE")})
    assert score(flatten(f, []))[1] == "MANUAL_REVIEW"


def test_tampered_document_rejects_and_caps():
    f = findings(documents=[document(noSignsOfTampering=verdict("FAIL"))])
    assert score(flatten(f, ["cert.pdf"])) == (39, "REJECT")


def test_document_the_ai_skipped_fails():
    checks = flatten(findings(documents=[document()]), ["cert.pdf", "bill.jpg"])
    assert any(c["document"] == "bill.jpg" and c["status"] == "FAIL" for c in checks)
    assert score(checks)[1] == "MANUAL_REVIEW"
