"""Notification Center, Preferences & Operational Digest Service."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, PulseError
from app.domain.deadline import TaskDeadlineService, resolve_zoneinfo
from app.domain.enums import DeadlineState, NotificationChannel, NotificationStatus, RiskLevel, TaskStatus
from app.models.notification import (
    Notification,
    NotificationDelivery,
    NotificationPreference,
    OutboxEvent,
    TaskReminder,
)
from app.models.user import User
from app.providers.notifications import InAppNotificationProvider
from app.repositories.project import ProjectRepository
from app.repositories.task import TaskRepository
from app.schemas.notification import (
    NotificationListResponse,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdate,
    NotificationResponse,
    OperationalDigestResponse,
    WorkerStatusResponse,
)
from app.services.project import ProjectService
from app.services.task import enrich_task


class NotificationService:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self.session = session
        self.organization_id = organization_id
        self.in_app = InAppNotificationProvider(session)

    async def list_notifications(
        self,
        user_id: UUID,
        *,
        type_filter: str | None = None,
        unread_only: bool = False,
        limit: int = 30,
        offset: int = 0,
    ) -> NotificationListResponse:
        conditions = [
            Notification.organization_id == self.organization_id,
            Notification.user_id == user_id,
        ]
        if type_filter:
            conditions.append(Notification.type == type_filter)
        if unread_only:
            conditions.append(Notification.is_read.is_(False))

        total_res = await self.session.execute(
            select(func.count(Notification.id)).where(*conditions)
        )
        total = int(total_res.scalar_one())

        unread = await self.unread_count(user_id)

        rows_res = await self.session.execute(
            select(Notification)
            .where(*conditions)
            .order_by(Notification.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = [NotificationResponse.model_validate(n) for n in rows_res.scalars().all()]
        return NotificationListResponse(
            items=items,
            total=total,
            unread_count=unread,
            limit=limit,
            offset=offset,
        )

    async def unread_count(self, user_id: UUID) -> int:
        res = await self.session.execute(
            select(func.count(Notification.id)).where(
                Notification.organization_id == self.organization_id,
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )
        return int(res.scalar_one())

    async def mark_read(self, notification_id: UUID, user_id: UUID) -> NotificationResponse:
        res = await self.session.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.organization_id == self.organization_id,
                Notification.user_id == user_id,
            )
        )
        notif = res.scalar_one_or_none()
        if notif is None:
            raise NotFoundError(
                code="NOTIFICATION_NOT_FOUND",
                message="Notification not found.",
            )
        if not notif.is_read:
            notif.is_read = True
            notif.read_at = datetime.now(UTC)
            await self.session.flush()
        return NotificationResponse.model_validate(notif)

    async def mark_all_read(self, user_id: UUID) -> int:
        now = datetime.now(UTC)
        res = await self.session.execute(
            update(Notification)
            .where(
                Notification.organization_id == self.organization_id,
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
            .values(is_read=True, read_at=now)
        )
        await self.session.flush()
        return int(res.rowcount or 0)

    async def get_preferences(self, user_id: UUID) -> NotificationPreferenceResponse:
        res = await self.session.execute(
            select(NotificationPreference).where(
                NotificationPreference.organization_id == self.organization_id,
                NotificationPreference.user_id == user_id,
            )
        )
        pref = res.scalar_one_or_none()
        if pref is None:
            user_res = await self.session.execute(select(User).where(User.id == user_id))
            user_obj = user_res.scalar_one_or_none()
            tz = user_obj.timezone if user_obj else "America/Sao_Paulo"
            pref = NotificationPreference(
                organization_id=self.organization_id,
                user_id=user_id,
                timezone=tz,
                preferred_hour=9,
                preferred_minute=0,
                offsets_days=[7, 5, 3, 1, 0, -1],
                notify_assigned=True,
                notify_participating=True,
                notify_project_watched=False,
                in_app_enabled=True,
                whatsapp_enabled=False,
                email_enabled=False,
                digest_daily_enabled=True,
                digest_weekly_enabled=True,
            )
            self.session.add(pref)
            await self.session.flush()
        return NotificationPreferenceResponse.model_validate(pref)

    async def update_preferences(
        self, user_id: UUID, payload: NotificationPreferenceUpdate
    ) -> NotificationPreferenceResponse:
        current = await self.get_preferences(user_id)
        res = await self.session.execute(
            select(NotificationPreference).where(NotificationPreference.id == current.id)
        )
        pref = res.scalar_one()

        data = payload.model_dump(exclude_unset=True)
        if data.get("whatsapp_enabled"):
            user_obj = await self.session.scalar(select(User).where(User.id == user_id))
            from app.services.whatsapp import has_individual_role

            if not await has_individual_role(self.session, user_id, self.organization_id):
                raise PulseError(
                    code="WHATSAPP_ADMINS_ONLY",
                    message="Seu acesso é somente leitura: os lembretes chegam pelo grupo da equipe.",
                    status_code=403,
                )
            if user_obj is None or not user_obj.whatsapp_phone or user_obj.whatsapp_verified_at is None:
                raise PulseError(
                    code="WHATSAPP_NOT_VERIFIED",
                    message="Confirme seu número de WhatsApp antes de ativar este canal.",
                    status_code=400,
                )
        for field, value in data.items():
            setattr(pref, field, value)

        if "timezone" in data and data["timezone"]:
            await self.session.execute(
                update(User).where(User.id == user_id).values(timezone=data["timezone"])
            )

        await self.session.flush()
        return NotificationPreferenceResponse.model_validate(pref)

    async def notify_user(
        self,
        *,
        user_id: UUID,
        notification_type: str,
        title: str,
        message: str,
        entity_type: str | None = None,
        entity_id: UUID | None = None,
        idempotency_key: str,
        metadata_json: dict | None = None,
        reminder_id: UUID | None = None,
    ) -> None:
        pref = await self.get_preferences(user_id)
        if not pref.in_app_enabled:
            return

        result = await self.in_app.send(
            organization_id=self.organization_id,
            user_id=user_id,
            recipient=str(user_id),
            notification_type=notification_type,
            title=title,
            message=message,
            entity_type=entity_type,
            entity_id=entity_id,
            idempotency_key=idempotency_key,
            metadata_json=metadata_json,
        )

        delivery_key = f"del:{NotificationChannel.IN_APP.value}:{idempotency_key}"
        existing_del = await self.session.execute(
            select(NotificationDelivery.id).where(
                NotificationDelivery.idempotency_key == delivery_key
            )
        )
        if existing_del.scalar_one_or_none() is None:
            self.session.add(
                NotificationDelivery(
                    organization_id=self.organization_id,
                    notification_id=UUID(result.external_id) if result.external_id else None,
                    reminder_id=reminder_id,
                    channel=NotificationChannel.IN_APP.value,
                    provider=self.in_app.provider_name,
                    recipient=str(user_id),
                    status=result.status.value,
                    attempts=1,
                    sent_at=datetime.now(UTC) if result.status == NotificationStatus.SENT else None,
                    last_error=result.error,
                    idempotency_key=delivery_key,
                )
            )
        await self.session.flush()

        if result.status == NotificationStatus.SENT and result.external_id:
            from app.services.push import enqueue_push_delivery

            await enqueue_push_delivery(
                self.session,
                organization_id=self.organization_id,
                user_id=user_id,
                notification_id=UUID(result.external_id),
                idempotency_key=idempotency_key,
                reminder_id=reminder_id,
            )

        if pref.whatsapp_enabled and result.status == NotificationStatus.SENT and result.external_id:
            from app.services.whatsapp import enqueue_whatsapp_delivery

            await enqueue_whatsapp_delivery(
                self.session,
                organization_id=self.organization_id,
                user_id=user_id,
                notification_id=UUID(result.external_id),
                notification_type=notification_type,
                idempotency_key=idempotency_key,
                reminder_id=reminder_id,
            )

    async def get_operational_digest(
        self, user_id: UUID, period: str = "daily"
    ) -> OperationalDigestResponse:
        pref = await self.get_preferences(user_id)
        tz_name = pref.timezone
        tz = resolve_zoneinfo(tz_name)
        now_utc = datetime.now(UTC)
        now_local = now_utc.astimezone(tz)

        task_repo = TaskRepository(self.session, self.organization_id)
        tasks, _ = await task_repo.list_filtered(limit=200, offset=0)

        task_ids = [t.id for t in tasks]
        project_ids = list({t.project_id for t in tasks if t.project_id is not None})
        projects_map = await task_repo.get_projects_map(project_ids)
        assignees_map = await task_repo.get_primary_assignees_map(task_ids)
        participants_map = await task_repo.get_participants_map(task_ids)
        labels_map = await task_repo.get_labels_map(task_ids)
        checklist_counts_map = await task_repo.get_checklist_counts_map(task_ids)
        dependency_stats_map = await task_repo.get_dependency_stats_map(task_ids)

        due_today = []
        overdue = []
        upcoming = []
        critical_risk = []

        horizon_days = 7 if period == "weekly" else 3
        horizon_date = (now_local + timedelta(days=horizon_days)).date()

        for t in tasks:
            if t.status in (TaskStatus.DONE.value, TaskStatus.CANCELLED.value):
                continue
            enriched = enrich_task(
                t,
                projects_map,
                assignees_map,
                participants_map,
                labels_map,
                checklist_counts_map,
                dependency_stats_map,
                now=now_utc,
                timezone_name=tz_name,
            )
            if enriched.deadline_state == DeadlineState.OVERDUE:
                overdue.append(enriched)
            elif enriched.deadline_state == DeadlineState.TODAY:
                due_today.append(enriched)
            elif t.due_at is not None:
                due_local_date = TaskDeadlineService._ensure_utc(t.due_at).astimezone(tz).date()
                if now_local.date() < due_local_date <= horizon_date:
                    upcoming.append(enriched)

            if enriched.risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL):
                critical_risk.append(enriched)

        all_projects = await ProjectService(self.session, self.organization_id).list_projects(
            limit=50, offset=0
        )
        projects_at_risk = [
            p
            for p in all_projects.items
            if p.indicators and (p.indicators.overdue_tasks > 0 or p.indicators.at_risk_tasks > 0)
        ]

        return OperationalDigestResponse(
            period=period,
            timezone=tz_name,
            generated_at=now_utc,
            due_today=due_today,
            overdue=overdue,
            upcoming=upcoming,
            critical_risk=sorted(critical_risk, key=lambda x: x.risk_score, reverse=True),
            projects_at_risk=projects_at_risk,
        )

    async def get_processing_status(self) -> WorkerStatusResponse:
        async def _count(model, *filters) -> int:
            res = await self.session.execute(
                select(func.count(model.id)).where(
                    model.organization_id == self.organization_id, *filters
                )
            )
            return int(res.scalar_one())

        return WorkerStatusResponse(
            pending_reminders=await _count(TaskReminder, TaskReminder.status == "PENDING"),
            failed_reminders=await _count(TaskReminder, TaskReminder.status == "FAILED"),
            sent_reminders=await _count(TaskReminder, TaskReminder.status == "SENT"),
            pending_outbox=await _count(OutboxEvent, OutboxEvent.status == "PENDING"),
            failed_outbox=await _count(OutboxEvent, OutboxEvent.status == "FAILED"),
            pending_deliveries=await _count(
                NotificationDelivery, NotificationDelivery.status == "PENDING"
            ),
            failed_deliveries=await _count(
                NotificationDelivery, NotificationDelivery.status == "FAILED"
            ),
        )

