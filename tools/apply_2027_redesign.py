#!/usr/bin/env python3
"""Apply the 2027 layout, theme, and P1 to P6 feature pass.

Safe to rerun. Does not delete pages or listings. Does not invent facts.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://shoplocalhanceville.github.io/"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def concat_css() -> None:
    style = ROOT / "style.css"
    theme = ROOT / "theme-2027.css"
    current = read(style)
    marker = "/* Hanceville Entertainment and Shopping, 2027 layout and theme."
    if marker not in current:
        write(style, current.rstrip() + "\n\n" + read(theme))
    place = ROOT / "place.css"
    place_txt = read(place)
    extra = """
/* 2027 place and category surfaces */
.pl-logo{border-color:var(--p2,#5b21b6)}
.pl-tile{background:var(--card,#fff);border-color:var(--line,#d5cde4);border-radius:16px}
.pl-ini{background:#5b21b6}
.pl-tabs a[aria-current="page"]{background:#5b21b6}
"""
    if "2027 place and category surfaces" not in place_txt:
        write(place, place_txt.rstrip() + "\n" + extra)
    assistant = ROOT / "assistant.css"
    as_txt = read(assistant)
    as_extra = """
/* 2027 assistant contrast */
.ws5-ask-btn{background:#5b21b6;color:#fff}
.ws5-assistant{background:#14111c;border-color:#5b21b6}
"""
    if "2027 assistant contrast" not in as_txt:
        write(assistant, as_txt.rstrip() + "\n" + as_extra)


def extract_home_css(index_html: str) -> str:
    blocks = re.findall(r"<style>(.*?)</style>", index_html, flags=re.S)
    return "\n\n".join(b.strip() for b in blocks) + "\n\n" + read(ROOT / "home-2027.css")


def featured_items(listings: list[dict], source_items: list[dict]) -> list[dict]:
    by_name = {}
    for item in source_items:
        node = item.get("item") or {}
        name = node.get("name")
        if name:
            by_name[name] = item
    picks = []
    for row in listings:
        if row.get("name") == "Cut N Up Barber and Style" and row.get("logo"):
            picks.append(row)
            break
    for row in listings:
        if len(picks) >= 12:
            break
        if row.get("logo") and row not in picks:
            picks.append(row)
    out = []
    for i, row in enumerate(picks, 1):
        src = by_name.get(row["name"])
        if src:
            item = dict(src)
            item["position"] = i
            out.append(item)
        else:
            node = {
                "@type": "Organization",
                "@id": BASE + "#listing-" + re.sub(r"[^a-z0-9]+", "-", row["name"].lower()).strip("-"),
                "name": row["name"],
            }
            if row.get("description"):
                node["description"] = row["description"]
            if row.get("website"):
                node["url"] = row["website"]
            out.append({"@type": "ListItem", "position": i, "item": node})
    return out


def move_jsonld(index_html: str) -> tuple[str, dict]:
    m = re.search(
        r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
        index_html,
        flags=re.S,
    )
    if not m:
        raise SystemExit("homepage JSON-LD block not found")
    data = json.loads(m.group(1))
    graph = data.get("@graph") or []
    website = next(n for n in graph if n.get("@type") == "WebSite")
    org = next(n for n in graph if n.get("@type") == "Organization")
    itemlist = next(n for n in graph if n.get("@type") == "ItemList")
    listings_js = read(ROOT / "data.js")
    lm = re.search(r"window\.SLH_LISTINGS = (\[.*?\]);\n", listings_js, re.S)
    listings = json.loads(lm.group(1)) if lm else []
    featured = featured_items(listings, itemlist.get("itemListElement") or [])
    small = {
        "@context": "https://schema.org",
        "@graph": [
            website,
            org,
            {
                "@type": "ItemList",
                "@id": BASE + "#featured",
                "name": "Featured Hanceville and Cullman County listings",
                "numberOfItems": len(featured),
                "itemListElement": featured,
            },
        ],
    }
    new_block = (
        '<script type="application/ld+json">\n'
        + json.dumps(small, ensure_ascii=False, indent=1)
        + "\n</script>"
    )
    index_html = index_html[: m.start()] + new_block + index_html[m.end() :]
    full = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "@id": BASE + "directory.html#full-directory",
        "name": itemlist.get("name") or "Hanceville and Cullman County local directory",
        "numberOfItems": itemlist.get("numberOfItems") or len(itemlist.get("itemListElement") or []),
        "itemListElement": itemlist.get("itemListElement") or [],
    }
    return index_html, {"full": full, "listings": listings, "source_items": itemlist.get("itemListElement") or []}


def inject_ld(html: str, obj: dict) -> str:
    tag = '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "</script>"
    if '"@id": "https://shoplocalhanceville.github.io/directory.html#full-directory"' in html:
        return html
    if '"@id":"' + obj.get("@id", "") + '"' in html.replace(" ", ""):
        return html
    if obj.get("@id") and obj["@id"] in html:
        return html
    return html.replace("</head>", tag + "\n</head>", 1)


def category_lists(payload: dict) -> None:
    listings = payload["listings"]
    source_items = payload["source_items"]
    by_name = {}
    for item in source_items:
        node = item.get("item") or {}
        if node.get("name"):
            by_name[node["name"]] = node
    cats: dict[str, list] = {}
    for row in listings:
        cats.setdefault(row.get("category") or "Other", []).append(row)

    def slug(s: str) -> str:
        return re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", (s or "").lower()))

    for cat, rows in cats.items():
        path = ROOT / f"category-{slug(cat)}.html"
        if not path.exists():
            continue
        html = read(path)
        elements = []
        for i, row in enumerate(rows, 1):
            node = by_name.get(row["name"]) or {
                "@type": "Organization",
                "name": row["name"],
                "url": BASE + "place-" + slug(row["name"]) + ".html",
            }
            elements.append({"@type": "ListItem", "position": i, "item": node})
        obj = {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "@id": BASE + path.name + "#listings",
            "name": cat + " listings in Hanceville and Cullman County",
            "numberOfItems": len(elements),
            "itemListElement": elements,
        }
        write(path, inject_ld(html, obj))


def update_homepage(index_html: str) -> str:
    home_css = extract_home_css(index_html)
    write(ROOT / "home.css", home_css)
    index_html = re.sub(r"<style>.*?</style>\s*", "", index_html, flags=re.S)
    if 'href="home.css' not in index_html:
        index_html = index_html.replace(
            '<meta name="theme-color" content="#6D28D9">',
            '<meta name="theme-color" content="#5B21B6">\n<link rel="preload" href="home.css?v=1" as="style">\n<link rel="stylesheet" href="home.css?v=1">',
            1,
        )
    index_html = index_html.replace(
        '<a href="#" onclick="window.scrollTo({top:0,behavior:\'smooth\'});return false;">',
        '<a href="#top" id="homeTab">',
    )
    if 'id="top"' not in index_html:
        index_html = index_html.replace("<body>", '<body id="top">', 1)
    return index_html


FORM = """<section class="pl-sec" id="listing-form"><h2>Community submission and listing update</h2>
<p>Use this form to draft a new listing, a correction, a removal, or a local news tip. The form is not connected yet, so it does not send anything. Until it is connected, please message <a href="https://www.facebook.com/2333964643484816" target="_blank" rel="noopener noreferrer">our Facebook Page</a>.</p>
<form class="submit-form" action="" method="post">
<label for="sub-kind">What are you sending?
<select id="sub-kind" name="kind" required>
<option value="">Choose one</option>
<option value="new">A new listing</option>
<option value="update">A listing update</option>
<option value="remove">A removal request</option>
<option value="news">Local news or an event</option>
</select></label>
<label for="sub-name">Business, organization, or event name
<input id="sub-name" name="name" type="text" autocomplete="organization" required></label>
<label for="sub-details">Details we should check
<textarea id="sub-details" name="details" required></textarea></label>
<label for="sub-source">Official source link, if you have one
<input id="sub-source" name="source" type="url" inputmode="url" placeholder="https://"></label>
<label for="sub-contact">How we can reach you
<input id="sub-contact" name="contact" type="text" autocomplete="on"></label>
<p class="form-note">This form stays on this page. It does not collect or send your information.</p>
<button class="btn" type="submit" disabled>Submit is not connected yet</button>
</form></section>"""


def add_form(html: str) -> str:
    if 'id="listing-form"' in html:
        return html
    needle = '<section class="pl-sec"><h2>Business owners</h2>'
    if needle in html:
        return html.replace(needle, FORM + needle, 1)
    return html.replace("</div></main>", FORM + "</div></main>", 1)


def bump_assets(html: str) -> str:
    html = re.sub(r"style\.css\?v=\d+", "style.css?v=17", html)
    html = re.sub(r"place\.css\?v=\d+", "place.css?v=3", html)
    html = re.sub(r"app\.js\?v=\d+", "app.js?v=18", html)
    html = html.replace('href="style.css"', 'href="style.css?v=17"')
    return html


def update_app_js() -> None:
    path = ROOT / "app.js"
    text = read(path)
    text = text.replace(
        "var today=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Chicago'}).format(new Date());",
        "var today=new Intl.DateTimeFormat('en-CA').format(new Date());",
    )
    old_biz = "(!t||[e.name,e.service,(e.tags||[]).join(' '),e.category,e.summary,e.address].join(' ').toLowerCase().indexOf(t)>=0)"
    new_biz = "(!t||matchAll(t,[e.name,e.service,(e.tags||[]).join(' '),e.category,e.summary,e.address].join(' ')))"
    old_page = "(!t||[e.name,e.summary,(e.tags||[]).join(' '),e.address,e.service,e.who,e.venue,e.host,e.town,e.group,e.level].join(' ').toLowerCase().indexOf(t)>=0)"
    new_page = "(!t||matchAll(t,[e.name,e.summary,(e.tags||[]).join(' '),e.address,e.service,e.who,e.venue,e.host,e.town,e.group,e.level].join(' ')))"
    helper = (
        "function matchAll(term,hay){hay=String(hay||'').toLowerCase();"
        "return term.split(/\\s+/).filter(Boolean).every(function(w){return hay.indexOf(w)>=0;});}\n"
    )
    if "function matchAll(" not in text:
        text = text.replace("function slug(s){", helper + "function slug(s){", 1)
    text = text.replace(old_biz, new_biz).replace(old_page, new_page)
    # Rank global search so name matches rise first, without dropping current matches.
    old_run = "var words=t.split(/\\s+/),out=[];all.forEach(function(x){if(words.every(function(w){return x.h.indexOf(w)>=0;}))out.push(x);});"
    new_run = (
        "var words=t.split(/\\s+/),out=[];all.forEach(function(x){if(words.every(function(w){return x.h.indexOf(w)>=0;}))out.push(x);});"
        "out.sort(function(a,b){var an=a.e.name.toLowerCase(),bn=b.e.name.toLowerCase();"
        "var as=an.indexOf(t)===0?0:an.indexOf(t)>=0?1:2;var bs=bn.indexOf(t)===0?0:bn.indexOf(t)>=0?1:2;"
        "return as-bs||an.localeCompare(bn);});"
    )
    text = text.replace(old_run, new_run)
    write(path, text)


def update_home_js() -> None:
    path = ROOT / "home.js"
    text = read(path)
    old = """  if(sortSel.value==="kind")filtered.sort(function(a,b){return (a.category||"").localeCompare(b.category||"")||a.name.localeCompare(b.name);});
  else filtered.sort(function(a,b){return a.name.localeCompare(b.name);});"""
    new = """  if(sortSel.value==="kind")filtered.sort(function(a,b){return (a.category||"").localeCompare(b.category||"")||a.name.localeCompare(b.name);});
  else if(toks.length)filtered.sort(function(a,b){
    var an=norm(a.name),bn=norm(b.name),term=toks.join(" ");
    var as=an.indexOf(term)===0?0:an.indexOf(term)>=0?1:2;
    var bs=bn.indexOf(term)===0?0:bn.indexOf(term)>=0?1:2;
    return as-bs||a.name.localeCompare(b.name);
  });
  else filtered.sort(function(a,b){return a.name.localeCompare(b.name);});"""
    if "toks.length)filtered.sort" not in text:
        text = text.replace(old, new)
    if 'getElementById("homeTab")' not in text:
        text = text.replace(
            'document.getElementById("toTop").addEventListener("click",function(){window.scrollTo({top:0,behavior:"smooth"});});',
            'document.getElementById("toTop").addEventListener("click",function(){window.scrollTo({top:0,behavior:"smooth"});});\n'
            'var homeTab=document.getElementById("homeTab");if(homeTab)homeTab.addEventListener("click",function(ev){ev.preventDefault();window.scrollTo({top:0,behavior:"smooth"});});',
        )
    text = text.replace(
        'wx.textContent="Weather unavailable right now \\u2014 see weather.gov.";',
        'wx.textContent="Weather unavailable right now. See weather.gov.";',
    )
    write(path, text)


def update_generators() -> None:
    build = ROOT / "tools/site-build/build.py"
    text = read(build)
    text = text.replace('V="15"', 'V="17"', 1)
    write(build, text)
    places = ROOT / "tools/build_places.py"
    ptxt = read(places)
    marker = '<section class="pl-sec"><h2>Business owners</h2>'
    if 'id="listing-form"' not in ptxt and marker in ptxt:
        ptxt = ptxt.replace(marker, FORM + marker, 1)
        write(places, ptxt)


def main() -> None:
    concat_css()
    index_path = ROOT / "index.html"
    index_html = read(index_path)
    if "home.css" not in index_html:
        index_html, payload = move_jsonld(index_html)
        index_html = update_homepage(index_html)
        write(index_path, index_html)
        directory = ROOT / "directory.html"
        write(directory, inject_ld(read(directory), payload["full"]))
        category_lists(payload)
    contact = ROOT / "contact.html"
    write(contact, add_form(read(contact)))
    update_app_js()
    update_home_js()
    update_generators()
    sw = ROOT / "sw.js"
    sw_txt = read(sw).replace("var V='hes-v7';", "var V='hes-v8';")
    write(sw, sw_txt)
    changed = 0
    for path in ROOT.glob("*.html"):
        html = read(path)
        new = bump_assets(html)
        if new != html:
            write(path, new)
            changed += 1
    print("updated html files", changed)
    t = read(index_path)
    body = t.find("<body")
    print("homepage before body bytes", len(t[:body].encode()))
    print("homepage bytes", len(t.encode()))


if __name__ == "__main__":
    main()
