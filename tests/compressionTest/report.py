"""CSV (Excel-friendly), machine-readable JSONL, and standalone HTML reports."""
from __future__ import annotations

import csv
import html
import json
from collections import defaultdict
from pathlib import Path
import statistics
from typing import Any

from engine import atomic_json


def percentile(values, fraction):
    ordered = sorted(values)
    if not ordered:
        return None
    index = (len(ordered) - 1) * fraction
    low, high = int(index), min(int(index) + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (index - low)


def flatten(job: dict, result: dict) -> dict:
    settings = result["settings"]
    candidates = result["candidates"]
    primary = [c for c in candidates if c["label"] != "jpeg_lossless" and c.get("score") is not None]
    best = min(primary, key=lambda c: c["bytes"]) if primary else {}
    scores = [t["score"] for t in result["attempts"] if t.get("score") is not None]
    return {
        "experiment": job["experiment"], "value": job["value"], "codec": settings["codec"], "mode": settings["mode"],
        "workers": result.get("execution", {}).get("workers", 1), "encoder_threads": settings["threads"],
        "timing_context": result.get("execution", {}).get("timing_context", "sequential"),
        "image": job["image"], "size_group": job["size_group"], "repeat": job["repeat"], "run_id": job["run_id"],
        "status": result["status"], "initial": settings["initial"], "step": settings["step"],
        "max_attempts": settings["max_attempts"], "budget_seconds": settings["budget_seconds"],
        "avif_chroma": settings["avif_chroma"], "input_format": result.get("source_info", {}).get("format"),
        "width": result.get("source_info", {}).get("width"), "height": result.get("source_info", {}).get("height"),
        "bit_depth": result.get("source_info", {}).get("depth"), "region_count": result.get("region_count", 0),
        "attempt_count": result["attempt_count"], "converged": result["converged"], "stop_reason": result["stop_reason"],
        "search_quality_reached": result.get("search_quality_reached", False), "search_best_score": max(scores) if scores else None,
        "final_quality_reached": result.get("final_quality_reached", False),
        "final_quality_rejected": result.get("final_quality_rejected", False),
        "search_last_score": scores[-1] if scores else None, "search_threshold": result.get("search_threshold"),
        "selected_original": result["selected_original"], "output_codec": result["output_codec"],
        "selected_label": result.get("selected_label"), "selected_parameter": result["selected_parameter"],
        "input_bytes": result["input_bytes"], "output_bytes": result["output_bytes"], "gain_bytes": result["gain_bytes"],
        "gain_percent": result["gain_ratio"] * 100, "output_ssimulacra2": result["output_score"],
        "primary_candidate_bytes": best.get("bytes"), "primary_candidate_ssimulacra2": best.get("score"),
        "min_gain_percent": settings["min_gain_ratio"] * 100, "min_gain_bytes": settings["min_gain_bytes"],
        "primary_gain_bytes": result["input_bytes"] - best["bytes"] if best else None,
        "primary_gain_percent": (result["input_bytes"] - best["bytes"]) * 100 / result["input_bytes"] if best else None,
        "primary_relative_gain_pass": (result["input_bytes"] - best["bytes"]) / result["input_bytes"] >= settings["min_gain_ratio"] if best else None,
        "primary_absolute_gain_pass": result["input_bytes"] - best["bytes"] >= settings["min_gain_bytes"] if best else None,
        "primary_candidate_quality_pass": best.get("quality_pass"), "primary_candidate_gain_pass": best.get("gain_pass"),
        "primary_candidate_technical_issues": ",".join(best.get("technical_issues", [])),
        "jpeg_lossless_verified": result.get("jpeg_lossless_verified", False),
        "total_seconds": result["total_seconds"], "budget_exceeded": result["budget_exceeded"],
        "budget_overrun_seconds": result["budget_overrun_seconds"],
        "preparation_seconds": result["phase_seconds"].get("preparation", 0),
        "search_seconds": result["phase_seconds"].get("search", 0),
        "final_encode_seconds": result["phase_seconds"].get("final_encode", 0),
        "encode_seconds": sum(c["seconds"] for c in result["commands"] if c["tool"] in ("cjxl", "avifenc", "heif-enc")),
        "metric_seconds": sum(c["seconds"] for c in result["commands"] if c["tool"] == "ssimulacra2"),
        "output_path": result.get("output_path"), "errors": " | ".join(result["errors"]),
    }


def summaries(rows: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        key = (row["experiment"], str(row["value"]), row["codec"], row["mode"], row.get("workers", 1))
        groups[(*key, "all")].append(row)
        groups[(*key, row["size_group"])].append(row)
    result = []
    for (experiment, value, codec, mode, workers, size_group), group in sorted(groups.items()):
        n = len(group)
        total_input = sum(r["input_bytes"] for r in group)
        compressed = [r for r in group if not r["selected_original"]]
        selected_scores = [r["output_ssimulacra2"] for r in compressed]
        primary_scores = [r["primary_candidate_ssimulacra2"] for r in group if r["primary_candidate_ssimulacra2"] is not None]
        result.append({
            "experiment": experiment, "value": value, "codec": codec, "mode": mode, "size_group": size_group,
            "workers": workers,
            "runs": n, "images": len({r["image"] for r in group}), "compressed_runs": len(compressed),
            "compression_rate_percent": len(compressed) * 100 / n,
            "input_bytes": total_input, "output_bytes": sum(r["output_bytes"] for r in group),
            "saved_bytes": sum(r["gain_bytes"] for r in group),
            "weighted_gain_percent": sum(r["gain_bytes"] for r in group) * 100 / total_input,
            "mean_gain_percent": statistics.mean(r["gain_percent"] for r in group),
            "convergence_rate_percent": sum(r["converged"] for r in group) * 100 / n,
            "search_quality_rate_percent": sum(r["search_quality_reached"] for r in group) * 100 / n,
            "final_quality_rate_percent": sum(r["final_quality_reached"] for r in group) * 100 / n,
            "sample_false_positive_runs": sum(r["final_quality_rejected"] for r in group),
            "mean_attempts": statistics.mean(r["attempt_count"] for r in group),
            "mean_seconds": statistics.mean(r["total_seconds"] for r in group),
            "median_seconds": statistics.median(r["total_seconds"] for r in group),
            "p95_seconds": percentile([r["total_seconds"] for r in group], .95),
            "budget_exceeded_rate_percent": sum(r["budget_exceeded"] for r in group) * 100 / n,
            "compressed_mean_ssimulacra2": statistics.mean(selected_scores) if selected_scores else None,
            "compressed_min_ssimulacra2": min(selected_scores) if selected_scores else None,
            "primary_candidate_mean_ssimulacra2": statistics.mean(primary_scores) if primary_scores else None,
            "error_runs": sum(r["status"] in ("error", "partial_error", "missing_codec") for r in group),
            "unsupported_runs": sum(r["status"] == "unsupported" for r in group),
        })
    return result


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        if not rows:
            stream.write("")
            return
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def recommendations(summary: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for row in summary:
        if row["size_group"] == "all" and row["experiment"] != "baseline":
            groups[(row["experiment"], row["codec"], row["mode"], row.get("workers", 1))].append(row)
    result = []
    for key, group in sorted(groups.items()):
        max_images = max(row["images"] for row in group)
        eligible = [row for row in group if row["error_runs"] == 0 and row["unsupported_runs"] == 0 and row.get("complete", True)
                    and row["images"] == max_images]
        if not eligible:
            continue
        best = min(eligible, key=lambda row: (-row["weighted_gain_percent"], row["mean_seconds"], row["mean_attempts"]))
        result.append({"experiment": key[0], "codec": key[1], "mode": key[2], "workers": key[3], "suggested_value": best["value"],
                       "images": best["images"], "weighted_gain_percent": best["weighted_gain_percent"],
                       "mean_seconds": best["mean_seconds"], "budget_exceeded_rate_percent": best["budget_exceeded_rate_percent"],
                       "tested_values": len(eligible), "provisional": True})
    return result


def write_report(output: Path, jobs: list[dict], manifest: dict) -> dict:
    rows = []
    attempts, candidates, visited = [], [], set()
    for job in jobs:
        record = output / "records" / f"{job['run_id']}.json"
        if record.is_file():
            result = json.loads(record.read_text(encoding="utf-8"))
            rows.append(flatten(job, result))
            if job["run_id"] not in visited:
                visited.add(job["run_id"])
                common = {"run_id": job["run_id"], "image": job["image"], "codec": result["settings"]["codec"],
                          "mode": result["settings"]["mode"], "repeat": job["repeat"]}
                for trial in result["attempts"]:
                    attempts.append({**common, "index": trial["index"], "parameter": trial["parameter"],
                        "score": trial.get("score"), "quality_pass": trial.get("quality_pass"), "status": trial["status"],
                        "region_scores": json.dumps(trial["region_scores"]), "encoded_bytes": json.dumps(trial["encoded_bytes"]),
                        "next_parameter": trial.get("next_parameter"), "ok_bound": trial.get("bounds", {}).get("ok"),
                        "ko_bound": trial.get("bounds", {}).get("ko"), "encode_seconds": trial["encode_seconds"],
                        "decode_seconds": trial["decode_seconds"], "metric_seconds": trial["metric_seconds"],
                        "seconds": trial["seconds"], "elapsed_seconds": trial["elapsed_seconds"], "error": trial.get("error")})
                for candidate in result["candidates"]:
                    candidates.append({**common, "label": candidate["label"], "candidate_codec": candidate["codec"],
                        "parameter": candidate["parameter"], "bytes": candidate["bytes"], "score": candidate.get("score"),
                        "threshold": candidate.get("threshold"), "quality_pass": candidate.get("quality_pass"),
                        "gain_pass": candidate.get("gain_pass"), "accepted": candidate["accepted"],
                        "gain_bytes": result["input_bytes"] - candidate["bytes"],
                        "gain_percent": (result["input_bytes"] - candidate["bytes"]) * 100 / result["input_bytes"],
                        "relative_gain_pass": (result["input_bytes"] - candidate["bytes"]) / result["input_bytes"] >= result["settings"]["min_gain_ratio"],
                        "absolute_gain_pass": result["input_bytes"] - candidate["bytes"] >= result["settings"]["min_gain_bytes"],
                        "technical_issues": ",".join(candidate["technical_issues"]), "error": candidate.get("error")})
    summary = summaries(rows)
    planned = defaultdict(int)
    for job in jobs:
        workers = manifest.get("execution", {}).get("workers", 1)
        key = (job["experiment"], str(job["value"]), job["settings"]["codec"], job["settings"]["mode"], workers)
        planned[(*key, "all")] += 1
        planned[(*key, job["size_group"])] += 1
    for row in summary:
        row["planned_runs"] = planned[tuple(row[k] for k in ("experiment", "value", "codec", "mode", "workers", "size_group"))]
        row["complete"] = row["runs"] == row["planned_runs"]
    suggestions = recommendations(summary)
    write_csv(output / "results.csv", rows)
    write_csv(output / "summary.csv", summary)
    write_csv(output / "suggestions.csv", suggestions)
    write_csv(output / "attempts.csv", attempts)
    write_csv(output / "candidates.csv", candidates)
    with (output / "results.jsonl").open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    completion = {"planned_comparisons": len(jobs), "completed_comparisons": len(rows),
                  "physical_runs": len({r["run_id"] for r in rows}), "complete": len(rows) == len(jobs)}
    atomic_json(output / "completion.json", completion)
    payload = json.dumps({"summary": summary, "rows": rows, "suggestions": suggestions}, ensure_ascii=True).replace("<", "\\u003c")
    overview = html.escape(json.dumps(completion, ensure_ascii=False))
    workers = manifest.get("execution", {}).get("workers", 1)
    execution_note = (f"Exécution : {workers} cas simultanés. Les durées et budgets sont mesurés sous charge concurrente ; "
                      "ils ne décrivent pas la latence d’une image traitée seule. Le budget peut arrêter la recherche plus tôt."
                      if workers > 1 else "Exécution séquentielle : un seul cas traité à la fois.")
    page = r"""<!doctype html><html lang="fr"><meta charset="utf-8">
<title>PixSeek — expériences de compression photo</title>
<style>body{font:14px system-ui;margin:28px;color:#152239;background:#f5f7fb}h1{font-size:25px}p{max-width:1100px;line-height:1.55}.controls{display:flex;gap:12px;flex-wrap:wrap;margin:20px 0}input,select,button{padding:9px;border:1px solid #bec9d8;border-radius:6px;background:white}section{overflow:auto;max-height:70vh;background:white;border:1px solid #ccd5e2;margin:16px 0}table{border-collapse:collapse;white-space:nowrap;width:100%}th,td{text-align:right;padding:8px 11px;border-bottom:1px solid #e4e9f1}th{position:sticky;top:0;background:#e8effb;cursor:pointer}td:first-child,th:first-child{text-align:left}tr:hover{background:#f1f6ff}.note{color:#4a5b74}a{color:#175bc3}code{background:#e8eef8;padding:3px}</style>
<h1>Expériences de compression photo</h1><p id="completion">OVERVIEW</p>
<p class="note">EXECUTION_NOTE</p>
<p>Les gains incluent les originaux conservés (gain nul). Les scores « compressed » portent uniquement sur les sorties compressées acceptées. « primary_candidate » décrit le candidat du codec testé, même si le JPEG→JXL sans perte est finalement choisi. Un score de sortie de 100 peut désigner l’original conservé.</p>
<p class="note">Budget souple de ALGO.md : arrêt avant le prochain essai sur régions à 80 % du budget. Un essai complet et la validation finale peuvent dépasser ce budget. Les temps comprennent préparation, décodage, métrique et vérifications. Le JPEG→JXL sans perte ne compte pas comme un essai d’optimisation. Les comparaisons identiques partagent un même run_id, sans réutiliser de temps d’encodages intermédiaires.</p>
<p><a href="results.csv">Résultats CSV</a> · <a href="summary.csv">Synthèse CSV</a> · <a href="attempts.csv">Chaque essai</a> · <a href="candidates.csv">Candidats finaux</a> · <a href="suggestions.csv">Suggestions CSV</a> · <a href="manifest.json">Conditions et versions</a></p>
<div class="controls"><select id="experiment"><option value="">Toutes les expériences</option></select><select id="codec"><option value="">Tous les codecs</option></select><select id="mode"><option value="">Tous les modes</option></select><select id="size_group"><option value="">Toutes les tailles</option></select><input id="filter" placeholder="Filtrer les lignes"><button id="reset">Réinitialiser</button></div>
<h2>Synthèse comparative</h2><p id="summary-count"></p><section id="summary"></section>
<h2>Suggestions provisoires</h2><p>Meilleur gain pondéré parmi les valeurs testées, puis durée moyenne et nombre d’essais. Valeurs comparées à couverture égale et sans erreur. Ces balayages isolés ne mesurent pas les interactions entre hyperparamètres ; une configuration combinée doit être validée par une nouvelle exécution. La fréquence des dépassements reste à examiner selon la contrainte de temps.</p><section id="suggestions"></section>
<h2>Résultats par photo</h2><div class="controls"><button id="previous">Page précédente</button><button id="next">Page suivante</button><select id="page-size"><option>50</option><option selected>100</option><option>250</option><option>500</option></select><span id="rows-count"></span></div><section id="rows"></section>
<script>const data=PAYLOAD;let order={},page=0;const ids=['experiment','codec','mode','size_group'];function refilter(){page=0;render()}for(const id of ids){const el=document.getElementById(id);for(const v of [...new Set(data.summary.map(r=>r[id]))].sort()){const o=document.createElement('option');o.value=v;o.textContent=v;el.append(o)}el.onchange=refilter}document.getElementById('filter').oninput=refilter;document.getElementById('page-size').onchange=refilter;document.getElementById('previous').onclick=()=>{page--;render()};document.getElementById('next').onclick=()=>{page++;render()};document.getElementById('reset').onclick=()=>{ids.forEach(id=>document.getElementById(id).value='');document.getElementById('filter').value='';order={};refilter()};
function renderTable(id,rows){const host=document.getElementById(id);host.replaceChildren();const size=Number(document.getElementById('page-size').value);if(id==='rows'){page=Math.max(0,Math.min(page,Math.ceil(rows.length/size)-1));document.getElementById('previous').disabled=page===0;document.getElementById('next').disabled=(page+1)*size>=rows.length;document.getElementById('rows-count').textContent=rows.length?`${page*size+1}–${Math.min((page+1)*size,rows.length)} / ${rows.length} lignes`:'0 ligne'}if(!rows.length){host.textContent='Aucun résultat';return}const cols=Object.keys(rows[0]);const table=document.createElement('table'),head=document.createElement('thead'),tr=document.createElement('tr');for(const col of cols){const th=document.createElement('th');th.textContent=col;th.onclick=()=>{const old=order[id];order[id]={col,dir:old?.col===col?-old.dir:1};render()};tr.append(th)}head.append(tr);table.append(head);const sorted=[...rows],s=order[id];if(s)sorted.sort((a,b)=>{let x=a[s.col]??'',y=b[s.col]??'';const numeric=v=>typeof v==='number'||typeof v==='string'&&/^-?\d+(\.\d+)?$/.test(v);return s.dir*(numeric(x)&&numeric(y)?Number(x)-Number(y):String(x).localeCompare(String(y),undefined,{numeric:true}))});const body=document.createElement('tbody');for(const row of id==='rows'?sorted.slice(page*size,(page+1)*size):sorted){const tr=document.createElement('tr');for(const col of cols){const td=document.createElement('td'),v=row[col];td.textContent=v===null?'':typeof v==='number'&&!Number.isInteger(v)?v.toFixed(3):String(v);tr.append(td)}body.append(tr)}table.append(body);host.append(table)}
function render(){const term=document.getElementById('filter').value.toLowerCase();for(const id of ['summary','rows','suggestions']){const rows=data[id].filter(r=>ids.every(k=>!document.getElementById(k).value||r[k]===undefined||String(r[k])===document.getElementById(k).value)&&(!term||Object.values(r).join(' ').toLowerCase().includes(term)));renderTable(id,rows);if(id==='summary')document.getElementById('summary-count').textContent=rows.length+' lignes'}}render();</script></html>"""
    (output / "report.html").write_text(page.replace("OVERVIEW", overview).replace("EXECUTION_NOTE", html.escape(execution_note)).replace("PAYLOAD", payload), encoding="utf-8")
    return completion
