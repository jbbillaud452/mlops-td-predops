"""Tiny function-call tracer: a poor man's Kubeflow lineage for Airflow tasks.

Every call to a function defined in src/ is recorded (sys.setprofile), with a
*fingerprint* of its arguments and return value: type, shape, data hash, a few
stats. Same hash = same data; new hash = the object was transformed. Events of
all tasks of one DAG run land in the same JSONL file, so `trace_view` can show
how objects evolve across tasks.

    with trace("train"):
        main()
"""
import contextlib
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

SRC = str(Path(__file__).resolve().parent)
TRACE_DIR = Path(os.getenv("TRACE_DIR", Path(SRC).parent / "traces"))


def run_file() -> Path:
    # Airflow run ids hold ':' and '+', which Windows bind mounts reject.
    run_id = re.sub(r"[^\w.-]", "_", os.getenv("LAB_RUN_ID", "local"))
    return TRACE_DIR / f"{run_id}.jsonl"


def fingerprint(obj) -> dict:
    """Small, JSON-safe summary of an object: enough to follow it, never the data itself."""
    import numpy as np
    import pandas as pd

    fp = {"type": type(obj).__name__}
    if isinstance(obj, (pd.DataFrame, pd.Series)):
        fp["shape"] = list(obj.shape)
        fp["hash"] = hashlib.md5(pd.util.hash_pandas_object(obj).values.tobytes()).hexdigest()[:8]
        if len(obj):
            fp["range"] = [str(obj.index[0])[:10], str(obj.index[-1])[:10]]
        if isinstance(obj, pd.DataFrame):
            fp["mean"] = {str(c): round(float(v), 2) for c, v in obj.select_dtypes("number").mean().items()}
        elif len(obj) and obj.dtype.kind in "if":
            fp["mean"] = round(float(obj.mean()), 2)
    elif isinstance(obj, np.ndarray):
        fp |= {"shape": list(obj.shape), "hash": hashlib.md5(obj.tobytes()).hexdigest()[:8]}
    elif hasattr(obj, "aic") and hasattr(obj, "model"):  # fitted statsmodels results
        m = obj.model
        fp |= {"order": list(getattr(m, "order", [])), "seasonal": list(getattr(m, "seasonal_order", [])),
               "aic": round(float(obj.aic), 1), "nobs": int(obj.nobs)}
    elif isinstance(obj, (int, float, str, bool)) or obj is None:
        fp["value"] = obj if not isinstance(obj, str) else obj[:80]
    elif isinstance(obj, dict):
        fp["keys"] = [str(k) for k in list(obj)[:10]]
        scalars = {str(k): round(v, 3) if isinstance(v, float) else v if not isinstance(v, str) else v[:40]
                   for k, v in obj.items() if isinstance(v, (int, float, str, bool))}
        if scalars:
            fp["value"] = scalars
    elif isinstance(obj, (list, tuple)):
        fp["len"] = len(obj)
        if len(obj) <= 3:
            fp["items"] = [_safe_fp(x) for x in obj]
    else:
        fp["repr"] = repr(obj)[:80]
    return fp


def _safe_fp(obj) -> dict:
    try:
        return fingerprint(obj)
    except Exception as e:  # tracing must never break the job
        return {"type": type(obj).__name__, "error": str(e)[:60]}


@contextlib.contextmanager
def trace(step: str):
    step = os.getenv("AIRFLOW_CTX_TASK_ID", step)  # inside Airflow, name the step after its task
    events, starts = [], []

    def profiler(frame, event, arg):
        if event not in ("call", "return"):
            return
        code = frame.f_code
        if (not code.co_filename.startswith(SRC) or code.co_filename == __file__
                or code.co_name.startswith("<") or code.co_flags & 0x20):  # skip lambdas, comprehensions, generators
            return
        fn = f"{Path(code.co_filename).stem}.{code.co_qualname}"
        if event == "call":
            names = code.co_varnames[:code.co_argcount + code.co_kwonlyargcount]
            args = {n: _safe_fp(frame.f_locals[n]) for n in names if n in frame.f_locals and n != "self"}
            starts.append(time.perf_counter())
            events.append({"step": step, "event": "call", "fn": fn, "depth": len(starts), "args": args})
        else:
            ms = round((time.perf_counter() - starts.pop()) * 1000, 1)
            events.append({"step": step, "event": "return", "fn": fn, "depth": len(starts) + 1,
                           "ms": ms, "result": _safe_fp(arg)})

    sys.setprofile(profiler)
    try:
        yield
    finally:
        sys.setprofile(None)
        path = run_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
        try:  # one write call, so parallel tasks of the same run don't cut each other's lines
            os.write(fd, "".join(json.dumps(e, default=str) + "\n" for e in events).encode())
        finally:
            os.close(fd)
        print(f"\n--- trace of step '{step}' -> {path} ---")
        for e in call_tree(events):
            print(f"{'  ' * (e['depth'] - 1)}{e['fn']}  {e['ms']} ms  -> {e['result']}")


def call_tree(events: list) -> list:
    """Return events in call order (parents first), each carrying its call's args."""
    out, stacks = [], {}
    for e in events:
        stack = stacks.setdefault(e["step"], [])  # one stack per task: parallel tasks may interleave
        if e["event"] == "call":
            stack.append(len(out))
            out.append(e)
        elif stack:
            i = stack.pop()
            out[i] = {**e, "args": out[i]["args"]}
    return [e for e in out if e["event"] == "return"]
