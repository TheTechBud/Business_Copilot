# Local Kubernetes Guide (`k8s/`)

Run **Business Copilot** on a local Kubernetes cluster (**Docker Desktop Kubernetes**, **kind**, or **minikube**) at zero cloud cost (avoiding AWS EKS control-plane charges of `~$72/mo`).

---

## 1. Prerequisites & Cluster Start

- **Option A (Docker Desktop — already bundled with `kubectl`):**  
  Open *Docker Desktop → Settings → Kubernetes → Enable Kubernetes → Apply & Restart*.
- **Option B (`kind`):**
  ```bash
  kind create cluster --name bic-local
  kind load docker-image business_copilot-api:latest business_copilot-frontend:latest --name bic-local
  ```

Build local images first (if not already built):
```bash
docker compose build
```

---

## 2. Create Secret & Apply Manifests

`k8s/secret.example.yaml` is a template only (`kustomization.yaml` intentionally excludes it so dummy values are never applied silently).

```bash
# 1. Create namespace & apply ConfigMap, Postgres, API, and Frontend
kubectl apply -f k8s/namespace.yaml
kubectl create secret generic bic-db-secrets -n business-copilot \
  --from-literal=POSTGRES_USER=postgres \
  --from-literal=POSTGRES_PASSWORD=change_me_local \
  --from-literal=API_DB_PASSWORD=change_me_local \
  --from-literal=COPILOT_DB_PASSWORD=change_me_local \
  --from-literal=BI_DB_PASSWORD=change_me_local

kubectl apply -k k8s/
```

---

## 3. Inspect, Debug & Verify Self-Healing

```bash
# Check pod status and readiness
kubectl get pods -n business-copilot -w

# Inspect probe results, events, and resource limits
kubectl describe pod -n business-copilot -l app=bic-api

# Stream API logs
kubectl logs -n business-copilot -l app=bic-api --tail=100

# Verify self-healing: delete an API pod and watch ReplicaSet recreate it automatically
kubectl delete pod -n business-copilot -l app=bic-api
kubectl get pods -n business-copilot
```

Access the UI locally via port-forwarding (works identically on Docker Desktop, `kind`, and `minikube`):
```bash
kubectl port-forward -n business-copilot svc/bic-frontend 8501:8501
# Open http://localhost:8501
```
*(Note: On Linux VMs or direct-host clusters, `bic-frontend` is also exposed via `NodePort` `:30501`.)*
