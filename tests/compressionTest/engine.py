"""Independent, timed implementation of docs/ALGO.md. Standard library only."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".heif", ".heic", ".jxl", ".tif", ".tiff", ".bmp"}


def digest_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def region_count(width: int, height: int) -> int:
    pixels = width * height
    for bound, count in [(1_000_000, 1), (3_000_000, 2), (6_000_000, 4), (9_000_000, 6)]:
        if pixels <= bound:
            return count
    # round-half-up(0.5 + megapixels ** .83), not Python's bankers' round.
    return math.floor(1 + (pixels / 1_000_000) ** .83)


def blocks(width: int, height: int, count: int) -> list[tuple[int, int, int, int]]:
    """x,y,w,h: exact 2/4/6 grids, equal-area recursive splits otherwise."""
    if count == 1:
        return [(0, 0, width, height)]
    if count in (2, 4, 6):
        major, minor = {2: (2, 1), 4: (2, 2), 6: (3, 2)}[count]
        nx, ny = (major, minor) if width >= height else (minor, major)
        return [(x * width // nx, y * height // ny,
                 (x + 1) * width // nx - x * width // nx,
                 (y + 1) * height // ny - y * height // ny)
                for y in range(ny) for x in range(nx)]

    def split(x: int, y: int, w: int, h: int, n: int) -> list[tuple[int, int, int, int]]:
        if n == 1:
            return [(x, y, w, h)]
        a = n // 2
        if w >= h:
            cut = max(1, min(w - 1, round(w * a / n)))
            return split(x, y, cut, h, a) + split(x + cut, y, w - cut, h, n - a)
        cut = max(1, min(h - 1, round(h * a / n)))
        return split(x, y, w, cut, a) + split(x, y + cut, w, h - cut, n - a)

    return split(0, 0, width, height, count)


def crop_boxes(width: int, height: int, count: int) -> list[tuple[int, int, int, int]]:
    if count == 1:
        return [(0, 0, width, height)]
    result = []
    for x, y, w, h in blocks(width, height, count):
        cw, ch = min(384, w), min(384, h)
        result.append((x + (w - cw) // 2, y + (h - ch) // 2, cw, ch))
    return result


@dataclass(frozen=True)
class Settings:
    codec: str
    mode: str
    initial: float
    step: float
    max_attempts: int
    budget_seconds: float
    avif_chroma: str
    whole_threshold: float
    region_threshold: float
    final_region_threshold: float
    min_gain_ratio: float
    min_gain_bytes: int
    region_budget_fraction: float
    jxl_min: float
    jxl_max: float
    jxl_tolerance: float
    jxl_effort: int
    avif_speed: int
    heif_preset: str
    threads: int
    process_timeout_seconds: float

    def validate(self) -> None:
        if self.codec not in ("jxl", "avif", "heif"):
            raise ValueError(f"Unknown codec: {self.codec}")
        if not (0 < self.jxl_min < self.jxl_max <= 25):
            raise ValueError("Invalid JXL bounds")
        low, high = (self.jxl_min, self.jxl_max) if self.codec == "jxl" else (1, 99 if self.codec == "avif" else 100)
        if not low <= self.initial <= high or (self.codec != "jxl" and int(self.initial) != self.initial):
            raise ValueError(f"Invalid initial value for {self.codec}: {self.initial}")
        if self.step <= (1 if self.codec == "jxl" else 0) or (self.codec != "jxl" and int(self.step) != self.step):
            raise ValueError("JXL step must be >1; AVIF/HEIF steps must be positive integers")
        if self.max_attempts < 1 or int(self.max_attempts) != self.max_attempts or self.budget_seconds <= 0:
            raise ValueError("Attempts and budget must be positive")
        if not 0 < self.region_budget_fraction < 1 or not 0 < self.jxl_tolerance < 1:
            raise ValueError("Invalid budget fraction / convergence tolerance")
        if not 1 <= self.threads or not 1 <= self.jxl_effort <= 10 or not 0 <= self.avif_speed <= 10:
            raise ValueError("Invalid effort, speed or thread count")
        if self.process_timeout_seconds <= 0 or self.avif_chroma not in ("444", "422", "420"):
            raise ValueError("Invalid process timeout or chroma")
        if not 0 <= self.min_gain_ratio < 1 or self.min_gain_bytes < 0:
            raise ValueError("Invalid gain thresholds")
        if not all(math.isfinite(float(v)) for v in asdict(self).values() if isinstance(v, (int, float))):
            raise ValueError("Settings must be finite")


class Optimizer:
    """Keep the best passing/failing bounds, including after several bisections."""
    def __init__(self, settings: Settings):
        self.settings = settings
        self.ok: float | None = None
        self.ko: float | None = None

    def observe(self, value: float, passed: bool) -> tuple[float | None, str | None]:
        s = self.settings
        if s.codec == "jxl":
            if passed:
                self.ok = value if self.ok is None else max(self.ok, value)
            else:
                self.ko = value if self.ko is None else min(self.ko, value)
            if self.ok is not None and self.ko is not None:
                if self.ok >= self.ko:
                    return None, "non_monotonic_quality"
                following = math.sqrt(self.ok * self.ko)
            else:
                following = min(s.jxl_max, value * s.step) if passed else max(s.jxl_min, value / s.step)
            if abs(1 - following / value) <= s.jxl_tolerance:
                return None, "converged" if self.ok is not None else "parameter_limit"
        else:
            if passed:
                self.ok = value if self.ok is None else min(self.ok, value)
            else:
                self.ko = value if self.ko is None else max(self.ko, value)
            if self.ok is not None and self.ko is not None:
                if self.ko >= self.ok:
                    return None, "non_monotonic_quality"
                if self.ok - self.ko <= 1:
                    return None, "converged"
                following = math.ceil((self.ok + self.ko) / 2)
            else:
                following = max(1, value - s.step) if passed else min(99 if s.codec == "avif" else 100, value + s.step)
            if following == value:
                return None, "converged" if passed else "parameter_limit"
        return following, None


class ToolError(RuntimeError):
    pass


class BenchmarkCancelled(Exception):
    """Cooperative cancellation; an incomplete run must not become an error record."""


class Tools:
    def __init__(self, native_dir: Path | None = None, stop_event: threading.Event | None = None):
        tag = {"Windows": "win", "Linux": "linux", "Darwin": "osx"}.get(platform.system(), "linux")
        arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
        self.native = (native_dir or ROOT / "runtimes" / f"{tag}-{arch}" / "native").resolve()
        self.paths: dict[str, str] = {}
        for name in ("magick", "cjxl", "djxl", "avifenc", "heif-enc", "ssimulacra2"):
            executable = name + (".exe" if os.name == "nt" else "")
            candidates = [self.native / executable, self.native / "compression" / "bin" / executable]
            path = next((str(p) for p in candidates if p.is_file()), shutil.which(name))
            if path:
                self.paths[name] = path
        self.timeout = 120.0
        self.threads = 4
        self.commands: list[dict[str, Any]] = []
        self.stop_event = stop_event
        self.env = os.environ.copy()
        self.env["PATH"] = os.pathsep.join([str(self.native), str(self.native / "compression" / "bin"), self.env.get("PATH", "")])

    def _invoke(self, command: list[str]) -> subprocess.CompletedProcess:
        options = {"env": self.env, "creationflags": subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0}
        if self.stop_event is None:
            return subprocess.run(command, capture_output=True, timeout=self.timeout, **options)
        if self.stop_event.is_set():
            raise BenchmarkCancelled()
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options) as process:
            deadline = time.monotonic() + self.timeout
            try:
                while True:
                    if self.stop_event.is_set():
                        raise BenchmarkCancelled()
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(command, self.timeout)
                    try:
                        stdout, stderr = process.communicate(timeout=min(.1, remaining))
                        return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
                    except subprocess.TimeoutExpired:
                        continue
            except BaseException:
                if process.poll() is None:
                    process.kill()
                process.communicate()
                raise

    def run(self, tool: str, arguments: list[Any], allowed: tuple[int, ...] = (0,)) -> str:
        if tool not in self.paths:
            raise ToolError(f"Missing executable: {tool}")
        command = [self.paths[tool], *map(str, arguments)]
        started = time.perf_counter()
        entry: dict[str, Any] = {"tool": tool, "argv": command}
        self.commands.append(entry)
        try:
            result = self._invoke(command)
            stdout = result.stdout.decode("utf-8", errors="replace")
            stderr = result.stderr.decode("utf-8", errors="replace")
            entry.update(returncode=result.returncode, stderr=stderr[-3000:])
            if result.returncode not in allowed:
                raise ToolError(f"{tool} exited {result.returncode}: {stderr[-2000:]} {stdout[-500:]}")
            return stdout
        except subprocess.TimeoutExpired as error:
            entry["timed_out"] = True
            raise ToolError(f"{tool}: process timeout after {self.timeout:g}s") from error
        finally:
            entry["seconds"] = time.perf_counter() - started

    def magick(self, args: list[Any]) -> str:
        return self.run("magick", ["-limit", "thread", self.threads, *args])

    def identify(self, path: Path) -> dict[str, Any]:
        value = self.run("magick", ["identify", "-quiet", "-format",
                         "%m|%w|%h|%z|%[colorspace]|%[channels]|%n|%[profiles]|%[orientation]\\n", path])
        lines = [line for line in value.strip().splitlines() if line.strip()]
        if not lines:
            raise ToolError(f"Cannot identify {path}")
        parts = lines[0].split("|")
        channels = parts[5].split()[0].lower()
        return {"format": parts[0], "width": int(parts[1]), "height": int(parts[2]), "depth": int(parts[3]),
                "colorspace": parts[4], "alpha": channels in ("srgba", "rgba", "graya", "grayalpha", "cmyka"),
                "frames": max(len(lines), int(parts[6])), "profiles": parts[7], "orientation": parts[8]}

    def png(self, source: Path, target: Path, depth: int, extra: list[Any] | None = None) -> None:
        self.magick([source, *(extra or []), "-depth", depth, "-define", "png:compression-level=1",
                     "-define", "png:exclude-chunks=date,time", target])

    def encode(self, source: Path, target: Path, value: float, settings: Settings,
               info: dict[str, Any], lossless_jpeg: bool = False) -> None:
        s = settings
        if s.codec == "jxl" or lossless_jpeg:
            self.run("cjxl", [source, target, "-d", 0 if lossless_jpeg else f"{value:.10g}", "-e", s.jxl_effort,
                              f"--num_threads={s.threads}", f"--lossless_jpeg={int(lossless_jpeg)}", "--container=1"])
        elif s.codec == "avif":
            self.run("avifenc", ["--qcolor", int(value), "--qalpha", 100, "--speed", s.avif_speed,
                                  "--jobs", s.threads, "--depth", info["depth"], "--yuv",
                                  "400" if info["colorspace"].lower() == "gray" else s.avif_chroma, source, target])
        else:
            # Alpha must be lossless, independently from the RGB quality.
            self.run("heif-enc", ["--hevc", "-e", "x265", "-q", int(value), "-p", f"preset={s.heif_preset}",
                                   "-p", "chroma=420", "-p", f"x265:pools={s.threads}", "-p", "x265:frame-threads=1",
                                   "-p", "x265:log-level=error", "-o", target, source])

    def score(self, reference: Path, decoded: Path, workspace: Path, alpha: bool) -> tuple[float, list[float]]:
        scores = []
        for background in (["black", "white"] if alpha else [None]):
            left, right = reference, decoded
            if background:
                left, right = workspace / "metric-reference.png", workspace / "metric-candidate.png"
                self.png(reference, left, 16, ["-background", background, "-alpha", "remove", "-alpha", "off"])
                self.png(decoded, right, 16, ["-background", background, "-alpha", "remove", "-alpha", "off"])
            output = self.run("ssimulacra2", [left, right]).strip()
            try:
                score = float(output)
            except ValueError as error:
                raise ToolError(f"Invalid SSIMULACRA2 output: {output!r}") from error
            if not math.isfinite(score):
                raise ToolError(f"Non-finite SSIMULACRA2 score: {output!r}")
            scores.append(score)
        return min(scores), scores

    def technical_check(self, reference: Path, decoded: Path, candidate: Path,
                        info: dict[str, Any], workspace: Path) -> list[str]:
        issues = []
        out = self.identify(candidate)
        if (out["width"], out["height"], out["frames"]) != (info["width"], info["height"], 1):
            issues.append("dimensions_or_frames_changed")
        if out["depth"] != info["depth"]:
            issues.append("bit_depth_changed")
        orientation = lambda value: "TopLeft" if value.strip() in ("", "Undefined", "TopLeft") else value.strip()
        if orientation(out["orientation"]) != orientation(info["orientation"]):
            issues.append("orientation_changed")
        if out["colorspace"].lower() != info["colorspace"].lower():
            # A gray HEIF may decode into RGB; require its actual pixels to remain gray.
            kind = self.magick([decoded, "-format", "%[type]", "info:"]).strip().lower()
            if info["colorspace"].lower() != "gray" or "gray" not in kind:
                issues.append("color_model_changed")
        if "icc" in info["profiles"].lower():
            if "icc" not in out["profiles"].lower():
                issues.append("icc_profile_missing")
            else:
                before, after = workspace / "before.icc", workspace / "after.icc"
                self.magick([reference, before])
                self.magick([candidate, after])
                if before.read_bytes() != after.read_bytes():
                    issues.append("icc_profile_changed")
        if info["alpha"]:
            left = self.magick([reference, "-alpha", "extract", "-format", "%#", "info:"]).strip()
            right = self.magick([decoded, "-alpha", "extract", "-format", "%#", "info:"]).strip()
            if left != right:
                issues.append("alpha_changed")
        return issues


def gain_passes(original_bytes: int, candidate_bytes: int, settings: Settings) -> bool:
    gain = original_bytes - candidate_bytes
    return gain >= settings.min_gain_bytes and gain / original_bytes >= settings.min_gain_ratio


def run_image(source: Path, settings: Settings, tools: Tools, workspace: Path,
              selected_path: Path | None = None) -> dict[str, Any]:
    """No timed-stage cache: every physical run starts again from the original."""
    settings.validate()
    s = settings
    workspace.mkdir(parents=True, exist_ok=True)
    tools.timeout, tools.threads, tools.commands = s.process_timeout_seconds, s.threads, []
    original_bytes = source.stat().st_size
    start = time.perf_counter()
    result: dict[str, Any] = {"settings": asdict(s), "source": str(source), "input_bytes": original_bytes,
                              "status": "ok", "attempts": [], "candidates": [], "errors": [], "converged": False,
                              "stop_reason": "max_attempts", "selected_original": True, "output_bytes": original_bytes,
                              "output_score": 100.0, "output_codec": "original", "selected_parameter": None,
                              "output_path": str(source), "regions": [], "phase_seconds": {}}

    def elapsed() -> float:
        return time.perf_counter() - start

    def add_candidate(encoded: Path, value: float, label: str, known_score: float | None = None,
                      known_decoded: Path | None = None) -> None:
        phase = time.perf_counter()
        candidate: dict[str, Any] = {"label": label, "parameter": value, "codec": "jxl" if label == "jpeg_lossless" else s.codec,
                                     "bytes": encoded.stat().st_size, "path": str(encoded), "score": known_score,
                                     "technical_issues": [], "accepted": False}
        result["candidates"].append(candidate)
        decoded = known_decoded or workspace / "full-decoded.png"
        try:
            if known_decoded is None:
                tools.png(encoded, decoded, info["depth"])
            candidate["technical_issues"] = tools.technical_check(reference, decoded, encoded, info, workspace)
            if known_score is None:
                candidate["score"], candidate["background_scores"] = tools.score(reference, decoded, workspace, info["alpha"])
            candidate["threshold"] = s.whole_threshold if count == 1 else s.final_region_threshold
            candidate["quality_pass"] = candidate["score"] >= candidate["threshold"]
            candidate["gain_pass"] = gain_passes(original_bytes, candidate["bytes"], s)
            candidate["accepted"] = candidate["quality_pass"] and candidate["gain_pass"] and not candidate["technical_issues"]
        except ToolError as error:
            candidate["error"] = str(error)
            result["errors"].append(str(error))
        candidate["verification_seconds"] = time.perf_counter() - phase

    try:
        info = tools.identify(source)
        result["source_info"] = info
        if info["frames"] != 1:
            result.update(status="unsupported", stop_reason="animated_or_multipage")
            return result
        if info["colorspace"].lower() not in ("srgb", "rgb", "gray"):
            result.update(status="unsupported", stop_reason="unsupported_colorspace")
            return result
        if info["depth"] not in (8, 16) or (s.codec in ("avif", "heif") and info["depth"] != 8):
            # Never silently quantize 16-bit sources into 10/12-bit codecs.
            result.update(status="unsupported", stop_reason="unsupported_bit_depth")
            return result
        reference = workspace / "reference.png"
        tools.png(source, reference, info["depth"])
        count = region_count(info["width"], info["height"])
        result["region_count"] = count
        result["search_threshold"] = s.whole_threshold if count == 1 else s.region_threshold
        regions: list[tuple[Path, Path, int, int]] = []
        for i, (x, y, w, h) in enumerate(crop_boxes(info["width"], info["height"], count)):
            crop = reference if count == 1 else workspace / f"region-{i}.png"
            metric_ref = crop if count == 1 else workspace / f"region-{i}-metric.png"
            ew, eh = (w, h) if count == 1 else (min(320, w), min(320, h))
            if count > 1:
                tools.png(reference, crop, info["depth"], ["-crop", f"{w}x{h}+{x}+{y}", "+repage"])
                tools.png(crop, metric_ref, info["depth"], ["-crop", f"{ew}x{eh}+{(w-ew)//2}+{(h-eh)//2}", "+repage"])
            regions.append((crop, metric_ref, w, h))
            result["regions"].append({"x": x, "y": y, "width": w, "height": h, "evaluation_width": ew, "evaluation_height": eh})
        result["phase_seconds"]["preparation"] = elapsed()

        # This branch competes with each forced codec if JXL is available, as in ALGO.md.
        if s.mode == "perceptual_lossless" and info["format"].upper() in ("JPEG", "JPG") and "cjxl" in tools.paths:
            phase = time.perf_counter()
            try:
                encoded = workspace / "jpeg-lossless.jxl"
                tools.encode(source, encoded, 0, s, info, lossless_jpeg=True)
                reconstructed = workspace / "reconstructed.jpg"
                tools.run("djxl", [encoded, reconstructed, f"--num_threads={s.threads}"])
                if digest_file(reconstructed) != digest_file(source):
                    raise ToolError("Lossless JXL: reconstructed JPEG differs from source")
                result["jpeg_lossless_verified"] = True
                add_candidate(encoded, 0, "jpeg_lossless")
            except ToolError as error:
                result["errors"].append(str(error))
            result["phase_seconds"]["jpeg_lossless"] = time.perf_counter() - phase

        optimizer = Optimizer(s)
        value = s.initial
        phase = time.perf_counter()
        for i in range(s.max_attempts):
            if count > 1 and elapsed() >= s.budget_seconds * s.region_budget_fraction:
                result["stop_reason"] = "region_time_budget"
                break
            trial_start = time.perf_counter()
            trial: dict[str, Any] = {"index": i + 1, "parameter": value, "region_scores": [], "encoded_bytes": [],
                                      "status": "ok", "encode_seconds": 0.0, "decode_seconds": 0.0, "metric_seconds": 0.0}
            result["attempts"].append(trial)
            try:
                for index, (crop, metric_ref, w, h) in enumerate(regions):
                    encoded = workspace / f"trial-{i}-region-{index}.{s.codec if s.codec != 'heif' else 'heic'}"
                    decoded = workspace / "region-decoded.png"
                    t = time.perf_counter()
                    tools.encode(crop, encoded, value, s, info)
                    trial["encode_seconds"] += time.perf_counter() - t
                    trial["encoded_bytes"].append(encoded.stat().st_size)
                    t = time.perf_counter()
                    extra: list[Any] = []
                    if count > 1:
                        ew, eh = min(320, w), min(320, h)
                        extra = ["-crop", f"{ew}x{eh}+{(w-ew)//2}+{(h-eh)//2}", "+repage"]
                    tools.png(encoded, decoded, info["depth"], extra)
                    trial["decode_seconds"] += time.perf_counter() - t
                    t = time.perf_counter()
                    score, backgrounds = tools.score(metric_ref, decoded, workspace, info["alpha"])
                    trial["metric_seconds"] += time.perf_counter() - t
                    trial["region_scores"].append({"index": index, "score": score, "background_scores": backgrounds})
                trial["score"] = min(r["score"] for r in trial["region_scores"])
                trial["quality_pass"] = trial["score"] >= result["search_threshold"]
                if count == 1:
                    # Every whole-image trial remains a candidate; no final re-encode.
                    add_candidate(encoded, value, "whole_trial", trial["score"], decoded)
                following, reason = optimizer.observe(value, trial["quality_pass"])
                trial["next_parameter"] = following
                trial["bounds"] = {"ok": optimizer.ok, "ko": optimizer.ko}
                if reason:
                    result["stop_reason"] = reason
                    result["converged"] = reason == "converged"
                    break
                value = following
            except ToolError as error:
                trial.update(status="error", error=str(error))
                result["errors"].append(str(error))
                result["stop_reason"] = "trial_error"
                break
            finally:
                trial["seconds"] = time.perf_counter() - trial_start
                trial["elapsed_seconds"] = elapsed()
        result["phase_seconds"]["search"] = time.perf_counter() - phase

        passing = [trial for trial in result["attempts"] if trial.get("quality_pass")]
        if count > 1 and passing:
            value = (max if s.codec == "jxl" else min)(t["parameter"] for t in passing)
            encoded = workspace / f"final.{s.codec if s.codec != 'heif' else 'heic'}"
            phase = time.perf_counter()
            try:
                tools.encode(reference, encoded, value, s, info)
                result["phase_seconds"]["final_encode"] = time.perf_counter() - phase
                add_candidate(encoded, value, "region_final")
            except ToolError as error:
                result["errors"].append(str(error))

        accepted = [candidate for candidate in result["candidates"] if candidate["accepted"]]
        result["search_quality_reached"] = bool(passing)
        result["final_quality_reached"] = any(c.get("quality_pass") for c in result["candidates"] if c["label"] != "jpeg_lossless")
        result["final_quality_rejected"] = any(c.get("quality_pass") is False for c in result["candidates"] if c["label"] == "region_final")
        result["primary_candidate_count"] = sum(c["label"] != "jpeg_lossless" for c in result["candidates"])
        if accepted:
            chosen = min(accepted, key=lambda c: c["bytes"])
            result.update(selected_original=False, output_bytes=chosen["bytes"], output_score=chosen["score"],
                          output_codec=chosen["codec"], selected_parameter=chosen["parameter"], selected_label=chosen["label"],
                          output_path=None)
            if selected_path:
                archive_start = time.perf_counter()
                destination = selected_path.with_suffix(".heic" if chosen["codec"] == "heif" else "." + chosen["codec"])
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(chosen["path"], destination)
                result["output_path"] = str(destination)
                result["output_sha256"] = digest_file(destination)
                result["archive_seconds"] = time.perf_counter() - archive_start
        if result["errors"]:
            result["status"] = "partial_error" if accepted or passing else "error"
        return result
    except (ToolError, OSError) as error:
        result.update(status="error", stop_reason="preparation_error")
        result["errors"].append(str(error))
        return result
    finally:
        result["total_seconds"] = elapsed() - result.get("archive_seconds", 0)
        result["budget_exceeded"] = result["total_seconds"] > s.budget_seconds
        result["budget_overrun_seconds"] = max(0.0, result["total_seconds"] - s.budget_seconds)
        result["gain_bytes"] = original_bytes - result["output_bytes"]
        result["gain_ratio"] = result["gain_bytes"] / original_bytes
        result["attempt_count"] = len(result["attempts"])
        result["commands"] = tools.commands
        # Workspace paths are historical diagnostics, not retained outputs.
        for candidate in result["candidates"]:
            candidate["temporary_path"] = candidate.pop("path")
