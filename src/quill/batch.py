"""
Batch Processor
Handles batch URL processing from files or clipboard
"""

import asyncio
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table

from quill.config import ConfigManager
from quill.utils import extract_url, detect_platform
from quill.adapters.registry import AdapterRegistry
from quill.extractor import KnowledgeExtractor
from quill.store import ObsidianStore
from quill.models import ProviderConfig, ExtractionConfig

console = Console()


class BatchProcessor:
    """
    Batch processor for multiple URLs
    Supports loading from file, clipboard, or interactive input
    """

    def __init__(self, config_manager: ConfigManager):
        self.config = config_manager.load()

        # Setup components
        self.speech_provider = self._create_speech_provider()
        self.adapter_registry = AdapterRegistry(
            speech_provider=self.speech_provider,
            bilibili_sessdata=self.config.bilibili_sessdata
        )

        provider_config = self._build_provider_config()
        extraction_config = ExtractionConfig(
            enable_todos=self.config.enable_todos,
            include_raw_transcript=self.config.include_raw_transcript,
            max_key_points=self.config.max_key_points,
            max_quotes=self.config.max_quotes,
            max_tags=self.config.max_tags
        )

        self.extractor = KnowledgeExtractor(provider_config, extraction_config)
        self.store = ObsidianStore(self.config.notes_save_path)

    def _build_provider_config(self) -> ProviderConfig:
        """Build ProviderConfig from active provider, fallback to legacy fields."""
        active = self.config_manager.get_active_provider()
        if active:
            return ProviderConfig(
                name=active.name,
                api_key=active.api_key,
                base_url=active.base_url,
                model=active.model,
            )
        # Legacy fallback
        return ProviderConfig(
            name=self.config.llm_provider,
            api_key=self.config.deepseek_api_key,
            base_url=self.config.deepseek_base_url,
            model=self.config.deepseek_model,
        )

    def _create_speech_provider(self):
        """Create speech recognition provider based on config"""
        if self.config.speech_provider == "whisper":
            from quill.providers.speech import WhisperProvider
            return WhisperProvider(model_size=self.config.whisper_model)
        elif self.config.speech_provider == "siliconflow":
            from quill.providers.speech import SiliconFlowProvider
            return SiliconFlowProvider(api_key=self.config.siliconflow_api_key)
        return None

    async def process_urls(self, urls: list[str]) -> list[dict]:
        """
        Process multiple URLs

        Args:
            urls: List of URLs to process

        Returns:
            List of results with success/failure info
        """
        results = []

        console.print(f"\n[bold cyan]批量处理 {len(urls)} 个链接[/bold cyan]\n")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("处理中...", total=len(urls))

            for i, url in enumerate(urls, 1):
                result = {
                    "url": url,
                    "success": False,
                    "file_path": None,
                    "error": None,
                    "title": None
                }

                try:
                    progress.update(task, description=f"[{i}/{len(urls)}] 处理中...")

                    # Extract content
                    content, source_info = await self.adapter_registry.extract(url)

                    if len(content) < 50:
                        raise ValueError(f"内容太短 ({len(content)} 字符)，可能提取失败")

                    # AI extract
                    note = await self.extractor.extract(content, source_info)

                    # Save to Obsidian
                    file_path = self.store.write_note(note)

                    result["success"] = True
                    result["file_path"] = str(file_path)
                    result["title"] = source_info.title

                except Exception as e:
                    result["error"] = str(e)

                results.append(result)
                progress.update(task, advance=1)

        # Print summary
        self._print_summary(results)

        return results

    def _print_summary(self, results: list[dict]) -> None:
        """Print processing summary"""
        console.print(f"\n[bold]处理完成！[/bold]\n")

        table = Table(title="处理结果")
        table.add_column("#", style="cyan", width=4)
        table.add_column("标题", style="white", width=40)
        table.add_column("状态", style="green", width=8)
        table.add_column("文件/错误", width=50)

        success_count = 0
        for i, result in enumerate(results, 1):
            if result["success"]:
                success_count += 1
                status = "[green]✓ 成功[/green]"
                info = Path(result["file_path"]).name
            else:
                status = "[red]✗ 失败[/red]"
                info = result["error"][:50] if result["error"] else "未知错误"

            title = (result["title"] or result["url"])[:40]
            table.add_row(str(i), title, status, info)

        console.print(table)
        console.print(f"\n[bold]成功: {success_count}/{len(results)}[/bold]")

    @staticmethod
    def load_urls_from_file(file_path: str | Path) -> list[str]:
        """
        Load URLs from text file
        Each line can contain a URL or share text with URL embedded
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        urls = []
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue

                # Extract URL from line (may contain share text)
                url = extract_url(line)
                if url:
                    urls.append(url)

        return urls

    @staticmethod
    def load_urls_from_text(text: str) -> list[str]:
        """
        Load URLs from pasted text
        Supports multiple URLs in one text block
        """
        import re
        # Find all URLs in text
        url_pattern = r'https?://[^\s<>"{}|\\^`\[\]]+'
        urls = re.findall(url_pattern, text)

        # Clean up URLs
        cleaned = []
        for url in urls:
            url = url.rstrip('.,;:!?)')
            # Remove common trailing share text
            for sep in ['复制此链接', '打开Dou音', '打开抖音']:
                if sep in url:
                    url = url.split(sep)[0].rstrip()
            cleaned.append(url)

        return cleaned