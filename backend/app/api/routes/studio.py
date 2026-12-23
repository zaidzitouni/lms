"""Course authoring for instructors and administrators.

Every route requires the instructor or admin role (router-level guard);
the services additionally check ownership of the course being edited.
Mutations return the complete updated course tree, so an editor can
redraw itself from a single response.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.api.deps import AdminUser, DbSession, SettingsDep, StaffUser, StorageDep, require_roles
from app.api.responses import error_responses
from app.models.course import CourseStatus
from app.models.user import UserRole
from app.schemas.common import Limit, Offset, Page
from app.schemas.course import (
    CourseCreate,
    CourseUpdate,
    LessonCreate,
    LessonUpdate,
    ModuleCreate,
    ModuleUpdate,
    OwnerChange,
    Reorder,
    StatusChange,
    StudioCourse,
    StudioCourseListItem,
)
from app.schemas.media import UploadRequest, UploadTicket
from app.schemas.quiz import QuizEdit, StudioQuiz
from app.services import media, quizzes, studio

router = APIRouter(
    prefix="/studio",
    tags=["studio"],
    dependencies=[Depends(require_roles(UserRole.INSTRUCTOR, UserRole.ADMIN))],
    responses=error_responses(401, 403),
)

NOT_FOUND = error_responses(404, 422)
CONFLICT = error_responses(404, 409, 422)


# --- Courses ----------------------------------------------------------------


@router.get("/courses", summary="My courses (all courses for admins)")
async def list_courses(
    user: StaffUser,
    db: DbSession,
    course_status: CourseStatus | None = None,
    offset: Offset = 0,
    limit: Limit = 20,
) -> Page[StudioCourseListItem]:
    items, total = await studio.list_courses(
        db, user, status=course_status, offset=offset, limit=limit
    )
    return Page[StudioCourseListItem](items=items, total=total, offset=offset, limit=limit)


@router.post(
    "/courses",
    status_code=status.HTTP_201_CREATED,
    summary="Create a draft course",
    responses=error_responses(422),
)
async def create_course(data: CourseCreate, user: StaffUser, db: DbSession) -> StudioCourse:
    return await studio.create_course(db, user, data)


@router.get("/courses/{course_id}", summary="Full editable course", responses=NOT_FOUND)
async def get_course(course_id: uuid.UUID, user: StaffUser, db: DbSession) -> StudioCourse:
    return await studio.get_course(db, user, course_id)


@router.patch("/courses/{course_id}", summary="Edit course details", responses=CONFLICT)
async def update_course(
    course_id: uuid.UUID, changes: CourseUpdate, user: StaffUser, db: DbSession
) -> StudioCourse:
    return await studio.update_course(db, user, course_id, changes)


@router.put(
    "/courses/{course_id}/status", summary="Publish, archive or unpublish", responses=CONFLICT
)
async def change_status(
    course_id: uuid.UUID, data: StatusChange, user: StaffUser, db: DbSession
) -> StudioCourse:
    return await studio.change_status(db, user, course_id, data.status)


@router.delete(
    "/courses/{course_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a never-published course",
    responses=CONFLICT,
)
async def delete_course(
    course_id: uuid.UUID, user: StaffUser, db: DbSession, storage: StorageDep
) -> None:
    await studio.delete_course(db, storage, user, course_id)


# --- Modules ----------------------------------------------------------------


@router.post(
    "/courses/{course_id}/modules",
    status_code=status.HTTP_201_CREATED,
    summary="Add a module",
    responses=NOT_FOUND,
)
async def add_module(
    course_id: uuid.UUID, data: ModuleCreate, user: StaffUser, db: DbSession
) -> StudioCourse:
    return await studio.add_module(db, user, course_id, data)


@router.put("/courses/{course_id}/modules/order", summary="Reorder modules", responses=NOT_FOUND)
async def reorder_modules(
    course_id: uuid.UUID, data: Reorder, user: StaffUser, db: DbSession
) -> StudioCourse:
    return await studio.reorder_modules(db, user, course_id, data.ids)


@router.patch("/modules/{module_id}", summary="Edit a module", responses=NOT_FOUND)
async def update_module(
    module_id: uuid.UUID, changes: ModuleUpdate, user: StaffUser, db: DbSession
) -> StudioCourse:
    return await studio.update_module(db, user, module_id, changes)


@router.delete("/modules/{module_id}", summary="Delete a module", responses=CONFLICT)
async def delete_module(
    module_id: uuid.UUID, user: StaffUser, db: DbSession, storage: StorageDep
) -> StudioCourse:
    return await studio.delete_module(db, storage, user, module_id)


# --- Lessons ----------------------------------------------------------------


@router.post(
    "/modules/{module_id}/lessons",
    status_code=status.HTTP_201_CREATED,
    summary="Add a lesson",
    responses=NOT_FOUND,
)
async def add_lesson(
    module_id: uuid.UUID, data: LessonCreate, user: StaffUser, db: DbSession
) -> StudioCourse:
    return await studio.add_lesson(db, user, module_id, data)


@router.put("/modules/{module_id}/lessons/order", summary="Reorder lessons", responses=NOT_FOUND)
async def reorder_lessons(
    module_id: uuid.UUID, data: Reorder, user: StaffUser, db: DbSession
) -> StudioCourse:
    return await studio.reorder_lessons(db, user, module_id, data.ids)


@router.patch("/lessons/{lesson_id}", summary="Edit a lesson", responses=NOT_FOUND)
async def update_lesson(
    lesson_id: uuid.UUID, changes: LessonUpdate, user: StaffUser, db: DbSession
) -> StudioCourse:
    return await studio.update_lesson(db, user, lesson_id, changes)


@router.delete("/lessons/{lesson_id}", summary="Delete a lesson", responses=CONFLICT)
async def delete_lesson(
    lesson_id: uuid.UUID, user: StaffUser, db: DbSession, storage: StorageDep
) -> StudioCourse:
    return await studio.delete_lesson(db, storage, user, lesson_id)


# --- Media files ------------------------------------------------------------


@router.post(
    "/lessons/{lesson_id}/media/uploads",
    status_code=status.HTTP_201_CREATED,
    summary="Get a one-time form to upload the lesson's video or PDF",
    responses=error_responses(404, 422, 503),
)
async def request_upload(
    lesson_id: uuid.UUID,
    data: UploadRequest,
    user: StaffUser,
    db: DbSession,
    storage: StorageDep,
    settings: SettingsDep,
) -> UploadTicket:
    """Step 1 of an upload. The browser then POSTs the file to ``upload_url``
    (directly to object storage) and calls ``/studio/media/{asset_id}/complete``."""
    return await media.request_upload(db, storage, settings, user, lesson_id, data)


@router.post(
    "/media/{asset_id}/complete",
    summary="Verify an uploaded file and attach it to its lesson",
    responses=error_responses(404, 409, 422, 503),
)
async def complete_upload(
    asset_id: uuid.UUID, user: StaffUser, db: DbSession, storage: StorageDep, settings: SettingsDep
) -> StudioCourse:
    """Idempotent: calling it again after success returns the same course."""
    return await media.complete_upload(db, storage, settings, user, asset_id)


@router.delete(
    "/lessons/{lesson_id}/media",
    summary="Remove the file of a draft course's lesson",
    responses=CONFLICT,
)
async def remove_media(
    lesson_id: uuid.UUID, user: StaffUser, db: DbSession, storage: StorageDep
) -> StudioCourse:
    return await media.remove_media(db, storage, user, lesson_id)


# --- Quizzes ------------------------------------------------------------------


@router.get("/lessons/{lesson_id}/quiz", summary="A quiz with its answers", responses=NOT_FOUND)
async def get_quiz(lesson_id: uuid.UUID, user: StaffUser, db: DbSession) -> StudioQuiz:
    return await quizzes.studio_quiz(db, user, lesson_id)


@router.put("/lessons/{lesson_id}/quiz", summary="Replace a quiz's questions", responses=NOT_FOUND)
async def save_quiz(
    lesson_id: uuid.UUID, data: QuizEdit, user: StaffUser, db: DbSession
) -> StudioQuiz:
    return await quizzes.save_quiz(db, user, lesson_id, data)


# --- Ownership (administrators) --------------------------------------------------


@router.put(
    "/courses/{course_id}/owner",
    summary="Give a course to another instructor (administrators)",
    responses=NOT_FOUND,
)
async def change_owner(
    course_id: uuid.UUID, data: OwnerChange, admin: AdminUser, db: DbSession
) -> StudioCourse:
    return await studio.transfer_ownership(db, admin, course_id, data.owner_id)
