"""Runs the REAL original telnet/install code against a scripted fake router on localhost."""
import hashlib, os, re, socket, sys, threading, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import qm_app as q

class Router:
    def __init__(self, state="NONE", password="Old-pass-123", fail_u=False, marker="[XX]"):
        self.state, self.password, self.fail_u, self.marker = state, password, fail_u, marker
        self.files, self.installs = {}, []
        self.s = socket.create_server(("127.0.0.1", 0)); self.port = self.s.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()
    def accept(self):
        while True:
            try: c, _ = self.s.accept()
            except OSError: return
            threading.Thread(target=self.serve, args=(c,), daemon=True).start()
    def serve(self, c):
        f = c.makefile("rb"); line = lambda: f.readline().decode().rstrip("\r\n")
        say = lambda s: c.sendall(s.encode())
        try:
            say("login: "); line(); say("Password: ")
            if line() != self.password: return say("Login incorrect\r\nlogin: ")
            say("\r\n# ")
            while (cmd := line()):
                say(cmd + "\r\n")                       # terminal echo, like a real shell
                if cmd.startswith("nc -l"): self.upload(cmd); say("QM_END:0\r\n# "); continue
                out, rc = self.reply(cmd.split("; echo QM_END")[0])
                say(out + "\r\n" + ("QM_END:%d\r\n" % rc if "QM_END" in cmd else "") + "# ")
        except OSError: pass
        finally: c.close()
    def upload(self, cmd):
        port, path = re.search(r"-p (\d+) > (\S+?);", cmd).groups()
        with socket.create_server(("127.0.0.1", int(port))) as s:
            c, _ = s.accept()
            with c, c.makefile("rb") as f: self.files[path] = f.read()
    def reply(self, cmd):
        if cmd.startswith("echo QMV="):
            x = cmd[11:-1]
            if "uname" in x: return "QMV=armv7l", 0
            if "df -k" in x: return "QMV=200000", 0
            if "qm_wg.sh" in x: return "QMV=" + self.state, 0
            if x.startswith("cat "): return "QMV=0", 0
            if "sha256sum" in x:
                return "QMV=" + hashlib.sha256(self.files[re.search(r"/tmp/\S+\.tar\.gz", x)[0]]).hexdigest(), 0
            if "command -v nc" in x: return "QMV=/usr/bin/nc", 0
            if "command -v" in x: return "QMV=/usr/sbin/chpasswd", 0
            return "QMV=OK", 0
        if "qm_b.sh install" in cmd:
            v = "u" if "qm_u" in cmd else "s"; self.installs.append(v)
            return (self.marker + " failed", 1) if v == "u" and self.fail_u else ("done", 0)
        m = re.search(r"root:%s\\n' '?([^' |]+)|root:([^\\']+)\\n", cmd)
        if "chpasswd" in cmd and m: self.password = m[1] or m[2]
        return "", 0

def install(router):
    for m in (q.core, q.old): m.PASSWORD, m.NEW_ROOT_PASSWORD = "Old-pass-123", "New-pass-456"
    log = []
    r = q.safe_install("127.0.0.1", os.path.join(q.BASE, "qm_u.tar.gz"), log.append, lambda *a: None, port=router.port)
    r[1].sock.close(); router.s.close()
    return r, "".join(log)

class T(unittest.TestCase):
    def test_fresh_install(self):
        x = Router(); r, _ = install(x)
        self.assertTrue(r[0]); self.assertEqual(x.installs, ["u"])
    def test_already_changed_password(self):
        x = Router("U", password="New-pass-456"); r, _ = install(x)
        self.assertTrue(r[0])
    def test_failed_upgrade_restores_s(self):
        x = Router("S", fail_u=True); r, log = install(x)
        self.assertFalse(r[0]); self.assertEqual(x.installs, ["u", "s"]); self.assertIn("Rollback to S: OK", log)
    def test_die_is_not_reported_as_success(self):
        r, log = install(Router("S", fail_u=True, marker="[QM][X]"))
        self.assertFalse(r[0]); self.assertIn("Rollback to S: OK", log)
    def test_passwords_never_logged(self):
        _, log = install(Router("S"))
        self.assertNotIn("Old-pass-123", log); self.assertNotIn("New-pass-456", log)
if __name__ == "__main__": unittest.main()
