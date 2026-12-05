"""Archived decoder policy and independently pinned local execution ledger."""

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256

from ai.contracts.core import ArtifactRef
from backend.external_codec import TOOL_APPROVAL, ToolPolicy
from training.dataset_ingest import RuntimePins
from training.external_dataset import digest
from training.external_native import CONVERSION, Conversion
from training.records import decode, load, require, save

EXECUTION = "stage14.external-decoder-execution"
LEDGER = "stage14.external-decoder-ledger"
CUSTODY = "stage14.external-decoder-custody"


@dataclass(frozen=True, slots=True)
class Execution:
    original_sha256: str
    conversion_sha256: str
    policy_sha256: str
    runtime: RuntimePins
    executed_at_utc: str
    host_platform: str
    wall_seconds: float
    peak_worker_bytes: int
    sampled_cpu_seconds: float
    output_bytes: int

    def __post_init__(self):
        for pin in (self.original_sha256, self.conversion_sha256, self.policy_sha256):
            digest(pin)
        at = datetime.fromisoformat(self.executed_at_utc)
        require(
            at.tzinfo is not None
            and at.utcoffset() == UTC.utcoffset(at)
            and at.isoformat() == self.executed_at_utc,
            "external_decoder_execution_time",
        )
        require(
            0 < len(self.host_platform) <= 180
            and 0 < self.wall_seconds <= 120
            and 0 <= self.peak_worker_bytes <= 512 * 1024**2
            and self.sampled_cpu_seconds >= 0
            and 0 < self.output_bytes <= 16 * (8 * 1024**2),
            "external_decoder_execution_resources",
        )


@dataclass(frozen=True, slots=True)
class Ledger:
    executions: tuple[Execution, ...]

    def __post_init__(self):
        pins = tuple(x.conversion_sha256 for x in self.executions)
        require(
            1 <= len(pins) <= 32 and pins == tuple(sorted(set(pins))),
            "external_decoder_execution_ledger_order",
        )


@dataclass(frozen=True, slots=True)
class Archived:
    version: ArtifactRef
    policy: ArtifactRef
    ledger: ArtifactRef
    configured_ledger_sha256: str


@dataclass(frozen=True, slots=True)
class DecoderEvidence:
    policy_bytes: bytes
    ledger_bytes: bytes
    trusted_ledger_sha256: str

    def verify(self, subset, conversions, rights_sha, *, test_only=False, admitted_at=None):
        policy_sha = sha256(self.policy_bytes).hexdigest()
        require(
            policy_sha == subset.decoder_policy_sha256
            and sha256(self.ledger_bytes).hexdigest() == self.trusted_ledger_sha256,
            "external_untrusted_decoder_evidence",
        )
        policy = decode(self.policy_bytes, TOOL_APPROVAL, ToolPolicy)
        ledger = decode(self.ledger_bytes, LEDGER, Ledger)
        require(
            policy.purpose
            == ("authored_fixture_decode" if test_only else "source_authorized_decode")
            and (test_only or policy.rights_receipt_sha256 == rights_sha)
            and (policy.ffmpeg_sha256, policy.ffprobe_sha256, policy.release)
            == (
                subset.decoder.ffmpeg_sha256,
                subset.decoder.ffprobe_sha256,
                subset.decoder.version,
            ),
            "external_decoder_evidence_scope",
        )
        by_digest = {
            sha256(raw).hexdigest(): decode(raw, CONVERSION, Conversion) for raw in conversions
        }
        require(
            set(by_digest) == {row.conversion_sha256 for row in ledger.executions},
            "external_decoder_execution_missing",
        )
        latest = admitted_at or datetime.now(UTC)
        for row in ledger.executions:
            proof = by_digest[row.conversion_sha256]
            require(
                row.policy_sha256 == proof.tool_policy_sha256 == policy_sha
                and row.original_sha256 == proof.original_sha256
                and proof.original_sha256 in policy.input_sha256
                and datetime.fromisoformat(row.executed_at_utc) <= latest
                and (proof.ffmpeg_sha256, proof.ffprobe_sha256, proof.version)
                == (policy.ffmpeg_sha256, policy.ffprobe_sha256, policy.release),
                "external_decoder_execution_correspondence",
            )

    def archive(self, archive, version):
        claim = Archived(
            version,
            archive.put(self.policy_bytes),
            archive.put(self.ledger_bytes),
            self.trusted_ledger_sha256,
        )
        save(archive, CUSTODY, claim, binding=_key(version))


def _key(version):
    return f"stage14-decoder-evidence-{version.identifier}"


def archived_evidence(archive, version):
    ref = archive.resolve(_key(version))
    require(ref is not None, "external_decoder_evidence_missing")
    record = load(archive, ref, CUSTODY, Archived)
    require(
        record.version == version and record.ledger.sha256 == record.configured_ledger_sha256,
        "external_decoder_evidence_correspondence",
    )
    return DecoderEvidence(
        archive.get(record.policy), archive.get(record.ledger), record.configured_ledger_sha256
    )


def conversion_payloads(subset, payloads):
    return tuple(
        payloads[a.delivery, a.member]
        for group in subset.groups
        for a in group.assets
        if a.role == "decoded-receipt"
    )
