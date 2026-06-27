from app.workers.celery_app import celery_app


@celery_app.task(name="render.timeline")
def render_timeline(project_id: str, render_version_id: str) -> dict[str, str]:
    return {
        "project_id": project_id,
        "render_version_id": render_version_id,
        "status": "queued_for_media_worker",
    }
