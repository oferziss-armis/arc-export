#!/usr/bin/env python3

import argparse
import datetime
import json
import logging
import os
import subprocess
from datetime import datetime
from pathlib import Path


class Colors:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    UNDERLINE = "\033[4m"

    BLACK = "\033[30m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"
    GREY = "\033[90m"

    @staticmethod
    def Background(color: str) -> str:
        return color.replace("[3", "[4", 1)


class CustomFormatter(logging.Formatter):
    time_format = f"{Colors.GREY}%(asctime)s{Colors.RESET}"
    FORMATS = {
        logging.DEBUG: f"{time_format} {Colors.BOLD}{Colors.CYAN}DEBG{Colors.RESET} %(message)s",
        logging.INFO: f"{time_format} {Colors.BOLD}{Colors.GREEN}INFO{Colors.RESET} %(message)s",
        logging.WARNING: f"{time_format} {Colors.BOLD}{Colors.YELLOW}WARN{Colors.RESET} %(message)s",
        logging.ERROR: f"{time_format} {Colors.BOLD}{Colors.RED}ERRR{Colors.RESET} %(message)s",
        logging.CRITICAL: f"{time_format} {Colors.BOLD}{Colors.Background(Colors.RED)}CRIT{Colors.RESET} %(message)s",
    }

    def format(self, record: any) -> str:
        log_fmt = self.FORMATS.get(record.levelno)
        formatter = logging.Formatter(log_fmt, datefmt="%H:%M")
        return formatter.format(record)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="reads Arc Browser JSON data, converts it to HTML, and writes the output to a specified file."
    )
    parser.add_argument("-s", "--silent", action="store_true", help="silence output")
    parser.add_argument(
        "-o", "--output", type=Path, required=False, help="specify the output file path"
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        default=False,
        help="enable verbose output",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="print the git short hash and commit time",
    )

    args = parser.parse_args()

    if args.silent:
        logging.disable(logging.CRITICAL)
    else:
        setup_logging(args.verbose)

    if args.version:
        commit_hash, commit_time = get_version()
        if commit_hash is None or commit_time is None:
            logging.critical("Could not fetch Git metadata.")
            return
        print(
            f"{Colors.BOLD}GIT TIME{Colors.RESET} | {Colors.GREEN}{commit_time.strftime('%Y-%m-%d')}{Colors.RESET} [{Colors.YELLOW}{int(commit_time.timestamp())}{Colors.RESET}]"
        )
        print(
            f"{Colors.BOLD}GIT HASH{Colors.RESET} | {Colors.MAGENTA}{commit_hash}{Colors.RESET}"
        )
        return

    data: dict = read_json()
    html: str = convert_json_to_html(data)
    write_html(html, args.output)
    logging.info("Done!")


def setup_logging(is_verbose: bool) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(CustomFormatter())
    logging.basicConfig(level=logging.DEBUG, handlers=[handler])

    if is_verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    else:
        logging.getLogger().setLevel(logging.INFO)


def get_version() -> tuple[str, datetime]:
    try:
        commit_hash: str = (
            subprocess.check_output(["git", "rev-parse", "--short", "HEAD"])
            .decode("utf-8")
            .strip()
        )
        commit_time_str: str = (
            subprocess.check_output(["git", "log", "-1", "--format=%ct"])
            .decode("utf-8")
            .strip()
        )
        commit_time = datetime.fromtimestamp(int(commit_time_str))
    except Exception:
        commit_hash = None
        commit_time = None

    return commit_hash, commit_time


def read_json() -> dict:
    logging.info("Reading JSON...")

    filename: Path = Path("StorableSidebar.json")
    if os.name == "nt":
        arc_root_parent_path: Path = Path(
            os.path.expanduser(r"~\AppData\Local\Packages")
        )
        arc_root_paths: list[Path] = [
            f
            for f in arc_root_parent_path.glob("*")
            if f.name.startswith("TheBrowserCompany.Arc")
        ]
        if len(arc_root_paths) != 1:
            raise FileNotFoundError

        library_path: Path = Path(
            arc_root_paths[0].joinpath(r"LocalCache\Local\Arc")
        ).joinpath(filename)

    else:
        library_path: Path = Path(
            os.path.expanduser("~/Library/Application Support/Arc/")
        ).joinpath(filename)

    data: dict = {}

    if filename.exists():
        with filename.open("r", encoding="utf-8") as f:
            logging.debug(f"Found {filename} in current directory.")
            data = json.load(f)

    elif library_path.exists():
        with library_path.open("r", encoding="utf-8") as f:
            logging.debug(f"Found {filename} in Library directory.")
            data = json.load(f)

    else:
        logging.critical(
            '> File not found. Look for the "StorableSidebar.json" '
            '  file within the "~/Library/Application Support/Arc/" folder.'
        )
        raise FileNotFoundError

    return data


def convert_json_to_html(json_data: dict) -> str:
    containers: list = json_data["sidebar"]["containers"]
    try:
        target: int = next(i + 1 for i, c in enumerate(containers) if "global" in c)
    except StopIteration:
        raise ValueError("No container with 'global' found in the sidebar data")

    spaces: dict = get_spaces(json_data["sidebar"]["containers"][target]["spaces"])
    items: list = json_data["sidebar"]["containers"][target]["items"]

    bookmarks: dict = convert_to_bookmarks(spaces, items)
    html_content: str = convert_bookmarks_to_html(bookmarks)

    return html_content


def get_spaces(spaces: list) -> dict:
    logging.info("Getting spaces...")

    spaces_names: dict = {"pinned": {}, "unpinned": {}}
    spaces_count: int = 0
    n: int = 1

    for space in spaces:
        if "title" in space:
            title: str = space["title"]
        else:
            title: str = "Space " + str(n)
            n += 1

        # TODO: Find a better way to determine if a space is pinned or not
        if isinstance(space, dict):
            containers: list = space["newContainerIDs"]

            for i in range(len(containers)):
                if isinstance(containers[i], dict):
                    if "pinned" in containers[i]:
                        spaces_names["pinned"][str(containers[i + 1])]: str = title
                    elif "unpinned" in containers[i]:
                        spaces_names["unpinned"][str(containers[i + 1])]: str = title

            spaces_count += 1

    logging.debug(f"Found {spaces_count} spaces.")

    return spaces_names


def convert_to_bookmarks(spaces: dict, items: list) -> dict:
    logging.info("Converting to bookmarks...")

    bookmarks: dict = {"bookmarks": []}
    bookmarks_count: int = 0
    item_dict: dict = {item["id"]: item for item in items if isinstance(item, dict)}

    def recurse_into_children(parent_id: str) -> list:
        nonlocal bookmarks_count
        children: list = []
        for item_id, item in item_dict.items():
            if item.get("parentID") == parent_id:
                if "data" in item and "tab" in item["data"]:
                    children.append(
                        {
                            "title": item.get("title", None)
                            or item["data"]["tab"].get("savedTitle", ""),
                            "type": "bookmark",
                            "url": item["data"]["tab"].get("savedURL", ""),
                        }
                    )
                    bookmarks_count += 1
                elif "title" in item:
                    child_folder: dict = {
                        "title": item["title"],
                        "type": "folder",
                        "children": recurse_into_children(item_id),
                    }
                    children.append(child_folder)
        return children

    for space_id, space_name in spaces["pinned"].items():
        space_folder: dict = {
            "title": space_name,
            "type": "folder",
            "children": recurse_into_children(space_id),
        }
        bookmarks["bookmarks"].append(space_folder)

    logging.debug(f"Found {bookmarks_count} bookmarks.")

    return bookmarks


def convert_bookmarks_to_html(bookmarks: dict) -> str:
    logging.info("Converting bookmarks to HTML...")

    # Count total bookmarks and folders
    def count_items(items: list) -> tuple[int, int]:
        bookmark_count = 0
        folder_count = 0
        for item in items:
            if item["type"] == "folder":
                folder_count += 1
                child_bookmarks, child_folders = count_items(item["children"])
                bookmark_count += child_bookmarks
                folder_count += child_folders
            elif item["type"] == "bookmark":
                bookmark_count += 1
        return bookmark_count, folder_count

    total_bookmarks, total_folders = count_items(bookmarks["bookmarks"])

    # Convert bookmarks to JSON for JavaScript
    import json
    bookmarks_json = json.dumps(bookmarks["bookmarks"], ensure_ascii=False)

    html_str = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Arc Bookmarks - Interactive Explorer</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }}

        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            border-radius: 16px;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
            overflow: hidden;
        }}

        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            text-align: center;
        }}

        .header h1 {{
            font-size: 2.5em;
            margin-bottom: 10px;
            font-weight: 700;
        }}

        .stats {{
            display: flex;
            justify-content: center;
            gap: 30px;
            margin-top: 20px;
            font-size: 0.95em;
        }}

        .stat {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}

        .stat-icon {{
            font-size: 1.2em;
        }}

        .controls {{
            padding: 20px 30px;
            background: #f8f9fa;
            border-bottom: 1px solid #e0e0e0;
        }}

        .search-box {{
            width: 100%;
            padding: 12px 20px;
            font-size: 16px;
            border: 2px solid #ddd;
            border-radius: 8px;
            transition: all 0.3s;
        }}

        .search-box:focus {{
            outline: none;
            border-color: #667eea;
            box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
        }}

        .toolbar {{
            display: flex;
            gap: 10px;
            margin-top: 15px;
            flex-wrap: wrap;
        }}

        .btn {{
            padding: 8px 16px;
            border: none;
            border-radius: 6px;
            cursor: pointer;
            font-size: 14px;
            transition: all 0.3s;
            background: white;
            border: 1px solid #ddd;
        }}

        .btn:hover {{
            background: #667eea;
            color: white;
            border-color: #667eea;
        }}

        .content {{
            padding: 30px;
            max-height: 70vh;
            overflow-y: auto;
        }}

        .tree {{
            list-style: none;
        }}

        .tree-item {{
            margin: 5px 0;
        }}

        .folder {{
            cursor: pointer;
            padding: 8px;
            border-radius: 6px;
            transition: background 0.2s;
            display: flex;
            align-items: center;
            gap: 8px;
            user-select: none;
        }}

        .folder:hover {{
            background: #f0f0f0;
        }}

        .folder-icon {{
            font-size: 1.1em;
            transition: transform 0.3s;
            display: inline-block;
        }}

        .folder-icon.expanded {{
            transform: rotate(90deg);
        }}

        .folder-title {{
            font-weight: 600;
            color: #333;
        }}

        .folder-count {{
            color: #888;
            font-size: 0.85em;
            margin-left: auto;
        }}

        .children {{
            margin-left: 25px;
            display: none;
            border-left: 2px solid #e0e0e0;
            padding-left: 10px;
        }}

        .children.expanded {{
            display: block;
        }}

        .bookmark {{
            padding: 8px;
            border-radius: 6px;
            transition: all 0.2s;
            display: flex;
            align-items: center;
            gap: 8px;
        }}

        .bookmark:hover {{
            background: #f8f9ff;
            transform: translateX(5px);
        }}

        .bookmark-icon {{
            font-size: 1em;
            color: #667eea;
        }}

        .bookmark-link {{
            color: #333;
            text-decoration: none;
            flex: 1;
        }}

        .bookmark-link:hover {{
            color: #667eea;
            text-decoration: underline;
        }}

        .bookmark-url {{
            font-size: 0.75em;
            color: #888;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            max-width: 300px;
        }}

        .hidden {{
            display: none !important;
        }}

        .no-results {{
            text-align: center;
            padding: 40px;
            color: #888;
            font-size: 1.1em;
        }}

        .highlight {{
            background-color: #ffeb3b;
            padding: 2px 4px;
            border-radius: 3px;
        }}

        ::-webkit-scrollbar {{
            width: 10px;
        }}

        ::-webkit-scrollbar-track {{
            background: #f1f1f1;
        }}

        ::-webkit-scrollbar-thumb {{
            background: #888;
            border-radius: 5px;
        }}

        ::-webkit-scrollbar-thumb:hover {{
            background: #555;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📚 Arc Bookmarks Explorer</h1>
            <div class="stats">
                <div class="stat">
                    <span class="stat-icon">📁</span>
                    <span><strong>{total_folders}</strong> Folders</span>
                </div>
                <div class="stat">
                    <span class="stat-icon">🔖</span>
                    <span><strong>{total_bookmarks}</strong> Bookmarks</span>
                </div>
            </div>
        </div>

        <div class="controls">
            <input type="text" id="searchBox" class="search-box" placeholder="🔍 Search bookmarks and folders...">
            <div class="toolbar">
                <button class="btn" id="expandAll">Expand All</button>
                <button class="btn" id="collapseAll">Collapse All</button>
                <button class="btn" id="exportClassic">Export Classic Format</button>
            </div>
        </div>

        <div class="content">
            <ul class="tree" id="bookmarkTree"></ul>
            <div class="no-results hidden" id="noResults">No bookmarks found matching your search.</div>
        </div>
    </div>

    <script>
        const bookmarksData = {bookmarks_json};
        let searchTerm = '';

        function escapeHtml(text) {{
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }}

        function highlightText(text, search) {{
            if (!search) return escapeHtml(text);
            const regex = new RegExp(`(${{search.replace(/[.*+?^${{}}()|[\\]\\\\]/g, '\\\\$&')}})`, 'gi');
            return escapeHtml(text).replace(regex, '<span class="highlight">$1</span>');
        }}

        function countItems(items) {{
            let count = 0;
            items.forEach(item => {{
                if (item.type === 'bookmark') {{
                    count++;
                }} else if (item.type === 'folder') {{
                    count += countItems(item.children);
                }}
            }});
            return count;
        }}

        function matchesSearch(item, search) {{
            if (!search) return true;
            const searchLower = search.toLowerCase();

            if (item.title && item.title.toLowerCase().includes(searchLower)) {{
                return true;
            }}

            if (item.type === 'bookmark' && item.url && item.url.toLowerCase().includes(searchLower)) {{
                return true;
            }}

            if (item.type === 'folder' && item.children) {{
                return item.children.some(child => matchesSearch(child, search));
            }}

            return false;
        }}

        function renderBookmark(bookmark) {{
            const li = document.createElement('li');
            li.className = 'tree-item bookmark';

            const icon = document.createElement('span');
            icon.className = 'bookmark-icon';
            icon.textContent = '🔖';

            const link = document.createElement('a');
            link.className = 'bookmark-link';
            link.href = bookmark.url;
            link.target = '_blank';
            link.innerHTML = highlightText(bookmark.title || 'Untitled', searchTerm);

            const url = document.createElement('span');
            url.className = 'bookmark-url';
            url.textContent = bookmark.url;

            li.appendChild(icon);
            li.appendChild(link);
            li.appendChild(url);

            if (!matchesSearch(bookmark, searchTerm)) {{
                li.classList.add('hidden');
            }}

            return li;
        }}

        function renderFolder(folder) {{
            const li = document.createElement('li');
            li.className = 'tree-item';

            const folderDiv = document.createElement('div');
            folderDiv.className = 'folder';

            const icon = document.createElement('span');
            icon.className = 'folder-icon';
            icon.textContent = '▶';

            const title = document.createElement('span');
            title.className = 'folder-title';
            title.innerHTML = highlightText(folder.title, searchTerm);

            const count = document.createElement('span');
            count.className = 'folder-count';
            const itemCount = countItems(folder.children);
            count.textContent = `(${{itemCount}})`;

            folderDiv.appendChild(icon);
            folderDiv.appendChild(title);
            folderDiv.appendChild(count);

            const childrenUl = document.createElement('ul');
            childrenUl.className = 'children';

            folder.children.forEach(child => {{
                if (child.type === 'folder') {{
                    childrenUl.appendChild(renderFolder(child));
                }} else if (child.type === 'bookmark') {{
                    childrenUl.appendChild(renderBookmark(child));
                }}
            }});

            folderDiv.addEventListener('click', (e) => {{
                e.stopPropagation();
                icon.classList.toggle('expanded');
                childrenUl.classList.toggle('expanded');
            }});

            li.appendChild(folderDiv);
            li.appendChild(childrenUl);

            if (!matchesSearch(folder, searchTerm)) {{
                li.classList.add('hidden');
            }}

            return li;
        }}

        function renderTree() {{
            const tree = document.getElementById('bookmarkTree');
            const noResults = document.getElementById('noResults');
            tree.innerHTML = '';

            let hasResults = false;
            bookmarksData.forEach(item => {{
                if (item.type === 'folder') {{
                    const folderElement = renderFolder(item);
                    tree.appendChild(folderElement);
                    if (!folderElement.classList.contains('hidden')) {{
                        hasResults = true;
                    }}
                }} else if (item.type === 'bookmark') {{
                    const bookmarkElement = renderBookmark(item);
                    tree.appendChild(bookmarkElement);
                    if (!bookmarkElement.classList.contains('hidden')) {{
                        hasResults = true;
                    }}
                }}
            }});

            tree.classList.toggle('hidden', !hasResults);
            noResults.classList.toggle('hidden', hasResults);
        }}

        function expandAll() {{
            document.querySelectorAll('.folder-icon').forEach(icon => {{
                icon.classList.add('expanded');
            }});
            document.querySelectorAll('.children').forEach(children => {{
                children.classList.add('expanded');
            }});
        }}

        function collapseAll() {{
            document.querySelectorAll('.folder-icon').forEach(icon => {{
                icon.classList.remove('expanded');
            }});
            document.querySelectorAll('.children').forEach(children => {{
                children.classList.remove('expanded');
            }});
        }}

        function exportClassicFormat() {{
            const classicHtml = generateClassicHtml(bookmarksData);
            const blob = new Blob([classicHtml], {{ type: 'text/html' }});
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'arc_bookmarks_classic.html';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
        }}

        function generateClassicHtml(items) {{
            let html = `<!DOCTYPE NETSCAPE-Bookmark-file-1>
<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">
<TITLE>Bookmarks</TITLE>
<H1>Bookmarks</H1>
<DL><p>`;

            function traverse(items, level) {{
                const indent = '\\t'.repeat(level);
                items.forEach(item => {{
                    if (item.type === 'folder') {{
                        html += `\\n${{indent}}<DT><H3>${{escapeHtml(item.title)}}</H3>`;
                        html += `\\n${{indent}}<DL><p>`;
                        traverse(item.children, level + 1);
                        html += `\\n${{indent}}</DL><p>`;
                    }} else if (item.type === 'bookmark') {{
                        html += `\\n${{indent}}<DT><A HREF="${{escapeHtml(item.url)}}">${{escapeHtml(item.title)}}</A>`;
                    }}
                }});
            }}

            traverse(items, 1);
            html += '\\n</DL><p>';
            return html;
        }}

        document.getElementById('searchBox').addEventListener('input', (e) => {{
            searchTerm = e.target.value;
            renderTree();
            if (searchTerm) {{
                expandAll();
            }}
        }});

        document.getElementById('expandAll').addEventListener('click', expandAll);
        document.getElementById('collapseAll').addEventListener('click', collapseAll);
        document.getElementById('exportClassic').addEventListener('click', exportClassicFormat);

        renderTree();
    </script>
</body>
</html>"""

    logging.debug("HTML converted.")

    return html_str


def write_html(html_content: str, output: Path = None) -> None:
    logging.info("Writing HTML...")

    if output is not None:
        output_file: Path = output
    else:
        current_date: str = datetime.now().strftime("%Y_%m_%d")
        output_file: Path = Path("arc_bookmarks_" + current_date).with_suffix(".html")

    with output_file.open("w", encoding="utf-8") as f:
        f.write(html_content)

    logging.debug(f"HTML written to {output_file}.")


if __name__ == "__main__":
    main()
