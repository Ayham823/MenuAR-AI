# Showcase Docker Compose configuration

Compose binds the MenuAR website to one configured address and port. By
default the binding is local. The gallery and control inputs mount read-only.
A healthcheck verifies the homepage, and the restart policy keeps the container
available while the Docker engine is running.
