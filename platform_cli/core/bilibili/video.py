import pathlib
import re
import shutil
import subprocess
import sys
import time

import requests

from platform_cli.core import net
from platform_cli.errors import DownloadError, InputError, MergeError
from platform_cli.events import (
    DownloadResult,
    ProgressCallback,
    ProgressEvent,
    emit_progress,
)
from platform_cli.logs import log

session = net.session

#: 下载分块大小（字节）
CHUNK_SIZE = 8192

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
            session.headers["User-Agent"] = net.headers["User-Agent"]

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
    on_progress: ProgressCallback | None = None,
    stream: str = "",
):
    """
    下载单个 m4s 文件。

    :param url: 主下载地址
    :param OutputPath: 输出文件路径
    :param cookies: 可选 Cookie
    :param fallback_urls: 主地址失败（连接超时/HTTP 错误等）时依次尝试的备用地址
    :param on_progress: 可选进度回调，按 chunk 上报 downloading 事件
    :param stream: 流标识（video/audio），随进度事件透出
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
            total = _content_length(resp)
            written = 0
            emit_progress(
                on_progress,
                ProgressEvent.make(
                    "downloading", stream=stream, current=0, total=total
                ),
            )
            with open(OutputPath, "wb") as f:
                for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
                    if not chunk:
                        continue
                    f.write(chunk)
                    written += len(chunk)
                    emit_progress(
                        on_progress,
                        ProgressEvent.make(
                            "downloading",
                            stream=stream,
                            current=written,
                            total=total,
                        ),
                    )
            return written
        except (requests.exceptions.RequestException, OSError) as exc:
            last_error = exc
            host = candidate.split("/")[2] if "//" in candidate else candidate
            log(f"下载失败（{host}），尝试备用地址: {exc}", "warning")
    if last_error is not None:
        raise last_error


def _content_length(resp) -> int | None:
    """从响应头取 Content-Length；缺失或非法时返回 None。"""
    headers = getattr(resp, "headers", None) or {}
    try:
        value = headers.get("Content-Length") or headers.get("content-length")
    except AttributeError:
        return None
    if value is None:
        return None
    try:
        total = int(value)
    except (TypeError, ValueError):
        return None
    return total if total > 0 else None


def _find_ffmpeg_in_dir(search_dir: pathlib.Path) -> pathlib.Path | None:
    """在指定目录（含 bin/ 子目录）查找 ffmpeg 可执行文件。"""
    suffix = ".exe" if sys.platform == "win32" else ""
    candidates = [
        search_dir / f"ffmpeg{suffix}",
        search_dir / "bin" / f"ffmpeg{suffix}",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def find_ffmpeg(extra_dirs: list[str] | None = None) -> str | None:
    """
    定位可用的 ffmpeg：先查给定目录（软件自带），再查系统 PATH。

    :param extra_dirs: 优先搜索的目录列表（如可执行文件所在目录）
    :return: 可用的 ffmpeg 命令；找不到返回 None
    """
    log("检测ffmpeg版本")
    for directory in extra_dirs or []:
        found = _find_ffmpeg_in_dir(pathlib.Path(directory))
        if found is not None:
            return str(found)

    try:
        out = subprocess.check_output(
            ["ffmpeg", "-version"], stderr=subprocess.STDOUT, text=True
        )
        m = re.search(r"ffmpeg version\s+([\w.+-]+)", out)
        version = m.group(1) if m else None
    except (subprocess.CalledProcessError, FileNotFoundError):
        version = None
    except Exception as e:
        log(f"执行ffmpeg -version时出现错误{e}", "Error")
        return None

    log(
        f"找到ffmpeg版本:{version}"
        if version is not None
        else "无法正确识别系统ffmpeg版本"
    )
    return "ffmpeg" if version is not None else None


def MergeFile(
    output,
    filelist,
    ffmpeg: str | None = None,
    extra_dirs: list[str] | None = None,
):
    """
    用 ffmpeg 把音视频分片合并为输出文件。

    失败时记录日志并返回（保持既有 CLI 行为）；需要结构化异常请用
    :func:`merge_file`。

    :param output: 输出文件路径
    :param filelist: 输入分片路径列表
    :param ffmpeg: 显式指定 ffmpeg 命令；默认自动探测
    :param extra_dirs: 额外搜索目录（如壳所在目录自带的 ffmpeg）
    """
    try:
        merge_file(output, filelist, ffmpeg=ffmpeg, extra_dirs=extra_dirs)
    except MergeError as exc:
        log(str(exc), "Error")


def merge_file(
    output,
    filelist,
    ffmpeg: str | None = None,
    extra_dirs: list[str] | None = None,
) -> str:
    """
    用 ffmpeg 把音视频分片合并为输出文件（失败抛结构化异常）。

    :param output: 输出文件路径
    :param filelist: 输入分片路径列表
    :param ffmpeg: 显式指定 ffmpeg 命令；默认自动探测
    :param extra_dirs: 额外搜索目录（如壳所在目录自带的 ffmpeg）
    :return: 输出文件路径
    :raises MergeError: ffmpeg 缺失或合并失败
    """
    if ffmpeg is None:
        ffmpeg = find_ffmpeg(extra_dirs)
    if not ffmpeg:
        raise MergeError("未找到可用的 ffmpeg，请安装后重试")

    run = [ffmpeg]
    for item in list(filelist):
        run.extend(["-i", item])
    run.append(output)

    try:
        subprocess.check_output(run, stderr=subprocess.STDOUT, text=True)
    except Exception as e:
        raise MergeError(f"执行命令{run}时出错:{e}", cause=e) from e
    return output


def resolve_bvid(source: str) -> str:
    """
    识别输入并返回 BV 号（:func:`_url_to_bvid` 的对外版本）。

    :param source: BV 号 / 视频链接 / b23.tv 短链
    :return: BV 号
    :raises InputError: 无法识别
    """
    bvid = _url_to_bvid(source)
    if not bvid:
        raise InputError(f"无法从输入识别 BV 号: {source}")
    return bvid


def download_m4s(
    url: str,
    path: str,
    *,
    cookies: dict | None = None,
    fallback_urls: list[str] | None = None,
    on_progress: ProgressCallback | None = None,
    stream: str = "",
) -> DownloadResult:
    """
    :func:`DownloadM4SFile` 的结构化封装（返回 :class:`DownloadResult`）。

    :raises DownloadError: 所有候选地址均失败
    """
    try:
        written = DownloadM4SFile(
            url,
            path,
            cookies,
            fallback_urls=fallback_urls,
            on_progress=on_progress,
            stream=stream,
        )
    except (requests.exceptions.RequestException, OSError) as exc:
        raise DownloadError(
            f"下载 m4s 失败: {exc}", stage=stream or "download", cause=exc
        ) from exc
    return DownloadResult(
        output_path=str(path),
        streams={stream: str(path)} if stream else {},
        bytes_written=written or 0,
    )


def download_video(
    source: str,
    output: str,
    *,
    cookies: dict | None = None,
    on_progress: ProgressCallback | None = None,
    keep_temp: bool = True,
    temp_dir: str | None = None,
    ffmpeg: str | None = None,
    ffmpeg_dirs: list[str] | None = None,
) -> DownloadResult:
    """
    下载 bilibili 视频（DASH m4s 音视频分离）并合并为 mp4。

    与 :func:`main` 的区别：本函数**抛出结构化异常**并返回
    :class:`DownloadResult`，且支持进度回调，供 GUI / HTTP 等非 CLI 调用方使用。

    :param source: BV 号 / 视频链接 / b23.tv 短链
    :param output: 合并后的输出文件路径
    :param cookies: 可选登录 cookies（解锁更高清晰度）
    :param on_progress: 进度回调，实时上报 resolving/downloading/merging/done
    :param keep_temp: 是否保留临时 m4s 分片（默认保留，便于排错）
    :param temp_dir: 自定义临时目录；默认为 ``<output 所在目录>/~.tmp~``
    :param ffmpeg: 显式指定 ffmpeg 可执行文件
    :param ffmpeg_dirs: 额外搜索目录（壳可传入自带 ffmpeg 的目录）
    :return: :class:`DownloadResult`
    :raises InputError: 无法识别 BV 号
    :raises DownloadError: 取流或下载失败
    :raises MergeError: 合并失败
    """
    cookies = cookies or {}
    started = time.monotonic()

    bvid = resolve_bvid(source)
    emit_progress(
        on_progress,
        ProgressEvent.make("resolving", message=f"已识别 BV 号: {bvid}"),
    )

    video_urls, audio_urls = GetM4sFileUrlCandidates(bvid, cookies)
    if not video_urls or not audio_urls:
        raise DownloadError(
            "未能获取视频/音频 m4s 直链（接口失败或当前网络不可用）",
            stage="resolving",
        )

    tmp_dir = (
        pathlib.Path(temp_dir) if temp_dir else pathlib.Path(output).parent / "~.tmp~"
    )
    tmp_dir.mkdir(parents=True, exist_ok=True)
    for stale in tmp_dir.glob("*.m4s"):
        stale.unlink()

    streams: dict[str, str] = {}
    bytes_written = 0
    for name, urls in (("video", video_urls), ("audio", audio_urls)):
        out = str(tmp_dir / f"{len(streams)}.m4s")
        try:
            written = DownloadM4SFile(
                urls[0],
                out,
                cookies,
                fallback_urls=urls[1:],
                on_progress=on_progress,
                stream=name,
            )
        except (requests.exceptions.RequestException, OSError) as exc:
            raise DownloadError(
                f"下载 {name} 流失败: {exc}", stage=name, cause=exc
            ) from exc
        streams[name] = out
        bytes_written += written or 0
        emit_progress(
            on_progress,
            ProgressEvent.make(
                "downloading",
                stream=name,
                current=bytes_written,
                total=bytes_written,
                message=f"{name} 流下载完成",
            ),
        )

    emit_progress(on_progress, ProgressEvent.make("merging", stream="merge"))
    merge_file(output, list(streams.values()), ffmpeg=ffmpeg, extra_dirs=ffmpeg_dirs)

    if not keep_temp:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    result = DownloadResult(
        output_path=str(output),
        temp_dir=str(tmp_dir),
        streams=streams,
        elapsed=time.monotonic() - started,
        bytes_written=bytes_written,
    )
    emit_progress(
        on_progress,
        ProgressEvent.make(
            "done",
            current=bytes_written,
            total=bytes_written,
            message=f"已输出 {output}",
        ),
    )
    return result
