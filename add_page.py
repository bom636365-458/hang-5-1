#!/usr/bin/env python3
"""새 쪽 사진 한 장을 pages/pNNN.jpg로 복사하고 pages.json에 빈 항목을 넣는다.

사용:
    python3 add_page.py <사진 경로> <쪽수> [단원] [단원명 ...]

예:
    python3 add_page.py ~/Downloads/KakaoTalk_111.jpg 111 "1. 자연수의 혼합 계산" "6. 혼합 계산식 만들기"

쪽 번호 순서대로 끼워 넣고, 이미 그 쪽이 있으면 덮어쓸지 묻는다.
텍스트 보기 내용(problems)은 나중에 pages.json을 직접 편집해 채우면 된다.
"""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PAGES = os.path.join(ROOT, "pages")
MANIFEST = os.path.join(ROOT, "pages.json")


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    src = os.path.expanduser(sys.argv[1])
    if not os.path.isfile(src):
        print("사진 파일을 찾을 수 없습니다:", src)
        sys.exit(1)
    try:
        page = int(sys.argv[2])
    except ValueError:
        print("쪽수는 숫자여야 합니다:", sys.argv[2])
        sys.exit(1)
    unit = sys.argv[3] if len(sys.argv) > 3 else ""
    sections = [s for s in sys.argv[4:] if s] if len(sys.argv) > 4 else ([unit] if unit else [])

    os.makedirs(PAGES, exist_ok=True)
    ext = os.path.splitext(src)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        print("지원하지 않는 이미지 형식입니다:", ext)
        sys.exit(1)
    dest_name = "p%03d%s" % (page, ".jpg" if ext in (".jpg", ".jpeg") else ext)
    dest = os.path.join(PAGES, dest_name)

    with open(MANIFEST, encoding="utf-8") as f:
        data = json.load(f)

    existing = next((i for i, p in enumerate(data["pages"]) if p.get("page") == page), None)
    if existing is not None and os.path.exists(dest):
        ans = input("%d쪽이 이미 있습니다. 사진과 항목을 바꿀까요? (y/N) " % page).strip().lower()
        if ans != "y":
            print("그대로 두었습니다.")
            return

    if ext in (".jpg", ".jpeg"):
        shutil.copyfile(src, dest)
    else:
        from PIL import Image
        Image.open(src).convert("RGB").save(dest, quality=92)

    entry = {
        "page": page,
        "file": "pages/" + dest_name,
        "unit": unit,
        "sections": sections,
        "problems": [],
    }
    if existing is not None:
        data["pages"][existing] = entry
    else:
        data["pages"].append(entry)
        data["pages"].sort(key=lambda p: p["page"])

    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("추가됨: %d쪽 → pages/%s (문제는 pages.json의 problems에 채워 주세요)" % (page, dest_name))
    print("이제 푸시: git add . && git commit -m \"쪽 추가: %d\" && git push origin main && git push origin main:gh-pages" % page)


if __name__ == "__main__":
    main()
