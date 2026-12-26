import os, sys, tempfile, unittest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import qm_app as q
PKG = os.path.join(q.BASE, "qm_u.tar.gz")

def run(state, new_ok):
    t = mock.Mock(); t.val.side_effect = lambda c, *a: state if "qm_wg.sh" in c else "0" if c.startswith("cat ") else "OK"
    def install(*a, **k):
        q.SCRIPT.update(ran=True, rc=0 if new_ok else 1); return (new_ok, t, True)
    with mock.patch.object(q.core, "Telnet", return_value=t), \
         mock.patch.object(q, "_install", side_effect=install), \
         mock.patch.object(q.old, "do_install", return_value=(True, t, True)) as back:
        q.safe_install("x", PKG, lambda s: None, None)
    return back.called

class T(unittest.TestCase):
    def test_retarget(self):
        self.assertEqual((q.core.PKG_NAME, q.old.PKG_NAME), ("qm_u.tar.gz", "qm_s.tar.gz"))
    def test_rollback_only_for_failed_s_upgrade(self):
        self.assertTrue(run("S", False)); self.assertFalse(run("S", True)); self.assertFalse(run("NONE", False))
    def test_no_rollback_if_script_never_ran(self):
        t = mock.Mock(); t.val.side_effect = lambda c, *a: "S" if "qm_wg.sh" in c else "0" if c.startswith("cat ") else "OK"
        with mock.patch.object(q.core, "Telnet", return_value=t), mock.patch.object(q.old, "do_install") as back, \
             mock.patch.object(q, "_install", side_effect=RuntimeError("upload failed")):
            with self.assertRaises(RuntimeError): q.safe_install("x", PKG, lambda s: None, None)
        back.assert_not_called()
    def test_password_is_entered_by_user(self):
        app = q.App.__new__(q.App)
        try:
            with mock.patch.object(q.simpledialog, "askstring",
                                   side_effect=["Old-pass-123", "New-pass-123", "New-pass-123"]) as ask, \
                 mock.patch.object(q.ui.Installer, "show_install") as start:
                app.show_install()
            self.assertEqual((ask.call_count, q.core.NEW_ROOT_PASSWORD, start.call_count),
                             (3, "New-pass-123", 1))
        finally:
            for m in (q.core, q.old): m.PASSWORD = m.NEW_ROOT_PASSWORD = ""
    def test_unknown_stops(self):
        with self.assertRaises(RuntimeError): run("UNKNOWN", True)
    def test_downgrade_refused(self):
        t = mock.Mock(); t.val.side_effect = lambda c, *a: "U" if "qm_wg.sh" in c else "9"
        with mock.patch.object(q.core, "Telnet", return_value=t), mock.patch.object(q, "_install") as inst:
            with self.assertRaises(RuntimeError): q.safe_install("x", PKG, lambda s: None, None)
        inst.assert_not_called()
    def test_no_passwords_shipped(self):
        for m in (q.core, q.old): self.assertEqual((m.PASSWORD, m.NEW_ROOT_PASSWORD), ("", ""))
        for bad in ("a'; reboot; '", "short", "has space 123", "100%sure123"): self.assertIsNone(q.SAFE_PW.fullmatch(bad))
    def test_signature(self):
        k = Ed25519PrivateKey.generate()
        pem = k.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(q, "BASE", d):
            q.save(os.path.join(d, "update_pub.pem"), pem)
            self.assertEqual(q.verify(b'{"a":1}', k.sign(b'{"a":1}')), {"a": 1})
            with self.assertRaises(InvalidSignature): q.verify(b'{"a":2}', k.sign(b'{"a":1}'))
    def test_broken_update_restores_old_exe(self):
        with tempfile.TemporaryDirectory() as d:
            exe = os.path.join(d, "a.exe"); q.save(exe, b"old")
            dead = mock.Mock(); dead.return_value.poll.return_value = 1
            self.assertFalse(q.swap_exe(exe, b"new", start=dead))
            with open(exe, "rb") as f: self.assertEqual(f.read(), b"old")
    def test_channels(self):
        rel = lambda v: {"tag_name": v, "assets": [{"name": "lemurlab-update.json"}, {"name": "lemurlab-update.sig"}]}
        r = [rel("v1.3.0-beta.1"), rel("v1.2.0")]
        self.assertEqual((q.pick(r)["tag_name"], q.pick(r, False)["tag_name"]), ("v1.3.0-beta.1", "v1.2.0"))
if __name__ == "__main__": unittest.main()
