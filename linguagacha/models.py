from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class ResultFile:
    id: str
    kind: str
    filename: str
    content_type: str
    size_bytes: int
    url: str


@dataclass(frozen=True)
class JobInfo:
    job_id: str
    status: str
    phase: str | None
    progress: dict[str, object] | None
    created_at: str | None
    started_at: str | None
    finished_at: str | None
    error: dict[str, object] | None
    files: tuple[ResultFile, ...]

    @property
    def terminal(self) -> bool:
        return self.status in {"succeeded", "failed", "canceled"}

    @classmethod
    def from_api(cls, payload: Mapping[str, object]) -> JobInfo:
        result = payload.get("result")
        files: list[ResultFile] = []
        if isinstance(result, Mapping):
            raw_files = result.get("files")
            if isinstance(raw_files, list):
                for raw in raw_files:
                    if not isinstance(raw, Mapping):
                        continue
                    files.append(
                        ResultFile(
                            id=str(raw.get("id") or ""),
                            kind=str(raw.get("kind") or ""),
                            filename=str(raw.get("filename") or ""),
                            content_type=str(raw.get("content_type") or ""),
                            size_bytes=_int(raw.get("size_bytes")),
                            url=str(raw.get("url") or ""),
                        )
                    )
        return cls(
            job_id=str(payload.get("job_id") or ""),
            status=str(payload.get("status") or ""),
            phase=_opt_str(payload.get("phase")),
            progress=_opt_dict(payload.get("progress")),
            created_at=_opt_str(payload.get("created_at")),
            started_at=_opt_str(payload.get("started_at")),
            finished_at=_opt_str(payload.get("finished_at")),
            error=_opt_dict(payload.get("error")),
            files=tuple(files),
        )


def _opt_str(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _opt_dict(value: object) -> dict[str, object] | None:
    if isinstance(value, Mapping):
        return dict(value)
    return None


def _int(value: object) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0
