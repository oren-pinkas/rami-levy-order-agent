#!/usr/bin/env bash
# Parse probes/.cart_curl.txt (a "Copy as cURL" of a cart POST) into
# probes/.session.env with RL_AUTH, RL_ECOMTOKEN, RL_COOKIE.
# Also decodes the ecomtoken JWT payload to report uid + expiry (point 4: do we
# need a Playwright login, or is the token long-lived enough to just persist?).
# Prints only lengths + decoded metadata — never the secret values themselves.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
SRC="$DIR/.cart_curl.txt"
ENV="$DIR/.session.env"
[ -f "$SRC" ] || { echo "missing $SRC"; exit 1; }

python3 - "$SRC" "$ENV" <<'PY'
import re, sys, os, json, base64, datetime
src, env = sys.argv[1], sys.argv[2]
t = open(src, encoding='utf-8').read()

def grab(pat):
    m = re.search(pat, t)
    return m.group(1) if m else ''

auth   = grab(r"authorization:\s*Bearer\s+([^\s']+)")
ecom   = grab(r"ecomtoken:\s+([^\s']+)")
cookie = grab(r"-b\s+'([^']+)'")

# the pasted bearer was truncated (trailing '$'); strip stray artifacts
auth = auth.rstrip('$')

with open(env, 'w', encoding='utf-8') as f:
    f.write("export RL_AUTH=%r\n"      % auth)
    f.write("export RL_ECOMTOKEN=%r\n" % ecom)
    f.write("export RL_COOKIE=%r\n"    % cookie)
os.chmod(env, 0o600)

def payload(jwt):
    try:
        p = jwt.split('.')[1]
        p += '=' * (-len(p) % 4)
        return json.loads(base64.urlsafe_b64decode(p))
    except Exception:
        return None

print("wrote", env)
print("  RL_AUTH       len=%-4d valid_jwt=%s" % (len(auth), auth.count('.')==2))
print("  RL_ECOMTOKEN  len=%-4d valid_jwt=%s" % (len(ecom), ecom.count('.')==2))
print("  RL_COOKIE     len=%d" % len(cookie))

ep = payload(ecom)
if ep:
    now = datetime.datetime.now(datetime.timezone.utc)
    exp = datetime.datetime.fromtimestamp(ep['exp'], datetime.timezone.utc)
    days = (exp - now).days
    email = ep.get('email','')
    masked = email[:3] + '***' + email[email.index('@'):] if '@' in email else '***'
    print("--- ecomtoken decoded ---")
    print("  uid  :", ep.get('id'))
    print("  cid  :", ep.get('cid'))
    print("  email:", masked)
    print("  iat  :", datetime.datetime.fromtimestamp(ep['iat'], datetime.timezone.utc).date())
    print("  exp  :", exp.date(), "(%d days from today)" % days)
PY
