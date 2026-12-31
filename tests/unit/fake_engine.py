"""A stand-in for snappy-engine that speaks protocol 1, for engine_client tests.

Behaviour is chosen by argv[1]:
  echo          replies ok with the request's params (method "sleep" waits params.ms first;
                method "progress" first sends a progress message carrying params.progress;
                method "busy" says every 50 ms for params.ms that it is alive;
                method "say" first says params.lines, whatever they are, with ID for the request's number;
                params.silent leaves its own reply out)
  mute          never says that it is ready
  deaf          says that it is ready, and reads nothing
  crash         sends ready, then exits on the first request (or at once with "crash-now")
  protocol2     announces protocol 2
  fail          answers every request with an error: its method's name, or what "cancelled" and "unchanged" say
  log           appends each start to the file in argv[2], then behaves like echo
"""

import json
import os
import sys
import time

mode = sys.argv[1]
if mode == "log":
    with open(sys.argv[2], "a", encoding="utf-8") as log:
        log.write(f"{time.monotonic()}\n")
    mode = sys.argv[3] if len(sys.argv) > 3 else "echo"
if mode == "crash-now":
    sys.exit(3)
if mode == "mute":
    time.sleep(60)
print(
    json.dumps(
        {"event": "ready", "protocol": 2 if mode == "protocol2" else 1, "engine": "fake", "capabilities": ["probe"]}
    ),
    flush=True,
)
if mode == "deaf":
    time.sleep(60)
controls = []
for line in sys.stdin:
    message = json.loads(line)
    if "control" in message:
        if message["control"] == "shutdown":
            break
        controls.append(message)
        continue
    if mode == "crash":
        print("boom", file=sys.stderr, flush=True)
        sys.exit(3)
    if mode == "fail":
        method = message["method"]
        error = {"code": "AQE-ENGINE-CANCELLED" if method == "cancelled" else "X", "message": method}
        if method == "unchanged":
            error["detail"] = {"unchanged": True}
        progress = {"id": message["id"], "progress": {"ffmpeg_equivalent": ["ffmpeg", "-y"]}}
        print(json.dumps(progress), json.dumps({"id": message["id"], "error": error}), sep="\n", flush=True)
        continue
    if message["method"] == "render" and "made" in message["params"]:  # a file that is made in spite of a cancel
        time.sleep(0.1)
        if not message["params"].get("untouched"):
            with open(message["params"]["made"], "w") as made:
                made.write("sound")
        print(json.dumps({"id": message["id"], "ok": {"output": message["params"]["made"]}}), flush=True)
        continue
    if message["method"] == "say":
        for said in message["params"]["lines"]:
            sys.stdout.buffer.write(said.replace("ID", str(message["id"])).encode("latin-1") + b"\n")
        sys.stdout.buffer.flush()
        if message["params"].get("silent"):
            continue
    if message["method"] == "sleep":
        time.sleep(message["params"]["ms"] / 1000)
    if message["method"] == "busy":
        for _ in range(message["params"]["ms"] // 50):
            time.sleep(0.05)
            print(json.dumps({"event": "alive"}), flush=True)
    if message["method"] == "progress":
        print(json.dumps({"id": message["id"], "progress": message["params"]["progress"]}), flush=True)
    print(
        json.dumps(
            {
                "id": message["id"],
                "ok": {
                    "params": message["params"],
                    "key": message.get("key"),
                    "lane": message["lane"],
                    "controls": controls,
                    "workers": os.environ["SNAPPY_BACKGROUND_WORKERS"],
                },
            }
        ),
        flush=True,
    )
