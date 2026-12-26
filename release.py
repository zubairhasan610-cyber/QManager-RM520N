"""CI: write and sign the update manifest. Key comes from the SIGNING_KEY secret."""
import hashlib, json, os, pathlib, shutil
from cryptography.hazmat.primitives.serialization import load_pem_private_key, load_pem_public_key
d = pathlib.Path("dist"); exe = "LemurLab-QManager-Setup.exe"
shutil.copy("qm_u.tar.gz", d)
sha = lambda n: hashlib.sha256((d / n).read_bytes()).hexdigest()
m = json.dumps({"app": {"name": exe, "version": pathlib.Path("VERSION").read_text().strip(), "sha256": sha(exe)},
    "package": {"version": int(pathlib.Path("PACKAGE_VERSION").read_text()), "sha256": sha("qm_u.tar.gz")}}).encode()
sig = load_pem_private_key(os.environ["SIGNING_KEY"].encode(), None).sign(m)
load_pem_public_key(pathlib.Path("update_pub.pem").read_bytes()).verify(sig, m)   # keys must match
(d / "lemurlab-update.json").write_bytes(m); (d / "lemurlab-update.sig").write_bytes(sig)
(d / "SHA256SUMS.txt").write_text("".join(f"{sha(n)}  {n}\n" for n in (exe, "qm_u.tar.gz")))
