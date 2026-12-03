# Standalone MongoDB for the Omada controller

The controller runs its bundled MongoDB by default. For an external one, set
`mongodb.external.uriSecretRef` in the Helm chart or apply
`k8s/overlays/external-mongodb`. This directory is a convenience deployment of
such a database: a single-node `mongo:8` StatefulSet with
persistence, authentication, and a hardened (non-root, no-caps) pod. It's optional,
bring your own managed MongoDB if you prefer.

Neither the Helm chart nor these manifests create MongoDB credentials for you. The
chart reads a Secret reference you supply (`mongodb.external.uriSecretRef`), and
these manifests expect the credentials Secret created by the one-liner below.

## Deploy

1. Create the credentials Secret. The password is generated for you (`openssl
   rand`) and never printed. The `get || create` guard makes re-running a no-op if
   the Secret already exists, so you never rotate a password Mongo has seeded:

   ```
   kubectl get secret omada-mongodb-credentials >/dev/null 2>&1 || \
   kubectl create secret generic omada-mongodb-credentials \
     --from-literal=username=omada \
     --from-literal=password="$(openssl rand -base64 24)"
   ```

2. Apply the manifests:

   ```
   kubectl apply -k k8s/mongo/
   ```

   This creates the `omada-mongodb` StatefulSet (with a 10Gi data PVC) and a
   headless `omada-mongodb` Service. Mongo starts with `--auth` and seeds the root
   user from the Secret on first init.

## Point the controller at it

Retrieve the generated password:

```
kubectl get secret omada-mongodb-credentials -o jsonpath='{.data.password}' | base64 -d
```

Then set the controller's `omada-mongodb-uri` Secret (see
[`../overlays/external-mongodb/secret.example.yaml`](../overlays/external-mongodb/secret.example.yaml)) to this instance:

```
mongodb://omada:<password>@omada-mongodb:27017/omada?authSource=admin
```

Use `omada-mongodb.<namespace>.svc.cluster.local` if the controller runs in a
different namespace.

## Notes

- Single node, no replica set, fine for most single-controller deployments. For
  HA, use a replica set or a managed MongoDB and skip this directory.
- The controller authenticates as the Mongo root user against `authSource=admin`
  for simplicity. For least privilege, add an init script that creates a scoped
  user owning only the `omada` database, and connect with `authSource=omada`.
- Scale it: adjust the `data` volumeClaimTemplate size and the container resource
  requests/limits in `statefulset.yaml` for your load.
