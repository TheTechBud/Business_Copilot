# Local Kubernetes Verification Evidence

## Cluster & Date
- **Date:** 2026-12-18
- **Cluster:** Docker Desktop Kubernetes (`desktop-control-plane`, Kubernetes `v1.36.1`)
- **Namespace:** `business-copilot`

## 1. Deployment & Readiness (`kubectl apply -k k8s/`)
```text
NAME                                READY   STATUS    RESTARTS   AGE
pod/bic-api-7b4ff68584-z6rh9        1/1     Running   0          73s
pod/bic-frontend-749b99b87c-zpss8   1/1     Running   0          73s
pod/bic-postgres-6bdd9ccb75-5ngtr   1/1     Running   0          73s

NAME                   TYPE        CLUSTER-IP      EXTERNAL-IP   PORT(S)          AGE
service/bic-api        ClusterIP   10.96.20.243    <none>        8000/TCP         73s
service/bic-frontend   NodePort    10.96.83.65     <none>        8501:30501/TCP   73s
service/bic-postgres   ClusterIP   10.96.106.111   <none>        5432/TCP         73s
```

## 2. In-Cluster Health & DB Readiness Verification
```text
/health: {"status":"ok","version":"1.0.0","time":"2026-12-18T11:50:16.454310+00:00"}
/health/ready: {"status":"ok","database":"ok","llm_reachable":false,"time":"2026-12-18T11:50:16.474883+00:00"}
```

## 3. Pod Self-Healing Test (`kubectl delete pod`)
Deleted `pod/bic-api-7b4ff68584-z6rh9`; ReplicaSet `bic-api-7b4ff68584` automatically scheduled replacement `bic-api-7b4ff68584-dktqf` to `1/1 Running` (`0` restarts) in ~12 seconds:
```text
pod "bic-api-7b4ff68584-z6rh9" deleted from business-copilot namespace
deployment "bic-api" successfully rolled out
NAME                            READY   STATUS    RESTARTS   AGE
bic-api-7b4ff68584-dktqf        1/1     Running   0          12s
bic-frontend-749b99b87c-zpss8   1/1     Running   0          108s
bic-postgres-6bdd9ccb75-5ngtr   1/1     Running   0          108s
```
