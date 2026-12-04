#!/bin/sh
# Reusable BOINC-on-sandbox setup.
# Installs BOINC 7.17.0 client + libssl1.1 locally, starts the client at
# nice 19 / idle IO, attaches the Science United account manager, and
# starts the host monitor + project rotation watchdogs.
# Usage: sh setup.sh <boinc_email> <boinc_password>
set -e
EMAIL="$1"; PASS="$2"
[ -z "$EMAIL" ] && { echo "usage: sh setup.sh <email> <passwd>"; exit 1; }
ROOT=/workspace
BOINC_DIR=$ROOT/BOINC
DATA=$ROOT/boinc-data
LIBS=$ROOT/libs
mkdir -p "$DATA" "$LIBS"

if [ ! -x "$BOINC_DIR/boinc" ]; then
  python3 - <<'PY'
import urllib.request, shutil
url = "https://boinc.berkeley.edu/dl/boinc_ubuntu_7.16.6_x86_64-pc-linux-gnu.sh"
with urllib.request.urlopen(url, timeout=120) as r, open("/tmp/boinc_installer.sh", "wb") as f:
    shutil.copyfileobj(r, f)
PY
  chmod +x /tmp/boinc_installer.sh
  cd "$ROOT" && sh /tmp/boinc_installer.sh || true
fi

if [ ! -f "$LIBS/usr/lib/x86_64-linux-gnu/libssl.so.1.1" ]; then
  python3 - <<'PY'
import urllib.request, shutil
url = "https://old-releases.ubuntu.com/ubuntu/pool/main/o/openssl/libssl1.1_1.1.1l-1ubuntu1.6_amd64.deb"
with urllib.request.urlopen(url, timeout=120) as r, open("/tmp/libssl1.1.deb", "wb") as f:
    shutil.copyfileobj(r, f)
PY
  dpkg-deb -x /tmp/libssl1.1.deb "$LIBS"
fi

export LD_LIBRARY_PATH=$LIBS/usr/lib/x86_64-linux-gnu
BC=$BOINC_DIR/boinccmd
cd "$DATA"

pgrep -f "boinc --daemon" >/dev/null || ionice -c3 nice -n 19 $BOINC_DIR/boinc --daemon --dir "$DATA"
sleep 3
$BC --set_run_mode always 0

if [ ! -f acct_mgr_url.xml ] || ! grep -q scienceunited acct_mgr_url.xml; then
  $BC --acct_mgr attach "https://scienceunited.org/" "$EMAIL" "$PASS"
fi
sleep 10
$BC --acct_mgr sync

cat > "$DATA/global_prefs_override.xml" <<'XML'
<global_preferences>
  <run_on_batteries>1</run_on_batteries>
  <suspend_when_in_use>0</suspend_when_in_use>
  <start_delay>0</start_delay>
  <cpu_usage_limit>100</cpu_usage_limit>
  <max_ncpus_pct>100</max_ncpus_pct>
</global_preferences>
XML
$BC --read_global_prefs_override

for s in hostmon.sh rotate.sh; do
  [ -f "$ROOT/$s" ] && { pgrep -f "$s" >/dev/null || ionice -c3 nice -n 19 nohup "$ROOT/$s" >/dev/null 2>&1 & }
done
echo "BOINC setup complete."
