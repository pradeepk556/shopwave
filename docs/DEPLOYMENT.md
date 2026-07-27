# Deployment & Orchestration Guide

## 🐳 Running with Docker Compose

To test the entire architecture stack locally with hot-reloading configurations, Docker Compose maps endpoints and containers seamlessly.

### Startup Steps:
1. Initialize the monorepo root config env:
   ```bash
   cp .env.example .env
   ```
2. Build and launch services in daemon mode:
   ```bash
   cd infrastructure/docker
   docker compose up -d --build
   ```
3. Inspect active container statuses:
   ```bash
   docker compose ps
   ```

---

## ☸️ Production Kubernetes Deployments

For high availability, ShopWave manifests configure namespaces, config maps, resource limits, readiness probes, scale rules, and routing.

### Prerequisites:
- A running Kubernetes cluster (e.g. minikube, EKS, GKE).
- Ingress NGINX controller installed in the cluster.

### Deploying the Stack:
1. Apply the entire resource descriptor:
   ```bash
   kubectl apply -f infrastructure/kubernetes/shopwave-stack.yaml
   ```
2. Verify that the pods, services, and HPAs are spinning up:
   ```bash
   kubectl get all -n shopwave
   ```
3. Map `shopwave.com` to your minikube or cluster IP inside `/etc/hosts` to access routing rules locally:
   ```
   127.0.0.1  shopwave.com
   ```
4. Access the React app at [https://shopwave.com](https://shopwave.com).
