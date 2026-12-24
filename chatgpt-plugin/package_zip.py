"""Validate Codex listing metadata and package only the public plugin files."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
FILES = [".codex-plugin/plugin.json", ".mcp.json", "assets/book.svg"]


def require(condition, field):
    if not condition:
        raise ValueError(field)


def validate(files):
    manifest = json.loads(files[FILES[0]])
    i = manifest["interface"]
    require(re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", manifest["name"]) and len(manifest["name"]) <= 64, "name")
    require(re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"]), "version")
    require(0 < len(manifest["description"]) <= 4000, "description")
    require(manifest["author"]["name"] == i["developerName"], "publisher")
    for key, size in [("displayName", 30), ("shortDescription", 30), ("longDescription", 4000),
                      ("developerName", 80), ("category", 100)]:
        require(isinstance(i[key], str) and 0 < len(i[key].strip()) <= size, key)
    for key, count, size in [("capabilities", 20, 120), ("defaultPrompt", 3, 128)]:
        values = i.get(key)
        require(isinstance(values, list) and 0 < len(values) <= count and
                all(isinstance(v, str) and 0 < len(v.strip()) <= size for v in values), key)
    for key in ["websiteURL", "supportURL", "privacyPolicyURL", "termsOfServiceURL"]:
        url = urlsplit(i[key])
        require(url.scheme == "https" and url.hostname and not url.username and len(i[key]) <= 1024, key)
    for field in ["logo", "composerIcon"]:
        icon = ElementTree.fromstring(files[i[field].removeprefix("./")])
        require(icon.get("width") == icon.get("height") and int(icon.get("width")) >= 48, field)
    mcp = json.loads(files[manifest["mcpServers"].removeprefix("./")])["mcpServers"]
    require(list(mcp) == ["koica-reg"], "mcpServers")
    server = mcp["koica-reg"]
    require(server["url"] == "https://koica-reg-mcp.fly.dev/mcp" and
            server["extensions"]["com.openai"]["auth"] == {"type": "none"}, "MCP")
    cases = manifest["extensions"]["com.openai"]["review"]["test_cases"]
    for group, count in [("positive", 5), ("negative", 3)]:
        require(len(cases[group]) == count, group)
        fields = ["description", "prompt"]
        if group == "positive":
            fields.extend(["tools_triggered", "expected_behavior"])
        for case in cases[group]:
            require(all(isinstance(case[k], str) and case[k].strip() for k in fields), group)
    return manifest["name"] + "-" + manifest["version"] + ".zip"


if __name__ == "__main__":
    files = {name: (ROOT / name).read_bytes() for name in FILES}
    dest = Path("outputs") / validate(files)
    dest.parent.mkdir(exist_ok=True)
    with ZipFile(dest, "w", compression=ZIP_DEFLATED) as archive:
        for key, content in files.items():
            archive.writestr(key, content)
    with ZipFile(dest) as archive:
        require(archive.testzip() is None and archive.namelist() == FILES, "ZIP")
        validate({name: archive.read(name) for name in FILES})
    print(dest.resolve())
