# Synthetic CR-017 fixture generator

Builds one fixed authored JSON evidence artifact and one minimal GLB under an authenticated local research operator. The selection records the checked-out Git revision, both committed lock digests, intended recipient, and synthetic lineage. It consumes no external model or data. The verification command reads the committed import receipt and rechecks the approved packet digest, environment pins, exact lineage and canonical local bytes. See the [two-host drill](../docs/00-project/cr-017/TWO-HOST-DRILL.md) for the supported invocation.
