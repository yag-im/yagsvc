"""Docker clients for the jukebox cluster nodes."""

import base64

import boto3
import docker

from yagsvc.core.config import get_settings
from yagsvc.errors import require_setting

DOCKER_CLIENT_VER = "1.45"
DOCKER_CLIENT_TIMEOUT = 10


def get_cluster_client(
    api_uri: str, timeout: int = DOCKER_CLIENT_TIMEOUT, ecr_login: bool = False
) -> docker.DockerClient:
    client = docker.DockerClient(base_url=api_uri, timeout=timeout, version=DOCKER_CLIENT_VER)
    # TODO: watch for https://github.com/docker/docker-py/issues/3217 and drop "if" below once resolved
    # use only for pulling images, do not use on container runs (make sure image is prepopulated on all cluster nodes)
    # aws sets rate limits on ecr endpoints and this call often fails
    if ecr_login:
        settings = get_settings()
        access_key = require_setting(settings.aws_ecr_access_key, "APP_AWS_ECR_ACCESS_KEY")
        secret_key = require_setting(settings.aws_ecr_secret_key, "APP_AWS_ECR_SECRET_KEY")
        session = boto3.Session(
            aws_access_key_id=access_key.get_secret_value(),
            aws_secret_access_key=secret_key.get_secret_value(),
            region_name=require_setting(settings.aws_ecr_region, "APP_AWS_ECR_REGION"),
        )
        ecr = session.client("ecr")
        response = ecr.get_authorization_token()
        username, password = (
            base64.b64decode(response["authorizationData"][0]["authorizationToken"]).decode().split(":")
        )
        registry = response["authorizationData"][0]["proxyEndpoint"]
        client.login(username, password, registry=registry)
    return client
