"""
Quill CLI - Command Line Interface
Enhanced version with batch processing, progress display, and history
"""

import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import pyperclip
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

# Add ffmpeg to PATH
FFMPEG_PATH = r"C:\Users\lenovo\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.2-full_build\bin"
if FFMPEG_PATH not in os.environ.get("PATH", ""):
    os.environ["PATH"] = FFMPEG_PATH + os.pathsep + os.environ.get("PATH", "")

console = Console()


def show_banner():
    """Show application banner"""
    console.print(Panel.fit(
        "[bold cyan]Quill[/bold cyan] - 知识萃取工具 v0.1.0\n"
        "从视频和文章中提取关键知识，写入 Obsidian",
        border_style="cyan"
    ))


def show_menu():
    """Show main menu"""
    console.print("\n[bold]请选择操作：[/bold]")
    console.print("  [cyan]1[/cyan]. 处理单个链接")
    console.print("  [cyan]2[/cyan]. 批量处理（从文件导入）")
    console.print("  [cyan]3[/cyan]. 批量处理（从剪贴板）")
    console.print("  [cyan]4[/cyan]. 查看历史记录")
    console.print("  [cyan]5[/cyan]. 配置设置")
    console.print("  [cyan]6[/cyan]. 查看已生成笔记")
    console.print("  [cyan]0[/cyan]. 退出")


async def process_single(url: str, config_manager):
    """Process a single URL"""
    from quill.adapters.registry import AdapterRegistry
    from quill.extractor import KnowledgeExtractor
    from quill.store import ObsidianStore
    from quill.models import ProviderConfig, ExtractionConfig
    from quill.config import ConfigManager

    config = config_manager.load()

    # Setup speech provider
    speech_provider = None
    if config.speech_provider == "whisper":
        from quill.providers.speech import WhisperProvider
        speech_provider = WhisperProvider(model_size=config.whisper_model)
    elif config.speech_provider == "siliconflow":
        from quill.providers.speech import SiliconFlowProvider
        speech_provider = SiliconFlowProvider(api_key=config.siliconflow_api_key)

    # Setup components
    adapter_registry = AdapterRegistry(
        speech_provider=speech_provider,
        bilibili_sessdata=config.bilibili_sessdata
    )

    provider_config = ProviderConfig(
        name=config.llm_provider,
        api_key=config.deepseek_api_key,
        base_url=config.deepseek_base_url,
        model=config.deepseek_model
    )

    extraction_config = ExtractionConfig(
        enable_todos=config.enable_todos,
        include_raw_transcript=config.include_raw_transcript,
        max_key_points=config.max_key_points,
        max_quotes=config.max_quotes,
        max_tags=config.max_tags
    )

    extractor = KnowledgeExtractor(provider_config, extraction_config)
    store = ObsidianStore(config.obsidian_vault_path)

    # Process
    console.print(f"\n[cyan]正在处理:[/cyan] {url}")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("解析内容中...", total=None)

        # Extract content
        content, source_info = await adapter_registry.extract(url)
        progress.update(task, description="AI提取知识中...")

        if len(content) < 50:
            console.print(f"[red]✗ 内容太短 ({len(content)} 字符)，可能提取失败[/red]")
            return

        # AI extract
        note = await extractor.extract(content, source_info)

        # Save
        progress.update(task, description="保存到Obsidian...")
        file_path = store.write_note(note)

    # Show result
    console.print(f"\n[green]✓ 处理完成！[/green]")
    console.print(f"  标题: {note.source.title}")
    console.print(f"  摘要: {note.summary[:100]}...")
    console.print(f"  要点: {len(note.key_points)} 条")
    console.print(f"  金句: {len(note.quotes)} 条")
    console.print(f"  标签: {' '.join(f'#{t}' for t in note.tags)}")
    console.print(f"  文件: {file_path}")

    # Save history
    if config.save_history:
        save_history(config_manager, url, note.source.title, str(file_path))

    return file_path


def save_history(config_manager, url: str, title: str, file_path: str):
    """Save processing history"""
    from quill.paths import data_dir
    history_path = data_dir() / "quill_history.json"
    history = []

    if history_path.exists():
        try:
            with open(history_path, "r", encoding="utf-8") as f:
                history = json.load(f)
        except:
            history = []

    history.append({
        "url": url,
        "title": title,
        "file_path": file_path,
        "timestamp": datetime.now().isoformat()
    })

    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


def show_history():
    """Show processing history"""
    from quill.paths import data_dir
    history_path = data_dir() / "quill_history.json"

    if not history_path.exists():
        console.print("[yellow]暂无历史记录[/yellow]")
        return

    try:
        with open(history_path, "r", encoding="utf-8") as f:
            history = json.load(f)
    except:
        console.print("[red]历史记录读取失败[/red]")
        return

    if not history:
        console.print("[yellow]暂无历史记录[/yellow]")
        return

    table = Table(title="处理历史")
    table.add_column("#", style="cyan", width=4)
    table.add_column("标题", style="white", width=40)
    table.add_column("时间", style="yellow", width=20)
    table.add_column("文件", width=40)

    for i, item in enumerate(history[-20:], 1):  # Show last 20
        title = item.get("title", "未知")[:40]
        timestamp = item.get("timestamp", "")[:19]
        file_path = Path(item.get("file_path", "")).name
        table.add_row(str(i), title, timestamp, file_path)

    console.print(table)


def show_config(config_manager):
    """Show current configuration"""
    config = config_manager.load()

    table = Table(title="当前配置")
    table.add_column("配置项", style="cyan", width=25)
    table.add_column("值", style="white", width=50)

    table.add_row("Obsidian Vault", config.obsidian_vault_path)
    table.add_row("LLM Provider", config.llm_provider)
    table.add_row("DeepSeek Model", config.deepseek_model)
    table.add_row("API Key", f"{'*' * 20}{config.deepseek_api_key[-4:]}")
    table.add_row("Speech Provider", config.speech_provider)
    table.add_row("Whisper Model", config.whisper_model)
    table.add_row("Bilibili Cookie", "已配置" if config.bilibili_sessdata else "未配置")
    table.add_row("待办提取", "开启" if config.enable_todos else "关闭")
    table.add_row("最大要点数", str(config.max_key_points))

    console.print(table)

    console.print(f"\n[dim]配置文件: {config_manager.config_path}[/dim]")


def show_notes(config_manager):
    """Show notes in Obsidian vault"""
    from quill.store import ObsidianStore

    config = config_manager.load()
    store = ObsidianStore(config.obsidian_vault_path)

    notes = store.list_notes()

    if not notes:
        console.print("[yellow]Vault中暂无笔记[/yellow]")
        return

    table = Table(title=f"Obsidian笔记 ({len(notes)} 个)")
    table.add_column("#", style="cyan", width=4)
    table.add_column("文件名", style="white", width=60)
    table.add_column("大小", style="green", width=10)

    for i, note_path in enumerate(sorted(notes, reverse=True)[:20], 1):
        size = note_path.stat().st_size
        size_str = f"{size/1024:.1f}KB" if size > 1024 else f"{size}B"
        table.add_row(str(i), note_path.name, size_str)

    console.print(table)


async def main():
    """Main CLI entry point"""
    from quill.config import ConfigManager
    from quill.utils import extract_url
    from quill.batch import BatchProcessor

    show_banner()

    # Load config
    config_manager = ConfigManager()
    config = config_manager.load()

    # Check vault
    from quill.store import ObsidianStore
    store = ObsidianStore(config.obsidian_vault_path)

    if not store.check_vault_exists():
        console.print(f"[red]错误：Obsidian Vault 不存在：{config.obsidian_vault_path}[/red]")
        console.print("请修改 config.json 中的 obsidian_vault_path")
        sys.exit(1)

    console.print(f"[green]✓[/green] Obsidian Vault: {config.obsidian_vault_path}")

    while True:
        show_menu()
        choice = Prompt.ask("\n选择", choices=["0", "1", "2", "3", "4", "5", "6"], default="1")

        if choice == "0":
            console.print("[cyan]再见！[/cyan]")
            break

        elif choice == "1":
            # Single URL
            console.print("\n[bold]处理单个链接[/bold]")
            console.print("[dim]粘贴分享文本或链接（支持抖音/B站/文章）[/dim]")

            # Check clipboard
            try:
                clipboard = pyperclip.paste()
                if "http" in clipboard:
                    console.print(f"\n[dim]剪贴板内容: {clipboard[:60]}...[/dim]")
                    use_cb = Confirm.ask("使用剪贴板内容？", default=True)
                    if use_cb:
                        input_text = clipboard
                    else:
                        input_text = Prompt.ask("请输入链接")
                else:
                    input_text = Prompt.ask("请输入链接")
            except:
                input_text = Prompt.ask("请输入链接")

            # Extract URL
            url = extract_url(input_text)
            if not url:
                console.print("[red]未找到有效链接[/red]")
                continue

            console.print(f"\n[dim]提取的URL: {url}[/dim]")

            try:
                await process_single(url, config_manager)
            except Exception as e:
                console.print(f"\n[red]处理失败: {e}[/red]")

        elif choice == "2":
            # Batch from file
            file_path = Prompt.ask("输入文件路径（每行一个链接）")

            try:
                urls = BatchProcessor.load_urls_from_file(file_path)
                if not urls:
                    console.print("[yellow]文件中未找到有效链接[/yellow]")
                    continue

                console.print(f"\n[green]找到 {len(urls)} 个链接[/green]")
                processor = BatchProcessor(config_manager)
                await processor.process_urls(urls)

            except FileNotFoundError as e:
                console.print(f"[red]{e}[/red]")

        elif choice == "3":
            # Batch from clipboard
            try:
                text = pyperclip.paste()
                urls = BatchProcessor.load_urls_from_text(text)

                if not urls:
                    console.print("[yellow]剪贴板中未找到链接[/yellow]")
                    continue

                console.print(f"\n[green]找到 {len(urls)} 个链接[/green]")
                for i, url in enumerate(urls, 1):
                    console.print(f"  {i}. {url[:60]}...")

                if Confirm.ask("\n开始批量处理？", default=True):
                    processor = BatchProcessor(config_manager)
                    await processor.process_urls(urls)

            except Exception as e:
                console.print(f"[red]错误: {e}[/red]")

        elif choice == "4":
            show_history()

        elif choice == "5":
            show_config(config_manager)

        elif choice == "6":
            show_notes(config_manager)

        # Pause before showing menu again
        if choice != "0":
            Prompt.ask("\n按回车继续", default="")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        console.print("\n[yellow]已取消[/yellow]")
    except Exception as e:
        console.print(f"\n[red]错误: {e}[/red]")
        sys.exit(1)