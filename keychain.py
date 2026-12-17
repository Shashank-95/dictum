"""
API keys in the operating system's secret store.

  macOS     the login Keychain, service "Dictum", through the system `security`
            tool. The secret is fed on standard input, never on the command
            line, so it cannot be seen in the process list.
  Windows   Credential Manager, entries "Dictum:groq" and "Dictum:deepgram",
            through the Win32 Cred* API. Windows protects them with the
            user's login (DPAPI).

get(account) -> secret or None, put(account, secret) -> bool, delete(account).
"""

import re
import subprocess
import sys

SERVICE = "Dictum"
_SAFE = re.compile(r"^[A-Za-z0-9_\-.]+$")


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _CRED_TYPE_GENERIC = 1
    _CRED_PERSIST_LOCAL_MACHINE = 2

    class _CREDENTIAL(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME),
            ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
            ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR),
            ("UserName", wintypes.LPWSTR),
        ]

    _advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    _CredReadW = _advapi.CredReadW
    _CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                           ctypes.POINTER(ctypes.POINTER(_CREDENTIAL))]
    _CredReadW.restype = wintypes.BOOL
    _CredWriteW = _advapi.CredWriteW
    _CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIAL), wintypes.DWORD]
    _CredWriteW.restype = wintypes.BOOL
    _CredDeleteW = _advapi.CredDeleteW
    _CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    _CredDeleteW.restype = wintypes.BOOL
    _CredFree = _advapi.CredFree
    _CredFree.argtypes = [ctypes.c_void_p]

    def _target(account):
        return f"{SERVICE}:{account}"

    def get(account):
        """The stored secret, or None."""
        ptr = ctypes.POINTER(_CREDENTIAL)()
        if not _CredReadW(_target(account), _CRED_TYPE_GENERIC, 0, ctypes.byref(ptr)):
            return None
        try:
            cred = ptr.contents
            raw = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
            value = raw.decode("utf-8", "replace")
            return value or None
        finally:
            _CredFree(ptr)

    def put(account, value):
        """Store or replace a secret. Returns True on success."""
        if not (_SAFE.match(account) and _SAFE.match(value)):
            return False
        blob = value.encode("utf-8")
        buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        cred = _CREDENTIAL()
        cred.Type = _CRED_TYPE_GENERIC
        cred.TargetName = _target(account)
        cred.Comment = "API key used by Dictum"
        cred.CredentialBlobSize = len(blob)
        cred.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
        cred.Persist = _CRED_PERSIST_LOCAL_MACHINE
        cred.UserName = account
        if not _CredWriteW(ctypes.byref(cred), 0):
            return False
        return get(account) == value

    def delete(account):
        _CredDeleteW(_target(account), _CRED_TYPE_GENERIC, 0)

else:
    _TOOL = "/usr/bin/security"

    def get(account):
        """The stored secret, or None."""
        try:
            r = subprocess.run([_TOOL, "find-generic-password", "-s", SERVICE, "-a", account, "-w"],
                               capture_output=True, text=True, timeout=10)
        except Exception:
            return None
        value = r.stdout.strip()
        return value if r.returncode == 0 and value else None

    def put(account, value):
        """Store or replace a secret. Returns True on success."""
        if not (_SAFE.match(account) and _SAFE.match(value)):
            return False
        command = f"add-generic-password -U -s {SERVICE} -a {account} -w {value}\n"
        try:
            r = subprocess.run([_TOOL, "-i"], input=command, capture_output=True, text=True, timeout=10)
        except Exception:
            return False
        return r.returncode == 0 and get(account) == value

    def delete(account):
        try:
            subprocess.run([_TOOL, "delete-generic-password", "-s", SERVICE, "-a", account],
                           capture_output=True, timeout=10)
        except Exception:
            pass
