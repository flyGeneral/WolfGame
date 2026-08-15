# WolfGame · AI 狼人杀（12人局）

1 名真人 + 11 名 AI 的文字狼人杀，AI 由大模型驱动（支持 **智谱 GLM / DeepSeek**，OpenAI 兼容接口）。

提供两种玩法：**CLI 终端版** 和 **网页版**（浏览器玩，iPad / 手机 / 局域网其他电脑都能访问）。

## 安装

```bash
pip install -r requirements.txt   # openai, anthropic, rich, fastapi, uvicorn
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

### CLI 版（终端里玩）

```bash
python3 main.py
```

启动后输入名字 → 发牌 → 进入对局。结束后在 `data/game_logs/` 生成 Markdown 战报。

### 网页版（浏览器里玩，推荐）

```bash
python3 run_web.py              # 默认 0.0.0.0:8000
python3 run_web.py --port 9000  # 自定义端口
```

然后：

- 本机浏览器打开 **http://localhost:8000**
- 同一局域网的 iPad / 手机 / 其他电脑打开 **http://<运行游戏的 Mac 的 IP>:8000**（IP 可在 Mac 上用 `ipconfig getifaddr en0` 查到）
- macOS 首次启动会弹「是否允许接入网络」，点允许即可

网页版特性：

- 游戏事件实时推送到页面（发言、投票、死亡、警长竞选……），玩家座位一目了然
- 轮到你行动时，页面底部弹出操作面板（点按钮投票/选目标，发言用文本框），不用再输编号
- **中途刷新页面、换设备都能续玩**：重新打开页面会自动恢复全部历史和当前等待中的操作
- 一局结束后页面可直接开下一局，无需重启服务

> 两个版本共用同一套游戏引擎与 AI；`data/game_logs/` 战报照常生成。

## 角色

4 狼人 / 4 村民 / 1 预言家 / 1 女巫 / 1 猎人 / 1 守卫，屠边制 + 上警 + 双爆吞警徽，详见 `roleRule/ynls.md`。
