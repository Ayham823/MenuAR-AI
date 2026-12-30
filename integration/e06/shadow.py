"""Product-side observer. Never replaces a product DecisionOutput."""

import json
import os
from hashlib import sha256
from http.client import HTTPConnection, HTTPException

PIN = "f8c6b05410a1cb3db8f39acfeaa58057601364d3"


def observe(product_result, *, poses=None, history=None, h=None, session=None, target=None):
    if os.getenv("MENUAR_E06") != "1":
        return product_result, {"status": "disabled"}
    if not poses or not history or not session:
        return product_result, {"status": "missing_pose_context"}
    connection = HTTPConnection("127.0.0.1", 5196, timeout=0.5)
    try:
        data = dict(
            source="shadow",
            frame="object_z_up_degrees",
            poses=poses,
            history=history,
            h=h,
            target=target,
        )
        connection.request(
            "POST",
            "/e06/compare",
            json.dumps(data, allow_nan=False),
            {"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            return product_result, {"status": "rejected"}
        record = json.loads(response.read(65536))
        if record["pin"] != PIN or record["source"] != "shadow" or not record["advisoryOnly"]:
            return product_result, {"status": "incompatible"}
        return product_result, dict(
            status="observed", sessionHash=sha256(session.encode()).hexdigest(), result=record
        )
    except (HTTPException, OSError, ValueError, TypeError, KeyError):
        return product_result, {"status": "unavailable"}
    finally:
        connection.close()
