"""Format arsip KecilinAja (.kres, .rle, .huff) untuk file dan folder."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Dict, List, Optional, Tuple

from .algorithms import ALGORITHM_ORDER, get_algorithm

MAGIC = b"KRES"
FORMAT_VERSION = 1
DEFAULT_CHUNK_SIZE = 256 * 1024  # 256 KB per chunk agar hemat RAM dan progress halus

SOURCE_FILE = 0
SOURCE_FOLDER = 1

CHUNK_RAW = 0
CHUNK_COMPRESSED = 1

ALGO_TO_CODE = {
    "RLE": 1,
    "HUFFMAN": 2,
    "LZ77": 3,
}
CODE_TO_ALGO = {code: name for name, code in ALGO_TO_CODE.items()}

SUPPORTED_ARCHIVE_EXTENSIONS = {".kres", ".rle", ".huff"}

# 4s (magic) + B (version) + B (algo) + B (source_type) + I (chunk_size) + I (meta_len) + 32s (meta_sha256)
HEADER_STRUCT = struct.Struct(">4sBBBII32s")
CHUNK_HEADER_STRUCT = struct.Struct(">BI")

ProgressCallback = Callable[[int, int, str], None]


class ArchiveError(Exception):
    """Kesalahan umum pada proses arsip KecilinAja."""


class CorruptArchiveError(ArchiveError):
    """File arsip rusak, terpotong, atau bukan arsip KecilinAja yang valid."""


class UnsafePathError(ArchiveError):
    """Path di dalam arsip tidak aman (berpotensi path traversal)."""


class DestinationExistsError(ArchiveError, FileExistsError):
    """File atau folder tujuan sudah ada dan tidak diizinkan menimpa."""


class ArchiveCancelledError(ArchiveError):
    """Proses arsip dibatalkan dengan aman di tengah jalan."""


@dataclass
class ArchiveCompressResult:
    """Ringkasan hasil kompresi arsip yang sebenarnya."""

    algorithm: str
    input_path: Path
    output_path: Path
    is_folder: bool
    file_count: int
    dir_count: int
    original_size: int
    archive_size: int
    savings_percent: float
    elapsed_seconds: float
    compressed_chunks: int
    raw_chunks: int
    is_smaller: bool
    notice: str


@dataclass
class ArchiveDecompressResult:
    """Ringkasan hasil dekompresi arsip yang sebenarnya."""

    algorithm: str
    archive_path: Path
    output_path: Path
    is_folder: bool
    file_count: int
    dir_count: int
    archive_size: int
    restored_size: int
    elapsed_seconds: float


def default_output_path(input_path: str | Path, algo_id: str) -> Path:
    """Buat path output default sesuai ekstensi algoritma (.rle, .huff, .kres)."""
    src = Path(input_path)
    spec = get_algorithm(algo_id)
    return src.parent / f"{src.name}{spec.extension}"


def _validate_single_name(name: str, label: str = "nama berkas") -> str:
    """Pastikan nama root hanya 1 segmen aman tanpa karakter path berbahaya."""
    if not isinstance(name, str) or not name:
        raise UnsafePathError(f"Arsip ditolak: {label} kosong.")
    if "\x00" in name or "/" in name or "\\" in name or ":" in name:
        raise UnsafePathError(f"Arsip ditolak: {label} mengandung karakter path berbahaya ({name!r}).")
    if name in (".", ".."):
        raise UnsafePathError(f"Arsip ditolak: {label} tidak valid ({name!r}).")
    return name


def _validate_relative_posix_path(rel_path: str) -> PurePosixPath:
    """Validasi path relatif di dalam metadata arsip untuk mencegah path traversal."""
    if not isinstance(rel_path, str) or not rel_path:
        raise UnsafePathError("Arsip ditolak: terdapat path kosong di dalam arsip.")
    if "\x00" in rel_path or "\\" in rel_path or ":" in rel_path:
        raise UnsafePathError(f"Arsip ditolak: path mengandung karakter berbahaya ({rel_path!r}).")
    if rel_path.startswith("/"):
        raise UnsafePathError(f"Arsip ditolak: path absolut tidak diizinkan ({rel_path!r}).")

    parts = rel_path.split("/")
    for part in parts:
        if part in ("", ".", ".."):
            raise UnsafePathError(f"Arsip ditolak: path traversal terdeteksi ({rel_path!r}).")

    return PurePosixPath(*parts)


def _safe_resolve_under(base_dir: Path, *parts: str) -> Path:
    """Gabungkan path lalu pastikan hasil resolve tidak keluar dari base_dir."""
    base_resolved = base_dir.resolve()
    candidate = base_resolved.joinpath(*parts)
    candidate_resolved = candidate.resolve()
    if candidate_resolved != base_resolved and base_resolved not in candidate_resolved.parents:
        raise UnsafePathError(f"Arsip ditolak: path mengarah ke luar folder tujuan ({candidate}).")
    return candidate


def _collect_entries(src_path: Path) -> Tuple[int, List[Dict[str, object]], int]:
    """Kumpulkan daftar file/folder dan hitung SHA-256 tiap file sumber."""
    if not src_path.exists():
        raise ArchiveError(f"File atau folder tidak ditemukan: {src_path}")
    if src_path.is_symlink():
        raise ArchiveError("Symlink tidak didukung demi keamanan proses arsip.")

    entries: List[Dict[str, object]] = []
    total_size = 0

    if src_path.is_file():
        file_size = src_path.stat().st_size
        sha256_hex = _hash_file(src_path)
        entries.append(
            {
                "path": src_path.name,
                "is_dir": False,
                "size": file_size,
                "sha256": sha256_hex,
                "src_path": src_path,
            }
        )
        return SOURCE_FILE, entries, file_size

    if not src_path.is_dir():
        raise ArchiveError(f"Jenis sumber tidak didukung: {src_path}")

    # Telusuri folder secara terurut agar deterministik
    for current_root, dirnames, filenames in os.walk(src_path, followlinks=False):
        dirnames.sort()
        filenames.sort()
        current_path = Path(current_root)

        # Tolak symlink di dalam folder
        safe_dirs: List[str] = []
        for dname in dirnames:
            dpath = current_path / dname
            if dpath.is_symlink():
                raise ArchiveError(f"Folder mengandung symlink yang tidak didukung: {dpath}")
            safe_dirs.append(dname)
        dirnames[:] = safe_dirs

        rel_dir = current_path.relative_to(src_path)
        if rel_dir != Path("."):
            entries.append(
                {
                    "path": rel_dir.as_posix(),
                    "is_dir": True,
                }
            )

        for fname in filenames:
            fpath = current_path / fname
            if fpath.is_symlink():
                raise ArchiveError(f"File symlink tidak didukung: {fpath}")
            file_size = fpath.stat().st_size
            sha256_hex = _hash_file(fpath)
            rel_file = fpath.relative_to(src_path).as_posix()
            entries.append(
                {
                    "path": rel_file,
                    "is_dir": False,
                    "size": file_size,
                    "sha256": sha256_hex,
                    "src_path": fpath,
                }
            )
            total_size += file_size

    return SOURCE_FOLDER, entries, total_size


def _hash_file(path: Path, chunk_size: int = DEFAULT_CHUNK_SIZE) -> str:
    """Hitung hash SHA-256 sebuah file secara bertahap."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _build_compress_notice(
    original_size: int,
    archive_size: int,
    compressed_chunks: int,
    raw_chunks: int,
) -> str:
    """Buat pesan jujur jika arsip tidak lebih kecil atau data tidak bisa dikecilkan."""
    if original_size == 0:
        return (
            "Sumber berukuran 0 byte, sehingga ukuran arsip lebih besar daripada "
            "aslinya karena menyimpan header dan metadata verifikasi."
        )
    if archive_size >= original_size:
        if compressed_chunks == 0 and raw_chunks > 0:
            return (
                "File tidak dapat dikecilkan dengan algoritma ini (data kemungkinan acak "
                "atau sudah terkompresi), sehingga chunk disimpan apa adanya dan hasil "
                "sedikit lebih besar karena header arsip."
            )
        return (
            "Ukuran hasil arsip tidak lebih kecil dari ukuran asli karena overhead "
            "header/metadata lebih besar daripada penghematan datanya."
        )
    if raw_chunks > 0:
        return (
            f"Sebagian blok data ({raw_chunks} dari {compressed_chunks + raw_chunks} chunk) "
            "disimpan apa adanya karena hasil kompresinya tidak lebih kecil."
        )
    return ""


def compress_to_archive(
    input_path: str | Path,
    output_path: str | Path,
    algo_id: str,
    progress_callback: Optional[ProgressCallback] = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    cancel_event: Optional[threading.Event] = None,
) -> ArchiveCompressResult:
    """Kompres satu file atau satu folder ke dalam file arsip KecilinAja."""
    if chunk_size <= 0:
        raise ValueError("chunk_size harus lebih besar dari 0.")

    start_time = time.perf_counter()
    src = Path(input_path)
    dst = Path(output_path)
    spec = get_algorithm(algo_id)
    algo_code = ALGO_TO_CODE[spec.id]

    if progress_callback:
        progress_callback(0, 1, "Memindai berkas dan menghitung SHA-256...")

    source_type, collected, total_original_size = _collect_entries(src)
    _validate_single_name(src.name, "nama sumber")

    # Siapkan metadata bersih tanpa src_path
    meta_entries: List[Dict[str, object]] = []
    file_entries: List[Dict[str, object]] = []
    dir_count = 0

    for item in collected:
        if item["is_dir"]:
            dir_count += 1
            meta_entries.append({"path": item["path"], "is_dir": True})
        else:
            file_size = int(item["size"])  # type: ignore[arg-type]
            chunk_count = (file_size + chunk_size - 1) // chunk_size if file_size > 0 else 0
            meta_entries.append(
                {
                    "path": item["path"],
                    "is_dir": False,
                    "size": file_size,
                    "sha256": item["sha256"],
                    "chunk_count": chunk_count,
                }
            )
            file_entries.append(item)

    metadata = {
        "root_name": src.name,
        "total_original_size": total_original_size,
        "entries": meta_entries,
    }
    meta_bytes = json.dumps(metadata, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    meta_sha256 = hashlib.sha256(meta_bytes).digest()
    header_bytes = HEADER_STRUCT.pack(
        MAGIC,
        FORMAT_VERSION,
        algo_code,
        source_type,
        chunk_size,
        len(meta_bytes),
        meta_sha256,
    )

    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_fd, tmp_name = tempfile.mkstemp(prefix=".kres_tmp_", dir=str(dst.parent))
    tmp_path = Path(tmp_name)

    processed_bytes = 0
    total_progress = max(total_original_size, 1)
    compressed_chunks = 0
    raw_chunks = 0

    try:
        with os.fdopen(tmp_fd, "wb") as out_fh:
            out_fh.write(header_bytes)
            out_fh.write(meta_bytes)

            for f_item in file_entries:
                if cancel_event is not None and cancel_event.is_set():
                    raise ArchiveCancelledError("Proses kompresi dibatalkan oleh pengguna.")
                fpath = f_item["src_path"]  # type: ignore[assignment]
                if not isinstance(fpath, Path):
                    raise ArchiveError("Path berkas internal tidak valid.")
                with fpath.open("rb") as in_fh:
                    while True:
                        if cancel_event is not None and cancel_event.is_set():
                            raise ArchiveCancelledError("Proses kompresi dibatalkan oleh pengguna.")
                        raw_chunk = in_fh.read(chunk_size)
                        if not raw_chunk:
                            break
                        comp_chunk = spec.compress(raw_chunk)
                        if len(comp_chunk) < len(raw_chunk):
                            out_fh.write(CHUNK_HEADER_STRUCT.pack(CHUNK_COMPRESSED, len(comp_chunk)))
                            out_fh.write(comp_chunk)
                            compressed_chunks += 1
                        else:
                            out_fh.write(CHUNK_HEADER_STRUCT.pack(CHUNK_RAW, len(raw_chunk)))
                            out_fh.write(raw_chunk)
                            raw_chunks += 1

                        processed_bytes += len(raw_chunk)
                        if progress_callback:
                            progress_callback(
                                processed_bytes,
                                total_progress,
                                f"Mengompresi ({spec.name}): {f_item['path']}",
                            )
                        if progress_callback is not None or cancel_event is not None:
                            time.sleep(0.001)

        # Pindahkan file sementara ke tujuan akhir setelah seluruh penulisan sukses
        os.replace(tmp_path, dst)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    if progress_callback:
        progress_callback(total_progress, total_progress, "Kompresi selesai.")

    elapsed = time.perf_counter() - start_time
    archive_size = dst.stat().st_size
    if total_original_size > 0:
        savings_percent = ((total_original_size - archive_size) / total_original_size) * 100.0
    else:
        savings_percent = 0.0

    is_smaller = archive_size < total_original_size
    notice = _build_compress_notice(
        total_original_size,
        archive_size,
        compressed_chunks,
        raw_chunks,
    )

    return ArchiveCompressResult(
        algorithm=spec.id,
        input_path=src,
        output_path=dst,
        is_folder=(source_type == SOURCE_FOLDER),
        file_count=len(file_entries),
        dir_count=dir_count,
        original_size=total_original_size,
        archive_size=archive_size,
        savings_percent=savings_percent,
        elapsed_seconds=elapsed,
        compressed_chunks=compressed_chunks,
        raw_chunks=raw_chunks,
        is_smaller=is_smaller,
        notice=notice,
    )


def _read_exact(fh, length: int, err_msg: str) -> bytes:
    """Baca tepat `length` byte atau lempar CorruptArchiveError jika terpotong."""
    data = fh.read(length)
    if len(data) != length:
        raise CorruptArchiveError(err_msg)
    return data


def _read_and_validate_header(fh) -> Tuple[str, int, int, dict]:
    """Baca dan validasi header tetap beserta metadata JSON dari stream arsip."""
    raw_header = fh.read(HEADER_STRUCT.size)
    if len(raw_header) < HEADER_STRUCT.size:
        raise CorruptArchiveError(
            "File arsip rusak atau terlalu pendek (header tidak lengkap)."
        )

    magic, version, algo_code, source_type, chunk_size, meta_len, expected_meta_sha = (
        HEADER_STRUCT.unpack(raw_header)
    )

    if magic != MAGIC:
        raise CorruptArchiveError(
            "File ini bukan arsip KecilinAja yang valid (penanda KRES tidak ditemukan)."
        )
    if version != FORMAT_VERSION:
        raise CorruptArchiveError(
            f"Versi format arsip ({version}) tidak didukung oleh aplikasi ini."
        )
    if algo_code not in CODE_TO_ALGO:
        raise CorruptArchiveError("Kode algoritma di dalam header arsip tidak dikenal.")
    if source_type not in (SOURCE_FILE, SOURCE_FOLDER):
        raise CorruptArchiveError("Tipe sumber di dalam header arsip tidak valid.")
    if chunk_size == 0 or meta_len == 0 or meta_len > 64 * 1024 * 1024:
        raise CorruptArchiveError("Ukuran chunk atau metadata di dalam header arsip tidak wajar.")

    meta_bytes = _read_exact(
        fh, meta_len, "File arsip rusak: bagian metadata terpotong."
    )
    if hashlib.sha256(meta_bytes).digest() != expected_meta_sha:
        raise CorruptArchiveError(
            "Header metadata arsip rusak (verifikasi SHA-256 metadata gagal)."
        )

    try:
        metadata = json.loads(meta_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CorruptArchiveError("Metadata arsip tidak dapat dibaca (JSON rusak).") from exc

    if not isinstance(metadata, dict) or "entries" not in metadata or "root_name" not in metadata:
        raise CorruptArchiveError("Struktur metadata arsip tidak lengkap.")

    _validate_single_name(metadata["root_name"], "root_name")

    entries = metadata["entries"]
    if not isinstance(entries, list):
        raise CorruptArchiveError("Daftar berkas di dalam metadata tidak valid.")

    for entry in entries:
        if not isinstance(entry, dict):
            raise CorruptArchiveError("Format entri berkas di metadata rusak.")
        rel_path = entry.get("path")
        _validate_relative_posix_path(rel_path)
        is_dir = entry.get("is_dir")
        if not isinstance(is_dir, bool):
            raise CorruptArchiveError("Penanda folder/berkas di metadata tidak valid.")
        if not is_dir:
            size = entry.get("size")
            sha_hex = entry.get("sha256")
            chunk_count = entry.get("chunk_count")
            if (
                not isinstance(size, int)
                or size < 0
                or not isinstance(chunk_count, int)
                or chunk_count < 0
                or not isinstance(sha_hex, str)
                or len(sha_hex) != 64
            ):
                raise CorruptArchiveError("Metadata ukuran atau SHA-256 berkas tidak valid.")

    return CODE_TO_ALGO[algo_code], source_type, chunk_size, metadata


def inspect_archive(archive_path: str | Path) -> dict:
    """Baca informasi header dan metadata arsip tanpa mengekstrak isinya."""
    src = Path(archive_path)
    if not src.exists() or not src.is_file():
        raise ArchiveError(f"File arsip tidak ditemukan: {src}")

    with src.open("rb") as fh:
        algo_id, source_type, chunk_size, metadata = _read_and_validate_header(fh)

    return {
        "algorithm": algo_id,
        "is_folder": source_type == SOURCE_FOLDER,
        "chunk_size": chunk_size,
        "root_name": metadata["root_name"],
        "total_original_size": metadata.get("total_original_size", 0),
        "entries": metadata["entries"],
    }


def _check_destination_conflicts(
    output_dir: Path,
    source_type: int,
    root_name: str,
    entries: List[dict],
) -> Optional[Path]:
    """Periksa apakah ada file atau folder tujuan yang sudah ada."""
    if source_type == SOURCE_FILE:
        target_file = _safe_resolve_under(output_dir, root_name)
        if target_file.exists():
            return target_file
        return None

    target_root = _safe_resolve_under(output_dir, root_name)
    if target_root.exists():
        # Jika sudah ada file bernama sama atau folder tujuan sudah ada
        if not target_root.is_dir():
            return target_root
        for entry in entries:
            rel_parts = _validate_relative_posix_path(entry["path"]).parts
            candidate = _safe_resolve_under(target_root, *rel_parts)
            if candidate.exists():
                return candidate
        return target_root
    return None


def decompress_from_archive(
    archive_path: str | Path,
    output_dir: str | Path,
    overwrite: bool = False,
    progress_callback: Optional[ProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
) -> ArchiveDecompressResult:
    """Dekompresi arsip (.kres/.rle/.huff) ke folder tujuan dengan verifikasi SHA-256."""
    start_time = time.perf_counter()
    src = Path(archive_path)
    dst_dir = Path(output_dir)

    if not src.exists() or not src.is_file():
        raise ArchiveError(f"File arsip tidak ditemukan: {src}")

    archive_size = src.stat().st_size

    with src.open("rb") as fh:
        algo_id, source_type, _chunk_size, metadata = _read_and_validate_header(fh)
        spec = get_algorithm(algo_id)

        root_name: str = metadata["root_name"]
        entries: List[dict] = metadata["entries"]
        total_original_size = int(metadata.get("total_original_size", 0))

        dst_dir.mkdir(parents=True, exist_ok=True)
        conflict = _check_destination_conflicts(dst_dir, source_type, root_name, entries)
        if conflict is not None and not overwrite:
            raise DestinationExistsError(
                f"Tujuan sudah ada ({conflict.name}). Konfirmasi penimpaan terlebih dahulu "
                "atau pilih folder tujuan lain."
            )

        total_progress = max(total_original_size, 1)
        restored_bytes = 0
        file_count = 0
        dir_count = 0

        if progress_callback:
            progress_callback(0, total_progress, f"Mengekstrak arsip ({spec.name})...")

        # Ekstrak ke direktori sementara di dst_dir agar kegagalan tidak meninggalkan file korup
        with tempfile.TemporaryDirectory(prefix=".kres_extract_", dir=str(dst_dir)) as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            stage_root = _safe_resolve_under(tmp_dir, root_name)

            if source_type == SOURCE_FOLDER:
                stage_root.mkdir(parents=True, exist_ok=True)

            for entry in entries:
                rel_parts = _validate_relative_posix_path(entry["path"]).parts
                if entry["is_dir"]:
                    dir_count += 1
                    dir_target = _safe_resolve_under(stage_root, *rel_parts)
                    dir_target.mkdir(parents=True, exist_ok=True)
                    continue

                file_count += 1
                expected_size = int(entry["size"])
                expected_sha = entry["sha256"]
                chunk_count = int(entry["chunk_count"])

                if source_type == SOURCE_FILE:
                    file_target = stage_root
                else:
                    file_target = _safe_resolve_under(stage_root, *rel_parts)

                file_target.parent.mkdir(parents=True, exist_ok=True)
                digest = hashlib.sha256()
                written_for_file = 0

                with file_target.open("wb") as out_fh:
                    for _ in range(chunk_count):
                        if cancel_event is not None and cancel_event.is_set():
                            raise ArchiveCancelledError("Proses dekompresi dibatalkan oleh pengguna.")
                        raw_ch_hdr = _read_exact(
                            fh,
                            CHUNK_HEADER_STRUCT.size,
                            f"File arsip rusak: header chunk untuk '{entry['path']}' terpotong.",
                        )
                        chunk_flag, stored_len = CHUNK_HEADER_STRUCT.unpack(raw_ch_hdr)
                        if chunk_flag not in (CHUNK_RAW, CHUNK_COMPRESSED):
                            raise CorruptArchiveError(
                                f"File arsip rusak: penanda chunk tidak valid ({chunk_flag})."
                            )

                        chunk_payload = _read_exact(
                            fh,
                            stored_len,
                            f"File arsip rusak: isi data '{entry['path']}' terpotong.",
                        )

                        if chunk_flag == CHUNK_RAW:
                            plain_chunk = chunk_payload
                        else:
                            try:
                                plain_chunk = spec.decompress(chunk_payload)
                            except ValueError as exc:
                                raise CorruptArchiveError(
                                    f"Gagal mendekode data '{entry['path']}': {exc}"
                                ) from exc

                        out_fh.write(plain_chunk)
                        digest.update(plain_chunk)
                        written_for_file += len(plain_chunk)
                        restored_bytes += len(plain_chunk)

                        if progress_callback:
                            progress_callback(
                                min(restored_bytes, total_progress),
                                total_progress,
                                f"Mengekstrak: {entry['path']}",
                            )
                        if progress_callback is not None or cancel_event is not None:
                            time.sleep(0.001)

                if written_for_file != expected_size:
                    raise CorruptArchiveError(
                        f"Ukuran berkas '{entry['path']}' tidak sesuai header "
                        f"(diharapkan {expected_size} byte, didapat {written_for_file} byte)."
                    )

                actual_sha = digest.hexdigest()
                if actual_sha != expected_sha:
                    raise CorruptArchiveError(
                        f"Verifikasi SHA-256 gagal untuk '{entry['path']}'. File arsip mungkin rusak atau telah diubah."
                    )

            # Pastikan tidak ada sisa byte korup di akhir arsip
            trailing = fh.read(1)
            if trailing:
                raise CorruptArchiveError(
                    "File arsip mengandung data tambahan tak dikenal di akhir berkas."
                )

            # Pindahkan hasil ekstraksi yang sudah terverifikasi ke tujuan akhir
            final_target = _safe_resolve_under(dst_dir, root_name)
            if final_target.exists():
                if not overwrite:
                    raise DestinationExistsError(
                        f"Tujuan sudah ada ({final_target.name})."
                    )
                if source_type == SOURCE_FILE:
                    if final_target.is_dir():
                        shutil.rmtree(final_target)
                    else:
                        final_target.unlink()
                else:
                    if final_target.is_file():
                        final_target.unlink()

            if source_type == SOURCE_FILE:
                shutil.move(str(stage_root), str(final_target))
            else:
                shutil.copytree(stage_root, final_target, dirs_exist_ok=True)

    if progress_callback:
        progress_callback(total_progress, total_progress, "Dekompresi selesai.")

    elapsed = time.perf_counter() - start_time
    return ArchiveDecompressResult(
        algorithm=spec.id,
        archive_path=src,
        output_path=final_target,
        is_folder=(source_type == SOURCE_FOLDER),
        file_count=file_count,
        dir_count=dir_count,
        archive_size=archive_size,
        restored_size=restored_bytes,
        elapsed_seconds=elapsed,
    )


def compare_algorithms(
    input_path: str | Path,
    progress_callback: Optional[ProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
) -> List[ArchiveCompressResult]:
    """Jalankan proses kompresi arsip sebenarnya untuk RLE, Huffman, dan LZ77."""
    src = Path(input_path)
    results: List[ArchiveCompressResult] = []
    total_algos = len(ALGORITHM_ORDER)

    with tempfile.TemporaryDirectory(prefix="kres_cmp_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        for idx, algo_id in enumerate(ALGORITHM_ORDER):
            if cancel_event is not None and cancel_event.is_set():
                raise ArchiveCancelledError("Perbandingan algoritma dibatalkan oleh pengguna.")
            spec = get_algorithm(algo_id)
            out_file = tmp_dir / f"{src.name}{spec.extension}"

            def _sub_progress(done: int, total: int, msg: str, step: int = idx) -> None:
                if progress_callback:
                    overall_total = total_algos * 100
                    frac = (done / total) if total > 0 else 1.0
                    overall_done = int(step * 100 + frac * 100)
                    progress_callback(overall_done, overall_total, msg)

            res = compress_to_archive(
                src,
                out_file,
                algo_id,
                progress_callback=_sub_progress,
                cancel_event=cancel_event,
            )
            results.append(res)

    return results
