import os
import pathlib
import re
import subprocess
import sys

import session as sessionModel
from RunTimeConfig import log

session = sessionModel.session

_BV_PATTERN = re.compile(r"BV[0-9A-Za-z]{10}")


def _url_to_bvid(inoto: str) -> str:
    """
    url/Bvid 自动识别并转 Bvid。

    支持三类输入：
    - BV 号本身（如 ``BV1Bu1jzgEaS``）→ 原样返回；
    - 视频链接（如 ``https://www.bilibili.com/video/BV1Bu1jzgEaS/?p=1``）→
      从链接中提取 BV 号；
    - b23.tv 短链 → 请求跟随重定向后，从最终地址中提取 BV 号。

    :param inoto: BV 号或视频链接
    :return: BV 号；无法识别时返回空字符串
    """
    if not isinstance(inoto, str):
        return ""
    text = inoto.strip()
    match = _BV_PATTERN.search(text)
    if match:
        return match.group(0)
    if "b23.tv" in text:
        try:
            response = session.get(text, allow_redirects=True, timeout=10)
            match = _BV_PATTERN.search(getattr(response, "url", "") or "")
            if match:
                return match.group(0)
        except Exception as exc:
            log(f"b23.tv 短链解析失败: {exc}", "Error")
    return ""


def main(Bvid: str, OutputPath, cookies: dict | None = None):
    cookies = cookies or {}
    bvid = _url_to_bvid(Bvid)
    if not bvid:
        log(f"无法从输入识别 BV 号: {Bvid}", "Error")
        return
    M4sFileTuple = GetM4sFileUrl(bvid, cookies)
    TmpFileDir = pathlib.Path(os.path.join(OutputPath, "~.tmp~"))
    TmpFileDir.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    for i in M4sFileTuple:
        DownloadM4SFile(i, str(TmpFileDir / f"{n}.m4s"), cookies)  # 后续使用线程下载
        n += 1
    FileList = []
    for f in range(n + 1):
        FileList.append(str(TmpFileDir / f"{f}.m4s"))
    MergeFile(OutputPath, FileList)


def GetM4sFileUrl(Bvid: str, cookies: dict | None = None) -> tuple[str, str]:
    """
    获取 BVID 视频的 DASH m4s 直链。

    :param Bvid: 视频 BV 编号，例：BV1Bu1jzgEaS
    :param cookies: 可选登录 Cookie（dict），用于解锁更高清晰度
    :return: (视频m4s URL, 音频m4s URL)；失败时对应位置为空字符串
    """
    cookies = cookies or {}

    def _use_bilibili_headers(_Bvid: str):
        """设置 bilibili 接口必需的请求头（Referer 精确到 video/{bvid}，UA 用浏览器模拟）。"""
        session.headers["Referer"] = f"https://www.bilibili.com/video/{_Bvid}"
        if not session.headers.get("User-Agent"):
            session.headers["User-Agent"] = sessionModel.headers["User-Agent"]

    def _pick_url(stream: dict) -> str:
        """从 dash 流对象(baseUrl 优先，失败用 backupUrl 第一个)取可用 URL。"""
        if not stream:
            return ""
        for key in ("baseUrl", "base_url"):
            if stream.get(key):
                return stream[key]
        backup = stream.get("backupUrl") or stream.get("backup_url") or []
        if backup:
            return backup[0]
        return ""

    def _get_cid(_Bvid: str, _cookies: dict | None = None) -> str:
        """从 /x/web-interface/view 获取 BVID 的首个分P cid。"""
        _cookies = _cookies or {}
        _params = {"bvid": _Bvid}
        _use_bilibili_headers(_Bvid)
        _resp = session.get(
            "https://api.bilibili.com/x/web-interface/view",
            params=_params,
            cookies=_cookies,
        )
        _data = _resp.json()
        if _data.get("code") != 0:
            return ""
        pages = _data.get("data", {}).get("pages", [])
        if not pages:
            return ""
        return str(pages[0].get("cid", ""))

    cid = _get_cid(Bvid, cookies)
    if not cid:
        return "", ""

    params = {
        "bvid": Bvid,
        "cid": cid,
        "fnval": 4048,  # DASH 音视频分离模式（m4s 流）
        "fnver": 0,
    }
    _use_bilibili_headers(Bvid)
    resp = session.get(
        "https://api.bilibili.com/x/player/playurl",
        params=params,
        cookies=cookies,
    )
    data = resp.json()
    if data.get("code") != 0:
        return "", ""

    dash = data.get("data", {}).get("dash", {})
    video_url = _pick_url(dash.get("video")[0]) if dash.get("video") else ""
    audio_url = _pick_url(dash.get("audio")[0]) if dash.get("audio") else ""
    return video_url, audio_url


def DownloadM4SFile(url: str, OutputPath: str, cookies: dict | None = None):
    cookies = cookies or {}
    session.headers["Referer"] = "https://www.bilibili.com"
    output_dir = pathlib.Path(OutputPath)
    output_dir.parent.mkdir(parents=True, exist_ok=True)

    resp = session.get(url, stream=True, cookies=cookies)
    resp.raise_for_status()

    with open(OutputPath, "wb") as f:
        f.writelines(resp.iter_content(chunk_size=8192))


def MergeFile(output, filelist):
    def __find_ffmpeg_in_dir(search_dir: pathlib.Path) -> pathlib.Path | None:
        suffix = ".exe" if sys.platform == "win32" else ""
        candidates = [
            search_dir / f"ffmpeg{suffix}",
            search_dir / "bin" / f"ffmpeg{suffix}",
        ]
        for p in candidates:
            if p.is_file():
                return p
        return None

    log("检测ffmpeg版本")
    ffmpeg = "ffmpeg"

    self_path = pathlib.Path(sys.argv[0]).resolve()
    file_dir = self_path.parent
    ffmpeg = __find_ffmpeg_in_dir(file_dir)
    if ffmpeg is None:
        log("无法找到软件目录下的ffmpeg", "warning")
        try:
            out = subprocess.check_output(
                ["ffmpeg", "-version"], stderr=subprocess.STDOUT, text=True
            )
            m = re.search(r"ffmpeg version\s+([\w.+-]+)", out)
            FfmpegVersion = m.group(1) if m else None
        except (subprocess.CalledProcessError, FileNotFoundError):
            FfmpegVersion = None
        except Exception as e:
            log(f"执行ffmpeg -version时出现错误{e}", "Error")
            return

        log(
            f"找到ffmpeg版本:{FfmpegVersion}"
            if FfmpegVersion is not None
            else "无法正确识别系统ffmpeg版本"
        )
        if FfmpegVersion is not None:
            ffmpeg = "ffmpeg"
        else:
            return
    else:
        ffmpeg = str(ffmpeg)

    Run = [ffmpeg]
    for i in list(filelist):
        Run.extend(["-i", i])
    Run.append(output)

    try:
        out = subprocess.check_output(Run, stderr=subprocess.STDOUT, text=True)
    except Exception as e:
        log(f"执行命令{Run}时出错:{e}", "Error")
        return
