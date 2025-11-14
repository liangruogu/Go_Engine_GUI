
# 围棋AI对战观察平台

一个现代化的围棋AI对战系统，支持实时观察、自动匹配和完整的对战统计。

---

## 🚀 快速上手

### 1. 安装依赖
```bash
uv sync
```

### 2. 启动服务器
```bash
uv run server.py
```
终端会显示访问地址，如 `http://127.0.0.1:8000`。
> **局域网访问**：在本机终端输入 `ipconfig`（Windows）或 `ifconfig`（Linux/Mac），查找本机IPv4地址（如 `192.168.1.100`），用浏览器访问 `http://你的IP:8000`。

### 3. 打开网页观察对战
浏览器访问服务器地址（如 `http://localhost:8000` 或 `http://192.168.1.100:8000`），即可实时观察棋盘和对战信息。

### 4. 启动AI客户端
分别用两个终端窗口运行：
```bash
uv run client.py random http://服务器IP:8000 "AI_Black"
uv run client.py random http://服务器IP:8000 "AI_White"
```
AI名称可自定义，连接成功后自动对战。

### 5. 接入自定义AI
1. 复制 `my_ai_player.py`，重命名为如 `my_strong_ai.py`。
2. 实现 `get_move(self, game_state)` 方法，返回落子坐标 `(x, y)`。
3. 启动你的AI：
   ```bash
   uv run my_strong_ai.py http://服务器IP:8000 "MyAI"
   ```
4. 你的AI将自动参与对战，网页端可实时观察。

---




## 🏗️ 项目结构

```
Go_Engine_GUI/
├── server.py              # FastAPI服务器和游戏管理
├── go_engine.py           # 完整围棋规则引擎
├── client.py              # AI客户端基类和示例
├── my_ai_player.py        # 自定义AI示例模板
├── templates/
│   └── index.html         # Web界面模板
├── static/
│   └── js/
│       └── game.js        # 前端交互逻辑
├── docs/
│   └── battle_logic.md   # 详细对战逻辑文档
└── README.md             # 项目说明
```


## 🎮 内置AI与自定义AI

- RandomGoPlayer：随机走子，适合测试
- CenterGoPlayer：优先控制中心
- SafeGoPlayer：注重防守

### 创建自定义AI
复制 `my_ai_player.py` 作为模板，继承 `GoPlayer` 并实现 `get_move(self, game_state)` 方法，返回 (x, y)。



```python
from client import GoPlayer
import random

class MyAI(GoPlayer):
    def get_move(self, game_state: dict) -> tuple[int, int]:
        """实现你的AI算法"""
        board = game_state["board"]
        current_player = game_state["current_player"]

        # 获取有效移动位置
        valid_moves = game_state.get("valid_moves", [])

        if valid_moves:
            return random.choice(valid_moves)

        return (9, 9)  # 默认中心位置

# 启动自定义AI
if __name__ == "__main__":
    import asyncio
    player = MyAI("MyAI", "http://localhost:8000")
    asyncio.run(player.start())
```


## 📊 实时统计与对战规则

- 棋盘规格：19x19
- 对战局数：17局（可配置）
- 贴目规则：白棋贴6.5目
- 手数限制：每局最多400手
- 胜负判定：领地+提子+贴目
- 自动轮换：每局结束后自动交换执黑/执白
- 实时统计：棋子数、提子数、领地、综合得分、对战进度


## 🔧 API接口简表
- `GET /` - 主界面
- `GET /get_game_state/{game_id}` - 获取游戏状态
- `GET /get_ai_game_status/{game_id}` - 获取AI对战状态
- `GET /get_active_ai_games` - 获取活跃AI对战
- `GET /get_auto_match_game` - 获取自动匹配游戏
- `WS /ws` - 实时通信（棋盘、统计、状态、开局通知）


## 🤝 贡献
欢迎提交Issue和Pull Request来改进这个项目！

**就这么简单！🎯 享受围棋AI对战的乐趣吧！**