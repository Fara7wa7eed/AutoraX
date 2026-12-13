"""Make configured copies; no credentials are stored here. Python 3."""
import sys,json,pathlib,urllib.parse
root=pathlib.Path(__file__).resolve().parent
if len(sys.argv)!=2: raise SystemExit("Usage: python configure_urls.py https://YOUR-BACKEND.onrender.com")
url=sys.argv[1].rstrip("/"); p=urllib.parse.urlparse(url)
if p.scheme!="https" or not p.hostname or p.path or p.query or p.fragment or p.username or p.password: raise SystemExit("Use an HTTPS backend origin without /v1 or any path")
output=root/"configured";output.mkdir(exist_ok=True)
for f in sorted((root/"workflows").glob("*.json")):
    data=f.read_text(encoding="utf-8").replace("https://autorax-api.example.invalid",url)
    json.loads(data)
    (output/f.name).write_text(data,encoding="utf-8")
print("Configured",len(list(output.glob("*.json"))),"workflow files in",output)
