"""Practice-video delivery: file_id fast path vs presigned-URL download path.

Per CONTRACT §6: an exercise carries a cached ``telegram_file_id`` once it has
been delivered. Prefer it; otherwise fetch a presigned URL, download the bytes,
send the practice as a Telegram **video** (never a document/link), then cache
the resulting ``file_id`` back to the backend so the next viewer hits the fast
path.
"""

from qigong_tgbot.backend.client import BackendClient, Exercise
from qigong_tgbot.bot.services.intro import VideoSink


async def deliver_practice(
    *,
    sink: VideoSink,
    backend: BackendClient,
    access_token: str,
    exercise: Exercise,
) -> None:
    """Deliver an exercise video as a Telegram video.

    file_id present -> send by file_id (fast path).
    else -> presign + download bytes, send, cache the resulting file_id.
    """
    if exercise.telegram_file_id is not None:
        await sink.send_video_file_id(exercise.telegram_file_id)
        return

    media = await backend.get_exercise_video_url(
        access_token=access_token,
        exercise_id=exercise.id,
    )
    data = await backend.download(media.url)
    file_id = await sink.send_video_bytes(data, filename=f"{exercise.id}.mp4")
    if file_id is not None:
        await backend.set_exercise_file_id(exercise_id=exercise.id, file_id=file_id)
