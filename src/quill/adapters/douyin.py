"""
Douyin (抖音) Video Adapter
Self-contained implementation using httpx + yt-dlp for extraction.
No dependency on douyinsx (which requires mcp.server.fastmcp).
Supports: link parsing, video download, audio extraction, speech recognition
"""

import os
import re
import json
import tempfile
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse, parse_qs

import httpx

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


class DouyinAdapter(BaseSourceAdapter):
    """
    Adapter for Douyin (抖音) short videos.

    Strategy:
    1. Follow share URL redirect to get the actual video page URL
    2. Extract video info (title, video URL, author) from the page HTML
    3. Download video with yt-dlp (if available) or direct HTTP
    4. Extract audio with ffmpeg
    5. Transcribe with speech provider
    """

    def __init__(self, speech_provider=None, progress_callback=None, temp_dir: str = ""):
        self.speech_provider = speech_provider
        self.progress_callback = progress_callback
        self.temp_dir = temp_dir

    @classmethod
    def get_supported_platforms(cls) -> list[str]:
        return ["douyin", "抖音"]

    @classmethod
    def get_source_type(cls) -> SourceType:
        return SourceType.VIDEO

    async def can_handle(self, url: str) -> bool:
        return "douyin.com" in url or "iesdouyin.com" in url

    async def extract_content(self, url: str) -> tuple[str, SourceInfo]:
        """Extract video content from Douyin URL."""
        # Step 1: Parse share URL to get video info
        video_info = await self._parse_share_url(url)

        title = video_info.get("title", "抖音视频")
        video_url = video_info.get("url", "")
        author = video_info.get("author", "")

        # Step 2: Try to transcribe if speech provider is available
        content = ""
        if self.speech_provider and video_url:
            try:
                content = await self._transcribe_video(video_url)
            except Exception as e:
                print(f"抖音语音识别失败: {e}")
                content = ""
            # Fallback to rich content if transcription produced too little
            if len(content) < 20:
                print("  转录内容过少，使用页面内容提取")
                content = await self._build_rich_content(video_info)
        else:
            # No speech provider — build rich content from metadata
            content = await self._build_rich_content(video_info)

        source_info = SourceInfo(
            type=SourceType.VIDEO,
            url=url,
            title=title,
            author=author or None,
            platform="douyin",
        )

        return content, source_info

    async def _build_rich_content(self, video_info: dict) -> str:
        """Build rich content from video metadata when speech recognition is unavailable."""
        parts = []
        title = video_info.get("title", "")
        description = video_info.get("description", "")
        author = video_info.get("author", "")
        video_url = video_info.get("url", "")

        if title:
            parts.append(f"标题：{title}")
        if author:
            parts.append(f"作者：{author}")
        if description:
            parts.append(f"描述：{description}")

        # Try to get more metadata via yt-dlp
        if video_url:
            try:
                ytdlp_info = await self._get_ytdlp_info(video_url)
                if ytdlp_info:
                    if ytdlp_info.get("description"):
                        desc = ytdlp_info["description"]
                        if desc not in description:
                            parts.append(f"视频简介：{desc}")
                    if ytdlp_info.get("tags"):
                        tags = ytdlp_info["tags"]
                        if isinstance(tags, list):
                            parts.append(f"标签：{'、'.join(tags[:10])}")
                        elif isinstance(tags, str):
                            parts.append(f"标签：{tags}")
                    if ytdlp_info.get("uploader"):
                        uploader = ytdlp_info["uploader"]
                        if uploader != author:
                            parts.append(f"发布者：{uploader}")
            except Exception as e:
                print(f"  抖音元数据获取失败: {e}")

        if not parts:
            return title or "抖音视频"

        return "\n\n".join(parts)

    def _find_ytdlp(self) -> str:
        """Find yt-dlp executable path."""
        import shutil
        import sys
        # Check if yt-dlp is in PATH
        path = shutil.which("yt-dlp")
        if path:
            return path
        # Check Python Scripts directory
        python_dir = os.path.dirname(sys.executable)
        scripts_dir = os.path.join(python_dir, "Scripts")
        candidate = os.path.join(scripts_dir, "yt-dlp.exe")
        if os.path.isfile(candidate):
            return candidate
        candidate = os.path.join(scripts_dir, "yt-dlp")
        if os.path.isfile(candidate):
            return candidate
        # Try python -m yt_dlp
        return ""

    async def _get_ytdlp_info(self, video_url: str) -> dict:
        """Get video metadata using yt-dlp (JSON dump)."""
        import asyncio
        import subprocess

        ytdlp = self._find_ytdlp()
        if not ytdlp:
            # Try via python -m yt_dlp
            import sys
            python_exe = sys.executable
            cmd = [python_exe, "-m", "yt_dlp", "--dump-json", "--no-download", "--skip-download", video_url]
        else:
            cmd = [ytdlp, "--dump-json", "--no-download", "--skip-download", video_url]

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await proc.communicate()
            if proc.returncode == 0 and stdout:
                import json
                return json.loads(stdout.decode("utf-8", errors="ignore"))
            else:
                err_msg = stderr.decode("utf-8", errors="ignore")[:200]
                print(f"  yt-dlp returned non-zero: {err_msg}")
        except FileNotFoundError:
            print("  yt-dlp not installed, skipping metadata extraction")
        except Exception as e:
            print(f"  yt-dlp metadata error: {e}")

        return {}

    async def _parse_share_url(self, url: str) -> dict:
        """
        Parse a Douyin share URL by following redirects and extracting video info.

        Returns dict with: video_id, url, title, author, description
        """
        headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.36 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": "https://www.douyin.com/",
        }

        final_url = url
        html = ""
        
        # Step 1: Follow redirect to get the actual video page URL
        async with httpx.AsyncClient(follow_redirects=True, timeout=30, headers=headers) as client:
            try:
                response = await client.get(url)
                final_url = str(response.url)
                html = response.text
            except Exception as e:
                print(f"抖音链接请求失败: {e}")
                return {"title": "抖音视频", "url": "", "video_id": "", "author": "", "description": ""}

        # Extract video ID from final URL
        video_id = self._extract_video_id(final_url)

        # If we got a video ID, try to get video info via Douyin API
        if video_id:
            try:
                api_info = await self._fetch_video_info_api(video_id)
                if api_info:
                    return api_info
            except Exception as e:
                print(f"  抖音API获取失败: {e}")

        # Fallback: extract from HTML
        title = self._extract_title(html) or "抖音视频"
        author = self._extract_author(html)
        description = self._extract_description(html)
        video_url = self._extract_video_url(html) or final_url

        # Try to get video URL via yt-dlp as fallback
        if not video_url or video_url == final_url:
            try:
                ytdlp_info = await self._get_ytdlp_info(final_url)
                if ytdlp_info and ytdlp_info.get("url"):
                    video_url = ytdlp_info["url"]
                    if not title or title == "抖音视频":
                        title = ytdlp_info.get("title", title)
                    if not author:
                        author = ytdlp_info.get("uploader", "")
                    if not description:
                        description = ytdlp_info.get("description", "")
            except Exception:
                pass

        return {
            "video_id": video_id,
            "url": video_url,
            "title": title,
            "author": author,
            "description": description,
        }

    async def _fetch_video_info_api(self, video_id: str) -> dict:
        """Fetch video info via Douyin mobile API (less restricted)."""
        # Try mobile Douyin API
        api_url = f"https://www.iesdouyin.com/web/api/v2/aweme/iteminfo/?item_ids={video_id}"
        headers = {
            "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.36 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
            "Accept": "application/json",
        }
        
        async with httpx.AsyncClient(timeout=15, headers=headers, follow_redirects=True) as client:
            try:
                response = await client.get(api_url)
                if response.status_code == 200:
                    data = response.json()
                    if data.get("status_code") == 0 and "item_info" in data:
                        item = data["item_info"]
                        title = item.get("desc", "") or "抖音视频"
                        author_info = item.get("author", {})
                        author = author_info.get("nickname", "") if author_info else ""
                        
                        # Get video URL
                        video_data = item.get("video", {})
                        play_addr = video_data.get("play_addr", {})
                        url_list = play_addr.get("url_list", [])
                        video_url = url_list[0] if url_list else ""
                        
                        # Build description
                        desc = item.get("desc", "")
                        text_extra = item.get("text_extra", [])
                        tags = []
                        if text_extra:
                            for tag in text_extra:
                                if tag.get("hashtag_name"):
                                    tags.append(tag["hashtag_name"])
                        
                        full_desc = desc
                        if tags:
                            full_desc = f"{desc}\n\n标签：{'、'.join(tags)}"
                        
                        return {
                            "video_id": video_id,
                            "url": video_url,
                            "title": title,
                            "author": author,
                            "description": full_desc,
                        }
            except Exception as e:
                print(f"  抖音移动API请求异常: {e}")
        
        return {}

    def _extract_video_id(self, url: str) -> str:
        """Extract Douyin video ID from URL."""
        # Patterns: /video/1234567890123456, /share/video/1234567890123456
        match = re.search(r'/video/(\d+)', url)
        if match:
            return match.group(1)
        match = re.search(r'video_id[=:](\d+)', url)
        if match:
            return match.group(1)
        # Try to find in query params
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        for key in ('video_id', 'item_id', 'id'):
            if key in params:
                return params[key][0]
        return ""

    def _extract_title(self, html: str) -> str:
        """Extract video title/description from HTML."""
        # First, try _ROUTER_DATA (mobile Douyin)
        router_data = self._extract_router_data(html)
        if router_data:
            item = self._get_item_from_router_data(router_data)
            if item:
                desc = item.get("desc", "")
                if desc:
                    return desc

        # Try __RENDER_DATA__ (desktop Douyin)
        match = re.search(r'__RENDER_DATA__\s*=\s*(.*?)\s*</script>', html, re.DOTALL)
        if match:
            try:
                import urllib.parse
                data = json.loads(urllib.parse.unquote(match.group(1)))
                if isinstance(data, dict):
                    for key in ('desc', 'title', 'description'):
                        if key in data:
                            val = data[key]
                            if isinstance(val, str) and len(val) > 5:
                                return val
            except Exception:
                pass

        # Try meta og:title
        match = re.search(r'<meta\s+property="og:title"\s+content="([^"]*)"', html)
        if match:
            return match.group(1).strip()

        # Try title tag
        match = re.search(r'<title[^>]*>(.*?)</title>', html, re.DOTALL)
        if match:
            title = match.group(1).strip()
            title = re.sub(r'\s*[-–—].*$', '', title)
            title = re.sub(r'\s*\|\s*抖音.*$', '', title)
            if len(title) > 5:
                return title

        return ""

    def _extract_router_data(self, html: str) -> dict:
        """Extract and parse _ROUTER_DATA from mobile Douyin page."""
        match = re.search(r'window\._ROUTER_DATA\s*=\s*({.*?})\s*</script>', html, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except Exception:
                pass
        return {}

    def _get_item_from_router_data(self, router_data: dict) -> dict:
        """Extract video item from _ROUTER_DATA structure."""
        try:
            loader = router_data.get("loaderData", {})
            page_data = loader.get("video_(id)/page", {}) or loader.get("video_layout", {})
            if not page_data:
                # Try to find any key with videoInfoRes
                for key, val in loader.items():
                    if isinstance(val, dict) and "videoInfoRes" in val:
                        page_data = val
                        break
            
            video_info = page_data.get("videoInfoRes", {})
            item_list = video_info.get("item_list", [])
            if item_list:
                return item_list[0]
        except Exception:
            pass
        return {}

    def _extract_author(self, html: str) -> str:
        """Extract video author/nickname from HTML."""
        # Try _ROUTER_DATA first
        router_data = self._extract_router_data(html)
        if router_data:
            item = self._get_item_from_router_data(router_data)
            if item:
                author = item.get("author", {})
                if isinstance(author, dict):
                    nickname = author.get("nickname", "")
                    if nickname:
                        return nickname
                elif isinstance(author, str) and author:
                    return author

        # Try __RENDER_DATA__ JSON
        match = re.search(r'__RENDER_DATA__\s*=\s*(.*?)\s*</script>', html, re.DOTALL)
        if match:
            try:
                import urllib.parse
                data = json.loads(urllib.parse.unquote(match.group(1)))
                if isinstance(data, dict):
                    for key in ('nickname', 'author', 'user_name'):
                        if key in data:
                            val = data[key]
                            if isinstance(val, str) and len(val) > 1:
                                return val
            except Exception:
                pass

        # Try meta tags
        match = re.search(r'<meta\s+property="og:author"\s+content="([^"]*)"', html)
        if match:
            return match.group(1).strip()

        match = re.search(r'<meta\s+name="author"\s+content="([^"]*)"', html)
        if match:
            return match.group(1).strip()

        return ""

    def _extract_description(self, html: str) -> str:
        """Extract video description from HTML."""
        # Try _ROUTER_DATA first for full description
        router_data = self._extract_router_data(html)
        if router_data:
            item = self._get_item_from_router_data(router_data)
            if item:
                desc = item.get("desc", "")
                if desc:
                    return desc

        # Try meta tags
        match = re.search(r'<meta\s+property="og:description"\s+content="([^"]*)"', html)
        if match:
            return match.group(1).strip()

        match = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', html)
        if match:
            return match.group(1).strip()

        return ""

    def _extract_video_url(self, html: str) -> str:
        """Extract direct video URL from HTML page."""
        # Try _ROUTER_DATA first
        router_data = self._extract_router_data(html)
        if router_data:
            item = self._get_item_from_router_data(router_data)
            if item:
                video = item.get("video", {})
                if isinstance(video, dict):
                    play_addr = video.get("play_addr", {})
                    if isinstance(play_addr, dict):
                        url_list = play_addr.get("url_list", [])
                        if url_list:
                            return url_list[0]
                    # Try bit_rate or other structures
                    for key in ('play_addr_lowbr', 'play_addr_265', 'play_addr_h264'):
                        if key in video:
                            addr = video[key]
                            if isinstance(addr, dict):
                                url_list = addr.get("url_list", [])
                                if url_list:
                                    return url_list[0]

        # Try __RENDER_DATA__ (desktop Douyin)
        match = re.search(r'__RENDER_DATA__\s*=\s*(.*?)\s*</script>', html, re.DOTALL)
        if match:
            try:
                import urllib.parse
                data = json.loads(urllib.parse.unquote(match.group(1)))
                if isinstance(data, dict):
                    for key in ('play_addr', 'video_url', 'url'):
                        if key in data:
                            val = data[key]
                            if isinstance(val, str) and val.startswith('http'):
                                return val
                            elif isinstance(val, dict) and 'url_list' in val:
                                urls = val['url_list']
                                if urls and urls[0].startswith('http'):
                                    return urls[0]
            except Exception:
                pass

        # Try <video> tag src
        match = re.search(r'<video[^>]*src="([^"]*)"', html)
        if match:
            return match.group(1)

        # Try <source> tag
        match = re.search(r'<source[^>]*src="([^"]*)"', html)
        if match:
            return match.group(1)

        return ""

    async def _transcribe_video(self, video_url: str) -> str:
        """Download video, extract audio, and transcribe."""
        import asyncio
        import subprocess
        import shutil

        # Use custom temp dir if configured (create unique subdir per extraction)
        # V3-3 便携化：未配置 temp_dir 时使用 AppData/cache/tmp（不再写系统 %TEMP%）
        if self.temp_dir:
            import uuid
            unique_dir = os.path.join(self.temp_dir, f"quill_{uuid.uuid4().hex[:8]}")
            os.makedirs(unique_dir, exist_ok=True)
            tmpdir = unique_dir
            use_tmp = None
        else:
            from quill.paths import cache_dir
            portable_tmp = cache_dir() / "tmp"
            portable_tmp.mkdir(parents=True, exist_ok=True)
            use_tmp = tempfile.TemporaryDirectory(dir=str(portable_tmp))
            tmpdir = use_tmp.name

        try:
            tmp = Path(tmpdir)
            video_path = tmp / "video.mp4"
            audio_path = tmp / "audio.wav"

            # Download video using yt-dlp or direct download
            print("  抖音: 正在下载视频...")
            if self.progress_callback:
                self.progress_callback("正在下载视频...", 10)
            try:
                await self._download_video(video_url, str(video_path))
            except Exception as e:
                print(f"  抖音下载失败: {e}")
                raise

            if not video_path.exists():
                raise RuntimeError("视频下载失败")

            # Find ffmpeg - prefer imageio-ffmpeg over system ffmpeg (which may be broken)
            ffmpeg_exe = None
            try:
                import imageio_ffmpeg
                candidate = imageio_ffmpeg.get_ffmpeg_exe()
                if os.path.isfile(candidate):
                    ffmpeg_exe = candidate
            except Exception:
                pass

            if not ffmpeg_exe:
                ffmpeg_exe = shutil.which("ffmpeg")

            if not ffmpeg_exe or not os.path.isfile(ffmpeg_exe):
                raise RuntimeError("未找到 ffmpeg，无法提取音频")

            # Extract audio with ffmpeg
            if self.progress_callback:
                self.progress_callback("正在提取音频...", 50)
            print(f"  抖音: 正在提取音频 (ffmpeg: {Path(ffmpeg_exe).name})...")
            try:
                # Use explicit format to avoid format detection issues
                result = subprocess.run(
                    [ffmpeg_exe, "-y", "-i", str(video_path), "-vn", "-acodec", "pcm_s16le",
                     "-ar", "16000", "-ac", "1", "-f", "wav", str(audio_path)],
                    capture_output=True, text=True, timeout=120
                )
                if result.returncode != 0:
                    err_msg = result.stderr[-300:] if result.stderr else "未知错误"
                    raise RuntimeError(f"ffmpeg 音频提取失败: {err_msg}")
            except FileNotFoundError:
                raise RuntimeError("未找到 ffmpeg，请确保 ffmpeg 已安装")

            if not audio_path.exists():
                raise RuntimeError("音频提取失败")

            # Transcribe
            if self.progress_callback:
                self.progress_callback("正在识别语音...", 70)
            print("  抖音: 正在识别语音...")
            text = self.speech_provider.transcribe(str(audio_path))

            if self.progress_callback:
                self.progress_callback("语音识别完成", 90)

            return text
        finally:
            if use_tmp:
                use_tmp.cleanup()
            # If using custom temp_dir, keep files for user but clean up temp audio
            elif self.temp_dir:
                try:
                    audio_file = Path(tmpdir) / "audio.wav"
                    if audio_file.exists():
                        audio_file.unlink()
                except Exception:
                    pass

    async def _download_video(self, video_url: str, output_path: str) -> None:
        """Download video using yt-dlp (preferred) or direct HTTP."""
        import asyncio
        import subprocess
        import sys

        if self.progress_callback:
            self.progress_callback("正在下载视频...", 0)

        # Try yt-dlp first - use full path if available
        ytdlp_path = self._find_ytdlp()
        ytdlp_cmd = None

        if ytdlp_path:
            ytdlp_cmd = [
                ytdlp_path,
                "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                "-o", output_path,
                "--no-playlist",
                "--user-agent", "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.36",
                video_url,
            ]
        else:
            # Try python -m yt_dlp
            try:
                proc = await asyncio.create_subprocess_exec(
                    sys.executable, "-m", "yt_dlp",
                    "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                    "-o", output_path,
                    "--no-playlist",
                    "--user-agent", "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.36",
                    video_url,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, stderr = await proc.communicate()
                if proc.returncode == 0:
                    if self.progress_callback:
                        self.progress_callback("正在下载视频...", 80)
                    return
                print(f"  yt-dlp (module) 失败: {stderr.decode('utf-8', errors='ignore')[:200]}")
            except (FileNotFoundError, Exception) as e:
                print(f"  yt-dlp 模块不可用: {e}")

        if ytdlp_cmd:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *ytdlp_cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, stderr = await proc.communicate()
                if proc.returncode == 0:
                    if self.progress_callback:
                        self.progress_callback("正在下载视频...", 80)
                    return
                print(f"  yt-dlp 失败: {stderr.decode('utf-8', errors='ignore')[:200]}")
            except FileNotFoundError:
                print("  yt-dlp 未找到，尝试直接下载...")
            except Exception as e:
                print(f"  yt-dlp 异常: {e}")

        # Fallback: direct HTTP download
        async with httpx.AsyncClient(follow_redirects=True, timeout=120) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.36",
                "Referer": "https://www.douyin.com/",
            }
            response = await client.get(video_url, headers=headers)
            response.raise_for_status()
            Path(output_path).write_bytes(response.content)
            if self.progress_callback:
                self.progress_callback("正在下载视频...", 80)

