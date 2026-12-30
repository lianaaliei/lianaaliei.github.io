import json, os, urllib.request
T = os.environ["TOKEN"]; U = "lianaaliei"
def call(m, path, body=None):
    req = urllib.request.Request("https://api.github.com" + path, method=m, data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + T, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(req) as r: return r.status, r.read().decode()[:120]
    except urllib.error.HTTPError as e: return e.code, e.read().decode()[:160]
cfg = json.load(open(".setup/meta.json"))
for repo in cfg["pages"]:
    br = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://api.github.com/repos/{U}/{repo}", headers={"Authorization": "Bearer " + T})).read())["default_branch"]
    print("pages", repo, call("POST", f"/repos/{U}/{repo}/pages", {"source": {"branch": br, "path": "/"}}))
for name, m in cfg["meta"].items():
    body = {"description": m["description"]}
    if m["homepage"]: body["homepage"] = m["homepage"]
    print("meta", name, call("PATCH", f"/repos/{U}/{name}", body)[0], call("PUT", f"/repos/{U}/{name}/topics", {"names": m["topics"]})[0])
