#!/bin/sh
LOG=/workspace/host_activity.log
ALERT=/workspace/alerts.log
export LD_LIBRARY_PATH=/workspace/libs/usr/lib/x86_64-linux-gnu
BC=/workspace/BOINC/boinccmd
prev_steal=""; prev_thr=""
while true; do
  ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  now=$(date +%s)
  load=$(cat /proc/loadavg | cut -d' ' -f1-3)
  steal=$(grep "^cpu " /proc/stat | awk '{print $8}')
  thr=$(grep nr_throttled /sys/fs/cgroup/cpu.stat 2>/dev/null | awk '{print $2}')
  vda=$(grep " vda " /proc/diskstats | awk '{print $6, $10}')
  memavail=$(grep MemAvailable /proc/meminfo | awk '{print $2}')
  echo "$ts load=$load steal=$steal throttled=$thr vda_rw=$vda memavail_kb=$memavail" >> "$LOG"
  # alerts: steal/min > 500 ticks, throttle/min > 300, load1 > 4.5, memavail < 500MB
  if [ -n "$prev_steal" ]; then
    ds=$((steal - prev_steal)); dt=$((thr - prev_thr))
    l1=$(cat /proc/loadavg | cut -d' ' -f1)
    if [ "$ds" -gt 500 ]; then echo "$ts ALERT steal/min=$ds" >> "$ALERT"; fi
    if [ "$dt" -gt 300 ]; then echo "$ts ALERT throttled/min=$dt" >> "$ALERT"; fi
    if awk -v l="$l1" 'BEGIN{exit !(l>4.5)}'; then echo "$ts ALERT load1=$l1" >> "$ALERT"; fi
    if [ "$memavail" -lt 500000 ]; then echo "$ts ALERT memavail_kb=$memavail" >> "$ALERT"; fi
  fi
  prev_steal=$steal; prev_thr=$thr
  cd /workspace/boinc-data && $BC --set_run_mode always 3700 >/dev/null 2>&1
  sleep 60
done
