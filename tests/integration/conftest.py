"""Spin a Redis container + NE:ONE container for the integration session."""

from __future__ import annotations

import os

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.redis import RedisContainer


@pytest.fixture(scope="session")
def redis_container():
    with RedisContainer() as redis:
        url = f"redis://{redis.get_container_host_ip()}:{redis.get_exposed_port(6379)}/0"
        os.environ["REDIS_URL"] = url
        yield url


@pytest.fixture(scope="session")
def neone_container():
    # Adjust image name once NE:ONE Docker image tag is confirmed.
    c = DockerContainer("ne-one-server:dev").with_exposed_ports(8080)
    c.start()
    try:
        host = c.get_container_host_ip()
        port = c.get_exposed_port(8080)
        yield f"http://{host}:{port}"
    finally:
        c.stop()
