# Incident Report P3-T02: Service Routing Failure (Unmatched Selector / Empty EndpointSlice)

- **Date:** 2027-01-02
- **Phase / Task:** P3 / `P3-T02` (`NV-011`)
- **Cluster:** Two-node K3s (`adamp` ARM64 control-plane `v1.36.4+k3s1`, `apailegion` AMD64 WSL2 worker `v1.37.2+k3s1`)
- **Disposable Manifest:** [`k8s/incidents/p3-t02-service-routing.yaml`](../../k8s/incidents/p3-t02-service-routing.yaml) (namespace `p3-routing-lab`)
- **Outcome:** PASS — healthy control verified, unmatched selector reproduced, empty `EndpointSlice` isolated against healthy direct pod traffic, recovery verified, `p3-routing-lab` cleaned up.

## 1. Healthy Control

Applied `k8s/incidents/p3-t02-service-routing.yaml` and waited for both
`web-backend` (`10.42.2.76`) and `probe-client` (`10.42.2.77`) to become `Ready`:

```text
NAME           READY   STATUS    RESTARTS   AGE   IP           NODE
probe-client   1/1     Running   0          12s   10.42.2.77   apailegion
web-backend    1/1     Running   0          13s   10.42.2.76   apailegion

NAME            ADDRESSTYPE   PORTS   ENDPOINTS    AGE
web-svc-4hs6s   IPv4          8080    10.42.2.76   15s
```

- Direct pod (`http://10.42.2.76:8080/`): `OK: web-backend`
- Via Service (`http://web-svc/`): `OK: web-backend`

## 2. Fault Injection (Single Variable Changed)

Patched only `spec.selector.app` on `Service/web-svc` to an unmatched label:

```bash
k3s kubectl patch svc web-svc -n p3-routing-lab \
  -p '{"spec":{"selector":{"app":"web-backend-typo"}}}'
```

## 3. Symptom

Requests from `probe-client` to `http://web-svc/` timed out (`wget: download timed out`, exit code `1`), even though `web-backend` remained `1/1 Running` with `0` restarts.

## 4. Competing Explanations

1. **Application crash / failing readiness probe:** `web-backend` stopped listening on port `8080` or failed its `readinessProbe`.
2. **CoreDNS resolution failure:** `web-svc` failed to resolve to a ClusterIP.
3. **Pod-network / Flannel / NetworkPolicy drop:** Traffic between `probe-client` and `web-backend` is blocked on the pod network.
4. **Service selector / EndpointSlice mismatch:** `Service/web-svc` no longer matches any ready pod, leaving its `EndpointSlice` empty so kube-proxy has no backend target.

## 5. Decisive Observation

Comparing pod readiness, `EndpointSlices`, direct pod HTTP, and Service HTTP side by side:

```text
NAME           READY   STATUS    RESTARTS   AGE   IP           NODE
web-backend    1/1     Running   0          26s   10.42.2.76   apailegion

NAME            ADDRESSTYPE   PORTS     ENDPOINTS   AGE
web-svc-4hs6s   IPv4          <unset>   <unset>     27s

Direct pod:  OK: web-backend
Via Service: wget: download timed out (exit=1)
```

- Direct HTTP to `10.42.2.76:8080` succeeded → rules out application failure (#1) and pod-network drop (#3).
- `web-backend` stayed `1/1 Running` (`Ready: True`) → rules out readiness probe failure (#1).
- `EndpointSlice/web-svc-4hs6s` showed `PORTS: <unset>` and `ENDPOINTS: <unset>` (while DNS resolved the Service ClusterIP and timed out against kube-proxy with zero backends) → decisively confirms Service selector mismatch (#4).

## 6. Root Cause

First failing layer: **Kubernetes Service endpoint discovery (`EndpointSlice` controller)** — `Service/web-svc` had `spec.selector.app=web-backend-typo`, which matched zero pods (`web-backend` carries `app=web-backend`), emptying `EndpointSlice/web-svc-4hs6s` and removing all kube-proxy backend rules for the ClusterIP.

## 7. Fix & Recovery Evidence

Restored `spec.selector.app` to `web-backend`, verified `EndpointSlice`
repopulation and `http://web-svc/` connectivity, then removed `p3-routing-lab`:

```bash
k3s kubectl patch svc web-svc -n p3-routing-lab \
  -p '{"spec":{"selector":{"app":"web-backend"}}}'
k3s kubectl get endpointslices -n p3-routing-lab -l kubernetes.io/service-name=web-svc
k3s kubectl exec -n p3-routing-lab probe-client -- wget -qO- -T 3 "http://web-svc/"
k3s kubectl delete -f k8s/incidents/p3-t02-service-routing.yaml
```

Observed recovery output:

```text
NAME            ADDRESSTYPE   PORTS   ENDPOINTS    AGE
web-svc-4hs6s   IPv4          8080    10.42.2.76   40s
Via Service after fix: OK: web-backend
namespace "p3-routing-lab" deleted
```

## 8. Preventive Check

Add a CI manifest check (or Prometheus alert on
`kube_endpoint_address_available == 0` / empty `EndpointSlice` for non-headless
Services) that verifies every `Service.spec.selector` in a deployment bundle
matches at least one `Pod`/`Deployment` template label before merge, and alerts
immediately in production if a Service drops to zero ready endpoints.
