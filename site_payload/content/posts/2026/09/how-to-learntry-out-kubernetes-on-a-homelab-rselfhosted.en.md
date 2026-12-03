---
title: "Learning Kubernetes on a Homelab: Setting Up k3s on a Mini PC"
date: 2026-09-18T01:41:59.061886+00:00
lastmod: 2026-12-03T00:00:00+08:00
draft: false
author: "Elvin Hui (陈佳辉)"
description: "Practical homelab notes for running k3s on a mini PC: system prep, kubeconfig permissions, Traefik Ingress, ServiceLB vs MetalLB, and storage trade-offs."
summary: "A beginner-friendly homelab walkthrough for installing k3s on a mini PC, exposing your first service via Traefik Ingress, and choosing simple storage and backups."
categories: ["Cloud & DevOps"]
tags: ["Kubernetes", "k3s", "Homelab", "Cloud Path"]
cover:
  image: "/images/cover_1789695719_3701.jpg"
  alt: "Homelab k3s mini PC setup"
  hiddenInList: false
  hiddenInSingle: false
---

## Key Takeaways

- **k3s is a practical starting point for a homelab.** It bundles Traefik Ingress, `local-path-provisioner`, and ServiceLB out of the box, letting you focus on core Kubernetes objects instead of wrestling with `kubeadm` certificates on day one.
- **Start with a single node.** Get Pods, Services, Ingress, and backups working cleanly on one machine before worrying about multi-node HA.
- **Watch the kubeconfig permissions trap.** k3s writes `/etc/rancher/k3s/k3s.yaml` with root-only permissions, so copy and `chown` it to `~/.kube/config` for regular user access.
- **Don't over-engineer homelab storage.** Reliable scheduled backups beat complex distributed storage on a single mini PC.

> **[TODO: 业主补充实物照片与真实成本]** 在这里插入你的小主机实物照片、具体型号与购买成本（RM / SGD）、以及你自己在搭建过程中实际踩过的 1–2 个坑。

---

## 1. Why Start a Homelab with k3s (and When Docker Compose Is Enough)

If your only goal is to run a couple of self-hosted apps at home, Docker Compose is simpler and completely fine. Running Kubernetes on a mini PC makes sense when your goal is **learning transferable cloud/ops skills**: declarative YAML, Deployments, Services, Ingress, Helm, and troubleshooting on real hardware.

### k3s vs. kubeadm vs. Talos Linux

| Dimension | k3s | kubeadm | Talos Linux |
|---|---|---|---|
| Install complexity | Single install script | Manual CNI & cert setup | Machine config driven |
| Built-in Ingress | Traefik (swappable) | None | None |
| Built-in Storage | `local-path-provisioner` | None | None |
| Built-in LoadBalancer | ServiceLB | None | None |
| Good fit for first homelab? | Yes | Better after learning basics | Better once experienced with K8s |

---

## 2. Step-by-Step Deployment on Debian/Ubuntu

Assume a mini PC running Debian 12 on your LAN (example IP: `192.168.1.50`).

### 2.1 System Preparation

Disable swap and load container networking modules:

```bash
sudo swapoff -a
sudo sed -i '/ swap / s/^/#/' /etc/fstab

cat <<EOF | sudo tee /etc/modules-load.d/k3s.conf
overlay
br_netfilter
EOF
sudo modprobe overlay
sudo modprobe br_netfilter

cat <<EOF | sudo tee /etc/sysctl.d/99-k3s.conf
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
EOF
sudo sysctl --system
```

### 2.2 Install k3s and Fix kubeconfig Permissions

```bash
curl -sfL https://get.k3s.io | sh -
sudo kubectl get nodes
```

To run `kubectl` as your regular user:

```bash
mkdir -p ~/.kube
sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
sudo chown $(id -u):$(id -g) ~/.kube/config
```

If you copy this kubeconfig to your laptop, replace `127.0.0.1` in `server: https://127.0.0.1:6443` with your mini PC's LAN IP.

### 2.3 Request Path Overview

```mermaid
flowchart TB
    Client[LAN Client] --> Traefik[Traefik Ingress built into k3s]
    Traefik --> SVC[Service ClusterIP]
    SVC --> POD1[Pod A]
    SVC --> POD2[Pod B]
    POD1 --> PVC1[PVC local-path]
    POD2 --> PVC2[PVC local-path]
```

### 2.4 Deploy a Test Service (`whoami`)

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: whoami
  namespace: default
spec:
  replicas: 2
  selector:
    matchLabels:
      app: whoami
  template:
    metadata:
      labels:
        app: whoami
    spec:
      containers:
      - name: whoami
        image: traefik/whoami:v1.10
        ports:
        - containerPort: 80
        resources:
          requests:
            memory: "32Mi"
            cpu: "50m"
          limits:
            memory: "64Mi"
            cpu: "200m"
---
apiVersion: v1
kind: Service
metadata:
  name: whoami
spec:
  selector:
    app: whoami
  ports:
  - port: 80
    targetPort: 80
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: whoami
  annotations:
    traefik.ingress.kubernetes.io/router.entrypoints: web
spec:
  rules:
  - host: whoami.home.lan
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: whoami
            port:
              number: 80
```

```bash
kubectl apply -f whoami.yaml
kubectl get pods -o wide
kubectl get ingress
```

Point `whoami.home.lan` to your mini PC IP in `/etc/hosts` or your home DNS server to verify the Ingress route.

### 2.5 `type: LoadBalancer`: ServiceLB vs. MetalLB

k3s includes ServiceLB out of the box, which is enough for most single-node homelabs. If you specifically want to practice assigning a dedicated LAN IP pool, MetalLB is a common next step:

```yaml
apiVersion: metallb.io/v1beta1
kind: IPAddressPool
metadata:
  name: homelab-pool
  namespace: metallb-system
spec:
  addresses:
  - 192.168.1.240-192.168.1.250
```

---

## 3. Storage & Security Basics

| Storage Option | Snapshots | Best Fit | Note |
|---|---|---|---|
| `local-path-provisioner` | No | Single-node lab | Default in k3s; back up stateful data externally |
| Longhorn | Yes | Multi-node lab with extra RAM | Heavy for small mini PCs |
| NFS (NAS) | Depends on NAS | Shared media/files | Keep write-heavy DBs off slow NFS |

> **[TODO: 业主确认]** 核对你在小主机上实际使用的存储与备份方式，以及实测功耗/成本数字，替换此占位说明。

Basic homelab security checklist:
- Avoid exposing the Kubernetes API or dashboard directly to the public internet; use Tailscale or WireGuard for remote access.
- Keep `~/.kube/config` permissions restricted (`chmod 600 ~/.kube/config`).
- Pin container image tags instead of `:latest`.
- Set `requests` and `limits` on every Pod so one runaway container doesn't starve the node.

---

## References

- [k3s Quick-Start Guide](https://docs.k3s.io/quick-start)
- [Kubernetes Core Concepts](https://kubernetes.io/docs/concepts/)
- [MetalLB Documentation](https://metallb.universe.tf/)

---

## FAQ

**Q1: What is the minimum hardware to run k3s at home?**
Single-node k3s runs on 2 CPU cores and 2 GB RAM for basic practice; 4 cores and 8–16 GB RAM gives comfortable room for multiple pods and monitoring.

**Q2: Will learning k3s transfer to production Kubernetes?**
Yes. k3s uses the same Kubernetes API objects — Deployments, Services, Ingress, ConfigMaps, Secrets, RBAC, and CRDs.
