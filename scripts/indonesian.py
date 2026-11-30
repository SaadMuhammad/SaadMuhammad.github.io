"""Build an Indonesian counterpart from each page rendered by the portfolio."""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

import html5lib


MONTHS = {"May": "Mei", "Aug": "Agu", "Oct": "Okt", "Dec": "Des"}
SWITCH_STYLE = """
:where(.language-switch){display:inline-flex;align-items:center;gap:2px;border:1px solid var(--line);border-radius:8px;padding:2px}
.language-switch a[hreflang]{padding:4px 8px;border-radius:5px}
.language-switch a[hreflang][aria-current="true"]{background:var(--blue);color:white}
html[lang="id"] .hero h1{white-space:normal;text-wrap:balance}
@media(min-width:761px){.header-inner,.nav-links{flex-wrap:wrap}}
"""


def translator(phrases):
    def translate(text):
        if not text or not text.strip():
            return text
        key = text.strip()
        value = phrase(key)
        return text.replace(key, value, 1)

    def phrase(key):
        if key in phrases:
            return phrases[key]
        if key.endswith(" - Writing & Notes"):
            return key.removesuffix(" - Writing & Notes") + " — Tulisan & Catatan (bahasa Inggris)"
        if key.endswith(" · Expand →"):
            return phrase(key.removesuffix(" · Expand →")) + " · Perbesar →"
        if key.endswith(" — interactive workflow"):
            return phrase(key.removesuffix(" — interactive workflow")) + " — alur kerja interaktif"
        if key.endswith(" preview"):
            return "Pratinjau " + phrase(key.removesuffix(" preview"))
        if key.endswith(" certificate"):
            return "Sertifikat " + key.removesuffix(" certificate")
        if key.startswith("Read "):
            return "Baca " + phrase(key.removeprefix("Read "))
        if key.startswith("Show ") and " at " in key:
            title, company = key[5:].split(" at ", 1)
            return "Tampilkan " + phrase(title) + " di " + phrase(company)
        match = re.fullmatch(r"(.+?) (?:-|—) (?:image|photo) (\d+)", key)
        if match:
            return f"{phrase(match[1])} — {'foto' if ' photo ' in key else 'gambar'} {match[2]}"
        match = re.fullmatch(r"Expand image (\d+) →", key)
        if match:
            return f"Perbesar gambar {match[1]} →"
        match = re.fullmatch(r"(\d+) (entry|entries|image|images|min read)", key)
        if match:
            unit = {"entry": "artikel", "entries": "artikel", "image": "gambar",
                    "images": "gambar", "min read": "menit baca"}[match[2]]
            return f"{match[1]} {unit}"
        match = re.fullmatch(r"(\d+) of (\d+)", key)
        if match:
            return f"{match[1]} dari {match[2]}"
        if " · " in key:
            return " · ".join(phrase(part) for part in key.split(" · "))
        if re.fullmatch(r"\d{1,2} [A-Za-z]{3} \d{4}", key):
            day, month, year = key.split()
            return f"{day} {MONTHS.get(month, month)} {year}"
        return key

    return translate


def localize_controls(source, tr):
    # Only the portfolio's two scripts write these labels after a click.
    labels = ("Full screen", "Restore", "Expand", "Copy", "Copied",
              "Select text to copy", "Article diagram")
    for label in labels:
        source = source.replace("'" + label + "'", json.dumps(tr(label), ensure_ascii=False))
    return source.replace("${visible === 1 ? 'entry' : 'entries'}", "entri")


def build_indonesian(out, pages, url, absolute):
    """Call after the English pages exist, just before writing the sitemap."""
    out = Path(out)
    catalog = out.parent / "content" / "i18n" / "id.json"
    tr = translator(json.loads(catalog.read_text(encoding="utf-8")))
    routes = tuple(p for p in pages if not p.startswith("/id/"))
    all_routes = (*routes, "/404.html")
    public_paths = {url(p): p for p in all_routes}
    origin = urlsplit(absolute("/"))
    base = url("/").rstrip("/")
    main_script = out / "assets/js/main.js"
    (main_script.parent / "main.id.js").write_text(
        localize_controls(main_script.read_text(encoding="utf-8"), tr), encoding="utf-8"
    )

    def page_file(route):
        rel = route.lstrip("/")
        return out / rel if rel.endswith(".html") else out / rel / "index.html"

    def target(reference, page, link=False):
        if not reference or reference.startswith(("#", "?", "//")):
            return reference
        dest = urlsplit(urljoin(absolute(page), reference))
        if (dest.scheme, dest.netloc) != (origin.scheme, origin.netloc):
            return reference
        path = dest.path
        if link and path in public_paths:
            path = url("/id" + public_paths[path])
        elif path == url("/assets/js/main.js"):
            path = url("/assets/js/main.id.js")
        elif path.startswith(url("/assets/workflows/")) and path.endswith("/index.html"):
            alternative = path.removesuffix("index.html") + "id.html"
            if (out / alternative[len(base):].lstrip("/")).is_file():
                path = alternative
        return urlunsplit(("", "", path, dest.query, dest.fragment))

    def translate_node(node, page):
        # Opaque artwork and code keep their own text, geometry, and case.
        if not isinstance(node.tag, str) or node.tag.startswith("{"):
            return
        if node.tag in {"pre", "code", "style", "script", "textarea", "math"}:
            if node.tag == "script" and node.get("src"):
                node.set("src", target(node.get("src"), page))
            elif node.tag == "script" and node.text and "'project-media-dialog'" in node.text:
                node.text = localize_controls(node.text, tr)
            return
        node.text = tr(node.text)
        for attr in ("alt", "title", "aria-label", "aria-roledescription", "placeholder", "data-title"):
            if attr in node.attrib:
                node.set(attr, tr(node.get(attr)))
        for attr in ("href", "src", "data-src", "poster"):
            if attr in node.attrib and node.tag != "link":
                node.set(attr, target(node.get(attr), page, link=node.tag == "a" and attr == "href"))
        if node.tag == "footer":
            node.set("lang", "id")
        if node.tag == "meta" and (node.get("name") == "description" or
                                    node.get("property") in {"og:title", "og:description"}):
            node.set("content", tr(node.get("content")))
        for child in node:
            translate_node(child, page)
            child.tail = tr(child.tail)
        if "data-content-card" in node.attrib:
            local = " ".join(s.strip() for s in node.itertext() if s.strip())
            node.set("data-search", node.get("data-search", "") + " " + local.lower())
            topics = json.loads(node.get("data-tags", "[]"))
            node.set("data-tags", json.dumps(list(dict.fromkeys(tr(t) for t in topics)), ensure_ascii=False))
        if node.tag == "select" and "data-topic" in node.attrib:
            # Multiple original spellings can share one translated topic.
            seen = set()
            for option in node.findall("option"):
                value = tr(option.get("value", option.text))
                if value in seen:
                    node.remove(option)
                else:
                    option.set("value", value)
                    seen.add(value)
        if node.tag == "article" and "article-row" in node.get("class", "").split():
            article_link = node.find(".//h3/a")
            if article_link is not None and urlsplit(article_link.get("href", "")).netloc:
                article_link.set("hreflang", "en")
                ET.SubElement(article_link, "small").text = " (EN)"
        if "data-inline-workflow" in node.attrib:
            frame = node.find("iframe")
            heading = node.find(".//h2")
            if frame is not None and heading is not None and frame.get("src", "").endswith("/index.html"):
                ET.SubElement(heading, "small").text = " (bahasa Inggris)"

    def set_language(doc, page, lang):
        doc.set("lang", lang)
        head = doc.find("head")
        for item in list(head.findall("link")):
            if "hreflang" in item.attrib:
                head.remove(item)
        current = page if lang == "en" else "/id" + page
        for item in head.findall("link"):
            if item.get("rel") == "canonical":
                item.set("href", absolute(current))
        for item in head.findall("meta"):
            if item.get("property") == "og:url":
                item.set("content", absolute(current))
        for code, route in (("en", page), ("id", "/id" + page), ("x-default", page)):
            ET.SubElement(head, "link", rel="alternate", hreflang=code, href=absolute(route))
        ET.SubElement(head, "style").text = SWITCH_STYLE
        nav = doc.find(".//nav[@data-navigation]")
        if nav is None:
            raise ValueError(f"Missing portfolio navigation on {page}")
        for elem in list(nav):
            if "language-switch" in elem.get("class", "").split():
                nav.remove(elem)
        switch = ET.SubElement(nav, "span", {"class": "language-switch", "role": "group",
                               "aria-label": "Bahasa" if lang == "id" else "Language"})
        for code, route, name in (("en", page, "English"), ("id", "/id" + page, "Bahasa Indonesia")):
            link = ET.SubElement(switch, "a", href=url(route), lang=code, hreflang=code)
            link.set("aria-label", name)
            if code == lang:
                link.set("aria-current", "true")
            link.text = code.upper()

    for page in all_routes:
        path = page_file(page)
        source = path.read_text(encoding="utf-8")
        for lang in ("en", "id"):
            doc = html5lib.parse(source, namespaceHTMLElements=False)
            if lang == "id":
                translate_node(doc, page)
            set_language(doc, page, lang)
            dest = path if lang == "en" else page_file("/id" + page)
            dest.parent.mkdir(parents=True, exist_ok=True)
            markup = html5lib.serialize(doc, tree="etree", omit_optional_tags=False,
                                        quote_attr_values="always", minimize_boolean_attributes=False,
                                        escape_lt_in_attrs=True, resolve_entities=False)
            dest.write_text("<!DOCTYPE html>\n" + markup, encoding="utf-8")
    pages.extend("/id" + p for p in routes)
