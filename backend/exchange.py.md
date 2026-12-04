# Synthetic artifact exchange

Provides a bounded local command for approved synthetic artifacts. The receiver verifies exact packet approval, source and target scopes, decoded artifact bytes, and current operator rights before canonical publication. Idempotency binds original IDs to local blob records. Rejections write safe quarantine markers. See [protocol and operational controls](../docs/00-project/cr-017/EXCHANGE.md). Verify using test_exchange.py plus the physical-host acceptance protocol.
