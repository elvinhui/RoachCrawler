---
title: "Proxmox VE 8 REST API Tutorial: Tickets, Tokens, and the pveproxy/pvedaemon Split Nobody Explains"
date: 2026-12-02T18:40:57.375178+00:00
draft: false
description: "Hands-on Proxmox VE 8 REST API tutorial covering pveproxy vs pvedaemon, API token vs ticket auth, CSRF, and real curl/Python examples to create a VM."
summary: "Proxmox VE 8's API is 'REST-like', not REST — it has tickets, CSRF, and two daemons standing in front of every call. This walks through the architecture, the auth paths, and the actual curl/Python needed to provision a VM without shooting yourself in the foot."
categories: ["Infrastructure"]
tags: ["Tech", "Analysis"]
cover:
  image: "https://image.pollinations.ai/prompt/High%20quality%20technology%20photography%20representing%20Infrastructure%20and%20IT_ops%2C%20tech%20data%20center%2C%208k%20resolution?width=1200&height=600&nologo=true&seed=6704"
  alt: "Infrastructure Visualization"
  hiddenInList: false
  hiddenInSingle: false
noindex: true
sitemap:
  disable: true
build:
  list: never
  render: always
---

## Key Takeaways

- Proxmox VE 8's API is "REST-like," not REST. Every request passes through `pveproxy` (an unprivileged HTTPS facade) and `pvedaemon` (the root-privileged backend). Understanding that split is the difference between "why is my curl 401-ing" and a working automation pipeline.
- There are two auth paths: short-lived tickets (`PVEAuthCookie` + `CSRFPreventionToken`, 2-hour TTL) and API tokens (`Authorization: PVEAPIToken=...`, permanent but **zero permissions by default**). Production automation uses tokens, full stop.
- VM creation is two-step: `POST /nodes/{node}/qemu` returns a UPID, then you poll `GET /nodes/{node}/tasks/{upid}/status`. Skip the polling and your CI runs the next step before the VM exists.
- Proxmox's ACL is a `/path` + `role` + `propagate` triple. `PVEAdmin` is too much, `PVEAuditor` is too little — you build custom roles for least privilege.
- The official API Viewer is the only trustworthy schema source, but its "return type" annotations frequently lie. Verify with local `pvesh` before you write a single line of code.

## Why Proxmox's API Trips Up Every VMware Admin

I've watched a dozen people come over from vSphere, open a terminal, and think "REST API, curl it." Then they hit `https://pve:8006/api2/json/nodes`, get a 401, and start questioning their career.

The Proxmox VE 8 docs are refreshingly honest on line one: "Proxmox VE uses a REST **like** API." That "like" is doing heavy lifting. This is not the Bearer-token-everywhere modern REST you're used to from Kubernetes or AWS. It has its own ticket system, its own CSRF protection, its own async task model. Bring your K8s mental model here and you will get wrecked.

Worse, most tutorials out there stop at "exchange root's password for a ticket." That's a toy. When you need CI/CD to build VMs, monitoring to scrape metrics, backup jobs to run unattended — that `curl -k -d "username=root@pam"` breaks down for three reasons:

1. Plaintext passwords in shell history. Your audit team will have opinions.
2. Tickets expire in 2 hours. Your long-running job dies mid-flight.
3. Root has all the permissions. One script bug and you've deleted the cluster.

This article is here to fill that gap.

## Architecture Deep Dive: pveproxy, pvedaemon, and pvesh Are Three Different Things

Before anything else, know how a request travels. Every auth confusion downstream traces back to this.

```mermaid
flowchart TD
    A[Client: curl / Python / SDK] -->|HTTPS :8006| B[pveproxy<br/>unprivileged user www-data]
    B -->|validates Ticket / Token<br/>CSRF check| C{Auth OK?}
    C -->|No| D[401 / 596 error]
    C -->|Yes| E[pvedaemon<br/>root-privileged process]
    E -->|executes API logic| F[PVE cluster / QEMU / LXC / storage]
    G[Local shell admin] -->|pvesh, via /run/pve/... unix socket| E
    E -->|returns JSON| B --> A
```

Three paths, three personalities:

- **pveproxy** is the network-facing HTTPS facade. It runs as the unprivileged `www-data` user and does exactly three things: TLS termination, auth validation, request forwarding. It never touches a VM. Everything hitting port 8006 lands here first.
- **pvedaemon** is the actual worker. Runs as root, holds cluster locks, owns write access to `/etc/pve`. pveproxy hands off to it after auth. So "auth lives in proxy, authorization lives in daemon" — both have to say yes.
- **pvesh** is the local CLI. It talks to pvedaemon through a unix socket, skipping pveproxy and the network entirely. That's why `pvesh get /nodes` on the node itself needs no ticket — it's authenticating via your unix identity.

This layering explains a classic confusion: **"Why does pvesh work locally but remote curl returns 401?"** Because pvesh never touches the auth layer. It validates your unix user, not a ticket.

And then there's the infamous **596 error**. It's not a standard HTTP status — it's a private code pveproxy throws when TLS or upstream connectivity breaks. See a 596, check `journalctl -u pveproxy -n 50` first. Nine times out of ten it's pvedaemon being down or a cert mismatch.

## Auth in Practice: Tickets vs API Tokens, and Which to Pick

### Path A: Ticket auth (ticket + CSRF)

High educational value, near-zero production value. But you need to know it, because lots of legacy scripts use it.

```bash
# Step 1: exchange username/password for ticket + CSRF token
curl -k -s -d "username=root@pam&password=YOUR_PASSWORD" \
  https://pve.example.com:8006/api2/json/access/ticket \
  | jq -r '.data | "\(.ticket)\n\(.CSRFPreventionToken)"'
```

The `ticket` is a URL-encoded base64 blob you stuff into a `PVEAuthCookie` cookie. The `CSRFPreventionToken` goes in a header on **every non-GET request**. Cookie without CSRF on a POST? pveproxy returns 401. I've burned half an hour on that one.

```bash
# After you have the ticket, GET just needs the cookie
curl -k -s -b "PVEAuthCookie=$TICKET" \
  https://pve.example.com:8006/api2/json/nodes

# POST requires the CSRF header
curl -k -s -b "PVEAuthCookie=$TICKET" \
  -H "CSRFPreventionToken: $CSRF" \
  -X POST https://pve.example.com:8006/api2/json/nodes/pve1/qemu \
  --data-urlencode "vmid=900" --data-urlencode "memory=2048" \
  --data-urlencode "cores=2" --data-urlencode "net0=virtio,bridge=vmbr0"
```

Tickets expire in 2 hours by default. Long-running tasks must refresh before expiry, or you get a 401 mid-flight — and the task itself keeps running in the background, you just can't see it anymore. This is exactly why I push tokens for anything production.

### Path B: API tokens (the only correct production answer)

Introduced after Proxmox VE 6, tokens are the right tool for automation. They don't expire, they're independently authorizable, they can be revoked on demand, and they **completely bypass CSRF** — because the token itself is an unambiguous identity claim.

Create one via UI or CLI:

```bash
# --privsep controls whether the token gets its own permission set
pveum user token add automation@pve ci-runner --privsep 0
# Prints a secret ONCE. Copy it. It will not be shown again.
```

`--privsep 0` means the token inherits the user's permissions directly. `--privsep 1` means you must authorize the token separately — stricter, but more setup.

The token metadata (no secret) lives in `/etc/pve/priv/token.cfg`. The secret appears exactly once at creation. Lose it and you rebuild.

Call it:

```bash
curl -k -s \
  -H "Authorization: PVEAPIToken=automation@pve!ci-runner=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" \
  https://pve.example.com:8006/api2/json/nodes
```

Note the `!` separator: `user@realm!tokenid=secret`. This is the single most common typo — people write `/` or `.` and then stare at a 401 for twenty minutes.

**A scar worth sharing**: the first time we created a token with `--privsep 0`, it still had no permissions, because the user `automation@pve` itself had no roles assigned. Tokens inherit the user's permissions — an unprivileged user means a useless token. You have to `pveum acl modify / --users automation@pve --roles PVEAuditor` first. The docs are maddeningly vague on this ordering. Cost us a solid afternoon on prod.

## Hands-On: Creating a VM Through the REST API

Enough theory. Let's actually create a VM with networking, disk, and a boot order — all via API.

### Step 1: Confirm node and storage

```bash
export PVE=https://pve.example.com:8006/api2/json
export TOKEN="PVEAPIToken=automation@pve!ci-runner=xxxx"

# List nodes
curl -k -s -H "Authorization: $TOKEN" $PVE/nodes | jq '.data[].node'

# List storage on the target node — find something that can hold disks
curl -k -s -H "Authorization: $TOKEN" $PVE/nodes/pve1/storage \
  | jq '.data[] | {storage, type, avail}'
```

### Step 2: Allocate a VMID

Don't guess at an unused vmid. Ask the cluster:

```bash
curl -k -s -H "Authorization: $TOKEN" $PVE/cluster/nextid
# {"data": 900}
```

### Step 3: Create the VM (returns a UPID, async)

```bash
curl -k -s -H "Authorization: $TOKEN" \
  -X POST $PVE/nodes/pve1/qemu \
  --data-urlencode "vmid=900" \
  --data-urlencode "name=api-demo" \
  --data-urlencode "memory=4096" \
  --data-urlencode "cores=4" \
  --data-urlencode "sockets=1" \
  --data-urlencode "ostype=l26" \
  --data-urlencode "net0=virtio,bridge=vmbr0,tag=10" \
  --data-urlencode "scsi0=local-lvm:32" \
  --data-urlencode "ide2=local:iso/debian-12.iso,media=cdrom" \
  --data-urlencode "boot=order=scsi0;ide2" \
  --data-urlencode "agent=1" \
  | jq -r '.data'
# UPID:pve1:0000ABCD:...:qmcreate:900:automation@pve:
```

That UPID is an **async task handle**, not a result. VM creation runs in the background. All you got back was "accepted."

### Step 4: Poll task status (do not skip this)

```bash
UPID="UPID:pve1:0000ABCD:..."
ENC=$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))" "$UPID")

while true; do
  RESP=$(curl -k -s -H "Authorization: $TOKEN" "$PVE/nodes/pve1/tasks/$ENC/status")
  STATUS=$(echo "$RESP" | jq -r '.data.status')
  echo "task: $STATUS"
  [[ "$STATUS" == "stopped" ]] && { echo "$RESP" | jq '.data.exitstatus'; break; }
  sleep 2
done
```

I've seen scripts that treat `status == stopped` as success. It isn't. `stopped` means "finished," `exitstatus == "OK"` means "succeeded." Anything else is an error string like `storage 'local-lvm' does not exist`. **Stopped ≠ OK.** Burn that into your brain.

### Step 5: Start and verify

```bash
curl -k -s -H "Authorization: $TOKEN" \
  -X POST $PVE/nodes/pve1/qemu/900/status/start

# Verify guest agent is reachable (requires qemu-guest-agent inside the VM)
curl -k -s -H "Authorization: $TOKEN" \
  $PVE/nodes/pve1/qemu/900/agent/network-get-interfaces
```

## Python Wrapper: Don't Reinvent the Wheel, But Don't Blindly Trust the SDK

There's a `proxmoxer` library that's genuinely good, but its abstraction hides UPID polling details — beginners end up writing "I thought it was done but it was still running" code. My advice: write auth and task management yourself, use `requests` for the actual calls.

```python
import time, requests, urllib.parse

BASE = "https://pve.example.com:8006/api2/json"
HEADERS = {"Authorization": "PVEAPIToken=automation@pve!ci-runner=xxxx"}

def wait_task(node, upid, timeout=600):
    enc = urllib.parse.quote(upid, safe="")
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = requests.get(f"{BASE}/nodes/{node}/tasks/{enc}/status",
                         headers=HEADERS, verify=False, timeout=15)
        d = r.json()["data"]
        if d["status"] == "stopped":
            if d.get("exitstatus") != "OK":
                raise RuntimeError(f"task failed: {d.get('exitstatus')}")
            return d
        time.sleep(2)
    raise TimeoutError(upid)

def create_vm(node, vmid, **params):
    data = {"vmid": vmid, **params}
    r = requests.post(f"{BASE}/nodes/{node}/qemu",
                      headers=HEADERS, data=data, verify=False, timeout=30)
    r.raise_for_status()
    return wait_task(node, r.json()["data"])
```

`verify=False` is debug-only. Swap in a proper CA cert for prod — Proxmox ships self-signed by default, so either install your CA in the trust chain or do it right. Don't be me.

## Performance, Permissions, and Security: A Senior Engineer's View

**Least privilege is not optional.** Don't hand your automation account `PVEAdmin`. Proxmox's ACL is a `path + role + propagate` triple — you can scope down to `/vms/900` or even `/storage/local-lvm`. Give CI a custom role with just `VM.Allocate, VM.Config.*, Datastore.AllocateSpace` and you're an order of magnitude safer.

```bash
pveum role add CIRunner -privs "VM.Allocate VM.Config.Disk VM.Config.Net VM.Config.Options Datastore.AllocateSpace Datastore.Audit"
pveum acl modify /vms --tokens 'automation@pve!ci-runner' --roles CIRunner
```

**Token leak blast radius depends on privsep.** With `--privsep 1`, token perms are independent of the user — a leak only affects what the token can touch. `--privsep 0` is equivalent to lending out the user's full permissions. Multi-team environments: always `privsep 1`. Single-team convenience: `0` is fine, but have a revoke plan.

**Rate limiting? There isn't any.** Proxmox has no built-in API rate limiting. pveproxy has an OS-level connection cap, but that's it. You need nginx or HAProxy in front doing `limit_req`, or a runaway script will saturate pvedaemon and freeze the entire cluster UI. We run nginx `limit_req` at 50 r/s in prod — night and day difference.

**Audit through task logs, not API logs.** Every mutation spawns a task. `/nodes/{node}/tasks` is the audit goldmine, but it only retains a few days (depends on `task-log-max-days`). Compliance scenarios need active archival.

## Comparison: Tokens, Tickets, pvesh, and SDKs

| Approach | Best For | Expiry | CSRF | Permission Granularity | My Take |
|---|---|---|---|---|---|
| Ticket (ticket + CSRF) | Ad-hoc debugging, browser sessions | 2 hours | Required | Follows user | Don't use for automation |
| API token (privsep 0) | Single-team CI/CD | Never | Not needed | Follows user | Easy, but over-privileged |
| API token (privsep 1) | Multi-team, production | Never | Not needed | Token-independent | **Recommended**, controlled blast radius |
| `pvesh` (local shell) | On-node troubleshooting | None (unix identity) | N/A | root | Not remote-capable, don't treat as API |
| `proxmoxer` SDK | Rapid prototyping | Inherits | Inherits | Inherits | Less code, hides details |
| Direct `requests`/`curl` | Production scripts, CI | Self-managed | Self-managed | Self-managed | Controllable, recommended |

One-liner: **production automation = privsep-1 token + your own task polling.** Everything else is a stepping stone.

## References & Community Insights

- Proxmox official API Viewer (the only authoritative schema source): https://pve.proxmox.com/pve-docs/api-viewer/index.html
- Proxmox VE Administration Guide — API chapter (auth and tickets): https://pve.proxmox.com/pve-docs/chapter-pveum.html
- `pveum` command reference (roles, ACL, token management): https://pve.proxmox.com/pve-docs/pveum.1.html
- Community-maintained `proxmoxer` Python wrapper: https://github.com/proxmoxer/proxmoxer
- Classic Proxmox forum thread on the 596 error: https://forum.proxmox.com/threads/596-error.38769/

## FAQ

**Q: My curl ticket exchange keeps returning 401, but the username and password are definitely correct. Why?**
A: Nine times out of ten it's the realm. `root@pam` and `root@pve` are different auth backends — PAM goes through system accounts, PVE through Proxmox's internal user store. Also, `-d` data must be URL-encoded: passwords containing `&` or `+` will truncate. Use `--data-urlencode`, not `-d`.

**Q: I created an API token but calls return 403 even though the user has permissions.**
A: Check the token's `privsep`. With `--privsep 1`, the token has independent permissions — giving the *user* a role does nothing for the token. Use `pveum acl modify /path --tokens 'user@realm!tokenid' --roles ...` to authorize the token directly.

**Q: Task status is `stopped` but the VM wasn't created.**
A: Check `exitstatus`. `stopped` only means the task finished — not that it succeeded. It's `OK` that indicates success; otherwise it contains the error reason. This is the single most misread aspect of Proxmox's task model.

**Q: Can I just use the root password to call the API and skip token setup?**
A: Technically yes, practically a disaster. Passwords end up in shell history and CI logs, tickets expire in 2 hours, and there's zero permission isolation. Unless you're doing a one-off experiment, don't.

**Q: What is pveproxy's 596 error?**
A: 596 is a pveproxy-private error code, not a standard HTTP status. It usually means the pveproxy → pvedaemon upstream connection is broken: daemon down, socket permission wrong, or cert chain busted. Start with `systemctl status pvedaemon` and `journalctl -u pveproxy`.

**Q: Can the API handle 50 concurrent VM creations?**
A: The API can, but don't fire 50 `POST /qemu` calls simultaneously. pvedaemon is a single-process event loop, and VM creation involves disk locks plus config writes to `/etc/pve` (which is the pmxcfs cluster filesystem). High concurrency means lock contention. Our sweet spot is 4–6 concurrent, batch after batch — total wall time ends up shorter.

<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {
      "@type": "Question",
      "name": "Why does my Proxmox API ticket exchange keep returning 401?",
      "acceptedAnswer": {
        "@type": "Answer",
        "text": "Usually it's the realm. root@pam and root@pve are different auth backends. Also, -d data must be URL-encoded — passwords containing & or + will truncate, so use --data-urlencode."
      }
    },
    {
      "@type": "Question",
      "name": "Why does my Proxmox API token return 403 even though the user has permissions?",
      "acceptedAnswer": {
        "@type": "Answer",
        "text": "Check the token's privsep setting. With privsep=1, tokens have independent permissions and must be authorized separately via pveum acl modify --tokens, not through the user."
      }
    },
    {
      "@type": "Question",
      "name": "Proxmox task status is stopped but the VM wasn't created. Why?",
      "acceptedAnswer": {
        "@type": "Answer",
        "text": "stopped only means the task finished executing. Check the exitstatus field — only 'OK' indicates success, otherwise it contains the error reason."
      }
    },
    {
      "@type": "Question",
      "name": "Can I use the root password to call the Proxmox API directly?",
      "acceptedAnswer": {
        "@type": "Answer",
        "text": "Technically yes but strongly discouraged. Passwords end up in shell history and CI logs, tickets expire in 2 hours, and there is zero permission isolation. Use API tokens for production."
      }
    },
    {
      "@type": "Question",
      "name": "What causes pveproxy's 596 error?",
      "acceptedAnswer": {
        "@type": "Answer",
        "text": "596 is a pveproxy-private code, usually indicating a broken upstream connection to pvedaemon — daemon down, socket permission error, or cert chain failure. Check systemctl status pvedaemon and journalctl -u pveproxy."
      }
    },
    {
      "@type": "Question",
      "name": "Can the Proxmox API handle 50 concurrent VM creations?",
      "acceptedAnswer": {
        "@type": "Answer",
        "text": "pvedaemon is a single-process event loop and VM creation involves disk locks plus pmxcfs config writes. Excessive concurrency causes lock contention. Keep concurrency around 4-6 and batch the work."
      }
    }
  ]
}
</script>
