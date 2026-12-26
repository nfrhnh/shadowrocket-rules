#!/usr/bin/env python3
"""Build Shadowrocket rule lists from upstream sources.

    python3 build.py            fetch upstreams, write rules/*.list
    python3 build.py --offline  reuse the downloads cached in .cache/

Each list in LISTS is merged from its sources, then custom/<name>.list
is added and exclude/<name>.list is removed. Standard library only.
"""
import io
import ipaddress
import os
import re
import sys
import tarfile
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(ROOT, ".cache")
OFFLINE = "--offline" in sys.argv

DLC = "https://github.com/v2fly/domain-list-community/archive/refs/heads/master.tar.gz"
VPS = "https://raw.githubusercontent.com/VPSDance/ai-proxy-rules/main/rules/shadowrocket/"
ROCM = "https://raw.githubusercontent.com/RocM301/Apple-Rule/refs/heads/main/Apple-AI.list"

# VPSDance lists end with a "# Third-Party" section of shared SaaS
# (stripe, sentry, intercom...). Only entries naming the service are kept.
BRAND = {
    "openai": r"openai|chatgpt|oai|sora",
    "claude": r"anthropic|claude",
    "gemini": r"gemini|deepmind|notebooklm|gemma|aistudio|generative",
}

# Source kinds:
#   ("dlc", name, drop_attrs)    v2fly/domain-list-community data file, includes resolved;
#                                entries carrying any attribute in drop_attrs are skipped
#   ("list", url, brand)         Shadowrocket list; brand filters its Third-Party section
#   ("vendor", file, types)      frozen copy in vendor/ (blackmatrix7 is archived);
#                                types limits which rule types are taken (None = all)
LISTS = {
    "ads": ("Ads and trackers (REJECT)", [
        ("dlc", "category-ads-all", {"cn"}),
    ]),
    "gemini": ("Gemini / Google AI", [
        ("list", VPS + "google-ai.list", "gemini"),
        ("dlc", "google-gemini", set()),
        ("vendor", "blackmatrix7-Gemini.list", None),
    ]),
    # Referenced before google.list with PROXY, so YouTube does not follow the GOOGLE group.
    "youtube": ("YouTube (PROXY)", [
        ("dlc", "youtube", set()),
    ]),
    "google": ("Google (incl. Google Voice)", [
        ("dlc", "google", set()),
        ("vendor", "blackmatrix7-Google.list", None),
        ("vendor", "blackmatrix7-GoogleVoice.list", None),
    ]),
    "apple-ai": ("Apple Intelligence / Siri / Private Relay (PROXY)", [
        ("list", ROCM, None),
        ("dlc", "apple-intelligence", set()),
    ]),
    "apple": ("Apple (DIRECT)", [
        # v2fly apple minus its beats include (~550 counterfeit shop domains);
        # the official Beats sites are listed in custom/apple.list instead.
        ("dlc-minus", "apple", "beats"),
        ("vendor", "blackmatrix7-Apple.list", None),
    ]),
    "claude": ("Claude / Anthropic", [
        ("list", VPS + "anthropic.list", "claude"),
        ("dlc", "anthropic", set()),
        ("vendor", "blackmatrix7-Claude.list", None),
    ]),
    "openai": ("OpenAI / ChatGPT", [
        ("list", VPS + "openai.list", "openai"),
        ("dlc", "openai", set()),
    ]),
    "bilibili": ("BiliBili (DIRECT)", [
        ("dlc", "bilibili", set()),
        ("vendor", "blackmatrix7-BiliBili.list", None),
    ]),
    "instagram": ("Instagram", [
        ("dlc", "instagram", set()),
    ]),
    "threads": ("Threads", [
        ("dlc", "threads", set()),
    ]),
    # Includes the shared fbcdn CDN that Instagram/Threads also load from.
    # WhatsApp and Messenger are left out on purpose (not used).
    "facebook": ("Facebook", [
        ("dlc", "facebook", set()),
    ]),
    "x": ("X / Twitter and xAI Grok", [
        ("dlc", "x", set()),
    ]),
    "telegram": ("Telegram", [
        ("dlc", "telegram", set()),
    ]),
}

KEEP = {"DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD", "DOMAIN-WILDCARD",
        "IP-CIDR", "IP-CIDR6", "IP-ASN", "USER-AGENT", "URL-REGEX"}
IP_TYPES = {"IP-CIDR", "IP-CIDR6", "IP-ASN"}
# US-based device: drop ad domains of Russian-language services from the upstream
# set. Brands are v2fly data files; the TLDs and names catch what they miss.
RU_AD_BRANDS = ("avito", "carrotquest", "kontur", "mailru-group", "mindbox", "mts-ru",
                "ozon", "rostelecom", "sber", "sberbank", "wildberries", "x5", "yandex")
RU_AD_TLDS = (".ru", ".su", ".by", ".kz", ".yandex")
RU_AD_RE = re.compile(r"yandex|yango|(^|\.)(vk|icq)\.|vk-portal|vk-analytics|ozon|carrot|dashly"
                      r"|mindbox|megamarket|viqeo|dahlmessenger|telega\.info|dev-my|mradx|smailru"
                      r"|(^|\.)my\.(com|games)$|x5media|sberauto|webvisor")
# China-app and China smart-TV ad names that is_domestic_app_ad does not catch.
CN_AD_RE = re.compile(r"zijieapi|fqnovel|tobsnssdk|bdurl|csjplatform|kwai|ykimg|qiyi|hunantv|xiaodutv"
                      r"|umtrack|reyun|kuyun|zhuge|giocdn|(^|\.)gio\.ren$|hiido|wetvinfo|umetrip|zybang"
                      r"|gamersky|36kr|126\.net|127\.net|bcebos|ipinyou|mediav|qhupdate|cpatrk"
                      r"|leiniao|huan\.tv|huantest|joyplus|my7v"
                      r"|cnaa123|china-caa|chinaciaf|mvad\.com|fenxi\.com|yfanads|optaim|unioncom\.cc|hwwt8|shuxinyc")
ORDER = ["DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-WILDCARD", "DOMAIN-KEYWORD",
         "URL-REGEX", "USER-AGENT", "IP-CIDR", "IP-CIDR6", "IP-ASN"]

# Exclude ad endpoints belonging to mainland-first consumer apps. The user
# primarily runs international services and explicitly asked to omit domestic
# app rule noise. Generic ad networks remain in the list.
DOMESTIC_AD_ROOTS = {
    "baidu.com", "baidustatic.com", "qq.com", "tencent.com", "tencentmusic.com",
    "bytedance.com", "byteimg.com", "snssdk.com", "toutiao.com", "douyin.com",
    "kuaishou.com", "kwai.com", "xiaomi.com", "mi.com", "huawei.com", "hicloud.com",
    "jd.com", "taobao.com", "alibaba.com", "meituan.com", "dianping.com",
    "sina.com", "weibo.com", "sohu.com", "163.com", "netease.com", "youku.com",
    "iqiyi.com", "bilibili.com", "hdslb.com", "zhihu.com", "weixin.qq.com",
    "hoyoverse.com", "mihoyo.com", "360.cn", "qihoo.com",
}
DOMESTIC_AD_MARKERS = {
    "baidu", "tencent", "qq", "bytedance", "byteimg", "snssdk", "toutiao",
    "douyin", "kuaishou", "xiaomi", "huawei", "hicloud", "migu", "mmarket",
    "bugly", "cmpassport", "weixin", "wechat", "alibaba", "alipay", "taobao",
    "tmall", "meituan", "dianping", "sina", "weibo", "sohu", "netease",
    "youku", "iqiyi", "bilibili", "hdslb", "zhihu", "hoyoverse", "mihoyo",
    "qihoo", "gdt",
}
# Separate sites/apps the main Bilibili app does not need. Short links, payment,
# the .cn video CDN and the in-app game center stay in bilibili.list.
BILIBILI_DOMESTIC_SUFFIXES = {
    "anitama.cn", "animetamashi.cn", "bigfun.cn", "bigfunapp.cn", "huasheng.cn",
    "updream.cn", "bilicomic.com", "bilicomics.com", "animetamashi.com",
    "anitama.net", "maoer.com", "missevan.com", "maoercdn.com", "dyhgames.com", "mcbbs.net",
}


def fetch(url, name):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, name)
    if not OFFLINE:
        req = urllib.request.Request(url, headers={"User-Agent": "sr-rules-build"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
    with open(path, "rb") as f:
        return f.read()


# ---------- v2fly/domain-list-community ----------
_dlc = None


def dlc_files():
    global _dlc
    if _dlc is None:
        _dlc = {}
        raw = fetch(DLC, "dlc.tar.gz")
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
            for m in tar.getmembers():
                p = m.name.split("/")
                if m.isfile() and len(p) == 3 and p[1] == "data":
                    _dlc[p[2]] = tar.extractfile(m).read().decode("utf-8")
    return _dlc


def dlc_resolve(name, stack=()):
    """[(type, value, attrs)] of a data file. On an include line,
    @x keeps only entries with attribute x and @-x drops them."""
    if name in stack:
        return []
    out = []
    for raw in dlc_files()[name].splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        body = parts[0]
        attrs = {p[1:] for p in parts[1:] if p.startswith("@")}
        if body.startswith("include:"):
            want = {a for a in attrs if not a.startswith("-")}
            drop = {a[1:] for a in attrs if a.startswith("-")}
            for t, v, a in dlc_resolve(body[8:], stack + (name,)):
                if want <= a and not drop & a:
                    out.append((t, v, a))
            continue
        t, v = body.split(":", 1) if ":" in body else ("domain", body)
        out.append((t, v.lower(), attrs))
    return out


def from_dlc(name, drop_attrs):
    kind = {"domain": "DOMAIN-SUFFIX", "full": "DOMAIN", "keyword": "DOMAIN-KEYWORD"}
    # regexp: entries have no Shadowrocket equivalent and are skipped
    return [(kind[t], v) for t, v, a in dlc_resolve(name)
            if t in kind and not drop_attrs & a]


# ---------- list files ----------
def parse_list(text, brand=None, types=None):
    rules, section = [], ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#"):
            section = line.lstrip("# ").lower()
            continue
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        t = parts[0].upper()
        if t == "HOST-SUFFIX":
            t = "DOMAIN-SUFFIX"
        if t not in KEEP or len(parts) < 2 or (types and t not in types):
            continue
        v = parts[1] if t in ("USER-AGENT", "URL-REGEX") else parts[1].lower()
        if brand and section.startswith("third-party") and not re.search(BRAND[brand], v):
            continue
        rules.append((t, v))
    return rules


def read_local(sub, name, types=None):
    path = os.path.join(ROOT, sub, name)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return parse_list(f.read(), types=types)


def is_domestic_app_ad(rule):
    t, value = rule
    if t in ("DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-WILDCARD"):
        host = value.lstrip("*.")
        return (any(host == root or host.endswith("." + root) for root in DOMESTIC_AD_ROOTS)
                or any(marker in host for marker in DOMESTIC_AD_MARKERS))
    if t == "DOMAIN-KEYWORD":
        return any(marker in value for marker in DOMESTIC_AD_MARKERS)
    if t == "URL-REGEX":
        return any(marker in value for marker in DOMESTIC_AD_MARKERS)
    return False


# ---------- clean-up ----------
def parents(d):
    labels = d.split(".")
    return {".".join(labels[i:]) for i in range(1, len(labels))}


def optimize(rules):
    uniq = list(dict.fromkeys(rules))
    sfx = {v for t, v in uniq if t == "DOMAIN-SUFFIX"}
    kws = [v for t, v in uniq if t == "DOMAIN-KEYWORD"]
    out = []
    for t, v in uniq:
        if t in ("DOMAIN", "DOMAIN-SUFFIX"):
            if parents(v) & sfx:                 # a parent suffix covers it
                continue
            if t == "DOMAIN" and v in sfx:       # same name is also a suffix
                continue
            if any(k in v for k in kws):         # a keyword covers it
                continue
        out.append((t, v))
    out.sort(key=lambda r: (ORDER.index(r[0]), r[1][::-1] if r[0].startswith("DOMAIN") else r[1]))
    return out


def shadowed(rule, earlier):
    """True if a rule from an earlier list matches everything `rule` matches."""
    t, v = rule
    for rt, rv in earlier:
        if t in ("DOMAIN", "DOMAIN-SUFFIX"):
            if rt == "DOMAIN-SUFFIX" and (v == rv or v.endswith("." + rv)):
                return True
            if rt == "DOMAIN" and t == "DOMAIN" and v == rv:
                return True
            if rt == "DOMAIN-KEYWORD" and rv in v:
                return True
        elif t == "DOMAIN-KEYWORD" and rt == "DOMAIN-KEYWORD" and rv in v:
            return True
        elif t in IP_TYPES and rt in IP_TYPES:
            try:
                a, b = ipaddress.ip_network(v, strict=False), ipaddress.ip_network(rv, strict=False)
            except ValueError:
                continue
            if a.version == b.version and a.subnet_of(b):
                return True
    return False


def describe(src):
    if src[0] == "dlc":
        return "v2fly/domain-list-community data/" + src[1]
    if src[0] == "dlc-minus":
        return f"v2fly/domain-list-community data/{src[1]} without " + ", ".join("data/" + n for n in src[2:])
    if src[0] == "vendor":
        return "vendor/" + src[1] + " (frozen copy)"
    return src[1]


def render(name, desc, rules, sources):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    counts = {}
    for t, _ in rules:
        counts[t] = counts.get(t, 0) + 1
    head = [f"# NAME: {name}", f"# DESC: {desc}", f"# UPDATED: {now}", f"# TOTAL: {len(rules)}"]
    head += [f"# {t}: {counts[t]}" for t in ORDER if t in counts]
    head += [f"# SOURCE: {s}" for s in sources]
    body = [f"{t},{v},no-resolve" if t in IP_TYPES else f"{t},{v}" for t, v in rules]
    return "\n".join(head + body) + "\n"


def build(name, desc, sources, earlier=None):
    rules = []
    for src in sources:
        if src[0] == "dlc":
            rules += from_dlc(src[1], src[2])
        elif src[0] == "dlc-minus":
            sub = {v for n in src[2:] for _, v, _ in dlc_resolve(n)}
            rules += [r for r in from_dlc(src[1], set()) if r[1] not in sub]
        elif src[0] == "vendor":
            rules += read_local("vendor", src[1], src[2])
        else:
            cache = re.sub(r"[^A-Za-z0-9.-]", "_", src[1].split("//", 1)[1])
            rules += parse_list(fetch(src[1], cache).decode("utf-8"), brand=src[2])
    if name == "ads":
        # Filter upstream only; entries in custom/ads.list are the user's own and always kept.
        rules = [r for r in rules if not is_domestic_app_ad(r)]
        russian = {v for n in RU_AD_BRANDS for _, v, _ in dlc_resolve(n)}
        rules = [r for r in rules if not (
            r[1] in russian or r[1].endswith(RU_AD_TLDS) or RU_AD_RE.search(r[1])
            or CN_AD_RE.search(r[1]))]
    rules += read_local("custom", name + ".list")
    drop = {v for _, v in read_local("exclude", name + ".list")}
    rules = [r for r in rules if r[1] not in drop]
    if name == "bilibili":
        rules = [r for r in rules if not (
            r[0] in {"DOMAIN", "DOMAIN-SUFFIX"}
            and any(r[1] == root or r[1].endswith("." + root) for root in BILIBILI_DOMESTIC_SUFFIXES)
        )]
    rules = optimize(rules)
    if earlier:
        # Lists are referenced in [Rule] in LISTS order; anything an earlier list
        # already matches would never reach this one.
        rules = [r for r in rules if not shadowed(r, earlier)]
    srcs = [describe(s) for s in sources]
    if os.path.exists(os.path.join(ROOT, "custom", name + ".list")):
        srcs.append(f"custom/{name}.list")
    with open(os.path.join(ROOT, "rules", name + ".list"), "w", encoding="utf-8") as f:
        f.write(render(name, desc, rules, srcs))
    return rules


def main():
    os.makedirs(os.path.join(ROOT, "rules"), exist_ok=True)
    earlier = []
    for name, (desc, sources) in LISTS.items():
        rules = build(name, desc, sources, earlier)
        earlier += rules
        print(f"{name:13s} {len(rules):6d}")
    personal = os.path.join(ROOT, "custom", "personal.conf")
    if os.path.exists(personal):
        with open(personal, encoding="utf-8") as f:
            lines = [line.rstrip() for line in f if line.strip()]
        with open(os.path.join(ROOT, "rules", "personal.conf"), "w", encoding="utf-8") as f:
            f.write("# Generated from custom/personal.conf; preserves per-rule policies.\n")
            f.write("\n".join(lines) + "\n")
        print(f"{'personal.conf':13s} {len(lines):6d}")


if __name__ == "__main__":
    main()
