"""Verify adapter artifact references at the scoped execution boundary."""

from ai.contracts.core import ArtifactRef
from ai.contracts.delivery import ARManifest, ExportFormat, MeshManifest
from ai.engine import AdapterFault
from backend import repository
from backend.artifact_formats import validate_embedded_mesh
from backend.errors import Fault


def pinned_bytes(records, ref: ArtifactRef, *, kind: str, media: str) -> bytes:
    row = records.read("artifacts", ref.identifier)
    if row["sha256"] != ref.sha256:
        raise Fault(422, "artifact_digest_mismatch")
    if (row["kind"], row["media_type"]) != (kind, media):
        raise Fault(422, "engine_artifact_role_mismatch")
    return records.download(ref.identifier)[0]


def verify_outputs(records, result: object) -> None:
    try:
        repository.verify_refs(records.connection, records.scope, result, records.store)
        if isinstance(result, (MeshManifest, ARManifest)):
            meshes = (
                (result.mesh,)
                if isinstance(result, MeshManifest)
                else tuple(
                    asset.asset for asset in result.assets if asset.format is ExportFormat.GLB
                )
            )
            for ref in meshes:
                validate_embedded_mesh(
                    pinned_bytes(records, ref, kind="reconstruction", media="model/gltf-binary")
                )
    except Fault as error:
        if error.status not in {403, 404, 409, 422}:
            raise
        raise AdapterFault("engine_artifact_unverified") from error
    except (ValueError, RecursionError) as error:
        raise AdapterFault("invalid_embedded_mesh") from error
