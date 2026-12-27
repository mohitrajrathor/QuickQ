import json, sys, os, httpx, datetime
key = None
for line in open("/home/mohit/workspace/QuickQ/.env"):
    if line.startswith("GROQ_API_KEY="):
        key = line.split("=",1)[1].strip().strip('"').strip("'")
out = {"measured_at": datetime.datetime.utcnow().isoformat()+"Z", "models": {}}
for m in sys.argv[1:]:
    r = httpx.post("https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": m, "messages":[{"role":"user","content":"hi"}], "max_tokens": 1} if "guard" not in m else {"model": m, "messages":[{"role":"user","content":"hi"}]}, timeout=30)
    h = {k:v for k,v in r.headers.items() if k.startswith("x-ratelimit") or k=="retry-after"}
    out["models"][m] = {"status": r.status_code, "headers": h, "body": (r.text[:300] if r.status_code!=200 else None)}
print(json.dumps(out, indent=2))
