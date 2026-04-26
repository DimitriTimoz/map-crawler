import argparse
import json
import re
import time
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup


BASE_URL = "https://www.minecraft-schematics.com"


def fetch_html(url):
    request = Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        },
    )
    with urlopen(request, timeout=20) as response:
        return response.read().decode("utf-8", errors="replace")


def build_latest_url(page):
    # Canonical pagination form used by the site.
    return f"{BASE_URL}/latest/{page}/"


def parse_total_pages(soup):
    page_numbers = []
    for anchor in soup.find_all("a", href=True):
        match = re.search(r"/latest/(\d+)/", anchor["href"])
        if match:
            page_numbers.append(int(match.group(1)))
    return max(page_numbers) if page_numbers else 1


def parse_formats(card):
    formats = []
    for button in card.select("button.btn"):
        classes = button.get("class", [])
        formats.extend(cls for cls in classes if cls.startswith("format_"))
    return sorted(set(formats))


def parse_schematics_from_html(html, page):
    soup = BeautifulSoup(html, "html.parser")
    items = []

    for card in soup.find_all("div", class_=re.compile(r"\bspan4\b")):
        heading = card.find("h3")
        if not heading:
            continue

        anchor = heading.find("a", href=re.compile(r"/schematic/"))
        if not anchor:
            continue

        title = anchor.text.strip()
        relative_link = anchor.get("href", "").strip()
        if not relative_link:
            continue

        link = relative_link if relative_link.startswith("http") else BASE_URL + relative_link
        match = re.search(r"/schematic/(\d+)/", link)
        schematic_id = int(match.group(1)) if match else None

        image = card.find("img")
        image_url = image.get("src", "").strip() if image else ""

        formats = parse_formats(card)
        is_paid = "format_non_free" in formats

        items.append(
            {
                "id": schematic_id,
                "title": title,
                "url": link,
                "page": page,
                "image_url": image_url,
                "formats": formats,
                "is_paid": is_paid,
            }
        )

    return items, soup


def crawl_all_latest_schematics(free_only=True, max_pages=None, delay_seconds=0.25):
    print("Loading pagination from minecraft-schematics.com...")
    first_html = fetch_html(build_latest_url(1))
    first_items, first_soup = parse_schematics_from_html(first_html, page=1)

    total_pages = parse_total_pages(first_soup)
    if max_pages is not None:
        total_pages = min(total_pages, max_pages)

    all_items = []
    seen_urls = set()

    def add_items(items):
        for item in items:
            if free_only and item["is_paid"]:
                continue
            if item["url"] in seen_urls:
                continue
            seen_urls.add(item["url"])
            all_items.append(item)

    add_items(first_items)

    for page in range(2, total_pages + 1):
        print(f"Loading page {page}/{total_pages}...")
        try:
            html = fetch_html(build_latest_url(page))
        except Exception as e:
            print(f"Warning: failed page {page}: {e}")
            continue

        items, _ = parse_schematics_from_html(html, page=page)
        add_items(items)
        time.sleep(delay_seconds)

    return {
        "source": f"{BASE_URL}/latest/",
        "total_pages_crawled": total_pages,
        "free_only": free_only,
        "count": len(all_items),
        "items": all_items,
    }


def save_json(data, output_path):
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def parse_args():
    parser = argparse.ArgumentParser(description="Crawl minecraft-schematics latest pages")
    parser.add_argument("--all", action="store_true", help="Include paid schematics")
    parser.add_argument("--output", default="schematics.json", help="Output JSON file path")
    parser.add_argument("--max-pages", type=int, default=None, help="Limit pages for testing")
    parser.add_argument("--delay", type=float, default=0.25, help="Delay between page requests")
    return parser.parse_args()


def main():
    args = parse_args()
    free_only = not args.all

    data = crawl_all_latest_schematics(
        free_only=free_only,
        max_pages=args.max_pages,
        delay_seconds=max(0.0, args.delay),
    )
    save_json(data, args.output)

    mode = "free-only" if free_only else "all"
    print(
        f"Saved {data['count']} schematics ({mode}) from {data['total_pages_crawled']} pages to {args.output}"
    )


if __name__ == "__main__":
    main()
