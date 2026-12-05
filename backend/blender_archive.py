"""Persist disclosed Blender receipts and auxiliary artifacts in the canonical archive."""

from hashlib import sha256

from training.blender_adapter import ARCHIVE_SCHEMA, AuthoredBlender, BlenderAdmission
from training.blender_evidence import FamilyProof, family_bytes
from training.records import load, require, save

OPERATION = "stage14-blender-support"
AUTHORITY_SCHEMA = "stage14-blender-executed-family"


def execution_key(proof: FamilyProof) -> str:
    return f"blender-executed-{sha256(family_bytes(proof)).hexdigest()}"


def binding(dataset: str, revision: int) -> str:
    return f"stage14-blender-{dataset}-{revision}"


def publish_support(archive, dataset: str, revision: int, adapter):
    if adapter.proof.execution is not None:
        require(adapter.authorize is not None, "blender_trusted_execution_required")
        adapter.authorize()
        save(archive, AUTHORITY_SCHEMA, adapter.proof, binding=execution_key(adapter.proof))
    references = {}
    for _, mime, file in adapter.support_pins():
        references[(mime, file.sha256)] = archive.publish(
            OPERATION,
            f"{mime}-{file.sha256}",
            adapter.supporting[file.sha256],
            "evidence",
            mime,
        )
    return save(
        archive,
        ARCHIVE_SCHEMA,
        BlenderAdmission(adapter.proof, tuple(references.values())),
        binding=binding(dataset, revision),
    )


def read_support(records, archive, dataset: str, revision: int):
    pin = archive.resolve(binding(dataset, revision))
    require(pin is not None, "blender_admission_missing")
    admission = load(archive, pin, ARCHIVE_SCHEMA, BlenderAdmission)
    if admission.proof.execution is not None:
        authority = archive.resolve(execution_key(admission.proof))
        require(
            authority is not None
            and load(archive, authority, AUTHORITY_SCHEMA, FamilyProof) == admission.proof,
            "blender_trusted_execution_required",
        )
    data = {}
    adapter = AuthoredBlender(admission.proof, data)
    known = {}
    for _, mime, file in adapter.support_pins():
        key = mime, file.sha256
        if key in known:
            continue
        ref = archive.bound_artifact(OPERATION, f"{mime}-{file.sha256}")
        require(ref is not None and ref.sha256 == file.sha256, "blender_support_binding")
        row = records.read("artifacts", ref.identifier)
        require(
            (row["media_type"], row["kind"], row["size_bytes"])
            == (mime, "evidence", file.size_bytes),
            "blender_support_binding",
        )
        data[file.sha256], _ = records.download(ref.identifier)
        known[key] = ref
    require(tuple(known.values()) == admission.supporting, "blender_support_inventory")
    return adapter, pin
