"""Separate live source/custody authority from immutable qualification evidence."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from hashlib import sha256

from ai.contracts.core import ArtifactRef
from backend.stage06_archive import ResearchReader
from training.external_dataset import APPROVAL, Approval, Subset, authorize, digest
from training.records import decode, load, require, save

CUSTODY = "stage14.external-custody"
ADMISSION = "stage14.external-admission"
EVENT = "stage14.external-admission-event"
TEST_PROFILE = "test_only_qualified_fixture"
QUALIFIED = "qualified_external"


def now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def _date(value: str) -> date:
    parsed = date.fromisoformat(value)
    require(parsed.isoformat() == value, "external_date_format")
    return parsed


@dataclass(frozen=True, slots=True)
class CustodyRule:
    approval_sha256: str
    withdrawn: bool
    operations: tuple[str, ...]

    def __post_init__(self):
        digest(self.approval_sha256)
        require(
            self.operations == tuple(sorted(set(self.operations)))
            and set(self.operations) <= {"audit", "develop", "screen", "retain"}
            and (
                not {"audit", "develop", "screen"}.intersection(self.operations)
                or "retain" in self.operations
            ),
            "external_custody_operations",
        )


@dataclass(frozen=True, slots=True)
class Custody:
    scope: str
    custodian: str
    expires_on: str
    rules: tuple[CustodyRule, ...]

    def __post_init__(self):
        _date(self.expires_on)
        keys = tuple(rule.approval_sha256 for rule in self.rules)
        require(keys == tuple(sorted(set(keys))), "external_custody_duplicate_rule")


@dataclass(frozen=True, slots=True)
class CurrentCustody:
    data: bytes
    trusted_digest: str

    def rule(self, scope: str, custodian: str, grant_sha: str, operation: str) -> CustodyRule:
        require(sha256(self.data).hexdigest() == self.trusted_digest, "external_untrusted_custody")
        policy = decode(self.data, CUSTODY, Custody)
        require(
            (policy.scope, policy.custodian) == (scope, custodian)
            and now().date() <= _date(policy.expires_on),
            "external_custody_scope_or_expiry",
        )
        rule = next((item for item in policy.rules if item.approval_sha256 == grant_sha), None)
        require(rule is not None and operation in rule.operations, "external_custody_denied")
        return rule


@dataclass(frozen=True, slots=True)
class SourceApproval:
    data: bytes
    trusted_digest: str
    # Only the in-process test harness uses this flag. The CLI always enables publisher mode.
    test_only: bool = False
    custody: CurrentCustody | None = None
    decoder_digest: str | None = None
    decoder_evidence: object | None = None
    bootstrap_evidence: object | None = None

    @property
    def profile(self) -> str:
        return TEST_PROFILE if self.test_only else QUALIFIED

    def verify(self, subset: Subset, manifest: bytes, operation: str) -> Approval:
        require(sha256(self.data).hexdigest() == self.trusted_digest, "external_untrusted_approval")
        value = decode(self.data, APPROVAL, Approval)
        authorize(subset, value, manifest, operation, now().date(), test_only=self.test_only)
        required_decoder = getattr(subset, "decoder_policy_sha256", None)
        require(
            required_decoder is None or self.decoder_digest == required_decoder,
            "external_untrusted_decoder_for_source",
        )
        rule = require_custody(self.custody, subset, self.trusted_digest, "retain")
        require(not rule.withdrawn, "external_approval_withdrawn")
        return value


def require_custody(
    custody: CurrentCustody | None,
    subset: Subset,
    grant_sha: str,
    operation: str,
) -> CustodyRule:
    require(custody is not None, "external_current_custody_required")
    return custody.rule(subset.scope, subset.custody, grant_sha, operation)


@dataclass(frozen=True, slots=True)
class Admission:
    version: ArtifactRef
    source_manifest: ArtifactRef
    approval: ArtifactRef
    configured_approval_sha256: str
    configured_custody_sha256: str
    configured_decoder_sha256: str | None
    admitted_at_utc: str
    expires_on: str
    rights_receipt_sha256: str
    lineage_review_sha256: str
    host_qualification_sha256: str
    operation: str
    profile: str
    ordinal: int
    predecessors: tuple[ArtifactRef, ...]


@dataclass(frozen=True, slots=True)
class Event:
    admission: ArtifactRef
    version: ArtifactRef


def _admission_key(pin: ArtifactRef) -> str:
    return f"stage14-external-admission-{pin.identifier}"


def event_key(profile: str, ordinal: int) -> str:
    return f"stage14-external-event-{profile}-{ordinal:02d}"


def record_admission(archive, pin, version, accepted: SourceApproval, grant: Approval) -> None:
    at = now()
    require(at.date() <= _date(grant.expires_on), "external_approval_expired_at_commit")
    if accepted.custody is None:
        raise ValueError("external_current_custody_required")
    custody_ref = archive.put(accepted.custody.data)
    require(custody_ref.sha256 == accepted.custody.trusted_digest, "external_untrusted_custody")
    receipt = Admission(
        pin,
        version.source_manifest,
        version.approval,
        accepted.trusted_digest,
        custody_ref.sha256,
        accepted.decoder_digest,
        at.isoformat(),
        grant.expires_on,
        grant.rights_receipt_sha256,
        grant.lineage_review_sha256,
        grant.host_qualification_sha256,
        "qualify",
        version.profile,
        len(version.history) + 1,
        version.history,
    )
    recorded = save(archive, ADMISSION, receipt, binding=_admission_key(pin))
    # Persist the original custody decision under its own canonical trust binding.
    save(archive, EVENT, Event(custody_ref, pin), binding=f"{_admission_key(pin)}-custody")
    save(archive, EVENT, Event(recorded, pin), binding=event_key(receipt.profile, receipt.ordinal))


def admission_status(
    archive: ResearchReader,
    pin,
    version,
    subset,
    manifest: bytes,
    custody: CurrentCustody | None,
    operation: str,
) -> tuple[Admission, str]:
    binding = archive.resolve(_admission_key(pin))
    require(binding is not None, "external_admission_receipt_missing")
    receipt = load(archive, binding, ADMISSION, Admission)
    event = archive.resolve(event_key(receipt.profile, receipt.ordinal))
    require(
        (
            receipt.version,
            receipt.source_manifest,
            receipt.approval,
            receipt.profile,
            receipt.predecessors,
        )
        == (pin, version.source_manifest, version.approval, version.profile, version.history)
        and receipt.configured_approval_sha256 == receipt.approval.sha256
        and receipt.operation == "qualify"
        and receipt.ordinal == len(version.history) + 1
        and event is not None
        and load(archive, event, EVENT, Event) == Event(binding, pin),
        "external_admission_correspondence",
    )
    prior_events = tuple(
        archive.resolve(event_key(receipt.profile, i)) for i in range(1, receipt.ordinal)
    )
    require(all(prior_events), "external_incomplete_screening_history")
    prior = tuple(load(archive, event, EVENT, Event).version for event in prior_events)
    require(set(prior) == set(version.history), "external_incomplete_screening_history")
    admitted = datetime.fromisoformat(receipt.admitted_at_utc)
    require(
        admitted.tzinfo is not None
        and admitted.utcoffset() == UTC.utcoffset(admitted)
        and admitted <= now()
        and admitted.isoformat() == receipt.admitted_at_utc,
        "external_admission_timestamp",
    )
    original_policy = archive.resolve(f"{_admission_key(pin)}-custody")
    require(original_policy is not None, "external_admission_custody_missing")
    policy_event = load(archive, original_policy, EVENT, Event)
    require(
        policy_event.version == pin
        and policy_event.admission.sha256 == receipt.configured_custody_sha256,
        "external_admission_custody_link",
    )
    original = decode(archive.get(policy_event.admission), CUSTODY, Custody)
    require(
        (original.scope, original.custodian) == (subset.scope, subset.custody)
        and admitted.date() <= _date(original.expires_on)
        and any(
            r.approval_sha256 == receipt.configured_approval_sha256
            and not r.withdrawn
            and "retain" in r.operations
            for r in original.rules
        ),
        "external_admission_historic_custody",
    )
    required_decoder = getattr(subset, "decoder_policy_sha256", None)
    require(
        required_decoder is None or receipt.configured_decoder_sha256 == required_decoder,
        "external_admission_decoder_link",
    )
    grant = decode(archive.get(receipt.approval), APPROVAL, Approval)
    require(
        (
            grant.expires_on,
            grant.rights_receipt_sha256,
            grant.lineage_review_sha256,
            grant.host_qualification_sha256,
        )
        == (
            receipt.expires_on,
            receipt.rights_receipt_sha256,
            receipt.lineage_review_sha256,
            receipt.host_qualification_sha256,
        ),
        "external_admission_grant_link",
    )
    authorize(
        subset,
        grant,
        manifest,
        receipt.operation,
        admitted.date(),
        test_only=receipt.profile == TEST_PROFILE,
    )
    rule = require_custody(custody, subset, receipt.configured_approval_sha256, operation)
    state = (
        "withdrawn"
        if rule.withdrawn
        else ("expired" if now().date() > _date(receipt.expires_on) else "active")
    )
    return receipt, state
