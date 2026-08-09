# WolfGame · AI 狼人杀（12人局）

1 名真人 + 11 名 AI 的文字狼人杀，AI 由大模型驱动（支持 **智谱 GLM / DeepSeek**，OpenAI 兼容接口）。

## 安装

```bash
pip install -r requirements.txt   # openai, rich
```

## 配置 AI（改文件即可，不用每次 export）

**① 选提供方** —— 打开 `config/__init__.py`，改这一行：

```python
LLM_PROVIDER = "zhipu"      # 用智谱
LLM_PROVIDER = "deepseek"   # 用 DeepSeek
```

**② 填 key** —— 打开对应的 `config/zhipu.py` 或 `config/deepseek.py`，把 key 粘到 `API_KEY = "..."` 引号里即可。

### 智谱 GLM（默认）
- `config/__init__.py` → `LLM_PROVIDER = "zhipu"`
- key 不填也行：会自动复用环境变量 `ANTHROPIC_AUTH_TOKEN`（即 Claude Code 用的那个 key）
- 模型默认 `glm-4.6`，想换改 `config/zhipu.py` 的 `MODEL`（如 `glm-4-plus`、免费 `glm-4-flash`）

### DeepSeek
- `config/__init__.py` → `LLM_PROVIDER = "deepseek"`
- 在 `config/deepseek.py` 把 key 粘到 `API_KEY = "..."` 里（或设环境变量 `DEEPSEEK_API_KEY`）
- 模型默认 `deepseek-chat`

> 环境变量仍然有效（`export LLM_PROVIDER=...`、`export ZHIPU_API_KEY=...`、`export DEEPSEEK_API_KEY=...`），
> 但上面的文件方式更省事、一劳永逸。

## 运行

```bash
python3 main.py
```

启动后输入名字 → 发牌 → 进入对局。结束后在 `data/game_logs/` 生成 Markdown 战报。

## 角色

4 狼人 / 4 村民 / 1 预言家 / 1 女巫 / 1 猎人 / 1 守卫，屠边制 + 上警 + 双爆吞警徽，详见 `roleRule/ynls.md`。
