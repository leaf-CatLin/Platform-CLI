import pathlib
import re
import subprocess
import sys

import requests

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
    video_urls, audio_urls = GetM4sFileUrlCandidates(bvid, cookies)
    if not video_urls or not audio_urls:
        log("未能获取视频/音频 m4s 直链（接口失败或当前网络不可用）", "Error")
        return

    TmpFileDir = pathlib.Path(OutputPath).parent / "~.tmp~"
    TmpFileDir.parent.mkdir(parents=True, exist_ok=True)
    if TmpFileDir.exists():
        for stale in TmpFileDir.glob("*.m4s"):
            stale.unlink()
    FileList: list[str] = []
    try:
        for n, urls in enumerate((video_urls, audio_urls)):
            out = str(TmpFileDir / f"{n}.m4s")
            DownloadM4SFile(urls[0], out, cookies, fallback_urls=urls[1:])
            FileList.append(out)
    except requests.exceptions.RequestException as exc:
        log(f"下载 m4s 失败: {exc}", "Error")
        return
    MergeFile(OutputPath, FileList)


def _pick_urls(stream: dict) -> list[str]:
    """从 dash 流对象取全部可用直链：baseUrl 优先，backupUrl 依次备选（去重）。"""
    if not stream:
        return []
    urls: list[str] = []
    for key in ("baseUrl", "base_url"):
        if stream.get(key):
            urls.append(stream[key])
            break
    for key in ("backupUrl", "backup_url"):
        value = stream.get(key)
        if value:
            for url in value:
                if url and url not in urls:
                    urls.append(url)
            break
    return urls


def _get_dash_urls(
    Bvid: str, cookies: dict | None = None
) -> tuple[list[str], list[str]]:
    """
    请求 view + playurl 接口，返回 DASH 音视频候选直链。

    :return: (视频候选 URL 列表, 音频候选 URL 列表)；失败时对应为空列表
    """
    cookies = cookies or {}

    def _use_bilibili_headers(_Bvid: str):
        """设置 bilibili 接口必需的请求头（Referer 精确到 video/{bvid}，UA 用浏览器模拟）。"""
        session.headers["Referer"] = f"https://www.bilibili.com/video/{_Bvid}"
        if not session.headers.get("User-Agent"):
            session.headers["User-Agent"] = sessionModel.headers["User-Agent"]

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
        return [], []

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
        return [], []

    dash = data.get("data", {}).get("dash", {})
    video_urls = _pick_urls(dash["video"][0]) if dash.get("video") else []
    audio_urls = _pick_urls(dash["audio"][0]) if dash.get("audio") else []
    return video_urls, audio_urls


def GetM4sFileUrl(Bvid: str, cookies: dict | None = None) -> tuple[str, str]:
    """
    获取 BVID 视频的 DASH m4s 直链（主地址）。

    :param Bvid: 视频 BV 编号，例：BV1Bu1jzgEaS
    :param cookies: 可选登录 Cookie（dict），用于解锁更高清晰度
    :return: (视频m4s URL, 音频m4s URL)；失败时对应位置为空字符串
    """
    video_urls, audio_urls = _get_dash_urls(Bvid, cookies)
    return (video_urls[0] if video_urls else ""), (audio_urls[0] if audio_urls else "")


def GetM4sFileUrlCandidates(
    Bvid: str, cookies: dict | None = None
) -> tuple[list[str], list[str]]:
    """
    获取 DASH m4s 候选直链（主地址 + backupUrl 备选），供下载失败时回退。

    :return: (视频候选 URL 列表, 音频候选 URL 列表)；失败时对应为空列表
    """
    return _get_dash_urls(Bvid, cookies)


def DownloadM4SFile(
    url: str,
    OutputPath: str,
    cookies: dict | None = None,
    fallback_urls: list[str] | None = None,
):
    """
    下载单个 m4s 文件。

    :param url: 主下载地址
    :param OutputPath: 输出文件路径
    :param cookies: 可选 Cookie
    :param fallback_urls: 主地址失败（连接超时/HTTP 错误等）时依次尝试的备用地址
    """
    cookies = cookies or {}
    session.headers["Referer"] = "https://www.bilibili.com"
    output_dir = pathlib.Path(OutputPath)
    output_dir.parent.mkdir(parents=True, exist_ok=True)

    last_error: Exception | None = None
    for candidate in [url, *(fallback_urls or [])]:
        try:
            resp = session.get(candidate, stream=True, cookies=cookies)
            resp.raise_for_status()
            with open(OutputPath, "wb") as f:
                f.writelines(resp.iter_content(chunk_size=8192))
            return
        except (requests.exceptions.RequestException, OSError) as exc:
            last_error = exc
            host = candidate.split("/")[2] if "//" in candidate else candidate
            log(f"下载失败（{host}），尝试备用地址: {exc}", "warning")
    if last_error is not None:
        raise last_error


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
