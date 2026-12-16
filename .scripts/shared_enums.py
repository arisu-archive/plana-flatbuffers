"""Normalize shared FlatData enums referenced by Excel schemas and emit legacy aliases."""

from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Dict, List, Optional, Sequence, Set, Tuple


_SOURCE_ENUM_PREFIX = "// arona-unflatd: source-enum "
_SOURCE_ENUM_ANY = "// arona-unflatd: source-enum"
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_DOTTED_IDENT_RE = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$"
)
_MARKER_LINE_RE = re.compile(
    r"^// arona-unflatd: source-enum ([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)$"
)
_SINGLE_ENUM_RE = re.compile(
    r"^\s*namespace\s+([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\s*;\s*"
    r"enum\s+([A-Za-z_][A-Za-z0-9_]*)\s*:\s*([A-Za-z_][A-Za-z0-9_]*)\s*\{(.*)\}\s*$",
    re.DOTALL,
)
_ENUM_MEMBER_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(-?\d+)\s*,?\s*$")
_INCLUDE_LINE_RE = re.compile(r'^include "([^"]+)";(\r?\n)?$')
_BLOCK_START_RE = re.compile(r"^\s*(table|struct|enum|union)\s+[A-Za-z_][A-Za-z0-9_]*\b")
_FIELD_LINE_RE = re.compile(
    r"^(?P<prefix>[ \t]*[A-Za-z_][A-Za-z0-9_]*[ \t]*:[ \t]*\[?)"
    r"(?P<type>[A-Za-z_][A-Za-z0-9_.]*)"
    r"(?P<suffix>\]?(?:[ \t]*=[ \t]*[^;(\r\n]+)?(?:[ \t]*\([^)\r\n]*\))?[ \t]*;.*)$"
)
_VALID_ENUM_BASE_TYPES = frozenset(
    {
        "byte",
        "ubyte",
        "short",
        "ushort",
        "int",
        "uint",
        "long",
        "ulong",
        "int8",
        "uint8",
        "int16",
        "uint16",
        "int32",
        "uint32",
        "int64",
        "uint64",
    }
)


class SharedEnumError(Exception):
    """Raised when schema inputs or generated targets violate shared-enum invariants."""


@dataclass(frozen=True)
class EnumSpec:
    name: str
    namespace: str
    base_type: str
    members: Tuple[Tuple[str, int], ...]
    source_marker: Optional[str]


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
        raise


def _relative_canonical_prefix(flatdata_dir: Path, excel_dir: Path) -> str:
    rel = os.path.relpath(flatdata_dir.resolve(), excel_dir.resolve())
    return Path(rel).as_posix().rstrip("/")


def _check_markers(path: Path, lines: Sequence[str]) -> Optional[str]:
    marker: Optional[str] = None
    for index, raw_line in enumerate(lines):
        stripped = raw_line.rstrip("\r\n")
        if _SOURCE_ENUM_ANY not in stripped:
            continue
        if index != 0:
            raise SharedEnumError(
                f"{path}: malformed source-enum marker on line {index + 1} (must be line 1)"
            )
        match = _MARKER_LINE_RE.match(stripped)
        if match is None:
            raise SharedEnumError(f"{path}: malformed source-enum marker on line 1")
        marker = match.group(1)
    return marker


def _parse_single_enum(
    path: Path,
    text: str,
    expected_namespace: str,
    allow_marker: bool,
) -> EnumSpec:
    lines = text.splitlines(keepends=True)
    marker = _check_markers(path, lines)
    if marker is not None and not allow_marker:
        raise SharedEnumError(
            f"{path}: unexpected source-enum marker in canonical namespace {expected_namespace}"
        )

    body_text = "".join(lines[1:]) if marker is not None else text
    match = _SINGLE_ENUM_RE.match(body_text)
    if match is None:
        raise SharedEnumError(
            f"{path}: expected a single enum schema in namespace {expected_namespace}"
        )

    namespace, enum_name, base_type, members_block = match.groups()
    if namespace != expected_namespace:
        raise SharedEnumError(
            f"{path}: namespace mismatch (got {namespace!r}, expected {expected_namespace!r})"
        )
    if enum_name != path.stem:
        raise SharedEnumError(
            f"{path}: enum name {enum_name!r} does not match file name {path.stem!r}"
        )
    if base_type not in _VALID_ENUM_BASE_TYPES:
        raise SharedEnumError(f"{path}: unsupported enum underlying type {base_type!r}")

    members: List[Tuple[str, int]] = []
    seen_names: Set[str] = set()
    for raw_member in members_block.splitlines():
        stripped = raw_member.strip()
        if not stripped or stripped.startswith("//"):
            continue
        member_match = _ENUM_MEMBER_RE.match(raw_member)
        if member_match is None:
            raise SharedEnumError(f"{path}: malformed enum member line: {raw_member!r}")
        member_name = member_match.group(1)
        member_value = int(member_match.group(2))
        if member_name in seen_names:
            raise SharedEnumError(f"{path}: duplicate enum member {member_name!r}")
        seen_names.add(member_name)
        members.append((member_name, member_value))

    if not members:
        raise SharedEnumError(f"{path}: enum {enum_name!r} has no members")

    return EnumSpec(
        name=enum_name,
        namespace=namespace,
        base_type=base_type,
        members=tuple(members),
        source_marker=marker,
    )


def _load_canonical_enum(
    flatdata_dir: Path,
    name: str,
    canonical_namespace: str,
    cache: Dict[str, EnumSpec],
) -> EnumSpec:
    if name in cache:
        return cache[name]
    canonical_path = flatdata_dir / f"{name}.fbs"
    if not canonical_path.is_file():
        raise SharedEnumError(
            f"missing canonical {canonical_namespace} enum schema: {canonical_path}"
        )
    text = canonical_path.read_text(encoding="utf-8")
    spec = _parse_single_enum(
        canonical_path, text, expected_namespace=canonical_namespace, allow_marker=False
    )
    cache[name] = spec
    return spec


def _rewrite_table_fields(
    path: Path,
    lines: Sequence[str],
    canonical_namespace: str,
    rewritten_shared: Set[str],
    existing_shared: Set[str],
    all_marked_shared: Set[str],
    to_flat_view: bool,
) -> List[str]:
    result: List[str] = []
    depth = 0
    block_kind: Optional[str] = None
    all_file_shared = rewritten_shared | existing_shared

    for raw_line in lines:
        line_ending = "\r\n" if raw_line.endswith("\r\n") else ("\n" if raw_line.endswith("\n") else "")
        content = raw_line[: len(raw_line) - len(line_ending)] if line_ending else raw_line

        if depth == 0:
            block_match = _BLOCK_START_RE.match(content)
            if block_match is not None:
                block_kind = block_match.group(1)

        updated_content = content
        if depth == 1 and block_kind in {"table", "struct"}:
            stripped = content.strip()
            if stripped and not stripped.startswith("//") and stripped != "}":
                field_match = _FIELD_LINE_RE.match(content)
                if field_match is not None:
                    raw_type = field_match.group("type")
                    new_type = raw_type
                    if to_flat_view:
                        if "." in raw_type:
                            ns_part, type_name = raw_type.rsplit(".", 1)
                            if ns_part != canonical_namespace or type_name not in existing_shared:
                                raise SharedEnumError(
                                    f"{path}: unexpected qualified field type {raw_type!r}"
                                )
                            new_type = type_name
                        elif raw_type in existing_shared:
                            raise SharedEnumError(
                                f"{path}: unqualified field type {raw_type!r} with cross-namespace include"
                            )
                    else:
                        if "." not in raw_type:
                            if raw_type in rewritten_shared:
                                new_type = f"{canonical_namespace}.{raw_type}"
                            elif raw_type in existing_shared:
                                raise SharedEnumError(
                                    f"{path}: unqualified reference {raw_type!r} with cross-namespace include; "
                                    f"expected {canonical_namespace}.{raw_type}"
                                )
                            elif raw_type in all_marked_shared:
                                raise SharedEnumError(
                                    f"{path}: unimported reference to shared enum {raw_type!r}"
                                )
                        else:
                            ns_part, type_name = raw_type.rsplit(".", 1)
                            if ns_part != canonical_namespace:
                                raise SharedEnumError(
                                    f"{path}: unsupported cross-namespace field type {raw_type!r}"
                                )
                            if type_name not in all_file_shared:
                                raise SharedEnumError(
                                    f"{path}: unimported qualified enum reference {raw_type!r}"
                                )
                    updated_content = (
                        field_match.group("prefix") + new_type + field_match.group("suffix")
                    )

        code_part = content.split("//", 1)[0]
        depth += code_part.count("{") - code_part.count("}")
        if depth < 0:
            raise SharedEnumError(f"{path}: unbalanced braces")
        if depth == 0 and "}" in code_part:
            block_kind = None

        result.append(updated_content + line_ending)

    if depth != 0:
        raise SharedEnumError(f"{path}: unbalanced braces at end of file")
    return result


def _parse_and_rewrite_excel_file(
    path: Path,
    text: str,
    flatdata_dir: Path,
    rel_prefix: str,
    canonical_namespace: str,
    excel_owned_names: Set[str],
    marked_shared: Set[str],
    canonical_cache: Dict[str, EnumSpec],
    to_flat_view: bool,
) -> Tuple[str, Set[str]]:
    lines = text.splitlines(keepends=True)
    _check_markers(path, lines)

    rewritten_shared: Set[str] = set()
    existing_shared: Set[str] = set()
    seen_targets: Set[str] = set()
    updated_lines: List[str] = []

    for raw_line in lines:
        stripped = raw_line.strip()
        if stripped.startswith("include ") or stripped == "include":
            match = _INCLUDE_LINE_RE.match(raw_line)
            if match is None:
                raise SharedEnumError(f"{path}: malformed include line: {raw_line!r}")
            target = match.group(1)
            line_ending = match.group(2) or ""
            if target in seen_targets:
                raise SharedEnumError(f"{path}: duplicate include {target!r}")
            seen_targets.add(target)

            if target.endswith(".fbs") and "/" not in target and ".." not in target:
                stem = target[:-4]
                if not _IDENTIFIER_RE.match(stem):
                    raise SharedEnumError(f"{path}: invalid include name {target!r}")
                if stem in marked_shared:
                    if to_flat_view:
                        raise SharedEnumError(
                            f"{path}: unnormalized marked enum include {target!r}"
                        )
                    rewritten_shared.add(stem)
                    updated_lines.append(f'include "{rel_prefix}/{stem}.fbs";{line_ending}')
                else:
                    if stem not in excel_owned_names:
                        raise SharedEnumError(f"{path}: unresolved local include {target!r}")
                    updated_lines.append(raw_line)
            elif target.startswith(rel_prefix + "/"):
                rest = target[len(rel_prefix) + 1 :]
                if not rest.endswith(".fbs") or "/" in rest or ".." in rest:
                    raise SharedEnumError(f"{path}: invalid cross-namespace include {target!r}")
                stem = rest[:-4]
                if not _IDENTIFIER_RE.match(stem):
                    raise SharedEnumError(f"{path}: invalid cross-namespace include {target!r}")
                if stem in excel_owned_names:
                    raise SharedEnumError(
                        f"{path}: collision between local Excel schema {stem}.fbs "
                        f"and shared {canonical_namespace} import {target!r}"
                    )
                _load_canonical_enum(flatdata_dir, stem, canonical_namespace, canonical_cache)
                existing_shared.add(stem)
                if to_flat_view:
                    updated_lines.append(f'include "{stem}.fbs";{line_ending}')
                else:
                    updated_lines.append(raw_line)
            else:
                raise SharedEnumError(
                    f"{path}: invalid include path {target!r} (outside {rel_prefix}/)"
                )
        else:
            updated_lines.append(raw_line)

    overlap = rewritten_shared & existing_shared
    if overlap:
        raise SharedEnumError(
            f"{path}: duplicate local and cross-namespace includes for {sorted(overlap)}"
        )

    final_lines = _rewrite_table_fields(
        path=path,
        lines=updated_lines,
        canonical_namespace=canonical_namespace,
        rewritten_shared=rewritten_shared,
        existing_shared=existing_shared,
        all_marked_shared=marked_shared,
        to_flat_view=to_flat_view,
    )
    return "".join(final_lines), (rewritten_shared | existing_shared)


def _validate_directories(flatdata_dir: Path, excel_dir: Path) -> None:
    if not flatdata_dir.is_dir():
        raise SharedEnumError(f"flatdata schema directory not found: {flatdata_dir}")
    if not excel_dir.is_dir():
        raise SharedEnumError(f"excel schema directory not found: {excel_dir}")


def _validate_flatdata_has_no_markers(flatdata_dir: Path) -> None:
    for path in sorted(flatdata_dir.glob("*.fbs")):
        text = path.read_text(encoding="utf-8")
        marker = _check_markers(path, text.splitlines(keepends=True))
        if marker is not None:
            raise SharedEnumError(
                f"{path}: unexpected source-enum marker {marker!r} in canonical directory"
            )


def normalize_schemas(
    flatdata_dir: Path,
    excel_dir: Path,
    canonical_namespace: str = "FlatData",
    excel_namespace: str = "MX.Data.Excel",
) -> Set[str]:
    _validate_directories(flatdata_dir, excel_dir)
    _validate_flatdata_has_no_markers(flatdata_dir)

    rel_prefix = _relative_canonical_prefix(flatdata_dir, excel_dir)
    excel_files = sorted(excel_dir.glob("*.fbs"))
    if not excel_files:
        raise SharedEnumError(f"no .fbs files found in {excel_dir}")

    marked_paths: Dict[str, Path] = {}
    unmarked_paths: List[Path] = []
    canonical_cache: Dict[str, EnumSpec] = {}

    for path in excel_files:
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines(keepends=True)
        marker = _check_markers(path, lines)
        if marker is None:
            unmarked_paths.append(path)
            continue

        expected_marker = f"{canonical_namespace}.{path.stem}"
        if marker != expected_marker:
            raise SharedEnumError(
                f"{path}: source-enum marker {marker!r} does not match expected {expected_marker!r}"
            )
        local_spec = _parse_single_enum(
            path, text, expected_namespace=excel_namespace, allow_marker=True
        )
        canonical_spec = _load_canonical_enum(
            flatdata_dir, path.stem, canonical_namespace, canonical_cache
        )
        if local_spec.base_type != canonical_spec.base_type:
            raise SharedEnumError(
                f"{path}: conflicting canonical enum base type for {path.stem}: "
                f"{local_spec.base_type!r} != {canonical_spec.base_type!r}"
            )
        if local_spec.members != canonical_spec.members:
            raise SharedEnumError(
                f"{path}: conflicting canonical enum values for {path.stem}"
            )
        marked_paths[path.stem] = path

    marked_shared = set(marked_paths.keys())
    excel_owned_names = {p.stem for p in unmarked_paths}

    pending_writes: Dict[Path, bytes] = {}
    referenced_shared: Set[str] = set()

    for path in unmarked_paths:
        original_text = path.read_text(encoding="utf-8")
        rewritten_text, file_shared = _parse_and_rewrite_excel_file(
            path=path,
            text=original_text,
            flatdata_dir=flatdata_dir,
            rel_prefix=rel_prefix,
            canonical_namespace=canonical_namespace,
            excel_owned_names=excel_owned_names,
            marked_shared=marked_shared,
            canonical_cache=canonical_cache,
            to_flat_view=False,
        )
        referenced_shared.update(file_shared)
        if rewritten_text != original_text:
            pending_writes[path] = rewritten_text.encode("utf-8")

    # All validation passed; commit file updates and remove duplicate marked enums.
    for path, content in pending_writes.items():
        _atomic_write(path, content)
    for path in marked_paths.values():
        path.unlink()

    return referenced_shared


def discover_normalized_shared_enums(
    flatdata_dir: Path,
    excel_dir: Path,
    canonical_namespace: str = "FlatData",
    excel_namespace: str = "MX.Data.Excel",
) -> Dict[str, EnumSpec]:
    _validate_directories(flatdata_dir, excel_dir)
    _validate_flatdata_has_no_markers(flatdata_dir)

    rel_prefix = _relative_canonical_prefix(flatdata_dir, excel_dir)
    excel_files = sorted(excel_dir.glob("*.fbs"))
    if not excel_files:
        raise SharedEnumError(f"no .fbs files found in {excel_dir}")

    excel_owned_names = {p.stem for p in excel_files}
    canonical_cache: Dict[str, EnumSpec] = {}
    referenced: Set[str] = set()

    for path in excel_files:
        text = path.read_text(encoding="utf-8")
        marker = _check_markers(path, text.splitlines(keepends=True))
        if marker is not None:
            raise SharedEnumError(
                f"{path}: unnormalized source-enum marker {marker!r}; run normalize first"
            )
        _, file_shared = _parse_and_rewrite_excel_file(
            path=path,
            text=text,
            flatdata_dir=flatdata_dir,
            rel_prefix=rel_prefix,
            canonical_namespace=canonical_namespace,
            excel_owned_names=excel_owned_names,
            marked_shared=set(),
            canonical_cache=canonical_cache,
            to_flat_view=False,
        )
        referenced.update(file_shared)

    return {name: canonical_cache[name] for name in sorted(referenced)}


def stage_flat_view(
    flatdata_dir: Path,
    excel_dir: Path,
    output_dir: Path,
    canonical_namespace: str = "FlatData",
    excel_namespace: str = "MX.Data.Excel",
) -> Set[str]:
    _validate_directories(flatdata_dir, excel_dir)
    _validate_flatdata_has_no_markers(flatdata_dir)

    rel_prefix = _relative_canonical_prefix(flatdata_dir, excel_dir)
    excel_files = sorted(excel_dir.glob("*.fbs"))
    if not excel_files:
        raise SharedEnumError(f"no .fbs files found in {excel_dir}")

    excel_owned_names = {p.stem for p in excel_files}
    canonical_cache: Dict[str, EnumSpec] = {}
    staged_files: Dict[Path, bytes] = {}
    referenced: Set[str] = set()

    for path in excel_files:
        text = path.read_text(encoding="utf-8")
        marker = _check_markers(path, text.splitlines(keepends=True))
        if marker is not None:
            raise SharedEnumError(
                f"{path}: unnormalized source-enum marker {marker!r}; run normalize first"
            )
        flat_text, file_shared = _parse_and_rewrite_excel_file(
            path=path,
            text=text,
            flatdata_dir=flatdata_dir,
            rel_prefix=rel_prefix,
            canonical_namespace=canonical_namespace,
            excel_owned_names=excel_owned_names,
            marked_shared=set(),
            canonical_cache=canonical_cache,
            to_flat_view=True,
        )
        referenced.update(file_shared)
        staged_files[output_dir / path.name] = flat_text.encode("utf-8")

    ns_pattern = re.compile(
        r"^namespace\s+" + re.escape(canonical_namespace) + r"\s*;",
        re.MULTILINE,
    )
    for name in sorted(referenced):
        canonical_text = (flatdata_dir / f"{name}.fbs").read_text(encoding="utf-8")
        rewritten_enum, count = ns_pattern.subn(
            f"namespace {excel_namespace};", canonical_text, count=1
        )
        if count != 1:
            raise SharedEnumError(
                f"failed rewriting namespace in canonical enum {name}.fbs for flat view"
            )
        staged_files[output_dir / f"{name}.fbs"] = rewritten_enum.encode("utf-8")

    output_dir.mkdir(parents=True, exist_ok=True)
    for dest, content in staged_files.items():
        _atomic_write(dest, content)

    return referenced


def _extract_canonical_go_constants(go_path: Path, spec: EnumSpec) -> List[str]:
    if not go_path.is_file():
        raise SharedEnumError(f"missing canonical Go enum file: {go_path}")
    go_text = go_path.read_text(encoding="utf-8")
    const_pattern = re.compile(
        r"^\s*(" + re.escape(spec.name) + r"[A-Za-z0-9_]+)\s+"
        + re.escape(spec.name)
        + r"\s*=\s*(-?\d+)\s*$",
        re.MULTILINE,
    )
    matches = const_pattern.findall(go_text)
    if len(matches) != len(spec.members):
        raise SharedEnumError(
            f"{go_path}: expected {len(spec.members)} constants for {spec.name}, found {len(matches)}"
        )
    expected_values = [val for _, val in spec.members]
    actual_values = [int(val) for _, val in matches]
    if actual_values != expected_values:
        raise SharedEnumError(
            f"{go_path}: canonical Go enum constant values do not match {spec.name}.fbs"
        )
    if f"var EnumNames{spec.name} =" not in go_text:
        raise SharedEnumError(f"{go_path}: missing EnumNames{spec.name}")
    if f"var EnumValues{spec.name} =" not in go_text:
        raise SharedEnumError(f"{go_path}: missing EnumValues{spec.name}")
    return [const_name for const_name, _ in matches]


def _render_go_alias(
    spec: EnumSpec,
    const_names: Sequence[str],
    go_excel_package: str,
    go_flatdata_package: str,
    go_flatdata_import: str,
) -> str:
    import_line = (
        f'import "{go_flatdata_import}"'
        if go_flatdata_import.rstrip("/").endswith("/" + go_flatdata_package)
        else f'import {go_flatdata_package} "{go_flatdata_import}"'
    )
    max_len = max(len(c) for c in const_names)
    const_lines = []
    for const_name in const_names:
        padding = " " * (max_len - len(const_name)) if len(const_names) > 1 else ""
        const_lines.append(
            f"\t{const_name}{padding} {spec.name} = {go_flatdata_package}.{const_name}"
        )
    lines = [
        "// Code generated by shared_enums.py. DO NOT EDIT.",
        "",
        f"package {go_excel_package}",
        "",
        import_line,
        "",
        f"type {spec.name} = {go_flatdata_package}.{spec.name}",
        "",
        "const (",
        *const_lines,
        ")",
        "",
        f"var EnumNames{spec.name} = {go_flatdata_package}.EnumNames{spec.name}",
        "",
        f"var EnumValues{spec.name} = {go_flatdata_package}.EnumValues{spec.name}",
        "",
    ]
    return "\n".join(lines)


def _validate_canonical_python_enum(py_path: Path, spec: EnumSpec) -> None:
    if not py_path.is_file():
        raise SharedEnumError(f"missing canonical Python enum file: {py_path}")
    source = py_path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=str(py_path))
    except SyntaxError as exc:
        raise SharedEnumError(f"{py_path}: invalid Python syntax: {exc}") from exc
    if not any(
        isinstance(node, ast.ClassDef) and node.name == spec.name for node in tree.body
    ):
        raise SharedEnumError(f"{py_path}: missing enum class {spec.name}")


def _render_python_alias(spec: EnumSpec, canonical_namespace: str) -> str:
    return (
        "# automatically generated by shared_enums.py, do not modify\n"
        "\n"
        f"from {canonical_namespace}.{spec.name} import {spec.name}\n"
        "\n"
        f'__all__ = ["{spec.name}"]\n'
    )


def emit_aliases(
    flatdata_dir: Path,
    excel_dir: Path,
    go_flatdata_dir: Path,
    go_excel_dir: Path,
    go_module: str,
    python_flatdata_dir: Path,
    python_excel_dir: Path,
    canonical_namespace: str = "FlatData",
    excel_namespace: str = "MX.Data.Excel",
    go_flatdata_package: str = "flatdata",
    go_excel_package: str = "excel",
) -> Set[str]:
    shared_specs = discover_normalized_shared_enums(
        flatdata_dir=flatdata_dir,
        excel_dir=excel_dir,
        canonical_namespace=canonical_namespace,
        excel_namespace=excel_namespace,
    )
    go_flatdata_import = f"{go_module.rstrip('/')}/{go_flatdata_package}"

    pending_writes: Dict[Path, bytes] = {}
    for name, spec in shared_specs.items():
        const_names = _extract_canonical_go_constants(go_flatdata_dir / f"{name}.go", spec)
        go_source = _render_go_alias(
            spec=spec,
            const_names=const_names,
            go_excel_package=go_excel_package,
            go_flatdata_package=go_flatdata_package,
            go_flatdata_import=go_flatdata_import,
        )
        pending_writes[go_excel_dir / f"{name}.go"] = go_source.encode("utf-8")

        _validate_canonical_python_enum(python_flatdata_dir / f"{name}.py", spec)
        py_source = _render_python_alias(spec, canonical_namespace)
        compile(py_source, str(python_excel_dir / f"{name}.py"), "exec")
        pending_writes[python_excel_dir / f"{name}.py"] = py_source.encode("utf-8")

    for dest, content in pending_writes.items():
        if not dest.exists() or dest.read_bytes() != content:
            _atomic_write(dest, content)

    return set(shared_specs.keys())


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Manage shared FlatData enums referenced by Excel schemas."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--flatdata-schema", type=Path, required=True)
        p.add_argument("--excel-schema", type=Path, required=True)
        p.add_argument("--canonical-namespace", default="FlatData")
        p.add_argument("--excel-namespace", default="MX.Data.Excel")

    p_norm = sub.add_parser("normalize", help="Normalize marked foreign enum schemas.")
    add_common(p_norm)

    p_stage = sub.add_parser(
        "stage-flat-view",
        help="Create a temporary flat-namespace schema view for tools that require one.",
    )
    add_common(p_stage)
    p_stage.add_argument("--output", type=Path, required=True)

    p_alias = sub.add_parser(
        "emit-aliases",
        help="Generate Go forwarding aliases and Python re-export modules for shared enums.",
    )
    add_common(p_alias)
    p_alias.add_argument("--go-flatdata-dir", type=Path, required=True)
    p_alias.add_argument("--go-excel-dir", type=Path, required=True)
    p_alias.add_argument("--go-module", required=True)
    p_alias.add_argument("--go-flatdata-package", default="flatdata")
    p_alias.add_argument("--go-excel-package", default="excel")
    p_alias.add_argument("--python-flatdata-dir", type=Path, required=True)
    p_alias.add_argument("--python-excel-dir", type=Path, required=True)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "normalize":
            normalize_schemas(
                flatdata_dir=args.flatdata_schema,
                excel_dir=args.excel_schema,
                canonical_namespace=args.canonical_namespace,
                excel_namespace=args.excel_namespace,
            )
        elif args.command == "stage-flat-view":
            stage_flat_view(
                flatdata_dir=args.flatdata_schema,
                excel_dir=args.excel_schema,
                output_dir=args.output,
                canonical_namespace=args.canonical_namespace,
                excel_namespace=args.excel_namespace,
            )
        elif args.command == "emit-aliases":
            emit_aliases(
                flatdata_dir=args.flatdata_schema,
                excel_dir=args.excel_schema,
                go_flatdata_dir=args.go_flatdata_dir,
                go_excel_dir=args.go_excel_dir,
                go_module=args.go_module,
                python_flatdata_dir=args.python_flatdata_dir,
                python_excel_dir=args.python_excel_dir,
                canonical_namespace=args.canonical_namespace,
                excel_namespace=args.excel_namespace,
                go_flatdata_package=args.go_flatdata_package,
                go_excel_package=args.go_excel_package,
            )
    except (OSError, SharedEnumError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
