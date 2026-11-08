"""A-8 backend review: small read-only experiments (stdlib + pre-installed jsonschema/PyYAML only).

Usage (from anywhere): python -I a8_experiments.py <repo_root>

Sections
  1. Schema gap probes: synthetic messages that the v0.3 contracts ACCEPT (or REJECT) and that the
     review argues they should not (or should). Output lines are labelled EXPECTED/UNEXPECTED
     relative to the review's claim, not PASS/FAIL of the contracts.
  2. Per-message cost on the Python side: VTM1 framing, json.dumps/loads of realistic headers,
     jsonschema validation of the same headers, blob slicing.
  3. WebSocket client-to-server unmasking cost for one 640x360 RGBA frame in pure Python
     (what happens if the websockets C speedups are missing).
  4. Windows clock resolution and asyncio behaviour on Python 3.11: time.monotonic resolution,
     asyncio.sleep lateness, worker-thread -> event-loop handoff latency with and without a
     GIL-holding background thread.
  5. Flow-control SIMULATION (a model, not a measurement of any system): processed rate and
     capture-to-result latency for maxInFlight 1 vs 2 at 30 and 60 fps camera rates.

All data is synthetic. No customer data, no camera frames, no network use.
"""
import asyncio
import copy
import glob
import hashlib
import json
import os
import platform
import random
import statistics
import struct
import sys
import threading
import time

import yaml
import jsonschema
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

root = sys.argv[1]
cdir = os.path.join(root, "contracts")
BASE = "file:///contracts/"
API_URI = BASE + "session-api.openapi.yaml"

print("python", sys.version.split()[0], "|", platform.platform(), "| jsonschema", jsonschema.__version__)
print("cpu_count", os.cpu_count(), "| switchinterval_s", sys.getswitchinterval())

schemas, resources = {}, []
for f in sorted(glob.glob(os.path.join(cdir, "*.schema.json"))):
    s = json.load(open(f, encoding="utf-8"))
    schemas[os.path.basename(f).split(".")[0]] = s
    r = Resource.from_contents(s)
    resources += [(s["$id"], r), (BASE + os.path.basename(f), r)]
api = yaml.safe_load(open(os.path.join(cdir, "session-api.openapi.yaml"), encoding="utf-8"))
resources.append((API_URI, Resource(contents=api, specification=DRAFT202012)))
registry = Registry().with_resources(resources)


def validator(schema):
    return Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())


ENV = validator(schemas["stream-envelope"])


def comp(name):
    return validator({"$ref": API_URI + "#/components/schemas/" + name})


# ------------------------------------------------------------------ 1. schema gap probes
print("\n=== 1. Schema gap probes (claim -> observed)")
unexpected = 0


def probe(label, v, inst, claim_accepts):
    global unexpected
    errs = list(v.iter_errors(inst))
    accepted = not errs
    ok = accepted == claim_accepts
    unexpected += not ok
    print(f"{'EXPECTED  ' if ok else 'UNEXPECTED'} {'accepted' if accepted else 'rejected'}: {label}"
          + ("" if accepted else f"  [{errs[0].message[:90]}]"))


SID = "AbCdEfGhIjKlMnOpQrStUv"


def env(**kw):
    return {"contractVersion": "0.2.0", "sessionId": SID, "seq": 0, **kw}


frame = env(type="frame", frameId=42, timestampMs=1234.5,
            payload={"width": 640, "height": 360, "pixelFormat": "RGBA8", "captureWidth": 1280, "captureHeight": 720, "ref": "msg:px"},
            blobs=[{"id": "px", "byteOffset": 0, "byteLength": 921600, "dtype": "uint8", "shape": [360, 640, 4]}])
ack = env(type="hello_ack", frameId=None,
          payload={"contracts": {"stream-envelope": "0.2.0"}, "maxInFlight": 1, "stages": {"perception": {"kind": "mock", "status": "ok"}}})
probe("hello_ack WITHOUT processWidth/processHeight (SEC-07 limit 5 then undefined)", ENV, ack, True)
probe("hello with contracts = {} (no required contract keys)", ENV,
      env(type="hello", payload={"contracts": {}, "capture": {"width": 1280, "height": 720}, "maxInFlight": 1}), True)
probe("hello maxInFlight = 4 (ADR-0002 says max 2)", ENV,
      env(type="hello", payload={"contracts": {}, "capture": {"width": 1280, "height": 720}, "maxInFlight": 4}), True)
probe("envelope sessionId 's1' (SessionIdString would reject)", ENV, {**frame, "sessionId": "s1"}, True)
probe("SessionIdString rejects 's1'", comp("SessionIdString"), "s1", False)
probe("stream error payload with free-form code and value-echoing message", ENV,
      env(type="error", payload={"code": "Bad Thing!", "message": "userHeightCm=172 invalid", "fatal": False}), True)
probe("HTTP Error with the same free-form code", comp("Error"), {"code": "Bad Thing!", "message": "x"}, False)
f2 = copy.deepcopy(frame); f2["blobs"][0].update(byteLength=0, shape=[0, 0, 4])
probe("frame blob with shape [0,0,4] and byteLength 0", ENV, f2, True)
f2 = copy.deepcopy(frame); f2["payload"]["width"] = 320
probe("frame payload width 320 but blob shape width 640 (cross-field, C-0 only)", ENV, f2, True)
probe("message type 'heartbeat' (no liveness message exists)", ENV, env(type="heartbeat", payload={}), False)
probe("message type 'session_state' (no state-change message exists)", ENV, env(type="session_state", payload={"state": "active"}), False)
probe("session_ended carrying receipt fields (verified/categories)", ENV,
      env(type="session_ended", payload={"reason": "idle_timeout", "deletedAt": "2026-11-08T12:05:00Z", "verified": True}), False)
perc_blob = env(type="perception_frame", frameId=1, timestampMs=1.0,
                payload={"contractVersion": "0.2.0", "sessionId": SID, "frameId": 1, "timestampMs": 1.0,
                         "image": {"width": 1280, "height": 720}, "source": {"kind": "mock", "name": "m"},
                         "persons": [], "primaryTrackId": None},
                blobs=[{"id": "mask0", "byteOffset": 3, "byteLength": 36864 * 4, "dtype": "float32", "shape": [144, 256]}])
probe("float32 mask blob at byteOffset 3 (no alignment rule; JS Float32Array view would throw)", ENV, perc_blob, True)
probe("Selection with 10000 productIds (no bounds)", comp("Selection"), {"productIds": [f"p{i}" for i in range(10000)]}, True)
print("UNEXPECTED count:", unexpected)

# ------------------------------------------------------------------ 2. per-message cost
print("\n=== 2. Per-message cost (Python side, single thread, best of 5 repeats)")


def bench(label, fn, n):
    best = float("inf")
    for _ in range(5):
        t0 = time.perf_counter()
        for _ in range(n):
            fn()
        best = min(best, (time.perf_counter() - t0) / n)
    print(f"{label:<72} {best * 1e6:9.1f} us")
    return best


rng = random.Random(7)
NAMES = [f"lm_{i}" for i in range(33)]
primary = {
    "trackId": 0, "bbox": [400.5, 50.25, 300.0, 650.0], "confidence": 0.93, "filtered": True,
    "pose2d": [{"name": n, "x": rng.uniform(0, 1280), "y": rng.uniform(0, 720), "confidence": rng.random(), "visibility": rng.random()} for n in NAMES],
    "pose3d": [{"name": n, "x": rng.uniform(-1, 1), "y": rng.uniform(-1, 1), "z": rng.uniform(-1, 1), "space": "hip_relative_m"} for n in NAMES],
    "hands": [{"side": s, "landmarks2d": [{"name": f"h{i}", "x": rng.uniform(0, 1280), "y": rng.uniform(0, 720), "confidence": rng.random()} for i in range(21)],
               "landmarks3d": [{"name": f"h{i}", "x": rng.random(), "y": rng.random(), "z": rng.random(), "space": "hip_relative_m"} for i in range(21)]}
              for s in ("left", "right")],
    "segmentation": {"encoding": "uint8", "width": 256, "height": 144, "ref": "msg:mask0"},
}
perception = {"contractVersion": "0.2.0", "sessionId": SID, "frameId": 42, "timestampMs": 1234.5,
              "image": {"width": 1280, "height": 720, "processedWidth": 640, "processedHeight": 360, "calibrationId": None},
              "source": {"kind": "mock", "name": "MockPerceptionSource"}, "primaryTrackId": 0,
              "persons": [primary, {"trackId": 1, "bbox": [900, 80, 200, 600], "confidence": 0.7}],
              "timings": {"pose": 21.0, "hands": 9.5, "segmentation": 11.2, "filter": 0.4}}
perc_env = env(type="perception_frame", frameId=42, timestampMs=1234.5, payload=perception,
               blobs=[{"id": "mask0", "byteOffset": 0, "byteLength": 36864, "dtype": "uint8", "shape": [144, 256]}])
body = {"contractVersion": "0.2.0", "sessionId": SID, "frameId": 42, "timestampMs": 1234.5,
        "representation": "proxy_capsules", "trackingState": "tracking",
        "coordinateSpace": {"frame": "camera", "handedness": "right", "units": "m", "up": "-y", "forward": "+z", "calibrationId": None},
        "scale": {"metric": False, "method": "none"},
        "skeleton": {"joints": [{"name": n, "position": [rng.random(), rng.random(), 2 + rng.random()]} for n in NAMES]},
        "mesh": {"ref": "res:mesh-3", "version": 3, "posed": False, "vertexCount": 6890, "faceCount": 13776},
        "source": {"kind": "mock", "name": "MockBodyReconstructor"}}
body_env = env(type="body_model", frameId=42, timestampMs=1234.5, payload=body)
for lbl, e in (("frame", frame), ("perception_frame", perc_env), ("body_model", body_env)):
    errs = list(ENV.iter_errors(e))
    print(f"{lbl} example valid against stream-envelope 0.2.0: {not errs}" + ("" if not errs else f" {errs[0].message[:100]}"))

frame_hdr = json.dumps(frame, separators=(",", ":")).encode()
perc_hdr = json.dumps(perc_env, separators=(",", ":")).encode()
body_hdr = json.dumps(body_env, separators=(",", ":")).encode()
print(f"header sizes (compact JSON): frame {len(frame_hdr)} B, perception_frame {len(perc_hdr)} B, body_model {len(body_hdr)} B")
pixels = bytes(921600)
msg = b"VTM1" + struct.pack("<I", len(frame_hdr)) + frame_hdr + pixels
print(f"frame message total {len(msg)} B; blob section starts at byte {8 + len(frame_hdr)} (mod 4 = {(8 + len(frame_hdr)) % 4}, mod 8 = {(8 + len(frame_hdr)) % 8})")


def decode_frame():
    mv = memoryview(msg)
    if mv[:4] != b"VTM1":
        raise ValueError
    (n,) = struct.unpack_from("<I", mv, 4)
    if n > 65536 or n > len(mv) - 8:
        raise ValueError
    h = json.loads(mv[8:8 + n].tobytes())
    b = h["blobs"][0]
    sect = mv[8 + n:]
    if b["byteOffset"] + b["byteLength"] > len(sect):
        raise ValueError
    return sect[b["byteOffset"]:b["byteOffset"] + b["byteLength"]]  # zero-copy view


bench("frame: magic+length check, json.loads header, bounds check, zero-copy view", decode_frame, 20000)
bench("frame: bytes(view) copy of 921600 B pixel blob (memcpy baseline)", lambda: bytes(memoryview(msg)[8 + len(frame_hdr):]), 2000)
bench("perception_frame: json.dumps envelope (compact)", lambda: json.dumps(perc_env, separators=(",", ":")).encode(), 5000)
bench("body_model: json.dumps envelope (compact)", lambda: json.dumps(body_env, separators=(",", ":")).encode(), 5000)
bench("perception_frame: json.loads envelope", lambda: json.loads(perc_hdr), 5000)
bench("jsonschema: validate frame envelope (pre-built validator)", lambda: ENV.validate(frame), 300)
bench("jsonschema: validate perception_frame envelope (pre-built validator)", lambda: ENV.validate(perc_env), 100)
bench("jsonschema: validate body_model envelope (pre-built validator)", lambda: ENV.validate(body_env), 300)
pad_hdr = frame_hdr + b" " * ((-(8 + len(frame_hdr))) % 8)
print(f"padding check: header padded with {len(pad_hdr) - len(frame_hdr)} spaces -> blob section at byte {8 + len(pad_hdr)} (mod 8 = {(8 + len(pad_hdr)) % 8}); "
      f"json.loads(padded) == json.loads(unpadded): {json.loads(pad_hdr) == json.loads(frame_hdr)}")

# ------------------------------------------------------------------ 3. unmasking cost
print("\n=== 3. RFC 6455 client->server unmasking of one 921600 B frame in pure Python")
mask = bytes([0x12, 0x34, 0x56, 0x78])
data = os.urandom(921600)


def unmask_loop():
    return bytes(b ^ mask[i & 3] for i, b in enumerate(data))


def unmask_int():
    m = int.from_bytes(mask * (len(data) // 4), "little")
    return (int.from_bytes(data, "little") ^ m).to_bytes(len(data), "little")


t0 = time.perf_counter(); r1 = unmask_loop(); t1 = time.perf_counter()
r2 = unmask_int(); t2 = time.perf_counter()
print(f"per-byte generator loop: {(t1 - t0) * 1e3:8.1f} ms")
print(f"big-int XOR trick:       {(t2 - t1) * 1e3:8.1f} ms   (results equal: {r1 == r2})")
print("(a C implementation such as the websockets 'speedups' extension is expected to be far below 1 ms; NOT TESTED here, not installed)")

# ------------------------------------------------------------------ 4. clocks, asyncio, GIL
print("\n=== 4. Clocks and asyncio on this machine")
for c in ("monotonic", "perf_counter", "time"):
    i = time.get_clock_info(c)
    print(f"clock {c:<12} implementation={i.implementation:<28} resolution={i.resolution:.9f} s")
steps = []
last = time.monotonic()
while len(steps) < 20:
    now = time.monotonic()
    if now != last:
        steps.append((now - last) * 1e3)
        last = now
print(f"observed time.monotonic() step: min {min(steps):.3f} ms, median {statistics.median(steps):.3f} ms (20 steps)")


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]


stop = threading.Event()


def busy_python():
    x = 0
    while not stop.is_set():
        x += 1


def busy_hashlib():
    buf = bytes(8 * 1024 * 1024)
    while not stop.is_set():
        hashlib.sha256(buf).digest()  # releases the GIL for large buffers


async def measure(n=200):
    loop = asyncio.get_running_loop()
    late = []
    for _ in range(n):
        t0 = time.perf_counter()
        await asyncio.sleep(0.002)
        late.append((time.perf_counter() - t0) * 1e3 - 2.0)
    hand = []
    for _ in range(n):
        fut = loop.create_future()
        box = {}

        def worker():
            box["t"] = time.perf_counter()
            loop.call_soon_threadsafe(fut.set_result, None)

        threading.Thread(target=worker).start()
        await fut
        hand.append((time.perf_counter() - box["t"]) * 1e3)
    return late, hand


def run(cond, target):
    stop.clear()
    th = threading.Thread(target=target, daemon=True) if target else None
    if th:
        th.start()
        time.sleep(0.2)
    late, hand = asyncio.run(measure())
    stop.set()
    if th:
        th.join()
    print(f"{cond:<38} loop={type(asyncio.new_event_loop()).__name__:<20} sleep(2ms) lateness p50 {pct(late, 50):6.2f} p95 {pct(late, 95):6.2f} max {max(late):6.2f} ms | "
          f"thread->loop handoff p50 {pct(hand, 50):6.3f} p95 {pct(hand, 95):6.3f} max {max(hand):6.2f} ms")


run("idle", None)
run("background thread: pure-Python loop", busy_python)
run("background thread: hashlib (GIL released)", busy_hashlib)

# ------------------------------------------------------------------ 5. flow-control simulation
print("\n=== 5. SIMULATION (model only): maxInFlight vs rate and capture->result latency")
print("model: camera ticks at 1000/fps ms; client reads back (4 ms, serial) and uploads (3 ms) only while unanswered < M;")
print("service: one perception worker, N(50, 5) ms clipped >= 30; one waiting slot, newest wins (older -> stale); downlink 3 ms.")


def simulate(M, fps, dur=120000.0, seed=1):
    import heapq
    r = random.Random(seed)
    ev, seqno = [], 0

    def push(t, kind, f):
        nonlocal seqno
        heapq.heappush(ev, (t, seqno, kind, f)); seqno += 1

    k = 0
    while k * 1000 / fps < dur:
        push(k * 1000 / fps, "cam", k); k += 1
    unanswered, client_free, busy, waiting = 0, 0.0, None, None
    cap, lat, stale, processed = {}, [], 0, 0
    while ev:
        t, _, kind, f = heapq.heappop(ev)
        if kind == "cam":
            if unanswered < M:
                unanswered += 1
                cap[f] = t
                client_free = max(t, client_free) + 4.0
                push(client_free + 3.0, "arrive", f)
        elif kind == "arrive":
            if busy is None:
                busy = f; push(t + max(30.0, r.gauss(50, 5)), "done", f)
            else:
                if waiting is not None:
                    stale += 1; push(t + 3.0, "answer", waiting)
                waiting = f
        elif kind == "done":
            processed += 1
            lat.append(t + 3.0 - cap[f])
            push(t + 3.0, "answer", f)
            busy = None
            if waiting is not None:
                busy, waiting = waiting, None
                push(t + max(30.0, r.gauss(50, 5)), "done", busy)
        elif kind == "answer":
            unanswered -= 1
    return processed / dur * 1000, statistics.median(lat), pct(lat, 95), stale / dur * 1000


for fps in (30, 60):
    for M in (1, 2, 99):
        rate, p50, p95, st = simulate(M, fps)
        lbl = f"maxInFlight {M}" if M < 99 else "send every frame"
        print(f"fps {fps:>2}  {lbl:<16}:  processed {rate:5.1f} Hz | capture->result-at-browser p50 {p50:5.1f} ms p95 {p95:5.1f} ms | stale drops {st:4.1f}/s")
print("note: 'capture->result' starts at the rVFC callback, so it covers budget lines 2-5 and 7 only (not 1, 6, 8-10).")
print("\nDONE")
