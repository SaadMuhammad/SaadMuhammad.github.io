"""Build the portfolio's three language editions from the English pages.

The module name and build_indonesian entry point keep existing build.py files
working. Both translated editions use the same English source and shared media.
"""
from copy import deepcopy
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit, urlunsplit
import xml.etree.ElementTree as ET

import html5lib


LANGUAGES = {"en": "English", "id": "Bahasa Indonesia", "de": "Deutsch"}
SWITCH_LABELS = {"en": "Language", "id": "Bahasa", "de": "Sprache"}
MONTHS = {
    "id": {"May": "Mei", "Aug": "Agu", "Oct": "Okt", "Dec": "Des"},
    "de": {
        "Jan": "Jan.", "Feb": "Feb.", "Mar": "März", "Apr": "Apr.",
        "May": "Mai", "Jun": "Juni", "Jul": "Juli", "Aug": "Aug.",
        "Sep": "Sept.", "Oct": "Okt.", "Nov": "Nov.", "Dec": "Dez.",
    },
}
UNITS = {
    "id": {"entry": "artikel", "entries": "artikel", "image": "gambar",
           "images": "gambar", "photo": "foto", "min read": "menit baca"},
    "de": {"entry": "Eintrag", "entries": "Einträge", "image": "Bild",
           "images": "Bilder", "photo": "Foto", "min read": "Min. Lesezeit"},
}
ENGLISH_LABELS = {"id": "bahasa Inggris", "de": "Englisch"}

SWITCH_STYLE = """
.language-switch{display:inline-flex;align-items:center;gap:3px;border:1px solid var(--line);border-radius:8px;padding:2px;white-space:nowrap}
.nav-links .language-switch a[hreflang]{padding:5px 8px;border:0;border-radius:5px;font-weight:600;line-height:1.55}
.nav-links .language-switch a[aria-current="true"]{background:var(--blue);color:var(--white)}
.nav-links .language-switch a:not([aria-current]):hover{background:var(--mist)}
html:is([lang="id"],[lang="de"]) .hero h1{white-space:normal;text-wrap:balance}
html[lang="de"] :is(h1,h2,h3,.tag,.skill-items li,.skill-tab,.project-banner,.eyebrow){hyphens:auto;overflow-wrap:anywhere}
html[lang="de"] .section-heading{flex-wrap:wrap;row-gap:12px}
html[lang="de"] .section-heading .text-link{white-space:normal}
html[lang="de"] .project-media.has-image{display:flex;flex-direction:column;padding-bottom:0}
html[lang="de"] .project-media.has-image .project-banner{position:static;width:100%;margin-top:auto}
@media(min-width:761px){.header-inner,.nav-links{flex-wrap:wrap}.language-switch{align-self:center}}
@media(min-width:761px) and (max-width:1000px){
  .header-inner{justify-content:center;gap:0 16px;padding-top:10px}
  .header-inner .nav-links{gap:4px 14px;justify-content:center}
  .nav-links>a{padding:10px 0}
}
@media(max-width:760px){
  .nav-links.is-open{max-height:calc(100dvh - 70px);overflow-y:auto}
  .language-switch{align-self:flex-start;margin:6px 0}
}
"""


def localized_path(page, lang):
    return page if lang == "en" else f"/{lang}{page}"


def translator(phrases, lang="id"):
    """Match complete strings first, then handle labels with variable parts."""
    german = lang == "de"
    units = UNITS[lang]

    def translate(text):
        if not text or not text.strip():
            return text
        key = text.strip()
        return text.replace(key, phrase(key), 1)

    def phrase(key):
        if key in phrases:
            return phrases[key]
        if key.endswith(" - Writing & Notes"):
            name = key.removesuffix(" - Writing & Notes")
            return f"{name} — {phrase('Writing & Notes')} ({ENGLISH_LABELS[lang]})"
        if key.endswith(" · Expand →"):
            caption = phrase(key.removesuffix(" · Expand →"))
            return f"{caption} · {phrase('Expand')} →"
        if key.endswith(" — interactive workflow"):
            title = phrase(key.removesuffix(" — interactive workflow"))
            label = "Interaktiver Ablauf" if german else "alur kerja interaktif"
            return f"{title} — {label}"
        if key.endswith(" preview"):
            title = phrase(key.removesuffix(" preview"))
            return f"Vorschau auf {title}" if german else f"Pratinjau {title}"
        if key.endswith(" certificate"):
            name = key.removesuffix(" certificate")
            return f"Zertifikat {name}" if german else f"Sertifikat {name}"
        if key.startswith("Read "):
            title = phrase(key.removeprefix("Read "))
            return f"„{title}“ lesen" if german else f"Baca {title}"
        if key.startswith("Show ") and " at " in key:
            title, company = key[5:].split(" at ", 1)
            if german:
                return f"{phrase(title)} bei {phrase(company)} anzeigen"
            return f"Tampilkan {phrase(title)} di {phrase(company)}"
        match = re.fullmatch(r"(.+?) (?:-|—) (image|photo) (\d+)", key)
        if match:
            name, kind, number = match.groups()
            return f"{phrase(name)} — {units[kind]} {number}"
        match = re.fullmatch(r"Expand image (\d+) →", key)
        if match:
            return f"Bild {match[1]} vergrößern →" if german else f"Perbesar gambar {match[1]} →"
        match = re.fullmatch(r"(\d+) (entry|entries|image|images|min read)", key)
        if match:
            number, unit = match.groups()
            if unit in ("entry", "entries"):
                unit = "entry" if number == "1" else "entries"
            return f"{number} {units[unit]}"
        match = re.fullmatch(r"(\d+) of (\d+)", key)
        if match:
            return f"{match[1]} {'von' if german else 'dari'} {match[2]}"
        if " · " in key:
            return " · ".join(phrase(part) for part in key.split(" · "))
        if re.fullmatch(r"\d{1,2} [A-Za-z]{3} \d{4}", key):
            day, month, year = key.split()
            if german:
                day = f"{int(day)}."
            return f"{day} {MONTHS[lang].get(month, month)} {year}"
        return key

    return translate


def localize_controls(source, tr, lang="id"):
    """Translate the labels main.js and the inline media viewer set after clicks."""
    labels = ("Full screen", "Restore", "Expand", "Copy", "Copied",
              "Select text to copy", "Article diagram")
    for label in labels:
        literal = json.dumps(tr(label), ensure_ascii=False).replace("<", "\\u003c")
        source = source.replace("'" + label + "'", literal)
    singular = json.dumps(UNITS[lang]["entry"], ensure_ascii=False)
    plural = json.dumps(UNITS[lang]["entries"], ensure_ascii=False)
    return source.replace("visible === 1 ? 'entry' : 'entries'",
                          f"visible === 1 ? {singular} : {plural}")


def set_language(doc, page, lang, url, absolute):
    """Replace the original bilingual switch and alternate links exactly once."""
    doc.set("lang", lang)
    head = doc.find("head")
    current = absolute(localized_path(page, lang))
    for link in head.findall("link"):
        if "hreflang" in link.attrib:
            head.remove(link)
        elif link.get("rel") == "canonical":
            link.set("href", current)
    for item in head.findall("meta"):
        if item.get("property") == "og:url":
            item.set("content", current)
    for code in LANGUAGES:
        ET.SubElement(head, "link", rel="alternate", hreflang=code,
                      href=absolute(localized_path(page, code)))
    ET.SubElement(head, "link", rel="alternate", hreflang="x-default", href=absolute(page))
    ET.SubElement(head, "style").text = SWITCH_STYLE

    nav = doc.find(".//nav[@data-navigation]")
    if nav is None:
        raise ValueError(f"Missing portfolio navigation on {page}")
    for elem in list(nav):
        if "language-switch" in elem.get("class", "").split():
            nav.remove(elem)
    switch = ET.SubElement(nav, "span", {
        "class": "language-switch", "role": "group", "aria-label": SWITCH_LABELS[lang]
    })
    for code, name in LANGUAGES.items():
        link = ET.SubElement(switch, "a", href=url(localized_path(page, code)),
                             lang=code, hreflang=code, title=name)
        link.set("aria-label", name)
        if code == lang:
            link.set("aria-current", "true")
        link.text = code.upper()


def translate_page(doc, page, lang, tr, out, public_paths, url, absolute):
    origin = urlsplit(absolute("/"))
    base = url("/").rstrip("/")

    def target(reference, link=False):
        if not reference or reference.startswith(("#", "?", "//")):
            return reference
        dest = urlsplit(urljoin(absolute(page), reference))
        if (dest.scheme, dest.netloc) != (origin.scheme, origin.netloc):
            return reference
        path = dest.path
        if link and path in public_paths:
            path = url(localized_path(public_paths[path], lang))
        elif path == url("/assets/js/main.js"):
            path = url(f"/assets/js/main.{lang}.js")
        elif path.startswith(url("/assets/workflows/")) and path.endswith("/index.html"):
            alternative = path.removesuffix("index.html") + lang + ".html"
            if (out / alternative[len(base):].lstrip("/")).is_file():
                path = alternative
        return urlunsplit(("", "", path, dest.query, dest.fragment))

    def visit(node):
        # Keep code, SVG geometry, scripts and user-supplied markup intact.
        if not isinstance(node.tag, str) or node.tag.startswith("{"):
            return
        if node.tag in {"pre", "code", "style", "script", "textarea", "math"}:
            if node.tag == "script" and node.get("src"):
                node.set("src", target(node.get("src")))
            elif node.tag == "script" and node.text and "'project-media-dialog'" in node.text:
                node.text = localize_controls(node.text, tr, lang)
            return
        node.text = tr(node.text)
        for attr in ("alt", "title", "aria-label", "aria-roledescription", "placeholder", "data-title"):
            if attr in node.attrib:
                node.set(attr, tr(node.get(attr)))
        for attr in ("href", "src", "data-src", "poster"):
            if attr in node.attrib and node.tag != "link":
                node.set(attr, target(node.get(attr), link=node.tag == "a" and attr == "href"))
        if node.tag == "footer":
            node.set("lang", lang)
        if node.tag == "meta" and (node.get("name") == "description" or
                                   node.get("property") in {"og:title", "og:description"}):
            node.set("content", tr(node.get("content")))
        for child in node:
            visit(child)
            child.tail = tr(child.tail)

        if "data-content-card" in node.attrib:
            local = " ".join(s.strip() for s in node.itertext() if s.strip())
            node.set("data-search", node.get("data-search", "") + " " + local.lower())
            topics = json.loads(node.get("data-tags", "[]"))
            tags = list(dict.fromkeys(tr(t) for t in topics))
            node.set("data-tags", json.dumps(tags, ensure_ascii=False))
        if node.tag == "select" and "data-topic" in node.attrib:
            seen = set()
            for option in node.findall("option"):
                value = tr(option.get("value", option.text))
                if value in seen:
                    node.remove(option)
                else:
                    option.set("value", value)
                    seen.add(value)
            if lang == "de":
                # Keep the all-topics option first and sort the translated labels.
                node[:] = sorted(node, key=lambda opt: opt.get("value", "").casefold())
        if node.tag == "article" and "article-row" in node.get("class", "").split():
            article_link = node.find(".//h3/a")
            if article_link is not None and urlsplit(article_link.get("href", "")).netloc:
                article_link.set("hreflang", "en")
                ET.SubElement(article_link, "small").text = " (EN)"
        if "data-inline-workflow" in node.attrib:
            frame = node.find("iframe")
            heading = node.find(".//h2")
            if frame is not None and heading is not None and frame.get("src", "").endswith("/index.html"):
                ET.SubElement(heading, "small").text = f" ({ENGLISH_LABELS[lang]})"

    visit(doc)


def build_indonesian(out, pages, url, absolute):
    """Existing build hook. Generate both translations before sitemap creation."""
    out = Path(out)
    translations = {}
    main_script = out / "assets/js/main.js"
    source_js = main_script.read_text(encoding="utf-8")
    for lang in LANGUAGES:
        if lang == "en":
            continue
        catalog = out.parent / "content" / "i18n" / f"{lang}.json"
        phrases = json.loads(catalog.read_text(encoding="utf-8-sig"))
        translations[lang] = translator(phrases, lang)
        main_script.with_name(f"main.{lang}.js").write_text(
            localize_controls(source_js, translations[lang], lang), encoding="utf-8"
        )

    def page_file(route):
        rel = route.lstrip("/")
        return out / rel if rel.endswith(".html") else out / rel / "index.html"

    routes = tuple(p for p in pages if not p.startswith(("/id/", "/de/")))
    all_routes = (*routes, "/404.html")
    public_paths = {url(p): p for p in all_routes}
    for page in all_routes:
        source = page_file(page).read_text(encoding="utf-8")
        original = html5lib.parse(source, namespaceHTMLElements=False)
        for lang in LANGUAGES:
            doc = deepcopy(original)
            if lang != "en":
                translate_page(doc, page, lang, translations[lang], out, public_paths, url, absolute)
            set_language(doc, page, lang, url, absolute)
            dest = page_file(localized_path(page, lang))
            dest.parent.mkdir(parents=True, exist_ok=True)
            markup = html5lib.serialize(
                doc, tree="etree", omit_optional_tags=False, quote_attr_values="always",
                minimize_boolean_attributes=False, escape_lt_in_attrs=True, resolve_entities=False
            )
            dest.write_text("<!DOCTYPE html>\n" + markup, encoding="utf-8")
    pages[:] = [localized_path(page, lang) for lang in LANGUAGES for page in routes]
