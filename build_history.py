"""Local, per-assembly snapshots. Never prune or overwrite a previous build."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from tempfile import mkdtemp

JST = timezone(timedelta(hours=9), "JST")


def write_json(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False),
                    encoding="utf-8")
    temp.replace(path)


@contextmanager
def revision(root, recipe, checks, **options):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    now = datetime.now(JST)
    folder = Path(mkdtemp(prefix=now.strftime("%Y%m%d-%H%M%S.%f-JST-"), dir=root))
    log = dict(started_at_jst=now.isoformat(), status="running", **options)
    write_json(folder/"log.json", log)
    try:
        copyfile(recipe, folder/"recipe.json")
        try:
            write_json(folder/"checks.json", checks)
        except (TypeError, ValueError) as error:
            # Preserve the engine's specific validation error for invalid inputs.
            log["checks_error"] = str(error)
        yield folder
        report = json.loads((folder/"report.json").read_text(encoding="utf-8"))
        log.update(status="passed" if report["ok"] else "rejected",
                   failures=report["failures"])
    except BaseException as error:
        log.update(status="error", error=type(error).__name__ + ": " + str(error))
        raise
    finally:
        model = folder/"model.glb"
        if model.is_file():
            digest = sha256()
            with model.open("rb") as stream:
                for block in iter(lambda: stream.read(1048576), b""):
                    digest.update(block)
            log["model_sha256"] = digest.hexdigest()
        log["finished_at_jst"] = datetime.now(JST).isoformat()
        write_json(folder/"log.json", log)
