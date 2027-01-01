import json
import time
from unittest import mock

from algotrace import problems
from algotrace.classroom import ClassroomError
from tests.test_roster import Server


class Panel:
    """代替算砚的面板，记下启动和关闭。"""
    made, embeds = [], True

    def __init__(self, folder, origin=None):
        if "坏" in str(folder):
            raise ClassroomError("算砚没有启动")
        self.folder, self.origin, self.url, self.open = folder, origin, "http://127.0.0.1:9/?token=秘密", True
        self.process = mock.Mock(poll=lambda: None if self.open else 1)
        Panel.made.append(self)

    def close(self):
        self.open = False


class Problems(Server):
    def setUp(self):
        super().setUp()
        Panel.made = []
        self.ready = False
        row = lambda: [{"id": "algohone", "ready": self.ready, "version": "0.9.0" if self.ready else None,
                        "installable": True, "own": None, "help": "", "can": {}}]
        self.status = self.patch(problems.plugins, "status", side_effect=row)
        self.installer = self.patch(problems.algohone_install, "install", side_effect=self.put)
        self.patch(problems.algohone_service, "Service", Panel)
        self.addCleanup(self.web.desk.close)

    def patch(self, *a, **k):
        p = mock.patch.object(*a, **k)
        self.addCleanup(p.stop)
        return p.start()

    def put(self, say):
        say("正在下载")
        self.ready = True

    def post(self, name, **v):
        return self.call("POST", "/api/problems/" + name, v)

    def done(self):
        for _ in range(200):
            v = self.call("GET", "/api/problems")[1]
            if not v["job"]["running"]:
                return v
            time.sleep(.02)
        self.fail("后台的事没有做完")

    def test_install(self):
        self.assertFalse(self.done()["plugin"]["ready"])
        self.installer.side_effect = ClassroomError("连不上")
        self.post("install")
        v = self.done()
        self.assertEqual((v["job"]["error"], v["plugin"]["ready"]), ("连不上", False))
        self.installer.side_effect = self.put
        self.post("install")
        v = self.done()
        self.assertEqual((v["job"]["lines"], v["job"]["error"], v["plugin"]["ready"]), (["正在下载"], "", True))
        times = self.status.call_count
        self.done()
        self.assertEqual(self.status.call_count, times)        # 结果记住了，不反复启动算砚
        self.call("GET", "/api/problems?again=1")
        self.assertEqual(self.status.call_count, times + 1)

    def test_folder(self):
        self.assertEqual(self.post("open")[0], 400)
        new = self.root / "题目"
        for bad in ("", "题目", str(new), str(self.web.desk.path)):
            self.assertEqual(self.post("folder", path=bad)[0], 400, bad)
        self.assertEqual(self.post("folder", path=f'"{new}"', create=True)[0], 200)
        self.assertTrue(new.is_dir())
        self.assertEqual(self.done()["folder"], str(new))

    def test_open(self):
        for name in ("甲", "乙", "坏"):
            (self.root / name).mkdir()
        self.post("folder", path=str(self.root / "甲"))
        self.assertIsNone(self.done()["page"])
        self.post("open")
        v = self.done()
        self.assertEqual(v["page"], {"url": Panel.made[0].url, "embeds": True})
        self.assertEqual(Panel.made[0].origin, f"http://127.0.0.1:{self.port}")
        self.assertNotIn("秘密", self.web.desk.path.read_text("utf-8") + json.dumps(v["job"], ensure_ascii=False))
        self.post("folder", path=str(self.root / "甲"))
        self.assertTrue(Panel.made[0].open)                    # 没换文件夹就不用重开
        self.post("folder", path=str(self.root / "乙"))
        self.assertFalse(Panel.made[0].open)
        self.post("open")
        self.done()
        Panel.made[1].open = False                             # 算砚自己退出了
        self.assertIsNone(self.done()["page"])
        self.post("folder", path=str(self.root / "坏"))
        self.post("open")
        self.assertEqual(self.done()["job"]["error"], "算砚没有启动")

    def test_close_while_starting(self):
        self.web.desk.choose(str(self.root))
        self.web.desk.closed = True
        self.web.desk.open()
        self.done()
        self.assertFalse(Panel.made[0].open)
