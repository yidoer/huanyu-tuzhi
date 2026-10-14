---
name: henan-standard-alignment
description: 落库标准以河南为基准；tools/standard_report.py 输出各省差距，未达标处按报告补
metadata:
  type: project
---

用户 2026-10-14 定的落库标准：**全面落库以河南省（41）的成果为标准**——summary 100%、climate ~98%、layout ~99%、customs ~96%、images ~90%、stats 均值 ≥5.7 键。

对齐工具：`python tools/standard_report.py` 输出各省与基准的逐项差距，未达标省份按报告补（语料不够的条目如实留空，不硬凑）。

已建省份（14 山西/34 安徽/37 山东/42 湖北/32 江苏/33 浙江/35 福建/44 广东）中，四省差距集中在：summary 短缺（大多是消歧义页语料已重抓、待子代理回填）、layout/customs 覆盖率低、images 未做（四省 0-1%）、stats 键数偏少（浙江/广东）。

相关：[[hubei-corpus-thin-then-shandong]]
