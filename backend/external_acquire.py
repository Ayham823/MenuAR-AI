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
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from training.external_dataset import Approval, Delivery, File, Subset, path_parts
from training.records import require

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


def _one_delivery(root: Path, delivery: Delivery, opener, until: float, reserve: int) -> None:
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
    offset = _regular(partial, maximum=file.size) if os.path.lexists(partial) else 0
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
                while remaining:
                    _deadline(until)
                    block = remote.read1(min(CHUNK, remaining))
                    require(
                        bool(block) and len(block) <= remaining, "external_interrupted_transfer"
                    )
                    require(
                        shutil.disk_usage(root).free >= reserve + len(block), "external_free_disk"
                    )
                    writer.write(block)
                    remaining -= len(block)
                writer.flush()
                os.fsync(writer.fileno())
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


def _acquire_approved(root: Path, subset: Subset, approval: Approval, preflight) -> None:
    until = monotonic() + approval.seconds
    require(
        not {"_partial", "_quarantine", "acquisition.lock", "manifest.sha256"}.intersection(
            d.file.name.casefold() for d in subset.deliveries
        ),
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
        opener = build_opener(ProxyHandler({}), _NoRedirect())
        for delivery in subset.deliveries:
            preflight()
            _one_delivery(root, delivery, opener, until, approval.free_disk_reserve_bytes)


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
