import unittest
from datetime import date, datetime, timedelta, timezone

from streak import clean_names, count_streak, looks_like_sessionid, parse_choice, session_cookies

TZ = timezone(timedelta(hours=3))
TODAY = date(2026, 12, 22)


def msg(ago, mine=True, scene="", num=0, level=0, hour=12, minute=0):
    d = TODAY - timedelta(days=ago)
    t = datetime(d.year, d.month, d.day, hour, minute, tzinfo=TZ)
    return dict(time=t.timestamp() * 1000, mine=mine, scene=scene, num=num, level=level, notice=bool(scene))


def both(*days):
    return [msg(d, m) for d in days for m in (True, False)]


class CountStreak(unittest.TestCase):
    def count(self, messages):
        return count_streak(messages, TODAY, TZ)

    def test_today_not_required(self):
        self.assertEqual(self.count(both(1, 2, 3, 5)), (3, True))

    def test_today_counts_when_mutual(self):
        self.assertEqual(self.count(both(0, 1, 2, 4)), (3, True))

    def test_one_sided_day_breaks(self):
        self.assertEqual(self.count(both(1, 2, 4, 5) + [msg(3)]), (2, True))

    def test_oldest_day_needs_more_history(self):
        self.assertEqual(self.count(both(1, 2, 3)), (2, False))
        self.assertEqual(self.count([]), (0, False))

    def test_restored_streak_adds_number(self):
        # Gerçek örnek: 211 geri yüklendi, 12 karşılıklı gün sonra TikTok 223 gösterdi.
        old = both(*range(1, 13), 13, 15) + [
            msg(13, False, "streak_end_with_restore", 211, 200, 0, 2),
            msg(13, True, "streak_new_recover_with_pet", 211, 200, 0, 3),
        ]
        self.assertEqual(self.count(old), (223, True))

    def test_number_only_in_end_notice(self):
        got = both(1, 2, 5) + [
            msg(2, False, "streak_end_with_restore", 227, 200, 0, 9),
            msg(2, True, "streak_new_recover_few_restore_left", 0, 200, 0, 10),
        ]
        self.assertEqual(self.count(got), (228, True))

    def test_lost_after_restore(self):
        got = both(1, 6) + [msg(4, True, "streak_new_recover_no_pet", 100, 100)]
        self.assertEqual(self.count(got), (1, True))

    def test_notices_are_not_messages(self):
        got = both(1, 3) + [msg(2, True, "like_notice"), msg(2, False, "like_notice")]
        self.assertEqual(self.count(got), (1, True))

    def test_midnight_uses_local_day(self):
        got = both(2, 3) + [msg(1, True, hour=0, minute=1), msg(1, False, hour=23, minute=59)]
        self.assertEqual(self.count(got), (2, False))


class Choosing(unittest.TestCase):
    def test_parse_choice(self):
        self.assertEqual(parse_choice("3, 1 1", 3), [0, 2])
        for bad in ("", "0", "4", "a", "-1"):
            self.assertIsNone(parse_choice(bad, 3))

    def test_clean_names(self):
        self.assertEqual(clean_names(["@Ali ", "", "ayse"]), {"ali", "ayse"})


class Cookie(unittest.TestCase):
    def test_sessionid_format(self):
        self.assertTrue(looks_like_sessionid("0123456789abcdef" * 2))
        self.assertFalse(looks_like_sessionid("a" * 160))
        self.assertFalse(looks_like_sessionid("0123456789ABCDEF" * 2))

    def test_region_cookie(self):
        def names(idc):
            return [c["name"] for c in session_cookies("x", idc)]
        self.assertNotIn("tt-target-idc", names(""))
        self.assertIn("tt-target-idc", names("alisg"))


if __name__ == "__main__":
    unittest.main()
