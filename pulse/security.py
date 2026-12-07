import hashlib
import os
import secrets
import subprocess
from collections import OrderedDict
from hmac import compare_digest
from threading import Lock

from fastapi import Header, HTTPException, Request

from .store import ROOT, audit, db, now, rows, run

COOKIE = "pulse_session"
LIFETIME = 8 * 3600
limits = OrderedDict()
limits_lock = Lock()
PASSWORD_FILE = ROOT / "admin-password.txt"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    hashed = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return f"{salt}:{hashed.hex()}"


def protect_password_file():
    if os.name != "nt":
        PASSWORD_FILE.chmod(0o600)
        return
    script = """
$ErrorActionPreference = 'Stop'
$path = $env:PULSE_PRIVATE_PASSWORD_FILE
$acl = Get-Acl -LiteralPath $path
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
$rules = @($acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]))
if ($acl.AreAccessRulesProtected -and $rules.Count -eq 1 -and
    $rules[0].IdentityReference -eq $sid -and $rules[0].AccessControlType -eq 'Allow' -and
    $rules[0].FileSystemRights -eq 'FullControl') { return }
$acl.SetAccessRuleProtection($true, $false)
foreach ($rule in @($acl.Access)) { $acl.RemoveAccessRuleSpecific($rule) }
$acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($sid,'FullControl','Allow'))
[System.IO.File]::SetAccessControl($path, $acl)
"""
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   env=dict(os.environ, PULSE_PRIVATE_PASSWORD_FILE=str(PASSWORD_FILE)), check=True,
                   capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def bootstrap(c):
    if PASSWORD_FILE.exists():
        protect_password_file()
    if run(c, "SELECT COUNT(*) FROM users").scalar():
        return
    supplied = os.getenv("PULSE_ADMIN_PASSWORD")
    password = secrets.token_urlsafe(22) if supplied is None else supplied
    if not 14 <= len(password) <= 256:
        raise RuntimeError("PULSE_ADMIN_PASSWORD must contain 14 to 256 characters")
    run(c, "INSERT INTO users VALUES('admin',?,'administrator')", password_hash(password))
    if supplied is None:
        fd = os.open(PASSWORD_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        try:
            protect_password_file()
            PASSWORD_FILE.write_text(password, encoding="utf-8")
        except Exception:
            PASSWORD_FILE.unlink(missing_ok=True)
            raise


def rate_limit(key, maximum, interval):
    timestamp = now()
    with limits_lock:
        start, count = limits.get(key, (timestamp, 0))
        if timestamp - start >= interval:
            start, count = timestamp, 0
        limits[key] = start, count + 1
        limits.move_to_end(key)
        if len(limits) > 2048:
            limits.popitem(last=False)
    if count >= maximum:
        raise HTTPException(429, "Rate limit exceeded")


def reset_admin(password):
    if not 14 <= len(password) <= 256:
        raise ValueError("Password must contain 14 to 256 characters")
    if PASSWORD_FILE.exists():
        protect_password_file()
    hashed = password_hash(password)
    with db(True) as c:
        result = run(c, "UPDATE users SET password=? WHERE name='admin' AND role='administrator'", hashed)
        if not result.rowcount:
            raise ValueError("The bootstrap administrator does not exist")
        run(c, "DELETE FROM sessions WHERE name='admin'")
        audit(c, "local operator", "reset administrator password", "admin")
    PASSWORD_FILE.unlink(missing_ok=True)


def session(token):
    if not token or len(token) > 100:
        return None
    with db() as c:
        result = rows(c, """SELECT u.name,u.role FROM sessions s JOIN users u ON u.name=s.name
                            WHERE s.token=? AND s.expires>?""", digest(token), now())
    return result[0] if result else None


async def viewer(request: Request):
    user = session(request.cookies.get(COOKIE))
    if not user:
        raise HTTPException(401, "Sign in required")
    return user


async def engineer(request: Request):
    user = await viewer(request)
    if user["role"] == "viewer":
        raise HTTPException(403, "Engineer role required")
    return user


async def administrator(request: Request):
    user = await viewer(request)
    if user["role"] != "administrator":
        raise HTTPException(403, "Administrator role required")
    return user


async def machine(authorization: str = Header("")):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not 32 <= len(token) <= 100:
        raise HTTPException(401, "Connector credential required")
    with db() as c:
        records = rows(c, "SELECT name,source,digest FROM keys WHERE digest=?", digest(token))
    if not records:
        raise HTTPException(401, "Invalid connector credential")
    rate_limit("machine:" + records[0]["name"], 1000, 1)
    return records[0]


def authenticate(item, address):
    rate_limit("login:" + address, 15, 60)
    with db() as c:
        users = rows(c, "SELECT * FROM users WHERE name=?", item.name)
    stored = users[0]["password"] if users else "0" * 32 + ":" + "0" * 128
    matches = compare_digest(stored, password_hash(item.password, stored.partition(":")[0]))
    if not users or not matches:
        with db(True) as c:
            audit(c, "anonymous", "login failed", "-")
        raise HTTPException(401, "Invalid credentials")
    token = secrets.token_urlsafe(32)
    with db(True) as c:
        current = rows(c, "SELECT password,role FROM users WHERE name=?", item.name)
        if not current or current[0]["password"] != stored:
            raise HTTPException(401, "Invalid credentials")
        run(c, "INSERT INTO sessions VALUES(?,?,?)", digest(token), item.name, now() + LIFETIME)
        audit(c, item.name, "login", "-")
    return token, {"name": item.name, "role": current[0]["role"]}
