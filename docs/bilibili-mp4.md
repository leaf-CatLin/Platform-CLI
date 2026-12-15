# Bilibili `/x/player/playurl` 接口说明文档

> 
> 文档用途：解析DASH m4s音视频流，仅针对网页PC端；不包含PowerShell/代码实现，专注接口入参、返回字段、数据结构、可获取资源、限制说明。
> 接口地址：`https://api.bilibili.com/x/player/playurl`

## 1. 请求基础信息

| 项目 | 内容 |
| --- | --- |
| 请求地址 | `https://api.bilibili.com/x/player/playurl` |
| 请求方法 | `GET` |
| 协议 | HTTPS |
| 必须请求头 | `Referer: https://www.bilibili.com/video/{bvid}`   `User‑Agent` 模拟浏览器UA，否则容易403/风控 |
| 可选请求头 | `Cookie`，携带`SESSDATA`登录凭证，用于解锁720P及以上、大会员专属清晰度 |

### Query 查询参数

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `bvid` | 是 | 视频BV编号，例：`BV1Bu1jzgEaS` |
| `cid` | 是 | 分P编号，从 `/x/web‑interface/view` 接口获取，多P视频取对应分页cid |
| `fnval` | 是 | 功能掩码；**`4048` = 开启DASH音视频分离模式（m4s流）**；fnval=16为旧版FLV分片模式 |
| `fnver` | 是 | 固定传 `0` |
| `fourk` | 否 | `1`开启4K；`0`关闭4K |

> 
> ⚠️ 重要：想要拿到`.m4s`音视频分离流，**fnval必须等于4048**。fnval不为4048时返回不会有`dash`对象。

## 2. 整体返回JSON外层结构

```
{
    "code": 0,
    "message": "0",
    "ttl": 1,
    "data": {
        "quality": 32,
        "format": "dash",
        "timelength": 1234000,
        "dash": {
            "video": [],
            "audio": [],
            "dolby": {},
            "flac": null
        },
        "support_formats": [
            {
                "quality": 32,
                "format": "dash",
                "new_description": "480P 清晰",
                "display_desc": "480P"
            }
        ],
        //其他次要字段...
    }
}
```

| 外层字段 | 含义 |
| --- | --- |
| `code` | 状态码；`0`=成功；非0代表接口报错 |
| `data.quality` | 当前请求返回的最高可用清晰度ID（受登录状态、视频权限控制） |
| `data.format` | 返回格式，DASH模式下值为`dash` |
| `data.timelength` | 视频总时长，单位：毫秒 |
| `data.dash` | **核心对象，m4s全部音视频流均在此对象内部** |
| `data.support_formats` | 当前账号允许访问的清晰度列表 |

> 
> 注意：匿名未登录调用，部分高清晰度（720P id=64、1080P id=80）**直接不在dash.video数组中返回，而不是返回空url**。就像本次示例：匿名接口只返回 id=16、32。

## 3. `data.dash` 核心数据结构（DASH m4s）

```
"dash": {
    "video": [
        {
            "id": 32,
            "baseUrl": "https://xxx.bilivideo.com/xxx.m4s?鉴权参数",
            "backupUrl": [
                "https://备用CDN1.m4s",
                "https://备用CDN2.m4s"
            ],
            "bandwidth": 887370,
            "codecs": "avc1.640033",
            "width": 854,
            "height": 480,
            "frameRate": "25",
            "mime": "video/mp4",
            "segment_base": {
                "initialization": "xxx",
                "index_range": "xxx"
            }
        }
    ],
    "audio": [
        {
            "id": 30280,
            "baseUrl": "https://xxx.bilivideo.com/xxx.m4s?鉴权参数",
            "backupUrl": [
                "备用音频CDN链接"
            ],
            "bandwidth": 144547,
            "codecs": "mp4a.40.2",
            "mime": "audio/mp4"
        }
    ],
    "dolby": {},
    "flac": null
}
```

### 3.1 dash.video 数组（视频轨道，.m4s 画面流）

数组每一项代表**一种清晰度+一种编码格式**的视频流。

| 字段 | 说明 |
| --- | --- |
| `id` | 清晰度ID【关键】 |
| `baseUrl` | **主m4s视频URL，带鉴权签名、timeout/deadline过期参数** |
| `backupUrl` | 备用CDN m4s链接，baseUrl访问失败可尝试备用地址数组 |
| `bandwidth` | 码率，bps，数值越大画质越高 |
| `codecs` | 编码格式：`avc1`(H.264兼容性最好) / `hvc1`(H.265 HEVC) / `av01`(AV1) |
| `width / height` | 分辨率宽高 |
| `frameRate` | 帧率字符串，如 `"25"` |
| `mime` | 固定为`video/mp4`，文件后缀为`.m4s` |

#### 清晰度ID对照表（网页端）

| id | 清晰度 | 备注 |
| --- | --- | --- |
| 16 | 360P | 匿名可获取 |
| 32 | 480P | 匿名可获取 |
| 64 | 720P | **需要登录SESSDATA，匿名不返回该对象** |
| 80 | 1080P | 登录账号，部分视频需要大会员 |
| 112 | 1080P+ | 大会员 |
| 116 | 4K | 大会员 |

> 
> 重点现象：匿名请求时，如果没有权限访问720P，**dash.video数组直接不存在id=64对象，不会返回空baseUrl**，遍历筛选会得到空变量。

### 3.2 dash.audio 数组（音频轨道，.m4s音频流）

独立音频m4s流，与视频分离。多个对象代表不同音频码率。

| 字段 | 说明 |
| --- | --- |
| `id` | 音频轨道ID，常见30280、30232等 |
| `baseUrl` | **音频m4s主URL，携带时效鉴权参数** |
| `backupUrl` | 音频备用CDN链接数组 |
| `bandwidth` | 音频码率bps，越大音质越好；取最大bandwidth即为最高音质音频 |
| `codecs` | 音频编码，一般为`mp4a.40.2` AAC编码 |
| `mime` | 固定 `audio/mp4`，后缀`.m4s` |

> 
> 音频流：大多数普通公开视频**匿名不需要SESSDATA即可返回音频m4s链接**，本次案例音频可以拿到，视频720P拿不到就是这个原因。

### 3.3 dash.dolby / dash.flac

- `dolby`：杜比音效音频轨道，部分视频才有
- `flac`：无损音频，大会员限定，无则为`null`

## 4. 接口可以拿到什么资源

1. ✅ 各个清晰度的**视频m4s直链(baseUrl)**，含多套CDN备用地址`backupUrl`
2. ✅ **独立音频m4s直链**（AAC/杜比/无损flac）
3. ✅ 每路流的码率、编码、分辨率、帧率元数据
4. ✅ 当前账号权限下允许访问的全部清晰度清单(`support_formats`)
5. ✅ 视频总时长 `timelength`

## 5. 接口拿不到什么 & 重要限制

1. ❌ **m4s链接不是永久链接**：URL查询参数带有`deadline`过期时间戳，有效期约2小时；过期直接403，需要重新调用接口获取新url。
2. ❌ 返回的m4s不能直接浏览器裸访问：访问bilivideo/mcdn CDN资源**必须带上Referer请求头**，缺少直接返回防盗链403。
3. ❌ 匿名状态不会返回登录/大会员清晰度轨道，不是url为空，是整个数组项直接不出现。
4. ❌ m4s音视频是分离两条文件，接口**不会返回合并完成mp4地址**；需要ffmpeg本地把视频m4s +音频m4s合并为完整mp4。
5. ❌ 无法绕过权限：需要大会员的视频，不带有效大会员Cookie，不会返回对应高清晰度dash轨道。

## 6. 典型业务故障现象（本次复现的问题）

> 
> 场景：`fnval=4048`，接口返回code=0成功，`dash`对象正常存在，音频数组正常；但是筛选`id=64(720P)`得到空。
> 根因：**当前请求没有携带有效的登录SESSDATA Cookie，服务端直接不在`dash.video`数组输出id=64视频对象，不是接口报错，不是baseUrl为空。**
> 排查方式：打印全部`dash.video`数组所有id，确认接口实际返回哪些清晰度轨道。

## 7. 补充说明

1. 该接口返回的m4s是DASH分片媒体片段，不是完整MP4文件。
2. `backupUrl`是备用CDN节点，如果`baseUrl`网络卡顿、访问403，可以循环尝试备用链接数组。
3. 该接口为B站网页端内部接口，无公开官方文档，接口字段、参数未来可能变更。

## 8. 代码实现对照（`platform_cli/core/bilibili/video.py`）

| 接口/行为 | 代码位置 |
| --- | --- |
| 取首个分P `cid`（`x/web-interface/view`） | `get_m4s_file_url` 内 `_get_cid(bvid, cookies)` |
| 拼 `fnval=4048` DASH 参数请求 playurl | `get_m4s_file_url` 主流程（`fnval: 4048, fnver: 0`） |
| 从 `dash.video[0]`/`dash.audio[0]` 取直链（`baseUrl` 优先，失败回退 `backupUrl`） | `get_m4s_file_url` 内 `_pick_url(stream)` |
| 防盗链请求头（`Referer: https://www.bilibili.com/video/{bvid}` + 浏览器 UA） | `get_m4s_file_url` 内 `_use_bilibili_headers(bvid)`；下载时 `download_m4s_file`（Referer 用根域 `https://www.bilibili.com`） |
| 匿名拿不到 720P（id=64）轨道 → 返回空字符串 | `_pick_url` 对空流返回 `""`，上层 `get_m4s_file_url` 返回 `("", "")` |
| 下载 m4s（应对第 4 条：m4s 不能裸访问，须带 Referer） | `download_m4s_file(url, output, cookies=..., fallback_urls=...)`（`stream=True` 分块写盘） |
| 合并分离的音视频 m4s 为 mp4（第 5 条限制） | `merge_file(output, files)`（ffmpeg：`-i v.m4s -i a.m4s output.mp4`；优先脚本目录/`bin/`，回退系统 PATH；失败抛 `MergeError`） |

完整调用方式见 [bilibili.md](./bilibili.md) 的 [2.5 视频下载](#25-视频下载)。

> 
> 合规提示：该文档仅用于技术学习研究；禁止用于爬虫批量下载、二次分发视频，遵守Bilibili用户协议。