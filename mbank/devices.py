"""Cảnh báo đăng nhập từ thiết bị mới (WO-2026-020).

Chưa đọc được nội dung WO trên Xora DLC; code theo plan đã được Developer duyệt. Các điểm tự suy ra:
- [GIẢ ĐỊNH] R3: vẫn cho đăng nhập; push gửi sau khi đăng nhập thành công, lỗi push chỉ ghi log.
- [GIẢ ĐỊNH] R4: N ngày tin cậy lấy từ MBANK_DEVICE_TRUST_DAYS, mặc định 90 (Q-02).
- [GIẢ ĐỊNH] R5: lần đăng nhập đầu tiên của khách không cảnh báo, chỉ ghi nhận thiết bị (Q-01).
- [GIẢ ĐỊNH] R6: push có tên thiết bị + giờ đăng nhập + hotline; không có IP, device_id (Q-03: chưa có nút "Không phải tôi").
- [GIẢ ĐỊNH] Q-04: thiếu device_id -> VALIDATION_ERROR.
Chỉ gửi push, không gửi SMS (R2).
"""
from __future__ import annotations

import logging
import os
import threading
import unicodedata
from datetime import datetime, timedelta
from typing import Callable, Optional

from .cards import HOTLINE, IDEMPOTENCY_TTL, AuditLog, Notifier, RequestContext
from .errors import VALIDATION_ERROR, BankError
from .masking import hash as hash_value

log = logging.getLogger(__name__)

DEVICE_TRUST_DAYS = int(os.environ.get("MBANK_DEVICE_TRUST_DAYS", "90"))  # R4, Q-02
DEVICE_NAME_MAX_LEN = 64
DEFAULT_DEVICE_NAME = "thiết bị mới"  # [GIẢ ĐỊNH] nhãn khi client không gửi tên thiết bị
NEW_DEVICE_ACTION = "LOGIN_NEW_DEVICE"


def is_new_device(last_seen: Optional[datetime], now: datetime, trust_days: int) -> bool:
    """R1: chưa từng đăng nhập thành công, hoặc lần gần nhất đã quá trust_days ngày."""
    return last_seen is None or now - last_seen > timedelta(days=trust_days)


def clean_device_name(name: Optional[str]) -> str:
    """device_name do client gửi: bỏ ký tự điều khiển / định dạng, cắt DEVICE_NAME_MAX_LEN ký tự."""
    text = "".join(ch for ch in (name or "") if unicodedata.category(ch)[0] != "C").strip()
    return text[:DEVICE_NAME_MAX_LEN].strip() or DEFAULT_DEVICE_NAME


class DeviceRegistry:
    """Thiết bị đã đăng nhập thành công theo khách: (customer_id, device_id) -> last_seen."""

    def __init__(self):
        # TODO WO-2026-020: kho in-memory một tiến trình; chạy nhiều instance cần kho dùng chung.
        self._seen: dict[tuple[str, str], datetime] = {}

    def last_seen(self, customer_id: str, device_id: str) -> Optional[datetime]:
        return self._seen.get((customer_id, device_id))

    def touch(self, customer_id: str, device_id: str, at: datetime) -> None:
        self._seen[(customer_id, device_id)] = at

    def has_any(self, customer_id: str) -> bool:
        return any(cid == customer_id for cid, _ in self._seen)


class LoginAlertService:
    """Lớp auth gọi on_login_success sau khi khách đăng nhập thành công."""

    def __init__(
        self,
        registry: DeviceRegistry,
        notifier: Notifier,
        audit: AuditLog,
        now: Callable[[], datetime] = datetime.now,
        trust_days: int = DEVICE_TRUST_DAYS,
    ):
        self.registry, self.notifier, self.audit = registry, notifier, audit
        self.now, self.trust_days = now, trust_days
        # TODO WO-2026-020: bản ghi idempotency và khoá theo khách nằm trong bộ nhớ một tiến trình.
        self._idem: dict[tuple[str, str], tuple[dict, datetime]] = {}
        self._guard = threading.Lock()
        self._customer_locks: dict[str, threading.Lock] = {}

    def on_login_success(self, ctx: RequestContext, device_name: Optional[str] = None) -> dict:
        if not ctx.customer_id or not ctx.device_id or not ctx.request_id:
            raise BankError(VALIDATION_ERROR)  # Q-04
        name = clean_device_name(device_name)
        key = (ctx.customer_id, ctx.request_id)

        with self._customer_lock(ctx.customer_id):
            now = self.now()
            cached = self._idem.get(key)
            if cached and now - cached[1] < IDEMPOTENCY_TTL:
                return dict(cached[0])  # gọi lặp: trả kết quả cũ, không push lại

            first_login = not self.registry.has_any(ctx.customer_id)
            new_device = is_new_device(self.registry.last_seen(ctx.customer_id, ctx.device_id), now, self.trust_days)
            self.registry.touch(ctx.customer_id, ctx.device_id, now)
            alert = new_device and not first_login  # R5
            result = {"newDevice": new_device, "alerted": alert}
            if alert:
                self._audit(ctx, now)
            self._idem[key] = (dict(result), now)

        log.info(
            "login device check customer=%s device=%s new=%s alerted=%s request_id=%s",
            hash_value(ctx.customer_id), hash_value(ctx.device_id), new_device, alert, ctx.request_id,
        )
        if alert:
            self._notify(ctx, name, now)
        return result

    def _customer_lock(self, customer_id: str) -> threading.Lock:
        with self._guard:
            return self._customer_locks.setdefault(customer_id, threading.Lock())

    def _audit(self, ctx: RequestContext, at: datetime) -> None:
        self.audit.record(
            {
                "at": at.isoformat(),
                "actor": hash_value(ctx.customer_id),
                "action": NEW_DEVICE_ACTION,
                "device": hash_value(ctx.device_id),
                "ip": hash_value(ctx.ip) if ctx.ip else "",
                "requestId": ctx.request_id,
            }
        )

    def _notify(self, ctx: RequestContext, device_name: str, at: datetime) -> None:
        """R2, R6: chỉ push; không có IP, device_id."""
        text = (
            f"Tài khoản của bạn vừa đăng nhập trên {device_name} lúc {at.strftime('%H:%M %d/%m/%Y')}. "
            f"Không phải bạn? Gọi {HOTLINE}."
        )
        try:
            self.notifier.push(ctx.customer_id, text)
        except Exception as exc:  # R3: lỗi push không chặn đăng nhập
            log.warning("login alert push failed device=%s err=%s", hash_value(ctx.device_id), type(exc).__name__)
