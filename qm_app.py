"""LemurLab: original GUI + core (Python 3.12 bytecode) with U upgrade, backup, rollback, update check."""
import base64, hashlib, hmac, ipaddress, json, marshal, os, queue, re, socket, sys, threading, time, types, urllib.request, webbrowser
import subprocess, tarfile
from tkinter import simpledialog
from cryptography.hazmat.primitives.serialization import load_pem_public_key
import tkinter as tk
from tkinter import ttk, messagebox

BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
REPO = "zubairhasan610-cyber/QManager-RM520N"
VERSION = open(os.path.join(BASE, "VERSION")).read().strip()
PKG_VERSION = int(open(os.path.join(BASE, "PACKAGE_VERSION")).read())
HOME = os.path.join(os.path.expanduser("~"), ".lemurlab")
MARK = "/usrdata/qmanager_data/lemurlab_pkg_version"
SAFE_PW = re.compile(r"[A-Za-z0-9@#_.,:+=!-]{8,64}")   # goes into a router shell command

def verify(manifest, sig):
    """Parsed manifest, only if signed with our release key. Fails closed."""
    with open(os.path.join(BASE, "update_pub.pem"), "rb") as f: key = load_pem_public_key(f.read())
    key.verify(sig, manifest)
    return json.loads(manifest)

def local_package(bundled):
    """(path, sha256, version): a newer signed download wins over the bundled package."""
    with open(os.path.join(BASE, "SHA256SUMS.txt")) as f:
        sha = dict(l.split()[::-1] for l in f.read().splitlines())["qm_u.tar.gz"]
    best = (bundled, sha, PKG_VERSION)
    try:
        with open(os.path.join(HOME, "manifest.json"), "rb") as f: m = f.read()
        with open(os.path.join(HOME, "manifest.sig"), "rb") as f: p = verify(m, f.read())["package"]
        got = os.path.join(HOME, "qm_u.tar.gz")
        with open(got, "rb") as f: intact = hashlib.sha256(f.read()).hexdigest() == p["sha256"]
        if intact and p["version"] > PKG_VERSION: best = (got, p["sha256"], p["version"])
    except Exception: pass   # missing, damaged or unsigned download: use the bundled package
    return best

def check_archive(path):
    with tarfile.open(path) as t:
        for m in t:
            parts = m.name.split("/")
            if parts[0] != "qm_u" or ".." in parts or not (m.isfile() or m.isdir()):
                raise RuntimeError("Unsafe entry in package: " + m.name)

def _retarget(code):
    fix = lambda c: _retarget(c) if isinstance(c, types.CodeType) else c.replace("qm_s", "qm_u") if isinstance(c, str) else c
    return code.replace(co_consts=tuple(fix(c) for c in code.co_consts))

def load(name, file, target_u):
    m = types.ModuleType(name); m.__file__ = os.path.join(BASE, file)
    with open(os.path.join(BASE, "original", file), "rb") as f: code = marshal.loads(f.read())
    exec(_retarget(code) if target_u else code, m.__dict__)
    return m

old = load("qm_core_s", "qm_core.bin", False)
core = load("qm_core", "qm_core.bin", True)
_login = old.Telnet.login

def make_login(mod):
    def login(t):
        first = mod.PASSWORD
        try: return _login_of[mod](t)
        except PermissionError:               # router already has the post-install password
            host, port = t.sock.getpeername()[:2]; t.sock.close(); t.__init__(host, port, 15)
            mod.PASSWORD = mod.NEW_ROOT_PASSWORD
            try: return _login_of[mod](t)
            finally: mod.PASSWORD = first
    return login

_login_of = {m: m.Telnet.login for m in (old, core)}
for m in (old, core): m.Telnet.login = make_login(m)

SCRIPT = {"ran": False, "rc": None}

def track(mod):
    """Record whether qm_b.sh install started and how it exited."""
    original = mod.Telnet.run
    def run(t, cmd, *a, **k):
        script = "qm_b.sh install" in cmd
        if script: SCRIPT.update(ran=True, rc=None)
        r = original(t, cmd, *a, **k)
        if script: SCRIPT["rc"] = r[0]
        return r
    mod.Telnet.run = run

for m in (old, core): track(m)

def detect(t):
    s = t.val("if [ -f /usrdata/qmanager/qm_wg.sh ]; then echo U; elif [ -f /usrdata/qmanager/qm_b.sh ]; then echo S; "
              "elif [ -e /usrdata/qmanager ]; then echo UNKNOWN; else echo NONE; fi")
    return s.strip()

def backup(t, log):
    f = "/usrdata/qm_backup_%d.tgz" % time.time()
    r = t.val("cd /usrdata && if [ -d qmanager_data ]; then (umask 077; tar czf %s qmanager_data) && tar tzf %s >/dev/null && echo OK || echo FAIL; else echo NODATA; fi" % (f, f), 60).strip()
    if r == "FAIL": raise RuntimeError("Settings backup failed. Nothing was changed.")
    if r == "OK": t.val("ls /usrdata/qm_backup_*.tgz | sort -r | tail -n +4 | xargs rm -f; echo OK")   # keep 3
    log("Settings backup: %s\n" % (f if r == "OK" else "no saved settings yet"))

_install = core.do_install

def checked(install, host, pkg, log, *a, **k):
    """The original only looks for [XX]; qm_b.sh die() prints [QM][X], so trust the exit code."""
    SCRIPT.update(ran=False, rc=None)
    r = install(host, pkg, log, *a, **k)
    if r[0] and SCRIPT["ran"] and SCRIPT["rc"] != 0:
        log("\nThe router script failed (exit code %s).\n" % SCRIPT["rc"]); r = (False,) + tuple(r[1:])
    return r

def safe_install(host, pkg, log, prog, *a, **k):
    pkg, want, version = local_package(pkg)
    with open(pkg, "rb") as f: digest = hashlib.sha256(f.read()).hexdigest()
    if digest != want: raise RuntimeError("qm_u.tar.gz is corrupted")
    check_archive(pkg)
    t = core.Telnet(host, k.get("port", 23), 15); t.login()
    state = detect(t); log("Existing installation: %s\n" % state)
    if state == "UNKNOWN": raise RuntimeError("Unknown files in /usrdata/qmanager. Stopped without changes.")
    if state != "NONE":
        found = t.val("cat %s 2>/dev/null || echo 0" % MARK).strip()
        if found.isdigit() and int(found) > version: raise RuntimeError("Router has a newer package. Downgrade refused.")
        backup(t, log)
    t.sock.close()
    error = None
    try:
        result = checked(_install, host, pkg, log, prog, *a, **k)
        if result[0]:
            try:
                t = core.Telnet(host, k.get("port", 23), 15); t.login()
                t.val("echo %d > %s; echo OK" % (version, MARK)); t.sock.close()
            except Exception as e: log("Could not record package version: %s\n" % e)
            return result
    except Exception as e: result, error = None, e
    # qm_b.sh removes a failed install, so put S back, but only if the script really ran
    touched = SCRIPT["ran"]
    if not touched: log("\nThe install script did not run, so QManager on the router was not replaced.\n")
    elif state == "S":
        log("\nU failed. Restoring the previous S version ...\n")
        try:
            r = checked(old.do_install, host, os.path.join(BASE, "qm_s.tar.gz"), log, prog, *a, **k)
            r[1].sock.close()
            log("Rollback to S: %s\n" % ("OK" if r[0] else "FAILED - manual recovery needed"))
        except Exception as e: log("Rollback FAILED: %s\n" % e)
    elif state == "U": log("\nThe previous U install may have been removed. Run the installer again.\n")
    if result and result[2]: log("The router root password may already be the new one.\n")
    if error: raise error
    return result

core.do_install = safe_install
sys.modules["qm_core"] = core
ui = load("qm_original_ui", "qm_installer", True)

def vkey(v):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?", v)
    return m and (int(m[1]), int(m[2]), int(m[3]), int(m[4]) if m[4] else 10**9)

def pick(releases, beta=True):
    """Newest release that ships a signed manifest."""
    c = [r for r in releases if not r.get("draft") and vkey(r["tag_name"]) and (beta or "-beta" not in r["tag_name"])
         and {"lemurlab-update.json", "lemurlab-update.sig"} <= {a["name"] for a in r["assets"]}]
    return max(c, key=lambda r: vkey(r["tag_name"]), default=None)

def fetch(url, limit=100 * 1024 * 1024):
    if not url.startswith(("https://github.com/%s/" % REPO, "https://api.github.com/repos/%s/" % REPO)): raise ValueError("Untrusted URL")
    with urllib.request.urlopen(url, timeout=60) as r: data = r.read(limit + 1)
    if len(data) > limit: raise ValueError("Download too large")
    return data

def download(url, sha):
    data = fetch(url)
    if hashlib.sha256(data).hexdigest() != sha: raise ValueError("SHA-256 mismatch")
    return data

def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as f: f.write(data)
    os.replace(path + ".part", path)

def swap_exe(exe, data, start=subprocess.Popen, wait=60):
    """Windows allows renaming a running exe. Keep it until the new one reports healthy."""
    old_exe, ok = exe + ".old", exe + ".ok"
    save(exe + ".new", data)
    for f in (old_exe, ok):
        if os.path.exists(f): os.remove(f)
    os.rename(exe, old_exe); os.rename(exe + ".new", exe)
    proc = None
    try:
        proc = start([exe, "--updated"], env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"))
        end = time.time() + wait
        while time.time() < end and proc.poll() is None:
            if os.path.exists(ok): return True
            time.sleep(0.2)
    except OSError: pass
    if proc and proc.poll() is None:
        if os.name == "nt": subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], creationflags=0x08000000)
        proc.kill(); proc.wait()
    time.sleep(1); os.replace(exe, exe + ".bad"); os.replace(old_exe, exe)   # works even if still running
    return False

class App(ui.Installer):
    busy = False

    def _layout(self):
        super()._layout()
        side = next(iter(self.step_labels.values())).master
        self.upd = tk.Button(side, text="Check updates  (v%s)" % VERSION, command=self.check_update, bg="#24415F", fg="white", relief="flat")
        self.upd.pack(side="bottom", fill="x", padx=16, pady=4)
        self.beta = tk.BooleanVar(value=True)
        tk.Checkbutton(side, text="Include beta updates", variable=self.beta, bg="#0B1F3A", fg="white", selectcolor="#24415F").pack(side="bottom")

    def show_install(self):
        ask = lambda text: simpledialog.askstring("Router password", text, show="*", parent=self) or ""
        now = ask("Current router root (telnet) password:")
        new = ask("New root password to set (8+ characters, no spaces or quotes):") if now else ""
        if not SAFE_PW.fullmatch(new) or new != ask("Repeat the new password:"):
            return messagebox.showerror("Password", "Passwords missing, not matching, or not allowed. Nothing was changed.")
        for m in (core, old): m.PASSWORD, m.NEW_ROOT_PASSWORD = now, new
        super().show_install()

    def check_update(self):
        if self.step == "install" or self.busy: return
        self.busy, out, beta = True, queue.Queue(), self.beta.get()
        self.upd.configure(state="disabled", text="Working ...")
        def run(job, then):
            def work():
                try: out.put((then, job()))
                except Exception as e: out.put((done, "Update failed: %s" % (e or type(e).__name__)))
            threading.Thread(target=work, daemon=True).start()
        def done(msg):
            self.busy = False
            self.upd.configure(state="normal", text="Check updates  (v%s)" % VERSION)
            if msg: messagebox.showinfo("Update", msg)
        def query():
            r = pick(json.loads(fetch("https://api.github.com/repos/%s/releases" % REPO)), beta)
            if not r: return None
            urls = {a["name"]: a["browser_download_url"] for a in r["assets"]}
            raw, sig = fetch(urls["lemurlab-update.json"]), fetch(urls["lemurlab-update.sig"])
            return r, urls, raw, sig, verify(raw, sig)
        def found(res):
            if not res: return done("No signed release found.")
            r, urls, raw, sig, info = res
            app, pkg = info["app"], info["package"]
            have = local_package(os.path.join(BASE, "qm_u.tar.gz"))[2]
            def get_package():
                save(os.path.join(HOME, "qm_u.tar.gz"), download(urls["qm_u.tar.gz"], pkg["sha256"]))
                save(os.path.join(HOME, "manifest.json"), raw); save(os.path.join(HOME, "manifest.sig"), sig)
                return "Router package saved. It is used only when you press Install."
            if pkg["version"] > have and messagebox.askyesno("Router package", "Newer router package %d is available. Download it?" % pkg["version"]):
                return run(get_package, done)
            newer = vkey(app["version"]) > vkey(VERSION)
            if newer and messagebox.askyesno("App update", "%s is available. Update and restart?\n\n%s" % (app["version"], (r.get("body") or "")[:500])):
                if not getattr(sys, "frozen", False): return done("Self-update works in the EXE only.")
                def apply():
                    if not swap_exe(sys.executable, download(urls[app["name"]], app["sha256"])):
                        raise RuntimeError("new version did not start; old version restored")
                    return True
                return run(apply, lambda _: (done(""), self.destroy()))
            done("" if newer else "You have the latest app version.")
        def poll():
            try: then, value = out.get_nowait()
            except queue.Empty: pass
            else:
                try: then(value)
                except Exception as e: done("Update failed: %s" % e)
            if self.busy: self.after(200, poll)
        run(query, found); poll()

    def close(self):
        if self.busy: return messagebox.showinfo("Update", "Wait for the update to finish.")
        super().close()

    def start_install(self):
        if self.busy: return messagebox.showinfo("Update", "Wait for the update to finish.")
        super().start_install()

def selftest():
    """Run by CI on the built EXE: bundled files are intact and the screens build."""
    with open(os.path.join(BASE, "SHA256SUMS.txt")) as f:
        for want, name in (line.split() for line in f):
            with open(os.path.join(BASE, name), "rb") as p:
                if hashlib.sha256(p.read()).hexdigest() != want: raise RuntimeError(name)
    check_archive(os.path.join(BASE, "qm_u.tar.gz"))
    app = App(); app.update(); app.show_login(); app.show_router(); app.update(); app.destroy()

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        try:
            selftest()
            os._exit(0)
        except BaseException:
            import traceback
            try:
                log = os.path.join(os.environ.get("TEMP", "."), "lemurlab-selftest.log")
                with open(log, "w", encoding="utf-8") as f:
                    f.write(traceback.format_exc())
            finally:
                os._exit(1)
    app = App()
    if "--updated" in sys.argv:
        app.update(); save(sys.executable + ".ok", b"ok")
    app.mainloop()
