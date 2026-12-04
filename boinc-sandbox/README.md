# BOINC sandbox setup (reusable)

Everything here recreates a low-priority BOINC volunteer-computing client
inside the sandbox, attached to a Science United account, with passive host
monitoring and project rotation.

## What persists (all under /workspace, on the 4.7 TB virtiofs store)

| Path | Purpose |
|---|---|
| `BOINC/` | BOINC 7.17.0 client binaries |
| `libs/` | libssl1.1 / libcrypto1.1 (host is Debian 13, client needs OpenSSL 1.1) |
| `boinc-data/` | client state: accounts, work units, checkpoints, perm run mode |
| `hostmon.sh` + `host_activity.log` | passive 1-min log of load, steal time, cgroup throttling, disk counters, memory |
| `rotate.sh` + `rotation.log` + `active_since.txt` | project rotation: max 24 h per project, switch only at task boundaries |

## What does NOT persist

Running processes. After a restart, rerun:

```sh
cd /workspace/boinc-data
LD_LIBRARY_PATH=/workspace/libs/usr/lib/x86_64-linux-gnu \
  ionice -c3 nice -n 19 /workspace/BOINC/boinc --daemon --dir /workspace/boinc-data
ionice -c3 nice -n 19 nohup /workspace/hostmon.sh >/dev/null 2>&1 &
ionice -c3 nice -n 19 nohup /workspace/rotate.sh >/dev/null 2>&1 &
```

Or from scratch (fresh sandbox): `sh boinc-sandbox-setup/setup.sh <email> <passwd>`

## Behavior

- Client runs at nice 19 + idle I/O class: never disturbs other work.
- Run mode is permanently "always" (client_state.xml + global_prefs_override.xml),
  so headless idle detection never pauses it.
- Strain protection remains: suspends if non-BOINC CPU load > 25% (Science United
  pref); nice 19 yields to anything else; cgroup caps at 4 CPU / 4.2 GB.
- Projects are chosen by the Science United account manager; rotation gives each
  project up to 24 h, switching only when no task is mid-run.

## Useful commands

```sh
export LD_LIBRARY_PATH=/workspace/libs/usr/lib/x86_64-linux-gnu
/workspace/BOINC/boinccmd --get_tasks            # task progress
/workspace/BOINC/boinccmd --get_project_status   # projects, credit, suspend state
/workspace/BOINC/boinccmd --get_messages         # event log
tail /workspace/host_activity.log                # host strain history
cat /workspace/rotation.log                      # project switches
```

## Notes

- Steal time (8th field of `cpu` line in /proc/stat) = CPU the hypervisor took
  away; rising fast = physical host contended.
- I/O: / is virtiofs; no PSI/cgroup io stats exposed; probe throughput only if
  needed (active probes can disturb the nice-19 BOINC tasks).
- Account/credit persist server-side at scienceunited.org, independent of sandbox.
