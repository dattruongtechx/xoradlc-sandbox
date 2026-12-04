"""WO-2026-020 cảnh báo đăng nhập từ thiết bị mới. Dữ liệu test là dữ liệu bịa."""
import threading
import time
import unittest
from datetime import datetime, timedelta

from mbank.cards import RequestContext
from mbank.devices import (
    DEFAULT_DEVICE_NAME,
    DEVICE_NAME_MAX_LEN,
    NEW_DEVICE_ACTION,
    DeviceRegistry,
    LoginAlertService,
    clean_device_name,
    is_new_device,
)
from mbank.errors import BankError
from mbank.masking import hash as hash_value

OWNER = "cust-001"
OTHER = "cust-002"
PHONE = "device-phone-aaaa"
TABLET = "device-tablet-bbbb"
IP = "10.0.0.7"
T0 = datetime(2026, 1, 1, 9, 0)


class FakeNotifier:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    def push(self, customer_id, text):
        self._send("push", customer_id, text)

    def sms(self, customer_id, text):
        self._send("sms", customer_id, text)

    def _send(self, channel, customer_id, text):
        if self.fail:
            raise ConnectionError("notification hub down")
        self.sent.append((channel, customer_id, text))


class FakeAudit:
    def __init__(self):
        self.entries = []

    def record(self, entry):
        self.entries.append(entry)


class Clock:
    def __init__(self):
        self.t = T0

    def __call__(self):
        return self.t


class SlowRegistry(DeviceRegistry):
    """Kéo dài khoảng giữa đọc last_seen và touch để lộ race nếu thiếu khoá."""

    def last_seen(self, customer_id, device_id):
        value = super().last_seen(customer_id, device_id)
        time.sleep(0.05)
        return value


def make(notify_fail=False, trust_days=90, registry=None):
    env = dict(registry=registry or DeviceRegistry(), notifier=FakeNotifier(notify_fail), audit=FakeAudit(), clock=Clock())
    env["svc"] = LoginAlertService(env["registry"], env["notifier"], env["audit"], now=env["clock"], trust_days=trust_days)
    return env


def ctx(device=PHONE, request="req-1", customer=OWNER, ip=IP):
    return RequestContext(customer, request, device, ip)


def known(env, device=PHONE, customer=OWNER, at=T0):
    env["registry"].touch(customer, device, at)


# ---- Task 1: phát hiện thiết bị chưa biết ----


class ValidationTest(unittest.TestCase):
    def test_missing_device_id_rejected(self):  # Q-04
        e = make()
        for bad in (ctx(device=""), ctx(request=""), ctx(customer="")):
            with self.assertRaises(BankError) as err:
                e["svc"].on_login_success(bad, "iPhone")
            self.assertEqual(err.exception.code, "VALIDATION_ERROR")
        self.assertFalse(e["registry"].has_any(OWNER))
        self.assertEqual(e["notifier"].sent, [])
        self.assertEqual(e["audit"].entries, [])


class RegistryTest(unittest.TestCase):
    def test_unknown_device_is_new(self):  # R1
        self.assertTrue(is_new_device(DeviceRegistry().last_seen(OWNER, PHONE), T0, 90))

    def test_touched_device_is_not_new(self):
        reg = DeviceRegistry()
        reg.touch(OWNER, PHONE, T0)
        self.assertFalse(is_new_device(reg.last_seen(OWNER, PHONE), T0, 90))
        self.assertTrue(reg.has_any(OWNER))

    def test_same_device_other_customer_is_new(self):
        reg = DeviceRegistry()
        reg.touch(OTHER, PHONE, T0)
        self.assertTrue(is_new_device(reg.last_seen(OWNER, PHONE), T0, 90))
        self.assertFalse(reg.has_any(OWNER))


# ---- Task 2: hết hạn tin cậy sau N ngày ----


class TrustExpiryTest(unittest.TestCase):
    def test_boundaries(self):  # R1, R4
        self.assertTrue(is_new_device(T0, T0 + timedelta(days=90, seconds=1), 90))
        self.assertFalse(is_new_device(T0, T0 + timedelta(days=90), 90))
        self.assertFalse(is_new_device(T0, T0 + timedelta(days=89), 90))

    def test_custom_trust_days(self):
        self.assertTrue(is_new_device(T0, T0 + timedelta(days=8), 7))
        self.assertFalse(is_new_device(T0, T0 + timedelta(days=7), 7))

    def test_service_uses_trust_days(self):
        e = make(trust_days=7)
        known(e, TABLET)
        known(e, PHONE)
        e["clock"].t = T0 + timedelta(days=7)
        self.assertEqual(e["svc"].on_login_success(ctx(request="r1"), "iPhone"), {"newDevice": False, "alerted": False})
        e["clock"].t = T0 + timedelta(days=14, seconds=1)
        self.assertEqual(e["svc"].on_login_success(ctx(request="r2"), "iPhone"), {"newDevice": True, "alerted": True})


# ---- Task 3: audit và push ----


class AlertErrorTest(unittest.TestCase):
    def test_push_failure_does_not_block_login(self):  # R3
        e = make(notify_fail=True)
        known(e, TABLET)
        with self.assertLogs("mbank.devices", level="WARNING") as logs:
            result = e["svc"].on_login_success(ctx(), "iPhone")
        self.assertEqual(result, {"newDevice": True, "alerted": True})
        self.assertEqual(e["registry"].last_seen(OWNER, PHONE), T0)
        self.assertEqual(len(e["audit"].entries), 1)
        self.assertIn("ConnectionError", "\n".join(logs.output))

    def test_first_login_of_customer_records_without_alert(self):  # R5
        e = make()
        result = e["svc"].on_login_success(ctx(), "iPhone")
        self.assertEqual(result, {"newDevice": True, "alerted": False})
        self.assertEqual(e["registry"].last_seen(OWNER, PHONE), T0)
        self.assertEqual(e["notifier"].sent, [])
        self.assertEqual(e["audit"].entries, [])

    def test_known_device_no_push_no_audit(self):
        e = make()
        known(e, PHONE)
        e["clock"].t = T0 + timedelta(days=1)
        self.assertEqual(e["svc"].on_login_success(ctx(), "iPhone"), {"newDevice": False, "alerted": False})
        self.assertEqual(e["notifier"].sent, [])
        self.assertEqual(e["audit"].entries, [])
        self.assertEqual(e["registry"].last_seen(OWNER, PHONE), T0 + timedelta(days=1))


class AlertTest(unittest.TestCase):
    def setUp(self):
        self.e = make()
        known(self.e, TABLET)
        self.e["clock"].t = datetime(2026, 3, 5, 21, 7)

    def test_new_device_push_once_no_sms(self):  # R1, R2
        result = self.e["svc"].on_login_success(ctx(), "iPhone 15")
        self.assertEqual(result, {"newDevice": True, "alerted": True})
        sent = self.e["notifier"].sent
        self.assertEqual(len(sent), 1)
        channel, customer, text = sent[0]
        self.assertEqual((channel, customer), ("push", OWNER))
        self.assertIn("iPhone 15", text)
        self.assertIn("21:07 05/03/2026", text)
        self.assertIn("Gọi", text)

    def test_push_has_no_ip_or_device_id(self):  # R6
        self.e["svc"].on_login_success(ctx(), "iPhone")
        text = self.e["notifier"].sent[0][2]
        self.assertNotIn(IP, text)
        self.assertNotIn(PHONE, text)

    def test_audit_only_hashed_values(self):  # R7
        self.e["svc"].on_login_success(ctx(), "iPhone")
        self.assertEqual(
            self.e["audit"].entries,
            [{
                "at": "2026-03-05T21:07:00",
                "actor": hash_value(OWNER),
                "action": NEW_DEVICE_ACTION,
                "device": hash_value(PHONE),
                "ip": hash_value(IP),
                "requestId": "req-1",
            }],
        )
        raw = repr(self.e["audit"].entries)
        for value in (OWNER, PHONE, IP):
            self.assertNotIn(value, raw)

    def test_logs_have_no_raw_ids(self):  # R7
        with self.assertLogs("mbank.devices", level="INFO") as logs:
            self.e["svc"].on_login_success(ctx(), "iPhone")
        out = "\n".join(logs.output)
        for value in (OWNER, PHONE, IP):
            self.assertNotIn(value, out)

    def test_device_name_is_sanitized(self):
        self.assertEqual(clean_device_name("iPhone\n\x00\u202e15"), "iPhone15")
        self.assertEqual(len(clean_device_name("x" * 200)), DEVICE_NAME_MAX_LEN)
        self.assertEqual(clean_device_name(None), DEFAULT_DEVICE_NAME)
        self.assertEqual(clean_device_name(" \t\r\n"), DEFAULT_DEVICE_NAME)
        self.e["svc"].on_login_success(ctx(), "Evil\r\nPhone" + "y" * 100)
        text = self.e["notifier"].sent[0][2]
        self.assertNotIn("\n", text)
        self.assertIn("EvilPhone", text)
        self.assertNotIn("y" * 60, text)


# ---- Task 4: gọi lặp và đồng thời ----


class IdempotencyTest(unittest.TestCase):
    def test_replay_same_request_returns_cached_once(self):
        e = make()
        known(e, TABLET)
        first = e["svc"].on_login_success(ctx(), "iPhone")
        again = e["svc"].on_login_success(ctx(), "iPhone")
        self.assertEqual(first, again)
        self.assertEqual(again, {"newDevice": True, "alerted": True})
        self.assertEqual(len(e["notifier"].sent), 1)
        self.assertEqual(len(e["audit"].entries), 1)

    def test_replay_after_ttl_is_new_request(self):
        e = make()
        known(e, TABLET)
        e["svc"].on_login_success(ctx(), "iPhone")
        e["clock"].t = T0 + timedelta(hours=25)
        self.assertEqual(e["svc"].on_login_success(ctx(), "iPhone"), {"newDevice": False, "alerted": False})
        self.assertEqual(len(e["notifier"].sent), 1)


class ConcurrencyTest(unittest.TestCase):
    def test_parallel_logins_same_new_device_alert_once(self):
        e = make(registry=SlowRegistry())
        known(e, TABLET)
        results = []
        threads = [
            threading.Thread(target=lambda r=r: results.append(e["svc"].on_login_success(ctx(request=r), "iPhone")))
            for r in ("r1", "r2", "r3")
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(e["notifier"].sent), 1)
        self.assertEqual(len(e["audit"].entries), 1)
        self.assertEqual(sum(r["alerted"] for r in results), 1)


# ---- Task 5: end-to-end ----


class EndToEndTest(unittest.TestCase):
    def test_first_device_second_device_then_expired_first(self):
        e = make()
        svc = e["svc"]
        self.assertEqual(svc.on_login_success(ctx(PHONE, "r1"), "iPhone"), {"newDevice": True, "alerted": False})
        e["clock"].t = T0 + timedelta(days=1)
        self.assertEqual(svc.on_login_success(ctx(TABLET, "r2"), "iPad"), {"newDevice": True, "alerted": True})
        e["clock"].t = T0 + timedelta(days=95)
        self.assertEqual(svc.on_login_success(ctx(PHONE, "r3"), "iPhone"), {"newDevice": True, "alerted": True})
        self.assertEqual([s[0] for s in e["notifier"].sent], ["push", "push"])
        self.assertEqual(len(e["audit"].entries), 2)


if __name__ == "__main__":
    unittest.main()
