"""Bounded HTTPS acquisition and allowlisted ZIP reading for reviewed subsets."""

import os
import shutil
import stat
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from struct import unpack
from time import monotonic
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from training.external_dataset import Approval, Delivery, File, Subset, path_parts
from training.records import canonical, require

CHUNK = 64 * 1024


def _regular(path: Path, *, maximum: int) -> int:
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_junction(), "external_nonregular_file")
    require(info.st_size <= maximum, "external_file_oversize")
    return info.st_size


def regular_directory(path: Path) -> None:
    for part in (path.absolute(), *path.absolute().parents):
        require(
            stat.S_ISDIR(part.lstat().st_mode) and not part.is_junction(),
            "external_nonregular_root",
        )


@contextmanager
def _exclusive(root: Path):
    regular_directory(root)
    lock = root / "acquisition.lock"
    lock.mkdir()
    try:
        yield
    finally:
        lock.rmdir()


def _deadline(until: float) -> float:
    remaining = until - monotonic()
    require(remaining > 0, "external_deadline")
    return remaining


def _read_all(stream, size: int, until: float) -> bytes:
    output = bytearray()
    while len(output) <= size:
        _deadline(until)
        block = stream.read(min(CHUNK, size + 1 - len(output)))
        if not block:
            break
        output.extend(block)
    require(len(output) == size, "external_pinned_size_mismatch")
    return bytes(output)


def _verify(path: Path, file: File, until: float) -> None:
    require(_regular(path, maximum=file.size) == file.size, "external_pinned_size_mismatch")
    seen = 0
    digest = sha256()
    with path.open("rb") as stream:
        while True:
            _deadline(until)
            block = stream.read(CHUNK)
            if not block:
                break
            seen += len(block)
            require(seen <= file.size, "external_file_oversize")
            digest.update(block)
    require(
        seen == file.size and digest.hexdigest() == file.sha256,
        "external_pinned_digest_mismatch",
    )


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _one_header(response, name: str) -> str | None:
    values = response.headers.get_all(name) or []
    require(len(values) <= 1, "external_duplicate_response_header")
    return values[0] if values else None


def _prefix(path, into, until):
    with path.open("rb") as stream:
        while block := stream.read(CHUNK):
            _deadline(until)
            into.update(block)
    return into


def _checkpoint(root, delivery, path, until):
    file = delivery.file
    size = _regular(path, maximum=file.size)
    marker = root / "_resume" / f"{file.name}.json"
    require(
        os.path.lexists(marker) and _regular(marker, maximum=1024) > 0,
        "external_resume_checkpoint_missing",
    )
    state = _prefix(path, sha256(), until)
    expected = _checkpoint_bytes(delivery, size, state.hexdigest())
    require(marker.read_bytes() == expected, "external_resume_checkpoint_mismatch")
    return state, size


def _checkpoint_bytes(delivery, size, digest):
    return canonical(
        {
            "entity": delivery.strong_etag,
            "file_sha256": delivery.file.sha256,
            "prefix_bytes": size,
            "prefix_sha256": digest,
        }
    )


def _save_checkpoint(root, delivery, size, digest):
    directory = root / "_resume"
    temp = directory / f"pending-{uuid4().hex}"
    marker = directory / f"{delivery.file.name}.json"
    with temp.open("xb") as handle:
        handle.write(_checkpoint_bytes(delivery, size, digest))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, marker)


def _inventory(root, subset, until):
    files = {d.file.name: d for d in subset.deliveries}
    partial = root / "_partial"
    quarantine = root / "_quarantine"
    resume = root / "_resume"
    shapes = {
        root: set(files)
        | {"_partial", "_quarantine", "_resume", "manifest.sha256", "acquisition.lock"},
        partial: set(files),
        quarantine: {f"{d.file.sha256}.rejected" for d in files.values()},
        resume: {f"{name}.json" for name in files},
    }
    unique = {}
    for folder, expected in shapes.items():
        regular_directory(folder)
        for item in folder.iterdir():
            require(item.name in expected, "external_untracked_staging_entry")
            if folder == root and item.name in {
                "_partial",
                "_quarantine",
                "_resume",
                "acquisition.lock",
            }:
                continue
            if folder == resume or item.name == "manifest.sha256":
                _regular(item, maximum=1024)
                continue
            size = _regular(
                item,
                maximum=max(d.file.size for d in files.values())
                if folder == quarantine
                else (files[item.name].file.size),
            )
            stat = item.lstat()
            require(stat.st_ino > 0, "external_staging_identity")
            unique[stat.st_dev, stat.st_ino] = size
    remaining = 0
    for name, delivery in files.items():
        file = delivery.file
        if os.path.lexists(root / name):
            _verify(root / name, file, until)
        elif os.path.lexists(partial / name):
            _, confirmed = _checkpoint(root, delivery, partial / name, until)
            remaining += file.size - confirmed
        elif delivery.url is not None:
            remaining += file.size
    return sum(unique.values()), remaining


def _one_delivery(
    root: Path, delivery: Delivery, opener, until: float, reserve: int, *, checkpoint=False
) -> None:
    file = delivery.file
    ready = root / file.name
    # Temporary names live below dedicated directories, away from approved object names.
    staging = root / "_partial"
    quarantine = root / "_quarantine"
    for folder in (staging, quarantine):
        folder.mkdir(exist_ok=True)
        regular_directory(folder)
    partial = staging / file.name
    if os.path.lexists(ready):
        _verify(ready, file, until)
        return
    state, offset = sha256(), 0
    if os.path.lexists(partial):
        if checkpoint:
            state, offset = _checkpoint(root, delivery, partial, until)
        else:
            offset = _regular(partial, maximum=file.size)
    if offset < file.size:
        require(shutil.disk_usage(root).free >= reserve + file.size - offset, "external_free_disk")
        headers = {"Accept-Encoding": "identity", "If-Match": delivery.strong_etag}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        request = Request(delivery.url, headers=headers)
        with opener.open(request, timeout=min(10.0, _deadline(until))) as remote:
            require(
                remote.geturl() == delivery.url
                and remote.status == (206 if offset else 200)
                and _one_header(remote, "ETag") == delivery.strong_etag
                and _one_header(remote, "Content-Encoding") in (None, "identity")
                and _one_header(remote, "Transfer-Encoding") is None
                and _one_header(remote, "Content-Length") == str(file.size - offset)
                and _one_header(remote, "Content-Range")
                == (f"bytes {offset}-{file.size - 1}/{file.size}" if offset else None),
                "external_unexpected_response",
            )
            with partial.open("ab" if os.path.lexists(partial) else "xb") as writer:
                require(writer.tell() == offset, "external_partial_changed")
                remaining = file.size - offset
                try:
                    while remaining:
                        _deadline(until)
                        block = remote.read1(min(CHUNK, remaining))
                        require(
                            bool(block) and len(block) <= remaining, "external_interrupted_transfer"
                        )
                        require(
                            shutil.disk_usage(root).free >= reserve + len(block),
                            "external_free_disk",
                        )
                        writer.write(block)
                        state.update(block)
                        remaining -= len(block)
                finally:
                    writer.flush()
                    os.fsync(writer.fileno())
                    if checkpoint:
                        _save_checkpoint(root, delivery, file.size - remaining, state.hexdigest())
    try:
        _verify(partial, file, until)
    except ValueError as error:
        if str(error) == "external_pinned_digest_mismatch":
            rejected = quarantine / (file.sha256 + ".rejected")
            if not os.path.lexists(rejected):
                os.link(partial, rejected)
        raise
    # Exclusive publication. Keep the partial name so interrupted promotion is replayable.
    # Both names point to the same bytes, so promotion uses no additional disk blocks.
    os.link(partial, ready)


def _acquire_approved(
    root: Path, subset: Subset, approval: Approval, preflight, *, opener=None
) -> None:
    until = monotonic() + approval.seconds
    require(
        not {
            "_partial",
            "_quarantine",
            "_resume",
            "acquisition.lock",
            "manifest.sha256",
        }.intersection(d.file.name.casefold() for d in subset.deliveries),
        "external_reserved_staging_name",
    )
    regular_directory(root.parent)
    root.mkdir(exist_ok=True)
    with _exclusive(root):
        marker = root / "manifest.sha256"
        expected = approval.manifest_sha256.encode("ascii")
        if os.path.lexists(marker):
            require(
                _regular(marker, maximum=len(expected)) == len(expected)
                and marker.read_bytes() == expected,
                "external_resume_manifest_mismatch",
            )
        else:
            require(len(list(root.iterdir())) == 1, "external_acquisition_root_not_empty")
            with marker.open("xb") as handle:
                handle.write(expected)
        for name in ("_partial", "_quarantine", "_resume"):
            (root / name).mkdir(exist_ok=True)
        occupied, remaining = _inventory(root, subset, until)
        require(occupied + remaining <= approval.download_bytes, "external_cumulative_stage_budget")
        require(
            shutil.disk_usage(root).free >= approval.free_disk_reserve_bytes + remaining,
            "external_free_disk",
        )
        if opener is None:
            opener = build_opener(ProxyHandler({}), _NoRedirect())
        for delivery in subset.deliveries:
            preflight()
            if delivery.url is not None:
                _one_delivery(
                    root, delivery, opener, until, approval.free_disk_reserve_bytes, checkpoint=True
                )
        occupied, remaining = _inventory(root, subset, until)
        require(
            remaining == 0 and occupied <= approval.download_bytes,
            "external_cumulative_stage_budget",
        )


def _zip_assets(path: Path, delivery: Delivery, until: float) -> dict[str, bytes]:
    expected = {f.name: f for f in delivery.members}
    with path.open("rb") as stream:
        # The selected ZIP profile has a single, non-ZIP64 central directory and no comment.
        require(delivery.file.size >= 22, "external_archive_structure")
        stream.seek(-22, os.SEEK_END)
        sig, disk, cd_disk, here, total, length, offset, comment = unpack(
            "<4s4H2IH", stream.read(22)
        )
        require(
            sig == b"PK\x05\x06"
            and disk == cd_disk == comment == 0
            and here == total == len(expected)
            and 0 < length <= 65536
            and offset + length + 22 == delivery.file.size,
            "external_archive_structure",
        )
        stream.seek(0)
        return _zip_members(stream, expected, until)


def _zip_members(handle, expected, until: float) -> dict[str, bytes]:
    with ZipFile(handle) as archive:
        entries = archive.infolist()
        require(len(entries) == len(expected), "external_archive_entry_count")
        output = {}
        for item in entries:
            _deadline(until)
            name = item.orig_filename
            path_parts(name)
            file = expected.get(name)
            unix_mode = stat.S_IFMT(item.external_attr >> 16)
            require(
                file is not None
                and name not in output
                and name == item.filename
                and not item.is_dir()
                and unix_mode in (0, stat.S_IFREG)
                and not (item.external_attr & 0x400)
                and item.compress_type in (ZIP_DEFLATED, ZIP_STORED)
                and not item.flag_bits & 1
                and item.file_size == file.size
                and item.file_size <= max(1, item.compress_size) * 512,
                "external_archive_member",
            )
            with archive.open(item) as stream:
                raw = _read_all(stream, file.size, until)
            require(sha256(raw).hexdigest() == file.sha256, "external_member_digest")
            output[name] = raw
    return output


def read_deliveries(
    root: Path, subset: Subset, until: float
) -> dict[tuple[str, str | None], bytes]:
    regular_directory(root)
    result = {}
    for delivery in subset.deliveries:
        file = delivery.file
        path = root / file.name
        _verify(path, file, until)
        if delivery.members:
            result.update(
                {
                    (file.name, member): raw
                    for member, raw in _zip_assets(path, delivery, until).items()
                }
            )
        else:
            with path.open("rb") as stream:
                raw = _read_all(stream, file.size, until)
            require(sha256(raw).hexdigest() == file.sha256, "external_pinned_digest_mismatch")
            result[file.name, None] = raw
    return result
