"""Uploads app release media assets (covers, screenshots) to the CDN bucket."""

import tempfile
from pathlib import Path
from typing import Any

import boto3
import requests
from boto3.exceptions import Boto3Error
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy.orm import Session, contains_eager

from yagsvc.core.config import get_settings
from yagsvc.errors import AppReleaseNotFound, upstream_errors
from yagsvc.models.games import AppDAO, AppReleaseDAO
from yagsvc.port.errors import IgdbFailed, S3Failed
from yagsvc.port.schemas import PortMediaAssets

# https://api-docs.igdb.com/#images
COVER_SIZE = "cover_big"
SCREENSHOT_SIZE = "screenshot_huge"


def upload(session: Session, igdb_slug: str, app_release_id: str) -> None:
    settings = get_settings()
    aws_session = boto3.Session(profile_name=settings.ports_aws_profile)
    s3 = aws_session.client("s3")

    app_release: AppReleaseDAO | None = (
        session.query(AppReleaseDAO)
        .join(AppReleaseDAO.game)
        .options(contains_eager(AppReleaseDAO.game))
        .filter(AppReleaseDAO.uuid == app_release_id, AppDAO.igdb["slug"].astext == igdb_slug)
        .first()
    )
    if app_release is None:
        raise AppReleaseNotFound(igdb_slug=igdb_slug, app_release_uuid=app_release_id)

    with (
        upstream_errors(S3Failed, BotoCoreError, ClientError, Boto3Error),
        upstream_errors(IgdbFailed, requests.RequestException),
    ):
        _upload(s3, app_release, settings.ports_data_media_dir, settings.ports_cdn_bucket)


def _download(url: str, dst: Path) -> None:
    response = requests.get(url, stream=True, timeout=(3, 10))
    response.raise_for_status()
    dst.write_bytes(response.content)


def _upload(s3: Any, app_release: AppReleaseDAO, media_dir: Path, bucket: str) -> None:
    if app_release.media_assets:
        localized_media_assets = PortMediaAssets.model_validate(app_release.media_assets)
        if localized_media_assets.cover:
            img_name = f"{localized_media_assets.cover.image_id}.jpg"
            s3.upload_file(media_dir / "covers" / img_name, bucket, f"covers/{img_name}")
        if localized_media_assets.screenshots:
            for ss in localized_media_assets.screenshots:
                img_name = f"{ss.image_id}.jpg"
                s3.upload_file(media_dir / "screenshots" / img_name, bucket, f"screenshots/{img_name}")

    game_media_assets = PortMediaAssets.model_validate(app_release.game.media_assets or {})
    with tempfile.TemporaryDirectory() as td:
        if not app_release.media_assets and game_media_assets.cover:
            # no localized cover - proceed with one from igdb
            tmp_img_name = f"{game_media_assets.cover.image_id}.jpg"
            tmp_img_path = Path(td) / tmp_img_name
            _download(f"https://images.igdb.com/igdb/image/upload/t_{COVER_SIZE}/{tmp_img_name}", tmp_img_path)
            s3.upload_file(tmp_img_path, bucket, f"covers/{tmp_img_name}")

        if game_media_assets.screenshots:
            for ss in game_media_assets.screenshots:
                tmp_img_name = f"{ss.image_id}.jpg"
                tmp_img_path = Path(td) / tmp_img_name
                _download(f"https://images.igdb.com/igdb/image/upload/t_{SCREENSHOT_SIZE}/{tmp_img_name}", tmp_img_path)
                s3.upload_file(tmp_img_path, bucket, f"screenshots/{tmp_img_name}")
