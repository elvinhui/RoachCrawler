---
title: "iDRAC 9 Configuration Field Notes: Out-of-Band Init, Hardening, and Redfish Basics"
date: 2026-10-13T04:02:43.562261+00:00
lastmod: 2026-12-03T00:00:00+08:00
draft: false
author: "Elvin Hui (陈佳辉)"
description: "Practical iDRAC 9 field notes from data hall work: initial out-of-band network setup, dedicated vs shared LOM, security hardening, and basic racadm/Redfish commands."
summary: "Hands-on iDRAC 9 configuration notes covering out-of-band network initialization, the 192.168.0.120 default IP pitfall, security hardening, and basic racadm / Redfish commands."
categories: ["Data Center"]
tags: ["iDRAC", "Dell", "Data Center", "Redfish"]
cover:
  image: "/images/cover_1791864163_5909.jpg"
  alt: "Dell iDRAC 9 out-of-band management field notes"
  hiddenInList: false
  hiddenInSingle: false
---

## Key Takeaways

- **Factory default IP is `192.168.0.120` with DHCP enabled** — if a server is plugged into a management switch before static addressing is set via `F2` or Lifecycle Controller, DHCP or fallback IP conflicts can happen immediately.
- **Use the Dedicated iDRAC port whenever rack ports allow** — Shared LOM shares fate with the host NIC and complicates troubleshooting.
- **Wait at least 10 seconds after web UI network changes before enabling OS-to-iDRAC Pass-through** — otherwise the network re-init can trigger a configuration error.
- **Change factory defaults before production** — disable unused legacy protocols (IPMI over LAN, SNMP v1/v2c), enforce TLS 1.2+, and enable IP blocking.
- **Check firmware and license tier first** — older iDRAC 9 firmware or Express licenses restrict Redfish write endpoints. Run `racadm getversion` before debugging scripts.

> **[TODO: 业主补充真实经历]** 这里补充你在机房现场遇到 `192.168.0.120` 默认 IP 冲突（或首次初始化 Dell PowerEdge iDRAC 9）的那次真实踩坑经过，以及 1–2 张**脱敏后的 iDRAC 9 界面截图**（遮挡 IP、Service Tag、序列号）。

---

## How iDRAC 9 Access Channels Work

Out-of-band (OOB) management lets you inspect hardware health, check SEL logs, mount virtual media, or power-cycle a host even when the operating system is unresponsive or not installed yet.

```mermaid
flowchart TB
    Admin[Admin Terminal] -->|HTTPS 443| Web[iDRAC Web UI]
    Admin -->|Redfish REST| RF[iDRAC Redfish API]
    Admin -->|SSH 22| SSH[iDRAC SSH / racadm]
    Admin -->|IPMI 623| IPMI[IPMI over LAN]
    OS[Host OS] -->|OS to iDRAC Pass-through| USBNIC[Internal USB NIC Channel]
    USBNIC --> iDRAC[iDRAC 9 Controller]
    Web --> iDRAC
    RF --> iDRAC
    SSH --> iDRAC
    IPMI --> iDRAC
    iDRAC -->|Dedicated NIC| Mgmt[Management Switch]
    iDRAC -->|Shared LOM| LOM[Host Business NIC]
```

**Dedicated vs. Shared LOM:** In data centre halls, Dedicated is standard because management traffic stays isolated from host NIC flaps and VLAN changes.

**OS-to-iDRAC Pass-through note:** Pass-through creates an internal USB NIC channel between the host OS and iDRAC so local `racadm` works without external network routing. After changing iDRAC network settings in the web UI, wait at least 10 seconds before toggling Pass-through so the network stack finishes restarting.

---

## Step 1: Initial Network Configuration

### Method 1: BIOS Setup (`F2`) at the Rack

Press `F2` during POST → **iDRAC Settings** → **Network**:

```text
Enable NIC: Enabled
NIC Selection: Dedicated
IPv4: Enabled
DHCP: Disabled
Static IP: <management-ip>
Subnet Mask: <subnet-mask>
Gateway: <gateway-ip>
DNS: <dns-ip>
```

Save and exit; iDRAC restarts its management interface and becomes reachable after roughly 30 seconds.

> **[TODO: 业主补充截图]** 插入脱敏后的 iDRAC 9 Network 配置界面截图（遮挡真实 IP / 序列号）。

### Method 2: Lifecycle Controller (`F10`)

Press `F10` during POST → **System Setup** → **Advanced Hardware Configuration** → **iDRAC Settings**. Useful when provisioning RAID, BIOS, and iDRAC together before OS installation.

### Method 3: `racadm` or Redfish PATCH

Once iDRAC is reachable on the management VLAN, `racadm` or Redfish avoids repetitive clicking:

```bash
# Set static IP remotely with racadm (replace credentials and IPs with your lab/site values)
racadm -r <idrac-ip> -u root -p <password> set iDRAC.IPv4.Address <new-ip>
racadm -r <idrac-ip> -u root -p <password> set iDRAC.IPv4.Netmask <netmask>
racadm -r <idrac-ip> -u root -p <password> set iDRAC.IPv4.Gateway <gateway>
racadm -r <idrac-ip> -u root -p <password> set iDRAC.IPv4.DHCPEnable Disabled
```

```bash
# Set static IP via Redfish PATCH (iDRAC 9 firmware >= 4.0)
curl -k -u root:<password> -X PATCH \
  https://<idrac-ip>/redfish/v1/Managers/iDRAC.Embedded.1/EthernetInterfaces/NIC.1 \
  -H "Content-Type: application/json" \
  -d '{
    "IPv4StaticAddresses": [
      {
        "Address": "<new-ip>",
        "SubnetMask": "<netmask>",
        "Gateway": "<gateway>"
      }
    ],
    "DHCPv4": { "DHCPEnabled": false }
  }'
```

*(For full Redfish session auth and Python scripts, see my [iDRAC 9 Redfish REST API notes](/posts/idrac-9-rest-api-tutorial/).)*

---

## Step 2: Basic Security Hardening Checklist

Factory iDRAC 9 defaults (`root` / `calvin` or the chassis luggage-tag password on newer builds) should never stay on a management network unchanged.

```bash
# Update root password and enable complexity policy
racadm -r <idrac-ip> -u root -p <current-pass> set iDRAC.Users.2.Password "<strong-password>"
racadm -r <idrac-ip> -u root -p <current-pass> set iDRAC.Users.PasswordComplexity Enabled

# Disable unused legacy protocols and enforce TLS 1.2+
racadm set iDRAC.IPMILan.Enable Disabled
racadm set iDRAC.SNMP.AgentEnable Disabled
racadm set iDRAC.WebServer.TLSProtocol TLS1.2

# Enable IP blocking after repeated failed logins
racadm set iDRAC.IPBlocking.BlockEnable Enabled
racadm set iDRAC.IPBlocking.FailCount 5
racadm set iDRAC.IPBlocking.FailWindow 60
racadm set iDRAC.IPBlocking.PenaltyTime 300
```

| Setting | Factory Default | Recommended Baseline | Why It Matters |
|---|---|---|---|
| IPv4 Mode | DHCP enabled | Static IP | Prevents IP drift on the management VLAN |
| NIC Selection | Auto / Dedicated | Dedicated | Isolates BMC from host NIC failures |
| Root Credentials | Default / luggage tag | Strong password + policy | Protects full hardware & firmware control |
| IPMI over LAN | Enabled | Disable if unused | Reduces legacy protocol attack surface |
| TLS Protocol | Legacy allowed on older FW | TLS 1.2+ only | Prevents downgrade attacks |
| IP Blocking | Disabled | Enabled (3–5 tries) | Slows brute-force attempts |
| SNMP | v1/v2c | SNMPv3 or disabled | Avoids plaintext community strings |
| OS Pass-through | Off / optional | Wait 10s after net change | Avoids configuration conflict errors |

---

## Licensing, Firmware, and Tooling Trade-offs

- **License tier matters:** iDRAC 9 Express restricts features such as full Virtual Console and several Redfish write operations; iDRAC Enterprise is typically required for full remote management and automation.
- **Firmware consistency:** Running `racadm getversion` first saves hours of debugging missing Redfish endpoints or slow legacy web UIs.
- **Tool choice by scale:** `racadm` is handy for quick one-off fixes, Redfish + Python/Ansible works well for repeatable scripting across vendors (Dell iDRAC, HPE iLO, Lenovo XCC), and Dell OpenManage Enterprise fits large dedicated Dell fleets.

---

## References

- [Dell iDRAC9 User's Guide](https://www.dell.com/support/manuals/en-us/idrac9-lifecycle-controller-v4.x-series)
- [DMTF Redfish Standard & Schemas](https://github.com/DMTF/Redfish)
- [Dell iDRAC-Redfish-Scripting (Official GitHub)](https://github.com/dell/iDRAC-Redfish-Scripting)

---

## FAQ

**Q1: What are iDRAC 9's factory default IP and login?**
The fallback IPv4 address is `192.168.0.120` (with DHCP enabled by default). Older units used `root` / `calvin`, while newer PowerEdge servers ship with a unique password printed on the physical pull-out service tag. Set a static IP and rotate credentials during initial setup.

**Q2: Why does OS-to-iDRAC Pass-through fail right after changing network settings?**
iDRAC reinitializes its network stack after a network change. Wait at least 10 seconds before enabling Pass-through so the configuration does not conflict.

**Q3: Should iDRAC 9 use Dedicated or Shared LOM?**
Use the Dedicated port whenever a management switch port is available. Shared LOM shares the physical host NIC, so a host NIC issue can cut off out-of-band access at the worst time.

**Q4: Why does a Redfish request return 403 or missing endpoint?**
Check two things first: iDRAC license tier (Express vs. Enterprise) and firmware version (`racadm getversion`).
