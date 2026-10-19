"""Fetch the 3416 (亳州市) source pages: municipal + county government overview pages.

Output: tools/_corpus/_corpus/web_3416/<slug>.html
"""
from __future__ import annotations

import pathlib
import re
import sys
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "web_3416"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120 Safari/537.36"}

PAGES = [
    # 亳州市人民政府 — 概况 / 名人 / 名胜 / 名产 / 非遗
    ("bz_gaikuang", "https://www.bozhou.gov.cn/News/show/104947.html"),
    ("bz_gaikuang_list", "https://www.bozhou.gov.cn/News/showList/1345/page_1.html"),
    ("bz_mingren", "https://www.bozhou.gov.cn/News/showList/1347/page_1.html"),
    ("bz_mingsheng", "https://www.bozhou.gov.cn/News/showList/1437/page_1.html"),
    ("bz_mingchan", "https://www.bozhou.gov.cn/News/showList/1372/page_1.html"),
    ("bz_caocao", "https://www.bozhou.gov.cn/News/show/104965.html"),
    ("bz_huatuo", "https://www.bozhou.gov.cn/News/show/104966.html"),
    ("bz_zhuangzi", "https://www.bozhou.gov.cn/News/show/104967.html"),
    ("bz_laozi", "https://www.bozhou.gov.cn/News/show/104970.html"),
    ("bz_chentuan", "https://www.bozhou.gov.cn/News/show/605332.html"),
    ("bz_huamulan", "https://www.bozhou.gov.cn/News/show/104960.html"),
    ("bz_shangtang", "https://www.bozhou.gov.cn/News/show/104971.html"),
    ("bz_diku", "https://www.bozhou.gov.cn/News/show/447967.html"),
    ("bz_caopi", "https://www.bozhou.gov.cn/News/show/104956.html"),
    ("bz_caozhi", "https://www.bozhou.gov.cn/News/show/104972.html"),
    ("bz_zhangliang", "https://www.bozhou.gov.cn/News/show/104961.html"),
    ("bz_liuxiahui", "https://www.bozhou.gov.cn/News/show/447970.html"),
    ("bz_caocao_yunbingdao", "https://www.bozhou.gov.cn/News/show/341759.html"),
    ("bz_huaxilou", "https://www.bozhou.gov.cn/News/show/341776.html"),
    ("bz_nanjingxiang", "https://www.bozhou.gov.cn/News/show/606836.html"),
    ("bz_huazu'an", "https://www.bozhou.gov.cn/News/show/341774.html"),
    ("bz_daodezhonggong", "https://www.bozhou.gov.cn/News/show/341773.html"),
    ("bz_xuegeta", "https://www.bozhou.gov.cn/News/show/341768.html"),
    ("bz_jiangning", "https://www.bozhou.gov.cn/News/show/341772.html"),
    ("bz_caotengmu", "https://www.bozhou.gov.cn/News/show/341758.html"),
    ("bz_chenzhuanmiao", "https://www.bozhou.gov.cn/News/show/448067.html"),
    ("bz_gujing", "https://www.bozhou.gov.cn/News/show/341688.html"),
    ("bz_wuqinxi", "https://www.bozhou.gov.cn/News/show/104973.html"),
    ("bz_jianzhi", "https://www.bozhou.gov.cn/News/show/104981.html"),
    ("bz_erjiaxian", "https://www.bozhou.gov.cn/News/show/104982.html"),
    ("bz_bangju", "https://www.bozhou.gov.cn/News/show/104984.html"),
    ("bz_suona", "https://www.bozhou.gov.cn/News/show/557460.html"),
    ("bz_qingyin", "https://www.bozhou.gov.cn/News/show/104974.html"),
    ("bz_guohehanqiang", "https://www.bozhou.gov.cn/News/show/593867.html"),
    ("bz_liuheba", "https://www.bozhou.gov.cn/News/show/447982.html"),
    ("bz_tangwangling", "https://www.bozhou.gov.cn/News/show/105113.html"),
    # 谯城区
    ("qc_home", "https://www.bzqc.gov.cn/"),
    # 涡阳县
    ("gy_home", "https://www.gy.gov.cn/"),
    ("gy_gaikuang", "https://www.gy.gov.cn/About/"),
    # 蒙城县
    ("mc_gaikuang", "https://www.mengcheng.gov.cn/About/"),
    ("mc_zhuangzici", "https://www.mengcheng.gov.cn/News/show/341770.html"),
    # 利辛县
    ("lx_gaikuang", "https://www.lixin.gov.cn/About/"),
    # 安徽省文化和旅游厅 — 全国重点文物保护单位名录 (S1)
    ("ah_nhi", "https://ct.ah.gov.cn/gzhd/wdzsk/8450772.html"),
    # 中国非物质文化遗产网 — 国家级非遗项目名录 (S1)
    ("ich_national", "https://www.ihchina.cn/project.html"),
]


def slug(url: str) -> str:
    return re.sub(r"[^0-9A-Za-z]+", "_", url)[-60:]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, url in PAGES:
        if only and only not in name:
            continue
        dest = OUT / f"{name}.html"
        if dest.exists() and dest.stat().st_size > 2000:
            print("skip", name)
            continue
        try:
            req = urllib.request.Request(url, headers=UA)
            raw = urllib.request.urlopen(req, timeout=45).read()
        except Exception as e:
            print("ERR", name, type(e).__name__, str(e)[:80], flush=True)
            continue
        dest.write_bytes(raw)
        print("ok", name, len(raw), flush=True)
        time.sleep(0.6)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
