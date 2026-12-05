"""helm template checks for the omada-controller chart."""

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

CHART = Path(__file__).resolve().parent.parent / "helm" / "omada-controller"
ADOPT = CHART / "examples" / "adopt-existing.yaml"
NAME = "omada-controller"
SELECTOR = {"app.kubernetes.io/name": NAME, "app.kubernetes.io/instance": NAME}
LEGACY = {
    ("manager-v1", 29811, "TCP"),
    ("adopt-v1", 29812, "TCP"),
    ("upgrade-v1", 29813, "TCP"),
    ("manager-v2", 29814, "TCP"),
    ("transfer-v2", 29815, "TCP"),
    ("rtty", 29816, "TCP"),
    ("olt-discovery", 19810, "UDP"),
}

pytestmark = pytest.mark.skipif(shutil.which("helm") is None, reason="helm not on PATH")


def helm_template(*args, check=True):
    cmd = ["helm", "template", NAME, str(CHART),
           "--set", "image.repository=example/omada-controller",
           "--set", "image.tag=v0.0.0.0", *args]
    return subprocess.run(cmd, capture_output=True, text=True, check=check)


def render(*args):
    docs = yaml.safe_load_all(helm_template(*args).stdout)
    return {d["kind"]: d for d in docs if d}


def ports(items, key):
    return {(p["name"], p[key], p.get("protocol", "TCP")) for p in items}


def assert_identity(objs, service_name=NAME):
    sts, svc = objs["StatefulSet"], objs["Service"]
    assert sts["metadata"]["name"] == NAME
    assert sts["spec"]["serviceName"] == service_name
    assert sts["spec"]["selector"]["matchLabels"] == SELECTOR
    assert svc["metadata"]["name"] == NAME
    assert svc["spec"]["selector"] == SELECTOR
    sc = sts["spec"]["template"]["spec"]["securityContext"]
    assert sc["runAsUser"] == 508
    assert sc["fsGroup"] == 508


def test_default_uses_claim_templates():
    objs = render()
    assert_identity(objs)
    spec = objs["StatefulSet"]["spec"]
    assert [t["metadata"]["name"] for t in spec["volumeClaimTemplates"]] == ["data", "logs"]
    assert "volumes" not in spec["template"]["spec"]
    assert "annotations" not in objs["Service"]["metadata"]
    assert "loadBalancerIP" not in objs["Service"]["spec"]


def test_adopt_example():
    objs = render("-f", str(ADOPT))
    assert_identity(objs, service_name="")
    assert backend_port(objs) == {"number": 8043}
    sts, svc = objs["StatefulSet"], objs["Service"]
    assert "volumeClaimTemplates" not in sts["spec"]
    pod = sts["spec"]["template"]["spec"]
    claims = {v["name"]: v["persistentVolumeClaim"]["claimName"] for v in pod["volumes"]}
    assert claims == {"data": "data-omada-controller-0", "logs": "logs-omada-controller-0"}
    mounts = {m["name"] for m in pod["containers"][0]["volumeMounts"]}
    assert {"data", "logs"} <= mounts
    assert svc["metadata"]["annotations"] == {"metallb.io/loadBalancerIPs": "192.0.2.10"}
    assert LEGACY <= ports(svc["spec"]["ports"], "port")
    assert LEGACY <= ports(pod["containers"][0]["ports"], "containerPort")


def test_one_existing_claim_keeps_other_template():
    spec = render("--set", "persistence.logs.existingClaim=old-logs")["StatefulSet"]["spec"]
    assert [t["metadata"]["name"] for t in spec["volumeClaimTemplates"]] == ["data"]
    claims = [v["persistentVolumeClaim"]["claimName"] for v in spec["template"]["spec"]["volumes"]]
    assert claims == ["old-logs"]


def test_bundled_guard_accepts_existing_claim():
    objs = render("--set", "persistence.data.enabled=false",
                  "--set", "persistence.data.existingClaim=old-data")
    env = objs["StatefulSet"]["spec"]["template"]["spec"]["containers"][0]["env"]
    assert "MONGODB_URI" not in {e["name"] for e in env}


def test_bundled_guard_refuses_no_data_volume():
    result = helm_template("--set", "persistence.data.enabled=false", check=False)
    assert result.returncode != 0
    assert "bundled MongoDB" in result.stderr


def test_load_balancer_ip():
    svc = render("--set", "service.loadBalancerIP=192.0.2.20")["Service"]
    assert svc["spec"]["loadBalancerIP"] == "192.0.2.20"


def test_labels_and_token():
    objs = render("--set", "podLabels.team=net", "--set", "service.labels.team=net")
    pod = objs["StatefulSet"]["spec"]["template"]
    assert pod["metadata"]["labels"]["team"] == "net"
    assert objs["Service"]["metadata"]["labels"]["team"] == "net"
    assert pod["spec"]["automountServiceAccountToken"] is False
    assert objs["StatefulSet"]["spec"]["selector"]["matchLabels"] == SELECTOR


INGRESS = [
    "--set", "ingress.enabled=true",
    "--set", "ingress.managementHosts[0].host=omada.example.com",
    "--set", "ingress.managementHosts[0].paths[0].path=/",
    "--set", "ingress.managementHosts[0].paths[0].pathType=Prefix",
]


def backend_port(objs):
    path = objs["Ingress"]["spec"]["rules"][0]["http"]["paths"][0]
    return path["backend"]["service"]["port"]


def test_service_name_defaults_to_fullname():
    objs = render(*INGRESS)
    assert objs["StatefulSet"]["spec"]["serviceName"] == NAME
    assert backend_port(objs) == {"name": "manage-http"}


def test_service_name_empty():
    sts = render("--set-string", "statefulset.serviceName=")["StatefulSet"]
    assert sts["spec"]["serviceName"] == ""


def test_ingress_backend_port():
    assert backend_port(render(*INGRESS, "--set", "ingress.backendPort=8043")) == {"number": 8043}
    assert backend_port(render(*INGRESS, "--set", "ingress.backendPort=manage-https")) == {
        "name": "manage-https"}
