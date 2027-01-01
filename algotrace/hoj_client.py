"""登录 HOJ 并只读取比赛数据。

登录方式与算砚 AlgoHone 的 hoj-bridge/hoj_api.py 相同（提交 b0d3bb7）：登录成功后，
服务端在 Authorization 响应头里给出令牌，之后的请求原样带上。区别：

- 用普通登录接口 /api/login，不要求后台管理权限；
- 只有登录和读取两类请求，没有任何修改接口；
- 不跟随跳转，令牌不会被带到别的网站；
- 不调用退出接口：HOJ 的退出按账号清除登录，会把浏览器里的登录也一起清掉。
"""
import json
import re
import time
from http.client import HTTPException
from urllib import error, parse, request

PAGE = 100
INTERVAL = 0.1          # 逐份读代码时的间隔，避免给站点压力
RETRY = (2, 5, 10)      # 读取失败后，等这么多秒再试


class HojError(Exception):
    """消息直接给用户看，不含密码和令牌。final 表示重试也没有用。"""

    def __init__(self, message, final=False):
        super().__init__(message)
        self.final = final


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def parse_url(text):
    """比赛网址 -> (站点地址, 比赛编号)。"""
    m = re.match(r"(https?://[^/?#\s@]+)(/[^?#\s]*)?/contest/(\d+)(?:[/?#]|$)", text.strip())
    if not m:
        raise HojError("请填写 HOJ 比赛页面的网址，例如 https://oj.example.com/contest/1001")
    return m[1] + (m[2] or ""), int(m[3])


class HojClient:
    def __init__(self, base, timeout=30):
        self.base, self.timeout, self._token = base.rstrip("/"), timeout, None
        self._opener = request.build_opener(NoRedirect)

    def _call(self, method, path, params=None, body=None):
        """登录只试一次，免得多次输错被锁；其余都是读取，出错后重试。"""
        for wait in () if path == "login" else RETRY:
            try:
                return self._once(method, path, params, body)
            except HojError as e:
                if e.final:
                    raise
                time.sleep(wait)
        return self._once(method, path, params, body)

    def _once(self, method, path, params, body):
        url = f"{self.base}/api/{path}" + ("?" + parse.urlencode(params) if params else "")
        headers = {"User-Agent": "algotrace", "Accept": "application/json"}
        if self._token:
            headers["Authorization"] = self._token
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json; charset=utf-8"
        try:
            with self._opener.open(request.Request(url, data, headers, method=method), timeout=self.timeout) as r:
                text, got, code = r.read(), r.headers, r.status
        except error.HTTPError as e:
            text, got, code = e.read(), e.headers, e.code
            if 300 <= e.code < 400:
                raise HojError(f"{path}：站点要求跳转，请填写最终的网址。", final=True) from None
        except (error.URLError, HTTPException, OSError) as e:
            raise HojError(f"{path}：连不上站点（{getattr(e, 'reason', None) or type(e).__name__}）。") from None
        try:
            answer = json.loads(text)
        except ValueError:
            answer = None
        if not isinstance(answer, dict) or "status" not in answer:
            raise HojError(f"{path}：返回的不是 HOJ 的数据（HTTP {code}），可能是访问太频繁被拦下，或网址不对。")
        if answer["status"] != 200:
            raise HojError(f"{path}：{answer.get('msg') or answer['status']}", final=answer["status"] in (401, 404))
        # 登录成功，或令牌快过期时，服务端在响应头里给新令牌
        if got.get("Authorization") and (path == "login" or got.get("Refresh-Token") == "true"):
            self._token = got["Authorization"]
        return answer.get("data")

    def login(self, username, password):
        self._token = None
        self._call("POST", "login", body={"username": username, "password": password})
        if not self._token:
            raise HojError("登录后没有拿到令牌。")

    def use_token(self, token):
        self._token = token
        self._call("GET", "get-user-auth-info")

    def _pages(self, read):
        page = 1
        while True:
            result = read(page) or {}
            records = result.get("records") or []
            yield from records
            if not records or page * PAGE >= int(result.get("total") or 0):
                return
            page += 1

    def contest(self, cid):
        """比赛的全部数据，格式见 hoj.py。"""
        submissions = {r["submitId"]: r for r in self._pages(lambda page: self._call("GET", "contest-submissions", {
            "contestID": cid, "limit": PAGE, "currentPage": page, "onlyMine": "false",
            "beforeContestSubmit": "false", "completeProblemID": "false", "containsEnd": "false"}))}
        # 当前账号会在榜单里重复出现
        rank = {r["uid"]: r for r in self._pages(lambda page: self._call("POST", "get-contest-rank", body={
            "cid": cid, "limit": PAGE, "currentPage": page, "forceRefresh": True, "removeStar": False,
            "containsEnd": False, "concernedList": []}))}
        return {
            "contest": self._call("GET", "get-contest-info", {"cid": cid}),
            "problems": self._call("GET", "get-contest-problem", {"cid": cid}) or [],
            "submissions": [submissions[k] for k in sorted(submissions)],
            "rank": list(rank.values()),
        }

    def problem(self, cid, label):
        data = self._call("GET", "get-contest-problem-details", {"cid": cid, "displayId": label, "containsEnd": "false"})
        tags = [t.get("name") for t in (data or {}).get("tags") or [] if isinstance(t, dict) and t.get("name")]
        return {**((data or {}).get("problem") or {}), "tags": tags}

    def code(self, submit_id):
        """一份代码；账号没有权限时是 None。"""
        time.sleep(INTERVAL)
        data = self._call("GET", "get-submission-detail", {"submitId": submit_id})
        return ((data or {}).get("submission") or {}).get("code")
