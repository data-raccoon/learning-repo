#!/bin/sh
export LD_LIBRARY_PATH=/workspace/libs/usr/lib/x86_64-linux-gnu
BC=/workspace/BOINC/boinccmd
cd /workspace/boinc-data
STATE=/workspace/active_since.txt
DAY=86400
while true; do
  now=$(date +%s)
  active=$($BC --get_project_status 2>/dev/null | awk '/master URL:/{u=$3} /suspended via GUI: no/{print u}' | grep -E "http" | head -1)
  running=$($BC --get_tasks 2>/dev/null | awk '/active_task_state: EXECUTING/{print "yes"}')
  pending=$($BC --get_tasks 2>/dev/null | awk '/project URL:/{u=$3} /active_task_state: (EXECUTING|UNINITIALIZED)/{print u}' | sort -u)
  if [ -n "$active" ]; then
    if [ ! -f "$STATE" ] || ! grep -q "$active" "$STATE"; then
      echo "$active $now" > "$STATE"
    fi
    started=$(awk -v a="$active" '$1==a{print $2}' "$STATE")
    age=$((now - started))
    if [ "$age" -ge "$DAY" ] && [ -z "$running" ]; then
      $BC --project "$active" suspend >/dev/null 2>&1
      $BC --project "$active" nomorework >/dev/null 2>&1
      next=$(echo "$pending" | grep -v "$active" | head -1)
      if [ -z "$next" ]; then next=$(echo "$pending" | head -1); fi
      if [ -n "$next" ]; then
        $BC --project "$next" resume >/dev/null 2>&1
        $BC --project "$next" allowmorework >/dev/null 2>&1
        echo "$next $now" > "$STATE"
        echo "$(date -u +%FT%TZ) rotated after ${age}s: $active -> $next" >> /workspace/rotation.log
      fi
    fi
  fi
  sleep 60
done
