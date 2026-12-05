# Plain Kubernetes manifests

Secondary/example artifacts for users who prefer to avoid Helm.
The Helm chart in `helm/omada-controller/` is the primary maintained artifact: keep these
manifests as a base + overlay example, not a fully-featured parallel implementation.

- `base/`: minimal StatefulSet + Service + ServiceAccount, no ingress. Runs the image's
  bundled MongoDB, with the database on the data volume. Runs as 508 with an `fsGroup`, like
  the Helm chart, see `docs/ARCHITECTURE.md`.
- `overlays/external-mongodb/`: points the controller at an external MongoDB through a
  `MONGODB_URI` Secret. `secret.example.yaml` documents that Secret but is deliberately **not**
  applied. Create the real Secret separately (see that file's header) and never commit real
  credentials. [`mongo/`](mongo/) is an optional single-node MongoDB for it.
- `overlays/adopt-existing/`: takes over a controller already running as `omada-controller`.
  Keeps an empty `serviceName`, mounts its existing claims in place of the claim templates,
  pins the load balancer address with a MetalLB annotation, adds the legacy device ports, and
  routes an Ingress to the HTTPS management port. Steps are in the main README,
  under Adopting an existing release.
- `overlays/example/`: a real, working overlay that adds an Ingress (dual management/portal host
  lists) and an example cert-manager `Certificate`, and demonstrates
  an (unapplied by default) Service-type patch to `LoadBalancer`. Copy this directory as a
  starting point for your own environment rather than editing it in place.

```bash
kubectl kustomize k8s/overlays/example   # render, inspect before applying
kubectl apply -k k8s/overlays/example    # after editing hostnames and image
```
