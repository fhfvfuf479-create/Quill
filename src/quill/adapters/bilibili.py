"""
Bilibili Video Adapter
Extracts subtitles from Bilibili videos using official API
Supports SESSDATA cookie for subtitle access
Falls back to Whisper speech recognition when no subtitles available
"""

import os
import re
import tempfile
from pathlib import Path
from typing import Optional
from urllib.parse import unquote

import httpx
import requests

from quill.models import SourceInfo, SourceType
from quill.adapters.base import BaseSourceAdapter


# Add ffmpeg to PATH for this session (prefer imageio-ffmpeg for audio support)
import shutil as _shutil
import subprocess as _subprocess

def _setup_ffmpeg() -> None:
    """Find a working ffmpeg and add it to PATH."""
    try:
        from quill.ffmpeg_setup import ensure_ffmpeg
        ffmpeg_bin = ensure_ffmpeg()
        if ffmpeg_bin:
            _ffmpeg_dir = os.path.dirname(ffmpeg_bin)
            if _ffmpeg_dir not in os.environ.get("PATH", ""):
                os.environ["PATH"] = _ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")
            return
    except Exception:
        pass

    # Fallback: try system PATH and candidate locations
    ffmpeg_bin = _shutil.which("ffmpeg")
    if not ffmpeg_bin:
        for _candidate in [
            r"d:\Trae CN\resources\app\bin",
            r"C:\Program Files\ffmpeg\bin",
            r"C:\ffmpeg\bin",
        ]:
            _exe = os.path.join(_candidate, "ffmpeg.exe")
            if os.path.isfile(_exe):
                ffmpeg_bin = _exe
                break

    if ffmpeg_bin:
        _ffmpeg_dir = os.path.dirname(ffmpeg_bin)
        if _ffmpeg_dir not in os.environ.get("PATH", ""):
            os.environ["PATH"] = _ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")

_setup_ffmpeg()


class BilibiliAdapter(BaseSourceAdapter):
    """
    Adapter for Bilibili videos

    Strategy:
    1. Try to get subtitles via API (if SESSDATA cookie available)
    2. If no subtitles, download video and use Whisper for transcription
    """

    API_BASE = "https://api.bilibili.com"
    DEFAULT_HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://www.bilibili.com",
    }

    def __init__(self, sessdata: str = "", speech_provider=None, max_duration: int = 600, progress_callback=None, temp_dir: str = ""):
        """
        Initialize Bilibili adapter

        Args:
            sessdata: Bilibili SESSDATA cookie value for subtitle access
            speech_provider: Speech recognition provider for fallback transcription
            max_duration: Max seconds to process for transcription (0 = no limit)
            progress_callback: Optional callback(percent: int) for download progress
            temp_dir: Custom temp directory for video downloads (empty = project temp)
        """
        self.sessdata = sessdata
        self.speech_provider = speech_provider
        self.max_duration = max_duration
        self.progress_callback = progress_callback
        self.temp_dir = temp_dir

    @classmethod
    def get_supported_platforms(cls) -> list[str]:
        return ["bilibili", "B站", "哔哩哔哩"]

    @classmethod
    def get_source_type(cls) -> SourceType:
        return SourceType.VIDEO

    async def can_handle(self, url: str) -> bool:
        """Check if URL is a Bilibili link"""
        return "bilibili.com" in url or "b23.tv" in url

    async def extract_content(self, url: str) -> tuple[str, SourceInfo]:
        """
        Extract video content from Bilibili URL

        Strategy:
        1. Get video info (title, author, cid)
        2. Try to get subtitles using SESSDATA cookie
        3. If no subtitle and speech_provider available, download and transcribe
        4. If no subtitle and no speech_provider, return video description
        """
        # Resolve short link
        if "b23.tv" in url:
            url = await self._resolve_short_url(url)

        # Extract BV ID
        bv_id = self._extract_bv_id(url)
        if not bv_id:
            raise ValueError(f"无法从URL提取BV号: {url}")

        # Get video info
        video_info = await self._get_video_info(bv_id)
        print(f"  ✓ 视频: {video_info.get('title')}")
        print(f"  ✓ 作者: {video_info.get('author')}")

        # Try to get subtitle
        subtitle_text = await self._get_subtitle(bv_id, video_info.get("cid"))

        if subtitle_text:
            content = subtitle_text
            print(f"  ✓ 获取到完整字幕 ({len(content)} 字符)")
        elif self.speech_provider:
            # Fallback: download video and transcribe
            print(f"  ℹ 无字幕，使用语音识别转写...")
            content = await self._transcribe_video(bv_id, video_info)
            if content:
                print(f"  ✓ 语音识别完成 ({len(content)} 字符)")
            else:
                content = video_info.get("desc", "") or video_info.get("title", "")
                print(f"  ⚠️ 语音识别失败，使用视频描述")
        else:
            # No subtitle, no speech provider - enrich fallback content
            content = await self._build_rich_description(bv_id, video_info)
            if self.sessdata:
                print(f"  ⚠️ 该视频没有字幕，配置语音识别可自动转写")
            else:
                print(f"  ⚠️ 未配置Cookie，获取视频简介和AI摘要")

        source_info = SourceInfo(
            type=SourceType.VIDEO,
            url=url,
            title=video_info.get("title", "B站视频"),
            author=video_info.get("author"),
            platform="bilibili"
        )

        return content, source_info

    def _get_headers(self) -> dict:
        """Get headers with cookie if available"""
        headers = self.DEFAULT_HEADERS.copy()
        if self.sessdata:
            sessdata = unquote(self.sessdata) if "%2C" in self.sessdata else self.sessdata
            headers["Cookie"] = f"SESSDATA={sessdata}"
        return headers

    async def _resolve_short_url(self, url: str) -> str:
        """Resolve b23.tv short URL to full URL"""
        async with httpx.AsyncClient(follow_redirects=True, timeout=10.0) as client:
            try:
                response = await client.get(url, headers=self._get_headers())
                return str(response.url)
            except Exception:
                return url

    def _extract_bv_id(self, url: str) -> Optional[str]:
        """Extract BV ID from URL"""
        match = re.search(r'/(BV[0-9a-zA-Z]+)', url)
        return match.group(1) if match else None

    async def _get_video_info(self, bv_id: str) -> dict:
        """Get video information using official API"""
        url = f"{self.API_BASE}/x/web-interface/view?bvid={bv_id}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url, headers=self._get_headers())
            data = response.json()

        if data.get("code") != 0:
            raise ValueError(f"获取视频信息失败: {data.get('message', 'Unknown error')}")

        video_data = data.get("data", {})
        return {
            "title": video_data.get("title", ""),
            "author": video_data.get("owner", {}).get("name", ""),
            "desc": video_data.get("desc", ""),
            "cid": video_data.get("cid"),
            "duration": video_data.get("duration", 0),
            "aid": video_data.get("aid"),
            "stat": video_data.get("stat", {}),
        }

    async def _get_subtitle(self, bv_id: str, cid: Optional[int]) -> Optional[str]:
        """Get subtitle text from Bilibili using v2 API (no WBI signature needed)"""
        if not cid:
            return None

        # Use v2 API (not wbi/v2 which requires signature)
        url = f"{self.API_BASE}/x/player/v2?bvid={bv_id}&cid={cid}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url, headers=self._get_headers())
            data = response.json()

        if data.get("code") != 0:
            return None

        subtitles = data.get("data", {}).get("subtitle", {}).get("subtitles", [])

        if not subtitles:
            return None

        # Prefer Chinese subtitle
        subtitle_url = None
        for sub in subtitles:
            if "zh" in sub.get("lan", ""):
                subtitle_url = sub.get("subtitle_url")
                break

        # Fallback to first subtitle
        if not subtitle_url and subtitles:
            subtitle_url = subtitles[0].get("subtitle_url")

        if not subtitle_url:
            return None

        # Ensure URL has protocol
        if subtitle_url.startswith("//"):
            subtitle_url = "https:" + subtitle_url

        return await self._download_subtitle(subtitle_url)

    async def _download_subtitle(self, subtitle_url: str) -> str:
        """Download and parse subtitle file"""
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(subtitle_url, headers=self._get_headers())
            data = response.json()

        body = data.get("body", [])
        if not body:
            return ""

        texts = [item.get("content", "") for item in body if item.get("content")]
        return "\n".join(texts)

    async def _transcribe_video(self, bv_id: str, video_info: dict) -> str:
        """Download video and transcribe using speech recognition"""
        import shutil
        from uuid import uuid4
        temp_dir = None
        try:
            import ffmpeg

            # Get video download URL
            video_url = await self._get_video_download_url(bv_id, video_info.get("cid"))
            if not video_url:
                return ""

            # Create temp directory (configurable path, defaults to project temp)
            if self.temp_dir:
                project_temp = Path(self.temp_dir)
            else:
                project_temp = Path(__file__).resolve().parent.parent.parent / "temp"
            project_temp.mkdir(parents=True, exist_ok=True)
            temp_dir = project_temp / f"quill_video_{uuid4().hex[:8]}"
            temp_dir.mkdir(parents=True, exist_ok=True)

            # Download video
            video_path = temp_dir / f"{bv_id}.mp4"
            print(f"  正在下载视频...")
            self._download_file(video_url, video_path)

            # Extract audio with duration limit
            audio_path = video_path.with_suffix('.mp3')
            duration = video_info.get("duration", 0)
            max_duration = getattr(self, 'max_duration', 600)  # default 10 min

            if max_duration > 0 and duration > max_duration:
                # Limit to first N seconds
                minutes = max_duration // 60
                print(f"  正在提取音频（前{minutes}分钟）...")
                stream = ffmpeg.input(str(video_path), t=max_duration)
            else:
                # Process entire video
                print(f"  正在提取音频...")
                stream = ffmpeg.input(str(video_path))

            (
                stream
                .output(str(audio_path), acodec='libmp3lame', q=0, ac=1, ar=16000)
                .run(capture_stdout=True, capture_stderr=True, overwrite_output=True)
            )

            # Transcribe
            if max_duration > 0 and duration > max_duration:
                minutes = max_duration // 60
                print(f"  正在识别语音（前{minutes}分钟）...")
            else:
                print(f"  正在识别语音...")
            text = self.speech_provider.transcribe(audio_path)
            return text

        except Exception as e:
            print(f"  语音识别失败: {e}")
            return ""
        finally:
            if temp_dir and temp_dir.exists():
                try:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    print(f"  ✓ 已清理临时文件")
                except Exception:
                    pass

    async def _build_rich_description(self, bv_id: str, video_info: dict) -> str:
        """Build a rich text description from video info, tags, and AI summary."""
        parts = []
        title = video_info.get("title", "")
        desc = video_info.get("desc", "")
        parts.append(f"标题: {title}")
        if desc:
            parts.append(f"简介: {desc}")

        # Get tags
        try:
            tags = await self._get_tags(bv_id)
            if tags:
                parts.append(f"标签: {', '.join(tags)}")
        except Exception:
            pass

        # Get AI summary
        try:
            ai_summary = await self._get_ai_summary(bv_id, video_info.get("cid"))
            if ai_summary:
                parts.append(f"AI摘要:\n{ai_summary}")
        except Exception:
            pass

        # Get chapters/sections from video description or AI
        try:
            chapters = await self._get_chapters(bv_id, video_info.get("cid"))
            if chapters:
                chapter_text = "\n".join(
                    f"  {i+1}. {ch.get('title', '')} ({ch.get('duration', 0)}秒)"
                    for i, ch in enumerate(chapters)
                )
                parts.append(f"章节:\n{chapter_text}")
        except Exception:
            pass

        # Get stat info
        stat = video_info.get("stat", {})
        if stat:
            views = stat.get("view", 0)
            danmaku = stat.get("danmaku", 0)
            likes = stat.get("like", 0)
            parts.append(f"播放: {views} | 弹幕: {danmaku} | 点赞: {likes}")

        return "\n\n".join(parts)

    async def _get_tags(self, bv_id: str) -> list[str]:
        """Get video tags from Bilibili API."""
        url = f"https://api.bilibili.com/x/tag/archive/tags?bvid={bv_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url, headers=self._get_headers())
            data = response.json()
        if data.get("code") == 0:
            tags = data.get("data", [])
            return [t.get("tag_name", "") for t in tags if t.get("tag_name")]
        return []

    async def _get_ai_summary(self, bv_id: str, cid: Optional[int]) -> str:
        """Get AI-generated summary from Bilibili (if available)."""
        if not cid:
            return ""
        url = f"https://api.bilibili.com/x/web-interface/view/conclusion/get?bvid={bv_id}&cid={cid}&up_mid=0"
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url, headers=self._get_headers())
            data = response.json()
        if data.get("code") == 0:
            conclusion = data.get("data", {}).get("conclusion", "")
            return conclusion or ""
        return ""

    async def _get_chapters(self, bv_id: str, cid: Optional[int]) -> list[dict]:
        """Get video chapters/sections."""
        if not cid:
            return []
        url = f"https://api.bilibili.com/x/player/v2?bvid={bv_id}&cid={cid}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url, headers=self._get_headers())
            data = response.json()
        if data.get("code") == 0:
            chapters = data.get("data", {}).get("chapter_info", [])
            if chapters:
                return chapters
        # Also try wbi chapter API
        url2 = f"https://api.bilibili.com/x/web-interface/view?bvid={bv_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url2, headers=self._get_headers())
            data2 = response.json()
        if data2.get("code") == 0:
            # Return parts (multi-part) info
            pages = data2.get("data", {}).get("pages", [])
            if len(pages) > 1:
                return [
                    {"title": p.get("part", f"P{p['page']}"), "duration": p.get("duration", 0)}
                    for p in pages
                ]
        return []

    async def _get_video_download_url(self, bv_id: str, cid: Optional[int]) -> Optional[str]:
        """Get video download URL - use lowest quality for faster speech recognition"""
        if not cid:
            return None

        # Use playurl API with lowest quality (qn=16 = 360P) to minimize download size
        # Higher qn values = higher quality = larger file = slower
        url = f"{self.API_BASE}/x/player/playurl?bvid={bv_id}&cid={cid}&qn=16&fnval=1&fourk=0"

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url, headers=self._get_headers())
            data = response.json()

        if data.get("code") != 0:
            return None

        durl = data.get("data", {}).get("durl", [])
        if durl:
            return durl[0].get("url")

        return None

    def _download_file(self, url: str, filepath: Path) -> None:
        """Download file to path, reporting progress if callback is set"""
        headers = self._get_headers()
        headers["Referer"] = "https://www.bilibili.com"

        response = requests.get(url, headers=headers, stream=True, timeout=120)
        response.raise_for_status()

        total_size = int(response.headers.get("Content-Length", 0))
        downloaded = 0

        with open(filepath, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total_size > 0 and self.progress_callback:
                        pct = min(int(downloaded * 100 / total_size), 100)
                        self.progress_callback(pct)