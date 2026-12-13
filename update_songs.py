# -*- coding: utf-8 -*-
"""
อัปเดตรายชื่อเพลงและลิงก์ YouTube จากเว็บเพลงธรรมหลี่เอวี๋ยน
ลงในไฟล์ "เพลงธรรมหลี่เอวี๋ยน.html" ที่อยู่ในโฟลเดอร์เดียวกับสคริปต์นี้

วิธีใช้:  python update_songs.py
(ใช้แค่ Python 3 ไม่ต้องติดตั้งอะไรเพิ่ม)
"""
import json, re, sys, os, shutil, html, time
import urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor

BASE = "https://liyuan.vegetarianthai.org/song/"
HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "เพลงธรรมหลี่เอวี๋ยน.html")
SKIP = {"00-oynmo"}           # หน้าวิธีทำไอคอน ไม่ใช่เพลง
START, END = "const SONGS=", ".map(o=>({page:o.p"

def get(url, tries=3):
    for t in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            if t == tries - 1:
                raise
            time.sleep(1.5)

def parse_title(text):
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("🎤", "").strip()
    code = ""
    first = text.split(" ", 1)
    if len(first) == 2 and re.fullmatch(r"\d{4}|[a-z]{4}", first[0]):
        code, text = first[0], first[1].strip()
    m = re.match(r"^(.*)\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)\s*$", text)
    title, melody = (m.group(1).strip(), m.group(2).strip()) if m else (text, "")
    return code, title, melody

def main():
    if not os.path.exists(PAGE):
        sys.exit(f"ไม่พบไฟล์ {PAGE}\nวางสคริปต์นี้ไว้โฟลเดอร์เดียวกับไฟล์หน้าเว็บ")
    page_html = open(PAGE, encoding="utf-8").read()
    if START not in page_html or END not in page_html:
        sys.exit("รูปแบบไฟล์หน้าเว็บไม่ตรงกับที่สคริปต์รู้จัก")

    print("1/3 อ่านรายชื่ออัลบั้ม...")
    albums = []
    for a in re.findall(r'href="\?p=album&(?:amp;)?a=([^"]+)"', get(BASE + "?p=album")):
        a = urllib.parse.unquote(html.unescape(a))
        if a not in albums:
            albums.append(a)
    print(f"   พบ {len(albums)} อัลบั้ม")

    print("2/3 อ่านรายชื่อเพลงในแต่ละอัลบั้ม...")
    songs, order = {}, []
    def album_page(a):
        return a, get(BASE + "?p=album&a=" + urllib.parse.quote(a))
    with ThreadPoolExecutor(6) as ex:
        results = list(ex.map(album_page, albums))
    for a, h in results:
        for sid, text in re.findall(r'<a href="\?s=([^"]+)">(.*?)</a>', h, re.S):
            sid = urllib.parse.unquote(html.unescape(sid)).strip()
            if sid in SKIP:
                continue
            if sid in songs:
                if a not in songs[sid]["a"].split(","):
                    songs[sid]["a"] += "," + a
                continue
            code, title, melody = parse_title(text)
            songs[sid] = {"p": sid, "c": code, "t": title, "m": melody, "a": a, "y": []}
            order.append(sid)
    print(f"   พบ {len(order)} เพลง")

    print("3/3 อ่านลิงก์ YouTube ของแต่ละเพลง (ใช้เวลาไม่กี่นาที)...")
    done = [0]
    def song_page(sid):
        try:
            h = get(BASE + "?s=" + urllib.parse.quote(sid))
            ids = re.findall(r"youtube(?:-nocookie)?\.com/embed/([A-Za-z0-9_-]{11})", h)
            songs[sid]["y"] = list(dict.fromkeys(ids))
        except Exception as e:
            print(f"   อ่านไม่ได้: {sid} ({e})")
        done[0] += 1
        if done[0] % 50 == 0:
            print(f"   {done[0]}/{len(order)}")
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(song_page, order))

    print("   อ่านชื่อคลิปของเพลงที่มีหลายเวอร์ชัน...")
    multi = [y for s in order for y in songs[s]["y"] if len(songs[s]["y"]) > 1]
    names = {}
    def clip_title(y):
        try:
            u = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote("https://www.youtube.com/watch?v=" + y)
            names[y] = re.sub(r"^\d{4,9}\s+", "", json.loads(get(u, 2)).get("title", "")).strip()
        except Exception:
            names[y] = ""
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(clip_title, multi))
    for s in order:
        if len(songs[s]["y"]) > 1:
            songs[s]["v"] = [names.get(y, "") for y in songs[s]["y"]]

    data = [songs[s] for s in order]
    with_yt = sum(1 for d in data if d["y"])
    s = page_html.index(START) + len(START)
    e = page_html.index(END, s)
    new_html = page_html[:s] + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + page_html[e:]

    # อัปเดตตัวเลือกอัลบั้มในหน้าเว็บ
    opts = "".join(f'<option value="{html.escape(a)}">อัลบั้ม {html.escape(a)}</option>' for a in albums)
    new_html = re.sub(r'(<select id="alb"[^>]*><option value="">)ทุกอัลบั้ม \(\d+ เพลง\)</option>.*?</select>',
                      lambda m: m.group(1) + f"ทุกอัลบั้ม ({len(data)} เพลง)</option>" + opts + "</select>",
                      new_html, count=1, flags=re.S)

    backup = PAGE.replace(".html", "-สำรอง.html")
    if not os.environ.get("CI"): shutil.copyfile(PAGE, backup)
    open(PAGE, "w", encoding="utf-8").write(new_html)
    print(f"\nเสร็จแล้ว: {len(data)} เพลง (มีลิงก์ YouTube {with_yt} เพลง)")
    print(f"ไฟล์เดิมสำรองไว้ที่: {os.path.basename(backup)}")

if __name__ == "__main__":
    main()
    if os.name == "nt" and not os.environ.get("CI"):
        input("\nกด Enter เพื่อปิด...")
