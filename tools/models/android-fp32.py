"""Package the original XLM-R/ViT weights for Android, with a disk-backed vocabulary."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

import onnx


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def package(source, compact, destination):
    if compact.resolve() == destination.resolve():
        raise ValueError("Use a separate staging directory.")
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8-sig"))
    weights = ("visual/model.onnx", "textual/model.onnx")
    for relative in weights:
        expected = next(item for item in manifest["files"] if item["path"] == relative)
        if digest(source / "xlmr" / relative) != expected["sha256"]:
            raise ValueError(f"Unexpected desktop weights: {relative}")
    for item in json.loads((compact / "asset-index.json").read_text(encoding="utf-8-sig")):
        if item["Path"] in ("models/manifest.json", *("models/xlmr/" + name for name in weights)):
            continue
        path = destination / item["Path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(compact / item["Path"], path)
        if digest(path) != item["Sha256"].lower():
            raise ValueError(f"Invalid mobile asset: {path.name}")

    xlmr = destination / "models/xlmr"
    (xlmr / "visual").mkdir(exist_ok=True)
    shutil.copyfile(source / "xlmr/visual/model.onnx", xlmr / "visual/model.onnx")
    model = onnx.load(source / "xlmr/textual/model.onnx")
    graph = model.graph
    table = next(t for t in graph.initializer if t.name.endswith(".word_embeddings.weight"))
    # Each query needs at most 77 rows. Move only this Gather out of ONNX so that
    # loading the text encoder never allocates the entire 768 MB table on the phone.
    (gather,) = (n for n in graph.node if table.name in n.input)
    ids = next(t for t in graph.input if t.name == gather.input[1])
    if (gather.op_type != "Gather" or list(table.dims) != [250002, 768]
            or table.data_type != onnx.TensorProto.FLOAT or len(table.raw_data) != 250002 * 768 * 4
            or any(attr.name == "axis" and attr.i != 0 for attr in gather.attribute)):
        raise ValueError("Unexpected XLM-R vocabulary layout")
    (xlmr / "textual/words.f32").write_bytes(table.raw_data)
    shape = [d.dim_param or d.dim_value for d in ids.type.tensor_type.shape.dim]
    graph.input.append(onnx.helper.make_tensor_value_info("word_vectors", onnx.TensorProto.FLOAT, [*shape, 768]))
    for node in graph.node:
        for i, name in enumerate(node.input):
            if name == gather.output[0]:
                node.input[i] = "word_vectors"
    graph.node.remove(gather)
    graph.initializer.remove(table)
    onnx.checker.check_model(model)
    onnx.save(model, xlmr / "textual/model.onnx")
    manifest.update(id=manifest["id"] + "-android-fp32",
                    preprocessingVersion="android-224-center-rgb-unigram-fp32-v1",
                    files=[dict(path=p.relative_to(xlmr).as_posix(), size=p.stat().st_size,
                                sha256=digest(p), url="") for p in sorted(xlmr.rglob("*")) if p.is_file()])
    (destination / "models/manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    index = [dict(Path=p.relative_to(destination).as_posix(), Size=p.stat().st_size, Sha256=digest(p))
             for p in sorted(destination.rglob("*")) if p.is_file() and p.name != "asset-index.json"]
    (destination / "asset-index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    print("FP32 Android assets ready:", sum(item["Size"] for item in index), "bytes")


if __name__ == "__main__":
    package(*map(Path, sys.argv[1:]))
