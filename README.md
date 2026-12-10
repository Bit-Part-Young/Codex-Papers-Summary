# Codex / Antigravity 文献总结与翻译 

保存 使用 Codex 和 Antigravity 进行文献总结与翻译的输出 '文献总结 - XXX - 年份' md 文档。

```bash
map_codex_paper_sessions.py   # 将 Codex 的 session 名称与 2-summaries/ 中的 文献总结_*_年份.md 文档进行映射与重命名
map_gemini_paper_sessions.py  # 将 Antigravity 的对话名称与 2-summaries-gemini/ 中的 文献总结_*_年份.md 文档进行映射与重命名

.codex/skills/                # 用于 Codex 文献总结与翻译的 SKILL.md 文档
.agent/skills/                # 用于 Antigravity 文献总结与翻译的 SKILL.md 文档（仅输出路径与 .codex/ 不同）

1-papers/                     # 要翻译的文献 pdf 文件
2-summaries/                  # Codex 直接输出的 *.md 文档
2-summaries-gemini/           # Antigravity 直接输出的 *.md 文档
3-summaries-renamed/          # Codex 重命名后的 *.md 文档
4-summaries-renamed-gemini/   # Antigravity 重命名后的 *.md 文档
```
