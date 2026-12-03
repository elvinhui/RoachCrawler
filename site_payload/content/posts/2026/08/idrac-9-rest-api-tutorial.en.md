---
title: "iDRAC 9 & HPE iLO Redfish REST API Tutorial: Session Auth, Python Scripting, and Common Errors"
date: 2026-08-28T07:11:55.948706+00:00
lastmod: 2026-12-03T00:00:00+08:00
draft: false
author: "Elvin Hui (陈佳辉)"
description: "Practical Redfish REST API guide for Dell iDRAC 9 (and HPE iLO 6): resource tree basics, X-Auth-Token session auth, Python requests scripts, and debugging 400/500 errors."
summary: "Consolidated field notes on automating bare-metal BMCs with the Redfish REST API: understanding Systems/Managers/Chassis, session-based Python scripts for Dell iDRAC 9 and HPE iLO 6, and common 400/500 error fixes."
categories: ["Data Center"]
tags: ["Redfish", "iDRAC", "iLO", "Python", "Data Center"]
cover:
  image: "/images/cover_1787901115_2078.jpg"
  alt: "Redfish REST API automation with Python"
  hiddenInList: false
  hiddenInSingle: false
---

## Key Takeaways

- **Learn the 3 core Redfish paths first:** `/Systems/` (compute & power), `/Managers/` (the BMC itself), and `/Chassis/` (fans, thermals, PSUs).
- **Use Session Auth (`X-Auth-Token`) instead of sending Basic Auth on every call**, and always delete sessions in a `finally` block so you don't exhaust the BMC's session table.
- **Redfish is cross-vendor:** The same Python `requests` pattern works on Dell iDRAC 9 and HPE iLO 6 with only minor path differences (`System.Embedded.1` vs `1`).
- **Most Redfish 400/403/500 errors come from three places:** password complexity policy rejection, Express license restrictions, or stale firmware.

> **[TODO: 业主补充真实脚本与输出截图]** 在这里替换/补充你自己在机房或实验环境里实际跑通的脱敏 Python Redfish 脚本、真实终端返回 JSON 输出以及跑通截图。

---

## 1. Redfish Resource Tree Mental Model

Redfish is the DMTF REST/JSON standard for out-of-band server management. Every compliant BMC exposes a root at `https://<bmc-ip>/redfish/v1/`.

| Resource Path | What It Represents | Common Tasks |
|---|---|---|
| `/redfish/v1/Systems/` | Compute node (CPU, RAM, BIOS, power state) | Power cycle, boot order, inventory |
| `/redfish/v1/Managers/` | Management controller (iDRAC / iLO) | BMC network, accounts, sessions, BMC reset |
| `/redfish/v1/Chassis/` | Physical enclosure | Temperatures, fans, PSU readings |
| `/redfish/v1/UpdateService/` | Firmware updates | Firmware inventory & SimpleUpdate |
| `/redfish/v1/SessionService/Sessions` | Session auth | Create / delete `X-Auth-Token` |

```mermaid
graph TD
    A["/redfish/v1/"] --> B["Systems/"]
    A --> C["Managers/"]
    A --> D["Chassis/"]
    A --> E["UpdateService/"]
    A --> F["SessionService/"]
    B --> B1["System.Embedded.1 (Dell) / 1 (HPE)"]
    C --> C1["iDRAC.Embedded.1 (Dell) / 1 (HPE)"]
    D --> D1["Chassis.Embedded.1 (Dell) / 1 (HPE)"]
```

---

## 2. Session-Based Authentication in Python (`requests`)

A common beginner trap: `X-Auth-Token` and the session URI (`Location`) are returned in the **HTTP response headers**, not the JSON body.

```python
import os
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BMC_IP = os.environ["BMC_IP"]
BMC_USER = os.environ["BMC_USER"]
BMC_PASS = os.environ["BMC_PASS"]
BASE_URL = f"https://{BMC_IP}/redfish/v1"

session_uri = None
headers = {}

try:
    resp = requests.post(
        f"{BASE_URL}/SessionService/Sessions",
        json={"UserName": BMC_USER, "Password": BMC_PASS},
        verify=False,
        timeout=15,
    )
    resp.raise_for_status()
    token = resp.headers["X-Auth-Token"]
    session_uri = resp.headers.get("Location")
    headers = {"X-Auth-Token": token}

    # Dell iDRAC 9 uses System.Embedded.1; HPE iLO 6 uses 1
    sys_resp = requests.get(
        f"{BASE_URL}/Systems/System.Embedded.1",
        headers=headers,
        verify=False,
        timeout=15,
    )
    sys_resp.raise_for_status()
    info = sys_resp.json()
    print(f"Model: {info.get('Model')} | Power: {info.get('PowerState')} | BIOS: {info.get('BiosVersion')}")
finally:
    if session_uri and headers:
        delete_url = session_uri if session_uri.startswith("http") else f"https://{BMC_IP}{session_uri}"
        requests.delete(delete_url, headers=headers, verify=False, timeout=10)
```

> **[TODO: 业主补充真实输出]** 贴一段你跑通上面脚本后的真实脱敏终端输出（遮挡真实 IP 和 SerialNumber）。

---

## 3. Common Operations: Sensors & Power Control

### Reading Thermal & PSU Health

```python
def read_chassis_health(base_url: str, headers: dict, chassis_id: str = "Chassis.Embedded.1"):
    thermal = requests.get(f"{base_url}/Chassis/{chassis_id}/Thermal", headers=headers, verify=False, timeout=15).json()
    power = requests.get(f"{base_url}/Chassis/{chassis_id}/Power", headers=headers, verify=False, timeout=15).json()

    alerts = []
    for t in thermal.get("Temperatures", []):
        health = t.get("Status", {}).get("Health")
        if health not in (None, "OK"):
            alerts.append(f"Temp {t.get('Name')}: {t.get('ReadingCelsius')}C ({health})")
    for p in power.get("PowerSupplies", []):
        health = p.get("Status", {}).get("Health")
        if health not in (None, "OK"):
            alerts.append(f"PSU {p.get('Name')}: {health}")
    return alerts
```

### Safe Remote Power Actions

Use `GracefulRestart` or `GracefulShutdown` whenever the OS is responsive; reserve `ForceRestart` / `ForceOff` for hung hosts.

```python
reset_url = f"{BASE_URL}/Systems/System.Embedded.1/Actions/ComputerSystem.Reset"
requests.post(reset_url, json={"ResetType": "GracefulRestart"}, headers=headers, verify=False, timeout=15).raise_for_status()
```

---

## 4. Cross-Vendor Note: Using the Same Pattern on HPE iLO 6

*(Consolidated from our HPE iLO 6 Python automation notes)*

Because HPE iLO 6 also implements DMTF Redfish, the same `requests` session flow works with two adjustments:
1. Resource IDs are numeric: `/redfish/v1/Systems/1`, `/redfish/v1/Managers/1`, `/redfish/v1/Chassis/1`.
2. Check `/redfish/v1/Systems/1` for `Model`, `SerialNumber`, `BiosVersion`, and `MemorySummary` to build a single multi-vendor inventory script covering both Dell and HPE racks.

```python
# HPE iLO 6 inventory lookup using the same X-Auth-Token headers
ilo_sys = requests.get(f"https://{ILO_IP}/redfish/v1/Systems/1", headers=headers, verify=False, timeout=15).json()
print(ilo_sys.get("Model"), ilo_sys.get("PowerState"), ilo_sys.get("BiosVersion"))
```

*(For HPE iLO 6 physical & firmware error troubleshooting, see [HPE iLO 6 Error Code Field Notes](/posts/post-1783734339/).)*

---

## 5. Debugging Common Redfish Errors (400 / 403 / 500 / 503)

*(Consolidated from our Redfish troubleshooting & session lifecycle notes)*

| HTTP Status | Common Cause | How to Check & Fix |
|---|---|---|
| **400 Bad Request** | Password complexity policy rejected payload, or missing required `@odata` / boot fields | Inspect `error.@Message.ExtendedInfo` in the JSON response body — BMCs explain the exact violated field |
| **401 Unauthorized** | Expired `X-Auth-Token` (default inactivity timeout ~30 min) | Catch `401` and re-authenticate cleanly |
| **403 Forbidden** | Insufficient user role (ReadOnly vs Operator) or iDRAC Express license limit | Verify user role and iDRAC license tier |
| **500 Internal Server Error** | BMC firmware bug or stale internal service state | Check firmware version (`racadm getversion`), reset iDRAC/iLO gracefully if stuck |
| **503 Service Unavailable** | Too many concurrent requests or full session table | Always `DELETE` sessions on exit and cap script concurrency |

---

## 6. Basic Automation Security Checklist

- Never hardcode credentials in scripts — load from environment variables or a secret store.
- Use a dedicated least-privilege automation account (e.g., Operator role) instead of `root`.
- Keep BMC ports on an isolated management VLAN reachable only via jump host.
- Replace factory self-signed certificates with internal CA certs so you can remove `verify=False`.

---

## References

- [Dell iDRAC-Redfish-Scripting (Official GitHub)](https://github.com/dell/iDRAC-Redfish-Scripting)
- [DMTF Redfish Specification](https://redfish.dmtf.org/)
- [HPE iLO RESTful API (Redfish) Documentation](https://servermanagementportal.ext.hpe.com/)
