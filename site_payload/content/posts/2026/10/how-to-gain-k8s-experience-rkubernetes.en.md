---
title: "Stop Reading Docs: Building Hands-On Kubernetes Practice with KIND and Failure Drills"
date: 2026-10-02T02:41:02.323953+00:00
lastmod: 2026-12-03T00:00:00+08:00
draft: false
author: "Elvin Hui (陈佳辉)"
description: "A practical lab path for learning Kubernetes locally with KIND: multi-node setup, intentional failure drills, kubectl debugging, and avoiding unnecessary cloud bills."
summary: "Reading docs alone doesn't build troubleshooting muscle. Here is a local lab workflow using KIND (Kubernetes IN Docker) and deliberate failure drills to practice debugging without burning money on cloud clusters."
categories: ["Cloud & DevOps"]
tags: ["Kubernetes", "KIND", "Cloud Path", "Lab Notes"]
cover:
  image: "/images/cover_1790908862_2384.jpg"
  alt: "Local Kubernetes KIND lab notes"
  hiddenInList: false
  hiddenInSingle: false
---

## Key Takeaways

- **Tutorials teach syntax; breaking things teaches debugging.** Running `kubectl apply` on a healthy nginx deployment does not prepare you for `CrashLoopBackOff`, `OOMKilled`, or DNS outages.
- **KIND (Kubernetes IN Docker) is lightweight and multi-node friendly.** Each node is a Docker container running `kubelet` and `containerd`, so you can `docker exec` directly into nodes to inspect logs or stop services.
- **Start local before paying for managed cloud clusters.** Spinning up an AWS EKS control plane costs ~$73/month before worker nodes and NAT Gateways — practice core troubleshooting locally first.
- **Write a short runbook after every drill.** Recording the symptom, `kubectl describe` / `events` clues, root cause, and recovery steps turns lab time into interview-ready experience.

> **[TODO: 业主补充真实截图与演练记录]** 补充你自己在本地跑 `kind create cluster`、`kubectl get nodes` 以及做故障演练时的终端截图和排查日志。

---

## 1. Why a Local Lab Path Works Better Than Passive Reading

When moving from data centre operations toward cloud roles, the hardest gap with Kubernetes is that you rarely get to break a production cluster on purpose. Reading documentation gives you vocabulary, but interviews and on-call work test whether you can trace *why* a Pod is stuck in `Pending` or `CrashLoopBackOff`.

```mermaid
flowchart TD
    A[Know Docker / Compose basics] --> B[Spin up local KIND cluster]
    B --> C[Deploy workload with probes & limits]
    C --> D[Inject failures: OOM / kubelet / CoreDNS]
    D --> E[Write a short debugging runbook]
    E --> F[Practice Helm / Kustomize]
    F --> G[Short-lived cloud lab on EKS/AKS, then tear down]
```

---

## 2. KIND vs. Minikube vs. k3d for Local Practice

| Dimension | KIND | Minikube | k3d |
|---|---|---|---|
| Underlying runtime | One Docker container per node | VM or container driver | k3s inside Docker |
| Multi-node setup | Simple YAML config | Extra flags/setup | Simple CLI flags |
| Resource footprint | Medium | Higher (VM driver) | Low |
| Best for | Practicing multi-node & node-level drills | Quick single-node addons | Fast lightweight tests |

Because each KIND node is a container, you can `docker exec` into a worker node, inspect `/var/log/pods`, run `crictl ps`, or kill `kubelet` to watch how the control plane reacts.

---

## 3. Step-by-Step Local Lab Setup

### 3.1 Prerequisites

```bash
docker version        # 20.10+
kubectl version --client
kind version
# Install kind if needed:
# go install sigs.k8s.io/kind@latest
```

### 3.2 Three-Node Cluster Configuration

```yaml
# kind-3node.yaml
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
name: lab
nodes:
  - role: control-plane
    kubeadmConfigPatches:
      - |
        kind: InitConfiguration
        nodeRegistration:
          kubeletExtraArgs:
            node-labels: "ingress-ready=true"
    extraPortMappings:
      - containerPort: 80
        hostPort: 80
        protocol: TCP
      - containerPort: 443
        hostPort: 443
        protocol: TCP
  - role: worker
  - role: worker
```

```bash
kind create cluster --config kind-3node.yaml
kubectl get nodes -o wide
```

> **[TODO: 业主补充截图]** 插入你本地运行 `kubectl get nodes -o wide` 的截图。

If nodes stay `NotReady`, check your Docker cgroup driver (`docker info | grep Cgroup`) to confirm systemd/cgroup compatibility.

### 3.3 Deploy an App That Intentionally Triggers OOMKilled

```yaml
# leaky-app.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: leaky
spec:
  replicas: 2
  selector:
    matchLabels: { app: leaky }
  template:
    metadata:
      labels: { app: leaky }
    spec:
      containers:
        - name: app
          image: polinux/stress
          args: ["--vm", "1", "--vm-bytes", "180M", "--vm-hang", "1"]
          resources:
            requests: { memory: "64Mi", cpu: "50m" }
            limits:   { memory: "128Mi", cpu: "100m" }
          livenessProbe:
            httpGet: { path: /healthz, port: 8080 }
            initialDelaySeconds: 5
            periodSeconds: 5
```

```bash
kubectl apply -f leaky-app.yaml
kubectl get pods -w
kubectl describe pod <pod-name> | tail -20
kubectl logs <pod-name> --previous
```

### 3.4 Three Deliberate Failure Drills

```bash
# Drill 1: Stop kubelet on a worker node and observe node status & eviction
docker exec lab-worker pkill -9 kubelet
kubectl get nodes -w

# Drill 2: Fill disk space inside a worker container to observe DiskPressure
# (Clean up /tmp/fill afterward so you don't fill your host disk!)
docker exec lab-worker dd if=/dev/zero of=/tmp/fill bs=1M count=2000
docker exec lab-worker rm -f /tmp/fill

# Drill 3: Break cluster DNS by scaling CoreDNS to 0, test, then restore
kubectl -n kube-system scale deploy coredns --replicas=0
kubectl run dns-test --image=busybox --rm -it -- nslookup kubernetes.default
kubectl -n kube-system scale deploy coredns --replicas=2
```

> **[TODO: 业主补充故障演练记录]** 写下你实际跑完上面 1–2 个演练后的观察记录（比如 `kubectl get events --sort-by=.lastTimestamp` 里看到的关键事件与恢复耗时）。

---

## 4. Resource, Cost, and Security Habits

- **Laptop RAM check:** A 3-node KIND cluster uses ~1.5–2 GB RAM. On an 8 GB laptop, start with 1 control-plane + 1 worker.
- **Avoid surprise cloud bills:** Practice core K8s concepts locally first. If you spin up EKS or AKS to test cloud-specific IAM/storage integrations, delete the cluster immediately after your study session.
- **Basic security habits to practice locally:**
  - Set `runAsNonRoot: true` and `readOnlyRootFilesystem: true` where possible
  - Inspect permissions with `kubectl auth can-i --list`
  - Preserve `kubectl get events --sort-by=.lastTimestamp` when troubleshooting

---

## 5. When You Don't Need Kubernetes

| Option | Fits Well When | Skip When |
|---|---|---|
| Docker Compose | Small set of services on one host | You need multi-node failover |
| Managed ECS / Cloud Run | You want minimal control-plane ops on one cloud | You need Kubernetes API portability |
| Managed K8s (EKS / AKS / GKE) | Multi-service teams needing K8s ecosystem | No one owns cluster upgrades & debugging |

---

## References

- [KIND Official Repository (kubernetes-sigs/kind)](https://github.com/kubernetes-sigs/kind)
- [Kubernetes Official Basics Tutorial](https://kubernetes.io/docs/tutorials/kubernetes-basics/)
- [Kubernetes Debugging Documentation](https://kubernetes.io/docs/tasks/debug/)

---

## FAQ

**Q1: Can I practice Kubernetes without paying for AWS or Azure?**
Yes. KIND or k3d on a laptop lets you practice Deployments, Services, Probes, RBAC, and failure drills for free. Only spin up a managed cloud cluster briefly when you specifically need to test cloud IAM or CSI storage drivers, then tear it down.

**Q2: How long does it take to get comfortable debugging Pods?**
You can finish the official Kubernetes Basics tutorial in a weekend, but debugging comfort comes from running failure drills (OOMKilled, ImagePullBackOff, CoreDNS outage, bad Probes) and writing down how you diagnosed each one.
