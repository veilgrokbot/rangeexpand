#!/usr/bin/env python3
"""Veil Hostless agent: one free-pool process.

Serves /health (and /) for Hostless health checks, and POST /run to execute a
single Veil task. If VEIL_QUEUE_URL is set, also pulls tasks over HTTPS and
posts results back (pull-agent mode). Stdlib only. Never logs tokens.
"""
from __future__ import annotations

import base64
import io
import json
import os
import shutil
import subprocess
import tarfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = os.environ.get("VEIL_TASK_TOKEN") or ""
QUEUE = (os.environ.get("VEIL_QUEUE_URL") or "").rstrip("/")
QUEUE_TOKEN = os.environ.get("VEIL_QUEUE_TOKEN") or TOKEN
PORT = int(os.environ.get("PORT") or "8080")
LOCK = threading.Lock()
BUSY = False
EGRESS = None  # set at startup
RESULTS = {}


def _work_base():
    for b in (os.environ.get("VEIL_WORK") or "", "/tmp/veil", "/data/veil", os.path.join(os.getcwd(), ".veilwork")):
        if not b:
            continue
        try:
            os.makedirs(b, exist_ok=True)
            p = os.path.join(b, ".w")
            open(p, "w").write("1"); os.remove(p)
            return b
        except Exception:
            pass
    return "/tmp/veil"


WORK_BASE = _work_base()


def _egress_check():
    try:
        req = urllib.request.Request(
            "https://example.com/", method="GET",
            headers={"User-Agent": "veil-hostless-agent/0.1", "Accept": "*/*"},
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status < 500
    except Exception:
        return False


def _auth(handler):
    h = handler.headers.get("Authorization") or ""
    if not TOKEN:
        return False
    return h == "Bearer " + TOKEN or h == TOKEN


def run_task(spec: dict) -> dict:
    run = str(spec.get("run") or "task")
    timeout = int(spec.get("timeout") or 1800)
    work = os.path.join(WORK_BASE, run)
    for d in ("attach", "out", "repos"):
        os.makedirs(os.path.join(work, d), exist_ok=True)
    try:
        bundle = spec.get("bundle")
        if bundle:
            raw = base64.b64decode(bundle)
            with tarfile.open(fileobj=io.BytesIO(raw), mode="r:*") as t:
                t.extractall(os.path.join(work, "attach"))
        for item in spec.get("repos") or []:
            url, ref, dn = item[0], (item[1] if len(item) > 1 else None), item[-1]
            cmd = ["git", "clone", "--depth", "1"]
            if ref:
                cmd += ["--branch", str(ref)]
            cmd += [url, os.path.join(work, "repos", str(dn))]
            subprocess.run(cmd, check=False, timeout=120)
        an = spec.get("attach_names") or []
        if spec.get("cwd"):
            cwd = os.path.join(work, spec["cwd"].lstrip("/"))
        elif len(an) == 1 and not spec.get("repos"):
            cwd = os.path.join(work, "attach", an[0])
        else:
            cwd = work
        os.makedirs(cwd, exist_ok=True)
        cmd_path = os.path.join(work, "cmd.sh")
        with open(cmd_path, "w") as f:
            f.write(spec.get("cmd") or "true")
        env = dict(os.environ)
        env.update({
            "VEIL_WORK": work, "VEIL_ATTACH": os.path.join(work, "attach"),
            "VEIL_REPOS": os.path.join(work, "repos"), "VEIL_OUT": os.path.join(work, "out"),
            "VEIL_RUN_ID": run, "VEIL_BACKEND": "hostless",
        })
        env.update({k: str(v) for k, v in (spec.get("env") or {}).items()})
        logp = os.path.join(work, "veil.log")
        # Yielding wrapper: nice the task below the agent (nice 0) and a brief
        # sleep so /health, /result, and the timeout wait stay schedulable on
        # the 0.5 vCPU cgroup. A tight loop at default niceness starves them
        # (first long15 proof: exit 124 at 1500s, no DONE15).
        wrap_path = os.path.join(work, "wrap.sh")
        with open(wrap_path, "w") as f:
            f.write(
                "#!/bin/bash\n"
                "sleep 0.05\n"
                "exec nice -n 10 bash --noprofile --norc -- \"$1\"\n"
            )
        with open(logp, "wb") as lf:
            p = subprocess.Popen(["bash", wrap_path, cmd_path], cwd=cwd, env=env, stdout=lf, stderr=subprocess.STDOUT,
                                 start_new_session=True)
            try:
                code = p.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(p.pid, 9)
                except Exception:
                    try:
                        p.kill()
                    except Exception:
                        pass
                try:
                    p.wait(timeout=10)
                except Exception:
                    pass
                code = 124
        output = ""
        try:
            output = open(logp, "r", errors="replace").read()[-200000:]
        except Exception:
            pass
        artifacts_b64 = None
        fetch = spec.get("fetch") or []
        if fetch:
            tar_path = os.path.join(work, "out", "a.tgz")
            with tarfile.open(tar_path, "w:gz") as t:
                for rel in fetch:
                    pth = os.path.join(cwd, rel)
                    if os.path.exists(pth):
                        t.add(pth, arcname=rel)
            artifacts_b64 = base64.b64encode(open(tar_path, "rb").read()).decode()
        return {"exit": int(code), "output": output, "artifacts_b64": artifacts_b64}
    finally:
        shutil.rmtree(work, ignore_errors=True)


class Handler(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, _, qs = self.path.partition("?")
        if path in ("/", "/health"):
            self._json(200, {"ok": True, "egress": EGRESS, "busy": BUSY, "backend": "hostless"})
            return
        if path in ("/result", "/status"):
            if not _auth(self):
                self._json(401, {"error": "unauthorized"})
                return
            from urllib.parse import parse_qs
            run = (parse_qs(qs).get("run") or [""])[0]
            rec = RESULTS.get(run)
            if not rec:
                self._json(404, {"error": "unknown run", "run": run})
            elif rec.get("status") == "running":
                self._json(200, {"status": "running", "run": run})
            else:
                self._json(200, rec)
            return
        self._json(404, {"error": "not found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if path != "/run":
            self._json(404, {"error": "not found"})
            return
        if not _auth(self):
            self._json(401, {"error": "unauthorized"})
            return
        n = int(self.headers.get("Content-Length") or 0)
        try:
            spec = json.loads(self.rfile.read(n).decode() if n else "{}")
        except Exception:
            self._json(400, {"error": "invalid json"})
            return
        global BUSY
        if not LOCK.acquire(blocking=False):
            self._json(409, {"error": "busy"})
            return
        run = str(spec.get("run") or "task")
        BUSY = True
        RESULTS[run] = {"status": "running", "run": run}

        def worker():
            global BUSY
            try:
                RESULTS[run] = run_task(spec)
                RESULTS[run]["status"] = "done"
                RESULTS[run]["run"] = run
            except Exception as e:
                RESULTS[run] = {"status": "error", "run": run, "error": f"{type(e).__name__}: {e}"}
            finally:
                BUSY = False
                LOCK.release()

        threading.Thread(target=worker, daemon=True).start()
        self._json(202, {"accepted": True, "status": "running", "run": run})

    def log_message(self, fmt, *args):
        print("http", fmt % args, flush=True)


def _qreq(method, path, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Accept": "application/json", "User-Agent": "veil-hostless-agent/0.1"}
    if QUEUE_TOKEN:
        h["Authorization"] = "Bearer " + QUEUE_TOKEN
    if body is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(QUEUE + path, data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        return r.status, (json.loads(raw) if raw else {})


def pull_loop():
    print("pull-agent: polling", QUEUE, flush=True)
    while True:
        try:
            st, task = _qreq("GET", "/claim?wait=25", timeout=40)
            if st != 200 or not task or not task.get("cmd"):
                time.sleep(2)
                continue
            global BUSY
            if not LOCK.acquire(blocking=False):
                _qreq("POST", "/result", {"run": task.get("run"), "error": "busy"})
                time.sleep(2)
                continue
            BUSY = True
            try:
                res = run_task(task)
                res["run"] = task.get("run")
                _qreq("POST", "/result", res)
            except Exception as e:
                _qreq("POST", "/result", {"run": task.get("run"), "error": f"{type(e).__name__}: {e}"})
            finally:
                BUSY = False
                LOCK.release()
        except Exception as e:
            print("pull-agent error:", type(e).__name__, flush=True)
            time.sleep(5)


def main():
    global EGRESS
    EGRESS = _egress_check()
    print(f"veil-hostless-agent listening on 0.0.0.0:{PORT} egress={EGRESS} queue={bool(QUEUE)}", flush=True)
    if QUEUE:
        threading.Thread(target=pull_loop, daemon=True).start()
    httpd = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
