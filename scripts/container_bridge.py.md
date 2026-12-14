# Container browser bridge

The host bridge binds only IPv4 loopback. A bounded number of Docker exec processes carry raw
browser bytes to the container's own IPv4 loopback. HTTP headers and the requested origin are
preserved. The container has no published network port. Docker operator access is required.
