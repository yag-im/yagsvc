"""WebRTC stats collection, also used to pick the best data center for a user (see app.get_preferred_dcs)."""

import json
from collections import deque

from sqlalchemy.orm import Session

from yagsvc.models.stats import UsersDcsDAO, WebRTCStatsLogsDAO
from yagsvc.session.errors import SessionConflict
from yagsvc.session.repository import get_session
from yagsvc.session.schemas import SubmitWebRtcStatsRequestDTO

MAX_RTTS = 100


def submit_webrtc_stats(db: Session, session_id: str, req: SubmitWebRtcStatsRequestDTO) -> None:
    """Submit webrtc stats.

    Create a new entry in the stats.webrtc_stats_logs table;
    Update dcs in the stats.users_dcs (recording only best rtt per region);
    """
    session = get_session(db, session_id)
    if not session.container:
        raise SessionConflict(detail=f"session {session_id} has no container")
    region = session.container.region
    user_id = session.user_id
    stats = json.loads(req.stats)
    if "remote_inbound_rtp" in stats:
        user_dcs = db.query(UsersDcsDAO).filter(UsersDcsDAO.user_id == user_id).first()
        cur_rtt = stats["remote_inbound_rtp"]["round_trip_time"]
        if cur_rtt and (0 < cur_rtt < 5):
            if user_dcs:
                cur_dcs = dict(user_dcs.dcs or {})
                if region not in cur_dcs:
                    rtts = [cur_rtt]
                else:
                    rtts_dq = deque(cur_dcs[region], maxlen=MAX_RTTS)
                    rtts_dq.append(cur_rtt)
                    rtts = list(rtts_dq)
                cur_dcs[region] = rtts
                db.query(UsersDcsDAO).filter(UsersDcsDAO.user_id == user_id).update({UsersDcsDAO.dcs: cur_dcs})
            else:
                db.add(UsersDcsDAO(dcs={region: [cur_rtt]}, user_id=user_id))

    db.add(
        WebRTCStatsLogsDAO(
            app_release_uuid=session.app_release_uuid,
            region=region,
            session_id=session_id,
            stats=stats,
            user_id=user_id,
        )
    )
    db.commit()
