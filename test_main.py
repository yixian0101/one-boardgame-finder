#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""離線單元測試：python -m unittest test_main -v（不需要網路，API 用假資料）"""
import unittest
from datetime import date, datetime
import main
from main import check_store_api, haversine, interval, judge, rooms_from_html, TW


class TestMain(unittest.TestCase):
    def setUp(self):
        self.want = interval(date(2026, 12, 19), "19:00", "23:00")

    def test_conflict(self):
        self.assertFalse(judge("已預約 18:00-20:00", self.want)[0])
        self.assertTrue(judge("已預約 13:00-17:00", self.want)[0])
        self.assertTrue(judge("已預約 17:00-19:00", self.want)[0])  # 端點相接不衝突
        self.assertIsNone(judge("豪華包廂 適合6人", self.want)[0])  # 無資訊不假裝有空位

    def test_cross_midnight(self):
        want = interval(date(2026, 12, 19), "22:00", "02:00")
        self.assertFalse(judge("已預約 23:30-01:30", want)[0])

    def test_geo(self):
        self.assertTrue(60 < haversine(25.0478, 121.5319, 24.8016, 120.9715) < 75)

    def test_check_store_api(self):
        def ts(h, m=0):
            return int(datetime(2026, 12, 19, h, m, tzinfo=TW).timestamp())
        fake = {"code": 200, "data": {"room_total": 2, "room": [
            {"name": "VIP包廂", "price": "350.00",
             "times": [{"start": ts(18), "end": ts(23, 59)}]},
            {"name": "小包", "price": "250.00", "times": []},
        ]}}
        orig = main.api_get
        main.api_get = lambda path, params: fake
        try:
            rooms, err = check_store_api({"id": "111"}, date(2026, 12, 19), self.want)
        finally:
            main.api_get = orig
        self.assertEqual(err, "")
        self.assertFalse(rooms["VIP包廂（$350/小時）"][0])  # 18:00-23:59 與期望衝突
        self.assertTrue(rooms["小包（$250/小時）"][0])


    def test_beautifulsoup_html(self):  # BeautifulSoup 解析詳情頁 HTML 備援
        doc = ("<body><div><div>布加迪VIP</div><div>已預約 18:00-24:00</div></div>"
               "<div><div>B1-1小包</div><div>可預約</div></div></body>")
        rooms = rooms_from_html(doc, self.want)
        self.assertFalse(rooms["布加迪VIP"][0])
        self.assertTrue(rooms["B1-1小包"][0])


if __name__ == "__main__":
    unittest.main()
