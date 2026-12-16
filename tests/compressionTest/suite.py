"""CLI, experiment construction, reproducibility, resume and reporting."""
from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import asdict, replace
from datetime import datetime, timezone
import fnmatch
import json
import os
from pathlib import Path
import platform
import random
import shutil
import sys
import tempfile
import threading
import time

from engine import ROOT, PHOTO_EXTENSIONS, BenchmarkCancelled, Settings, Tools, ToolError, atomic_json, digest_file, fingerprint, run_image
from report import write_report
from scheduler import run_jobs
import test_initial_quality
import test_optimization_step
import test_max_attempts
import test_time_budget

EXPERIMENTS = {module.EXPERIMENT: module for module in
               (test_initial_quality, test_optimization_step, test_max_attempts, test_time_budget)}
HERE = Path(__file__).resolve().parent


def default_dataset() -> Path:
    candidates = [ROOT / "TestDataset" / "photos", ROOT / "TestDataset" / "CompressionTest" / "photos"]
    return next((p for p in candidates if p.is_dir()), candidates[0])


def base_settings(config: dict, codec: str, mode: str) -> Settings:
    m = config["modes"][mode]
    return Settings(codec=codec, mode=mode, **config["defaults"],
                    **{k: v for k, v in m.items() if k not in ("initial", "step")},
                    initial=m["initial"][codec], step=m["step"][codec])


def cases(config: dict, codecs: list[str], modes: list[str], experiments: list[str],
          baseline_only: bool = False, overrides: dict | None = None) -> list[dict]:
    result = []
    for codec in codecs:
        for mode in modes:
            baseline = replace(base_settings(config, codec, mode), **(overrides or {}))
            baseline.validate()
            result.append({"experiment": "baseline", "value": "reference", "settings": asdict(baseline)})
            if baseline_only:
                continue
            for name in experiments:
                for value, changed in EXPERIMENTS[name].variations(config, codec, mode):
                    settings = replace(baseline, **changed)
                    settings.validate()
                    result.append({"experiment": name, "value": value, "settings": asdict(settings)})
    return result


def discover(dataset: Path, include: str | None = None, per_size: int | None = None,
             limit: int | None = None) -> list[Path]:
    images = sorted(p for p in dataset.rglob("*") if p.is_file() and p.suffix.lower() in PHOTO_EXTENSIONS
                    and (not include or fnmatch.fnmatch(p.relative_to(dataset).as_posix(), include)))
    if per_size:
        counts = {}
        selected = []
        for p in images:
            group = size_group(p, dataset)
            if counts.get(group, 0) < per_size:
                selected.append(p)
                counts[group] = counts.get(group, 0) + 1
        images = selected
    return images[:limit] if limit else images


def size_group(path: Path, dataset: Path) -> str:
    parts = path.relative_to(dataset).parts
    return parts[0] if len(parts) > 1 else "root"


def probe(tools: Tools, codecs: list[str], allow_missing: bool) -> tuple[dict, list[str]]:
    for required in ("magick", "ssimulacra2"):
        if required not in tools.paths:
            raise ValueError(f"Outil requis introuvable : {required}. Utiliser --native-dir ou PATH.")
    versions = {}
    for tool, args in {"magick": ["-version"], "ssimulacra2": [], "cjxl": ["--version"],
                       "djxl": ["--version"], "avifenc": ["--version"], "heif-enc": ["--version"]}.items():
        if tool not in tools.paths:
            continue
        before = len(tools.commands)
        value = tools.run(tool, args, allowed=(0, 1))
        entry = tools.commands[before]
        versions[tool] = {"path": tools.paths[tool], "sha256": digest_file(Path(tools.paths[tool])),
                          "version": (value + entry.get("stderr", "")).strip()[:2500]}
    missing = [c for c in codecs if {"jxl": "cjxl", "avif": "avifenc", "heif": "heif-enc"}[c] not in tools.paths]
    if "cjxl" in tools.paths and "djxl" not in tools.paths:
        raise ValueError("cjxl est présent mais djxl manque pour vérifier la reconstruction JPEG sans perte.")
    if "heif" in codecs and "heif" not in missing:
        encoders = tools.run("heif-enc", ["--list-encoders"])
        if "x265" not in encoders:
            missing.append("heif")
        versions["heif-enc"]["encoders"] = encoders
    if missing and not allow_missing:
        raise ValueError("Encodeurs absents : " + ", ".join(missing) + ". Corriger les outils ou utiliser --allow-missing-codecs.")
    # Actual end-to-end capability trials, outside all benchmark budgets.
    with tempfile.TemporaryDirectory(prefix="pixseek-photo-probe-") as temporary:
        work = Path(temporary)
        original = work / "probe.png"
        tools.magick(["-size", "64x64", "gradient:red-blue", "-depth", "8", original])
        score, _ = tools.score(original, original, work, False)
        if score < 99:
            raise ValueError(f"Échec de l'autotest SSIMULACRA2 : {score}")
        for codec in codecs:
            if codec in missing:
                continue
            settings = base_settings(json.loads((HERE / "config.json").read_text(encoding="utf-8")), codec, "quality")
            encoded = work / ("probe.heic" if codec == "heif" else "probe." + codec)
            try:
                tools.encode(original, encoded, settings.initial, settings, tools.identify(original))
                decoded = work / "decoded.png"
                tools.png(encoded, decoded, 8)
                tools.score(original, decoded, work, False)
            except ToolError as error:
                if not allow_missing:
                    raise ValueError(f"Autotest {codec} échoué : {error}") from error
                missing.append(codec)
                versions[{"jxl": "cjxl", "avif": "avifenc", "heif": "heif-enc"}[codec]]["probe_error"] = str(error)
    return versions, missing


def parser(default_experiments: list[str] | None) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Banc d'essai de docs/ALGO.md (Python 3.10+, aucune dépendance Python).")
    p.add_argument("--dataset", type=Path, default=default_dataset())
    p.add_argument("--config", type=Path, default=HERE / "config.json")
    p.add_argument("--output", type=Path, default=HERE / "results" / datetime.now().strftime("%Y%m%d-%H%M%S"))
    p.add_argument("--codecs", nargs="+", choices=["jxl", "avif", "heif", "auto"], default=["jxl", "avif", "heif"])
    p.add_argument("--modes", nargs="+", choices=["perceptual_lossless", "quality", "best_compression"],
                   default=["perceptual_lossless", "quality", "best_compression"])
    p.add_argument("--experiments", nargs="+", choices=list(EXPERIMENTS), default=default_experiments or list(EXPERIMENTS))
    p.add_argument("--baseline-only", action="store_true", help="Seulement les constantes de référence, tous codecs/modes/photos sélectionnés.")
    p.add_argument("--native-dir", type=Path)
    p.add_argument("--allow-missing-codecs", action="store_true")
    p.add_argument("--include", help="Glob sur le chemin relatif, ex. small/*.jpg")
    p.add_argument("--per-size", type=int, help="Limiter à N photos de chaque sous-dossier.")
    p.add_argument("--limit", type=int)
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--seed", type=int, default=20261213)
    p.add_argument("--keep-outputs", choices=["selected", "none"], default="selected")
    p.add_argument("--workers", type=int, default=1, help="Nombre de cas simultanés (défaut : 1 ; exemple : 8).")
    p.add_argument("--threads", type=int, help="Threads par encodeur (défaut : config en séquentiel, 1 si --workers > 1).")
    p.add_argument("--budget-seconds", type=float, help="Budget de référence ; la grille time_budget le remplace.")
    p.add_argument("--attempts", type=int, help="Essais de référence ; la grille max_attempts les remplace.")
    p.add_argument("--plan", action="store_true", help="Afficher les volumes sans encoder ni écrire de fichiers.")
    p.add_argument("--check-tools", action="store_true", help="Vérifier encodeurs, décodage et métrique puis sortir.")
    p.add_argument("--report-only", action="store_true", help="Reconstruire les tableaux depuis --output, sans relancer les tests.")
    p.add_argument("--retry-errors", action="store_true", help="Rejouer les runs en erreur déjà enregistrés.")
    return p


def main(default_experiments: list[str] | None = None, argv: list[str] | None = None) -> int:
    p = parser(default_experiments)
    args = p.parse_args(argv)
    output = args.output.resolve()
    if args.report_only:
        manifest_path = output / "manifest.json"
        if not manifest_path.is_file():
            p.error(f"Manifest absent : {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        jobs = json.loads((output / "jobs.json").read_text(encoding="utf-8"))
        print(json.dumps(write_report(output, jobs, manifest), ensure_ascii=False))
        return 0
    if args.repeats < 1 or args.workers < 1 or any(v is not None and v < 1 for v in [args.limit, args.per_size, args.attempts, args.threads]):
        p.error("Répétitions, limites, essais, workers et threads doivent être positifs.")
    try:
        config = json.loads(args.config.read_text(encoding="utf-8-sig"))
        dataset = args.dataset.resolve()
        if not dataset.is_dir():
            raise ValueError(f"Dataset introuvable : {dataset}")
        if output == dataset or dataset in output.parents:
            raise ValueError("Le dossier de résultats doit se trouver hors du dataset.")
        images = discover(dataset, args.include, args.per_size, args.limit)
        if not images:
            raise ValueError("Aucune photo trouvée dans le dataset sélectionné.")
        tools = Tools(args.native_dir)
        codecs = list(dict.fromkeys(args.codecs))
        if "auto" in codecs:
            if len(codecs) != 1:
                raise ValueError("--codecs auto doit être utilisé seul.")
            codecs = [next((c for c, t in [("jxl", "cjxl"), ("avif", "avifenc"), ("heif", "heif-enc")] if t in tools.paths), "jxl")]
        encoder_threads = args.threads if args.threads is not None else (1 if args.workers > 1 else config["defaults"]["threads"])
        overrides = {k: v for k, v in {"threads": encoder_threads, "budget_seconds": args.budget_seconds,
                                      "max_attempts": args.attempts}.items() if v is not None}
        execution = {"workers": args.workers, "encoder_threads": encoder_threads,
                     "timing_context": "concurrent" if args.workers > 1 else "sequential"}
        specs = cases(config, codecs, list(dict.fromkeys(args.modes)), list(dict.fromkeys(args.experiments)), args.baseline_only, overrides)
        distinct = {fingerprint(spec["settings"]) for spec in specs}
        print(f"Dataset : {dataset}\nPhotos : {len(images)} ; configurations distinctes : {len(distinct)} ; "
              f"runs physiques : {len(images) * len(distinct) * args.repeats} ; "
              f"lignes comparatives : {len(images) * len(specs) * args.repeats}", flush=True)
        print(f"Exécution : {args.workers} cas simultané(s), {encoder_threads} thread(s) par encodeur.", flush=True)
        if args.workers > 1:
            print("Les budgets et durées seront mesurés sous charge concurrente ; utiliser un dossier de résultats distinct.", flush=True)
        if args.plan:
            return 0
        versions, missing = probe(tools, codecs, args.allow_missing_codecs)
        if args.check_tools:
            print(json.dumps({"tools": versions, "missing_codecs": missing}, ensure_ascii=False, indent=2))
            return 0
    except (ValueError, KeyError, TypeError, OSError, ToolError) as error:
        p.error(str(error))

    output.mkdir(parents=True, exist_ok=True)
    lock_path = output / "run.lock"
    try:
        lock = lock_path.open("x", encoding="utf-8")
    except FileExistsError:
        p.error(f"Exécution déjà active ou interrompue brutalement : {lock_path}. Vérifier le processus avant de retirer ce verrou.")
    lock.write(str(os.getpid()))
    lock.close()
    jobs = []
    interrupted = False
    had_error = False
    try:
        # Code/config/source/tool identities prevent resuming incompatible results.
        algorithm_hash = fingerprint({name: digest_file(HERE / name) for name in ("engine.py", "suite.py", "scheduler.py")})
        native_libraries = {str(path.relative_to(tools.native)): {"size": path.stat().st_size, "sha256": digest_file(path)}
                            for path in tools.native.rglob("*.dll") if path.is_file() and path.parent in
                            (tools.native, tools.native / "compression" / "bin")}
        environment = {"tools": versions, "libraries": native_libraries, "system": platform.platform(),
                       "machine": platform.machine(), "processor": platform.processor(), "cpu_count": os.cpu_count(),
                       "python": sys.version, "algorithm_hash": algorithm_hash, "execution": execution,
                       "specification_sha256": digest_file(ROOT / "docs" / "ALGO.md")}
        tool_hash = fingerprint(environment)
        inventory = [{"path": str(image), "relative": image.relative_to(dataset).as_posix(), "sha256": digest_file(image),
                      "bytes": image.stat().st_size, "size_group": size_group(image, dataset)} for image in images]
        manifest = {"created_utc": datetime.now(timezone.utc).isoformat(), "dataset": str(dataset), "output": str(output),
                    "arguments": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
                    "config": config, "environment": environment, "execution": execution, "inventory": inventory,
                    "missing_codecs": missing, "notes": ["One-factor-at-a-time; no factorial interactions tested.",
                        "Identical complete runs share run_id across experiments. No intermediate encode-time cache.",
                        "Budget includes all image processing, excludes output archival copy and result serialization.",
                        "No hard cancellation at the image budget; per-process watchdog remains active.",
                        "Raw metadata other than ICC is transported by tools when supported; EXIF/XMP preservation is not certified."]}
        manifest["benchmark_identity"] = fingerprint({"environment": tool_hash, "dataset": str(dataset),
            "baseline": {"defaults": config["defaults"], "modes": config["modes"]},
            "overrides": overrides, "keep_outputs": args.keep_outputs})
        previous_manifest = output / "manifest.json"
        if previous_manifest.is_file():
            previous = json.loads(previous_manifest.read_text(encoding="utf-8"))
            if previous.get("benchmark_identity") != manifest["benchmark_identity"]:
                raise ValueError("Ce dossier contient des résultats avec un autre code, environnement, nombre de workers ou réglage de référence. "
                                 "Choisir un nouveau --output pour éviter de mélanger des comparaisons incompatibles.")
        for image in inventory:
            for spec in specs:
                for repeat in range(1, args.repeats + 1):
                    run_id = fingerprint({"source_path": image["path"], "source_sha256": image["sha256"],
                                          "settings": spec["settings"], "repeat": repeat, "environment": tool_hash,
                                          "keep_outputs": args.keep_outputs})
                    jobs.append({"run_id": run_id, "image": image["relative"], "size_group": image["size_group"],
                                 "source": image["path"], "source_sha256": image["sha256"], "repeat": repeat, **spec})
        # A folder can accumulate standalone experiments; never silently lose earlier comparisons.
        jobs_path = output / "jobs.json"
        old_jobs = json.loads(jobs_path.read_text(encoding="utf-8")) if jobs_path.is_file() else []
        job_key = lambda j: (j["run_id"], j["experiment"], str(j["value"]))
        merged = {job_key(job): job for job in old_jobs}
        merged.update({job_key(job): job for job in jobs})
        all_jobs = list(merged.values())
        atomic_json(jobs_path, all_jobs)
        history = output / "manifests" / (datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
        atomic_json(history, manifest)
        atomic_json(output / "manifest.json", manifest)
        physical = list({job["run_id"]: job for job in jobs}.values())
        random.Random(args.seed).shuffle(physical)
        output.joinpath("records").mkdir(exist_ok=True)
        completed = 0
        todo = []
        last_report = time.monotonic()
        for job in physical:
            record_path = output / "records" / (job["run_id"] + ".json")
            if record_path.is_file():
                old = json.loads(record_path.read_text(encoding="utf-8"))
                retained = Path(old["output_path"]) if old.get("output_path") else None
                output_valid = (old["selected_original"] or args.keep_outputs == "none" or
                                (retained is not None and retained.is_file() and
                                 digest_file(retained) == old.get("output_sha256")))
                if output_valid and not (args.retry_errors and old["status"] in ("error", "partial_error", "missing_codec")):
                    completed += 1
                    had_error |= old["status"] in ("error", "partial_error", "missing_codec")
                    continue
            todo.append(job)
        print(f"Reprise : {completed} cas réutilisé(s), {len(todo)} à exécuter.", flush=True)
        stop_event = threading.Event()
        record_lock = threading.Lock()

        def execute(job):
            return execute_job(job, tools.native, output, args.keep_outputs, missing, execution, stop_event, record_lock)

        with closing(run_jobs(todo, args.workers, execute, stop_event)) as running:
            for job, result in running:
                completed += 1
                settings = Settings(**job["settings"])
                had_error |= result["status"] in ("error", "partial_error", "missing_codec")
                print(f"[{completed}/{len(physical)}] {job['image']} | {settings.codec}/{settings.mode} "
                      f"initial={settings.initial:g} p={settings.step:g} n={settings.max_attempts} t={settings.budget_seconds:g}s | "
                      f"{result['attempt_count']} essais | {result['gain_ratio'] * 100:.1f}% | "
                      f"SSIM2={result['output_score']:.2f} | {result['total_seconds']:.2f}s | {result['stop_reason']} | {result['status']}", flush=True)
                if time.monotonic() - last_report >= 30:
                    # Windows cannot replace a record while another thread has it open.
                    with record_lock:
                        write_report(output, all_jobs, manifest)
                    last_report = time.monotonic()
        completion = write_report(output, all_jobs, manifest)
        print(f"Rapport : {output / 'report.html'}\n{json.dumps(completion, ensure_ascii=False)}", flush=True)
    except (KeyboardInterrupt, BenchmarkCancelled):
        interrupted = True
        print("Interruption : résultats terminés conservés. Relancer avec le même --output pour reprendre.", flush=True)
        if (output / "manifest.json").is_file():
            write_report(output, json.loads((output / "jobs.json").read_text(encoding="utf-8")), manifest)
    except (ValueError, OSError, ToolError) as error:
        print(f"Erreur : {error}", file=sys.stderr, flush=True)
        return 2
    finally:
        lock_path.unlink(missing_ok=True)
    return 130 if interrupted else 1 if had_error else 0


def execute_job(job: dict, native_dir: Path, output: Path, keep_outputs: str, missing: list[str],
                execution: dict, stop_event: threading.Event, record_lock: threading.Lock) -> dict:
    if stop_event.is_set():
        raise BenchmarkCancelled()
    started = datetime.now(timezone.utc).isoformat()
    settings = Settings(**job["settings"])
    if settings.codec in missing:
        result = missing_result(job)
    else:
        if digest_file(Path(job["source"])) != job["source_sha256"]:
            raise ValueError(f"Source modifiée pendant l'exécution : {job['source']}")
        # Tools owns mutable command traces, timeout and settings: never share it across workers.
        local_tools = Tools(native_dir, stop_event)
        with tempfile.TemporaryDirectory(prefix="work-", dir=output) as temporary:
            destination = output / "outputs" / job["run_id"] if keep_outputs == "selected" else None
            result = run_image(Path(job["source"]), settings, local_tools, Path(temporary), destination)
    result.update(run_id=job["run_id"], repeat=job["repeat"], source_sha256=job["source_sha256"],
                  execution=dict(execution), worker=threading.current_thread().name,
                  worker_started_utc=started, worker_finished_utc=datetime.now(timezone.utc).isoformat())
    # Distinct run IDs and atomic writes allow completed workers to persist before Ctrl+C.
    with record_lock:
        atomic_json(output / "records" / (job["run_id"] + ".json"), result)
    return result


def missing_result(job: dict) -> dict:
    size = Path(job["source"]).stat().st_size
    return {"settings": job["settings"], "status": "missing_codec", "input_bytes": size, "output_bytes": size,
            "gain_bytes": 0, "gain_ratio": 0, "attempt_count": 0, "attempts": [], "candidates": [], "commands": [],
            "converged": False, "stop_reason": "missing_codec", "selected_original": True, "output_codec": "original",
            "selected_parameter": None, "output_score": 100, "output_path": job["source"], "phase_seconds": {},
            "total_seconds": 0, "budget_exceeded": False, "budget_overrun_seconds": 0, "errors": ["Missing codec"]}
