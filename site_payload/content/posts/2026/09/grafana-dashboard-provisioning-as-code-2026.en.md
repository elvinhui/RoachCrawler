---
title: "Grafana Dashboard Provisioning as Code: File Providers, Datasource UIDs, and GitOps Basics"
date: 2026-09-13T01:33:10.335421+00:00
lastmod: 2026-12-03T00:00:00+08:00
draft: false
author: "Elvin Hui (陈佳辉)"
description: "Practical guide to Grafana dashboard provisioning as code: two-stage YAML + JSON layout, pinning datasource UIDs, allowUiUpdates, and simple Git validation."
summary: "Consolidated notes on managing Grafana dashboards as code: setting up file provisioning providers, pinning datasource UIDs so panels don't break, and validating dashboard JSON in Git."
categories: ["Data Center"]
tags: ["Grafana", "Monitoring", "GitOps", "Data Center"]
cover:
  image: "/images/cover_1789263190_7877.jpg"
  alt: "Grafana dashboard provisioning as code"
  hiddenInList: false
  hiddenInSingle: false
---

## Key Takeaways

- **Grafana provisioning is two-stage:** declare a provider path in `provisioning/dashboards/*.yaml`, then place dashboard JSON files in that path.
- **Pin your datasource `uid` explicitly** in `provisioning/datasources/*.yaml` so dashboards don't break when Grafana is recreated.
- **Keep `allowUiUpdates: false` for provisioned dashboards** so Git stays the single source of truth instead of drifting with ad-hoc UI clicks.
- **Start with raw JSON + Git validation** before adding heavier DSLs like Jsonnet/Grafonnet.

> **[TODO: 业主补充脱敏看板截图]** 在这里插入你自己的 Grafana 监控看板截图（脱敏 IP / 主机名 / 站点名称），并补充 3–5 句话说明一个机房/小主机监控看板最核心要盯哪几个面板（如主机在线状态、CPU/内存、磁盘、温湿度或电源指标）。

---

## 1. Two-Stage Provisioning Structure

Grafana loads provisioning configs from `/etc/grafana/provisioning/` (split into `datasources/`, `dashboards/`, and `alerting/`).

### Stage 1: Pin Your Datasource UID

Never rely on Grafana's auto-generated datasource UID — if you rebuild the container or VM, every panel referencing the old UID breaks:

```yaml
# /etc/grafana/provisioning/datasources/prometheus.yaml
apiVersion: 1
datasources:
  - name: Prometheus
    type: prometheus
    uid: prometheus-main
    access: proxy
    url: http://prometheus:9090
    isDefault: true
```

### Stage 2: Declare the Dashboard Provider

```yaml
# /etc/grafana/provisioning/dashboards/main.yaml
apiVersion: 1
providers:
  - name: 'infra-dashboards'
    orgId: 1
    folder: 'Infrastructure'
    type: file
    disableDeletion: false
    updateIntervalSeconds: 30
    allowUiUpdates: false
    options:
      path: /var/lib/grafana/dashboards
      foldersFromFilesStructure: true
```

- `updateIntervalSeconds: 30`: Grafana rescans the directory automatically — no restart required after updating JSON files.
- `allowUiUpdates: false`: prevents silent drift between UI edits and Git.
- `foldersFromFilesStructure: true`: maps subdirectories directly to Grafana folders.

```mermaid
flowchart LR
    Git[Dashboard JSON in Git] --> CI[Validate JSON with jq]
    CI --> Mount[Mount / Sync to Grafana]
    Mount --> Scan[Provider scans every 30s]
    Scan --> UI[Read-only Dashboard in Grafana UI]
```

---

## 2. Raw JSON vs. Grafonnet vs. Terraform Provider

| Approach | Learning Curve | Best Fit |
|---|---|---|
| **Raw JSON + Git + CI validation** | Low | Homelabs & small-to-mid ops teams (easiest diffs & onboarding) |
| **Grafonnet (Jsonnet)** | Higher (new DSL + compile step) | Large platform teams generating dozens of repetitive service dashboards |
| **Grafana Terraform Provider** | Medium | Good for datasources & alert rules; dashboard JSON inside HCL strings is harder to review |

---

## 3. Minimal CI Validation Check

Even a simple `jq` check in GitHub Actions catches broken exports and empty `panels` arrays before they deploy:

```bash
find dashboards -name '*.json' -print0 | while IFS= read -r -d '' f; do
  jq empty "$f" || exit 1
  jq -e '.title and .panels and .schemaVersion' "$f" > /dev/null || exit 1
done
```

---

## 4. Common Provisioning Pitfalls

1. **Blank dashboard or silent skip:** Check Grafana logs (`grep provisioning`) — invalid JSON or schema version mismatches are logged without crashing startup.
2. **UI edits vanish after 30 seconds:** Expected when `allowUiUpdates: false`. Export changes from a staging/scratch folder, commit to Git, and deploy through provisioning.
3. **Panels show "Datasource not found":** Confirm the `"uid"` field inside the dashboard JSON matches `uid: prometheus-main` in `datasources/*.yaml`.

---

## References

- [Grafana Official Provisioning Documentation](https://grafana.com/docs/grafana/latest/administration/provisioning/)
- [Grafana Observability as Code](https://grafana.com/docs/grafana/latest/as-code/)
- [Grafonnet Official Repository](https://github.com/grafana/grafonnet)
