"""Business logic for apps search and app lifecycle (run, pause, resume, stop) on the jukebox cluster."""

import datetime
import logging
from statistics import median

from dateutil.relativedelta import relativedelta
from sqlalchemy import (
    ARRAY,
    BigInteger,
    ColumnElement,
    Integer,
    Text,
    cast,
    exists,
    false,
    func,
    lateral,
    select,
    true,
)
from sqlalchemy.orm import Query, Session, contains_eager

from yagsvc.app.schemas import (
    DEFAULT_AGE_MODE,
    AgeMode,
    AppContainerDescr,
    AppReleaseDetails,
    AppsLib,
    MyStuffType,
    PauseAppRequestDTO,
    ResumeAppRequestDTO,
    RunAppRequestDTO,
    RunAppResponseDTO,
    SearchAppsAclRequestDTO,
    SearchAppsOrderBy,
    SearchAppsRequestDTO,
    SearchAppsResponseItem,
    StopAppRequestDTO,
)
from yagsvc.core.config import get_settings
from yagsvc.core.decorators import log_input_output
from yagsvc.errors import AppReleaseNotFound
from yagsvc.jukebox import service as jukebox
from yagsvc.jukebox.errors import ContainerNotFound, NodeNotFound
from yagsvc.jukebox.schemas.container import (
    AppPlatform,
    DcRegion,
    GpuModel,
    ResumeContainerRequestDTO,
    RunContainerRequestDTO,
    WindowSystem,
    WsConnDC,
)
from yagsvc.models.accounts import UserDAO
from yagsvc.models.games import AppCompanyDAO, AppDAO, AppReleaseDAO
from yagsvc.models.stats import UsersDcsDAO

AppDescr = RunContainerRequestDTO.AppDescr
Requirements = RunContainerRequestDTO.Requirements
AppRequirements = Requirements.AppRequirements
ContainerSpecs = Requirements.ContainerSpecs
HardwareRequirements = Requirements.HardwareRequirements
Runner = ContainerSpecs.Runner

APPS_SEARCH_LIMIT = 200
APPS_ACL_SEARCH_LIMIT = 25

DEFAULT_APP_REQ_MIDI = False
DEFAULT_APP_REQ_COLOR_BITS = 24
MIN_COLOR_BITS = 16  # xorg fails to start with lower Depth
MAX_COLOR_BITS = 24  # xorg fails to start with higher Depth
MIN_SCREEN_HEIGHT = 400  # xorg fails to start with lower
MIN_SCREEN_WIDTH = 640  # xorg fails to start with lower
DEFAULT_HW_REQ_MEMORY = 1 * 1024 * 1024 * 1024  # 1GB
DEFAULT_HW_REQ_MEMORY_SHARED = None
DEFAULT_HW_REQ_NANOCPUS = 1 * 1_000_000_000  # 1 CPU core

ESRB_RATING_T_ID = 10
ESRB_RATING_M_ID = 11
MAX_GOOD_RTT = 0.05  # 50 ms

GENRE_EDUCATIONAL_ID = 1000000  # custom genre for educational games (suitable for kids)
TAG_KIDS = "kids"
TAG_ADULTS = "adults"
TAG_MATURE = "mature"

log = logging.getLogger(__name__)


def age_mode_filter_expr(age_mode: AgeMode) -> ColumnElement[bool]:
    if age_mode == AgeMode.KID:
        return (
            (AppDAO.esrb_rating < ESRB_RATING_T_ID)
            | AppDAO.tags.contains(cast([TAG_KIDS], ARRAY(Text())))
            | (
                AppDAO.genres.contains([GENRE_EDUCATIONAL_ID])
                & ~AppDAO.tags.contains(cast([TAG_ADULTS], ARRAY(Text())))
                & ~AppDAO.tags.contains(cast([TAG_MATURE], ARRAY(Text())))
            )
        )
    elif age_mode == AgeMode.TEEN:
        return (AppDAO.esrb_rating < ESRB_RATING_M_ID) | (
            AppDAO.esrb_rating.is_(None)
            & ~AppDAO.tags.contains(cast([TAG_ADULTS], ARRAY(Text())))
            & ~AppDAO.tags.contains(cast([TAG_MATURE], ARRAY(Text())))
        )
    elif age_mode == AgeMode.ADULT:
        return true()
    else:
        return false()


def get_app_release(db: Session, release_uuid: str) -> AppReleaseDetails:
    # support "human-readable" urls (using games.releases.id instead of uuid)
    if len(release_uuid) == 36:
        filter_by_id = AppReleaseDAO.uuid == release_uuid
    elif release_uuid.isdigit():
        filter_by_id = AppReleaseDAO.id == int(release_uuid)
    else:
        raise AppReleaseNotFound(app_release_uuid=release_uuid)
    filter_by = [filter_by_id, AppReleaseDAO.is_visible.is_(True)]
    r = db.query(AppReleaseDAO).filter(*filter_by).first()
    if not r:
        raise AppReleaseNotFound(app_release_uuid=release_uuid)
    # fetch company names; normalized on copies, so the loaded (session-tracked) row isn't modified
    companies = [dict(c) for c in r.companies]
    for c in companies:
        company_dao = db.query(AppCompanyDAO).filter_by(id=c["id"]).first()
        if company_dao is None:
            raise LookupError(f"company {c['id']} not found")
        c["name"] = company_dao.name
    # norm refs
    refs = {k: (None if v in {-1, ""} else v) for k, v in (r.game.refs or {}).items()}
    return AppReleaseDetails(
        addl_artifacts=r.game.addl_artifacts,
        alternative_names=r.game.alternative_names,
        app_reqs=AppReleaseDetails.AppReqs.model_validate(r.app_reqs),
        companies=[AppReleaseDetails.Company.model_validate(c) for c in companies],
        distro=AppReleaseDetails.Distro.model_validate(r.distro),
        esrb_rating=r.game.esrb_rating,
        id=r.id,
        igdb=AppReleaseDetails.IgdbDescr.model_validate(r.game.igdb),
        is_visible=r.is_visible,
        lang=r.lang,
        long_descr=r.game.long_descr,
        media_assets=AppReleaseDetails.MediaAssets.model_validate(r.game.media_assets),
        media_assets_localized=(
            AppReleaseDetails.MediaAssets.model_validate(r.media_assets) if r.media_assets else None
        ),
        name=r.name,
        platform=AppReleaseDetails.ReleasePlatform(
            id=r.platform.id,
            name=r.platform.name,
            abbreviation=r.platform.abbreviation,
            alternative_name=r.platform.alternative_name,
            slug=r.platform.slug,
        ),
        refs=AppReleaseDetails.GameRefs.model_validate(refs),
        runner=AppReleaseDetails.ReleaseRunner.model_validate(r.runner),
        short_descr=r.game.short_descr,
        uuid=r.uuid,
        year_released=r.year_released,
        tags=r.game.tags,
        uuidv4=r.uuidv4,  # for legacy apps path in appstor; None for new releases
    )


def get_hw_reqs(app_release: AppReleaseDetails, runner_conf: dict) -> HardwareRequirements:
    """Gets hardware requirements.

    Based on app, streamd and runner requirements, e.g. gpu requirement may come from either app (3D game) or
    streamd (powerfull codec / highres may require a secondary dedicated GPU)
    """

    hw_req_gpu = app_release.app_reqs.hw.gpu
    hw_req_memory = max(
        (app_release.app_reqs.hw.memory or 0),
        (runner_conf.get("memory", 0) or 0),
        DEFAULT_HW_REQ_MEMORY,
    )
    hw_req_memory_shared = (
        (app_release.app_reqs.hw.memory_shared or 0) + (runner_conf.get("memory_shared", 0) or 0)
    ) or DEFAULT_HW_REQ_MEMORY_SHARED

    hw_req_nanocpus = (
        (app_release.app_reqs.hw.nanocpus or 0) + (runner_conf.get("nanocpus", 0) or 0) + DEFAULT_HW_REQ_NANOCPUS
    )

    return HardwareRequirements(
        gpu=GpuModel[hw_req_gpu.name] if hw_req_gpu else None,
        memory=hw_req_memory,
        memory_shared=hw_req_memory_shared,
        nanocpus=hw_req_nanocpus,
    )


@log_input_output
def get_preferred_dcs(db: Session, user_id: int, known_dcs: list[str]) -> list[str]:
    """Returns DCs sorted in preferred order (fastest first)

    known_dcs: DCs sorted from West to East (geographically)

    When there is a DC with a known max good rtt - return this DC as preferred,
    no need to check other DCs as they would be worse

    # TODO: do not go further to the East if current DC is slower than the previous DC
    """
    user_dcs = db.query(UsersDcsDAO).filter(UsersDcsDAO.user_id == user_id).first()
    if not user_dcs:
        # new user
        return known_dcs
    # make default preferred_dcs = {W: .05, E: .051, C: .052}
    preferred_dcs = {k: MAX_GOOD_RTT + (ix / 1000) for ix, k in enumerate(known_dcs)}
    for k, v in (user_dcs.dcs or {}).items():
        preferred_dcs[k] = median(v)
    return sorted(preferred_dcs, key=lambda k: preferred_dcs[k])


@log_input_output
def run_app(db: Session, req: RunAppRequestDTO) -> RunAppResponseDTO:
    settings = get_settings()
    app_release: AppReleaseDetails = get_app_release(db, req.app_release_uuid)
    runner_name = app_release.runner.name
    runner_conf = settings.runners_conf[runner_name]

    # preferred_dcs may come directly from the UA (TODO: not supported)
    # or be picked based on the collected webrtc stats
    preferred_dcs: list[str] = req.preferred_dcs or get_preferred_dcs(db, req.user_id, settings.data_centers)
    runner_ver = app_release.runner.ver or runner_conf["ver"]
    runner_window_system = app_release.runner.window_system or WindowSystem(runner_conf["window_system"])

    # turn e.g. 320x200 to 640x400 as xorg wouldn't start
    screen_height = app_release.app_reqs.screen_height
    screen_width = app_release.app_reqs.screen_width
    if screen_height < MIN_SCREEN_HEIGHT or screen_width < MIN_SCREEN_WIDTH:
        screen_height *= 2
        screen_width *= 2

    # same for color-depth: set min/max allowed
    color_bits = min(
        MAX_COLOR_BITS,
        max((app_release.app_reqs.color_bits or DEFAULT_APP_REQ_COLOR_BITS), MIN_COLOR_BITS),
    )

    # wine fix (removes transparent square around the cursor in many games):
    if (
        app_release.runner.name == "wine"
        and color_bits == 16
        and app_release.igdb.slug != "skippy-the-curse-of-the-temple-of-ock"
    ):
        color_bits = 24

    run_container_req: RunContainerRequestDTO = RunContainerRequestDTO(
        app_descr=AppDescr(
            slug=app_release.igdb.slug,
            release_uuid=app_release.uuid,
            release_uuidv4=app_release.uuidv4,
            platform=AppPlatform(app_release.platform.slug),
        ),
        reqs=Requirements(
            app=AppRequirements(
                midi=app_release.app_reqs.midi or DEFAULT_APP_REQ_MIDI,
                screen_height=screen_height,
                screen_width=screen_width,
                color_bits=color_bits,
                loading_duration=app_release.app_reqs.loading_duration,
            ),
            container=ContainerSpecs(
                runner=Runner(name=runner_name, ver=runner_ver, window_system=runner_window_system),
            ),
            hw=get_hw_reqs(app_release, runner_conf),
        ),
        user_id=req.user_id,
        preferred_dcs=[DcRegion(dc) for dc in preferred_dcs],
        ws_conn=WsConnDC(
            id=req.ws_conn.id,
            consumer_id=req.ws_conn.consumer_id,
        ),
    )
    run_container_res = jukebox.run_container(db, run_container_req)
    return RunAppResponseDTO(
        container=AppContainerDescr(
            id=run_container_res.container.id,
            node_id=run_container_res.node.id,
            region=run_container_res.node.region,
            cpuset_cpus=run_container_res.container.cpuset_cpus,
        ),
    )


@log_input_output
def pause_app(db: Session, req: PauseAppRequestDTO) -> None:
    jukebox.pause_container(db, req.container.node_id, req.container.id)


@log_input_output
def resume_app(db: Session, req: ResumeAppRequestDTO) -> None:
    jukebox.resume_container(
        db,
        req.container.node_id,
        req.container.id,
        ResumeContainerRequestDTO(ws_conn=WsConnDC(id=req.ws_conn.id, consumer_id=req.ws_conn.consumer_id)),
    )


@log_input_output
def stop_app(db: Session, req: StopAppRequestDTO) -> None:
    try:
        jukebox.stop_container(db, req.container.node_id, req.container.id)
    except ContainerNotFound, NodeNotFound:
        log.warning("container %s was already stopped", req.container.id)


def get_age_mode(db: Session, user_id: int | None) -> AgeMode:
    age_mode = DEFAULT_AGE_MODE
    if user_id is None:
        return age_mode
    now_date = datetime.datetime.now(datetime.UTC).date()
    current_user = db.query(UserDAO).filter(UserDAO.id == user_id).first()
    if current_user is None:
        return age_mode
    age = relativedelta(now_date, current_user.dob).years
    if age < 13:
        age_mode = AgeMode.KID
    elif age < 18:
        age_mode = AgeMode.TEEN
    else:
        age_mode = AgeMode.ADULT
    return age_mode


def get_order_by(order_by: SearchAppsOrderBy | None) -> list[ColumnElement]:
    if order_by == SearchAppsOrderBy.TS_ADDED:
        return [AppReleaseDAO.uuid.desc()]  # uuidv7 reflects creation time
    elif order_by == SearchAppsOrderBy.YEAR_RELEASED:
        return [AppReleaseDAO.year_released.desc(), AppReleaseDAO.uuid.desc()]
    else:
        return [AppReleaseDAO.name.asc()]


def _visible_releases(db: Session, user_id: int | None) -> Query[AppReleaseDAO]:
    """Visible app releases (with their game eagerly loaded) suitable for the user's age."""
    return (
        db.query(AppReleaseDAO)
        .join(AppReleaseDAO.game)
        .options(contains_eager(AppReleaseDAO.game))
        .filter(AppReleaseDAO.is_visible.is_(True), age_mode_filter_expr(get_age_mode(db, user_id)))
    )


def _page(q: Query[AppReleaseDAO], req: SearchAppsRequestDTO) -> list[AppReleaseDAO]:
    return q.order_by(*get_order_by(req.order_by)).offset(req.offset).limit(min(APPS_SEARCH_LIMIT, req.limit)).all()


def search_apps_acl(db: Session, req: SearchAppsAclRequestDTO) -> list[str]:
    q_base = _visible_releases(db, req.user_id)
    if req.app_name:
        q_base = q_base.filter(AppReleaseDAO.name.ilike(f"%{req.app_name}%"))
    res = [ar.name for ar in q_base.with_entities(AppReleaseDAO.name).limit(APPS_ACL_SEARCH_LIMIT).all()]
    return res


def search_by_app_name(db: Session, req: SearchAppsRequestDTO) -> list[AppReleaseDAO]:
    app_name_mask = f"%{req.app_name}%"
    q = _visible_releases(db, req.user_id).filter(
        AppReleaseDAO.name.ilike(app_name_mask)
        | AppDAO.name.ilike(app_name_mask)
        | func.array_to_string(AppDAO.alternative_names, ",").ilike(app_name_mask),
    )
    return _page(q, req)


def search_by_publisher(db: Session, req: SearchAppsRequestDTO) -> list[AppReleaseDAO]:
    company_mask = f"%{req.publisher_name}%"
    elem = lateral(func.jsonb_array_elements(AppReleaseDAO.companies).table_valued("value")).alias("elem")
    elem_company_id_txt = elem.c.value.op("->>")("id")
    elem_is_publisher_txt = elem.c.value.op("->>")("publisher")
    publisher_exists = exists(
        select(1)
        .select_from(elem)
        .join(AppCompanyDAO, AppCompanyDAO.id == cast(elem_company_id_txt, Integer))
        .where(elem_is_publisher_txt == "true")
        .where(AppCompanyDAO.name.ilike(company_mask))
        .correlate(AppReleaseDAO)
    )
    return _page(_visible_releases(db, req.user_id).filter(publisher_exists), req)


def search_by_lang(db: Session, req: SearchAppsRequestDTO) -> list[AppReleaseDAO]:
    return _page(_visible_releases(db, req.user_id).filter(AppReleaseDAO.lang == req.lang), req)


def search_by_my_stuff(db: Session, req: SearchAppsRequestDTO) -> list[AppReleaseDAO]:
    user = db.query(UserDAO).filter(UserDAO.id == req.user_id).first()
    if not user or not user.apps_lib:
        return []
    apps_lib = AppsLib.model_validate(user.apps_lib)
    if req.my_stuff == MyStuffType.FAVORITES:
        release_ids = apps_lib.favorite_games
    elif req.my_stuff == MyStuffType.RECENTLY_PLAYED:
        release_ids = apps_lib.recently_played_games
    else:
        return []
    if not release_ids:
        return []
    q = _visible_releases(db, req.user_id).filter(AppReleaseDAO.id.in_(release_ids))
    if req.my_stuff == MyStuffType.FAVORITES:
        order_by = [AppReleaseDAO.name.asc()]
    else:
        # preserve the order of ids in recently_played_games
        order_by = [func.array_position(cast(release_ids, ARRAY(BigInteger)), AppReleaseDAO.id)]
    return q.order_by(*order_by).offset(req.offset).limit(min(APPS_SEARCH_LIMIT, req.limit)).all()


def search_all(db: Session, req: SearchAppsRequestDTO) -> list[AppReleaseDAO]:
    return _page(_visible_releases(db, req.user_id), req)


def _cover_image_id(r: AppReleaseDAO) -> str | None:
    # localized media assets (if any) replace the game's ones
    media_assets = r.media_assets if r.media_assets else (r.game.media_assets or {})
    cover = media_assets.get("cover")
    return cover["image_id"] if cover else None


def search_apps(db: Session, req: SearchAppsRequestDTO) -> list[SearchAppsResponseItem]:
    res: list[AppReleaseDAO]
    if req.app_name:
        res = search_by_app_name(db, req)
    elif req.publisher_name:
        res = search_by_publisher(db, req)
    elif req.lang:
        res = search_by_lang(db, req)
    elif req.my_stuff:
        res = search_by_my_stuff(db, req)
    else:
        res = search_all(db, req)
    return [
        SearchAppsResponseItem(
            cover_image_id=_cover_image_id(r),
            esrb_rating=r.game.esrb_rating,
            id=str(r.id),
            lang=r.lang,
            name=r.name,
            slug=r.game.igdb["slug"],
            year_released=r.year_released,
            platform=r.platform.slug,
            distro_format=r.distro["format"],
            tags=r.game.tags,
        )
        for r in res
    ]
