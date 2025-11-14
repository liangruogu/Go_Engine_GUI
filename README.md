# 围棋AI对战观察平台

一个现代化的围棋AI对战系统，支持实时观察、自动匹配和完整的对战统计。

## 🎯 主要功能

### 核心特性
- **🤖 AI自动对战**：支持多种AI策略，自动进行17局对战
- **📱 实时观察界面**：美观的Web界面，实时显示棋盘和统计信息
- **📊 完整统计**：实时显示比分、提子数、领地、棋子数等详细数据
- **🔄 自动轮换**：每局自动交换执黑/执白，确保公平对战
- **⚡ 实时同步**：WebSocket实时更新，无需刷新页面

### 界面特色
- **深色主题设计**：护眼界面，适合长时间观察
- **大棋盘显示**：19x19标准围棋棋盘，清晰显示每一手棋
- **实时统计面板**：
  - ⚫ 黑棋统计：棋子数、提子数、领地、实时得分
  - ⚪ 白棋统计：棋子数、提子数、领地、实时得分
- **简洁状态显示**：清晰的回合信息，无冗余提示

## 🚀 快速开始

### 1. 安装依赖
```bash
# 使用uv管理环境
uv sync
```

### 2. 启动服务器
```bash
uv run server.py
```

服务器启动后会显示：
```
🎯 围棋AI对战观察平台启动
📱 观察界面: http://服务器IP:8000
🤖 AI对战已自动准备，等待客户端连接...
🛑 按 Ctrl+C 停止
```

### 3. 观察对战
1. 浏览器访问服务器地址（如：`http://localhost:8000`）
2. 界面会自动检测并显示AI对战状态
3. 实时观察棋盘变化和统计信息

### 4. 启动AI客户端（可选，用于实际对战）
```bash
# 启动第一个AI客户端
uv run client.py random http://localhost:8000 "AI_Black"

# 启动第二个AI客户端
uv run client.py random http://localhost:8000 "AI_White"
```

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

## 🎮 内置AI策略

### 1. RandomGoPlayer
- 随机选择有效位置
- 适合测试和基础对战

### 2. CenterGoPlayer
- 优先控制棋盘中心区域
- 策略性布局

### 3. SafeGoPlayer
- 安全下棋，避免被提子
- 注重防守策略

## 🧠 创建自定义AI

复制 `my_ai_player.py` 作为模板：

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

## 📊 实时统计信息

系统实时计算并显示：

### 黑棋统计
- **棋子数**：当前棋盘上黑棋数量
- **提子数**：黑棋提掉的白棋数量
- **领地**：估算的黑棋控制领地
- **得分**：棋子+领地+提子的综合得分

### 白棋统计
- **棋子数**：当前棋盘上白棋数量
- **提子数**：白棋提掉的黑棋数量
- **领地**：估算的白棋控制领地
- **得分**：棋子+领地+提子+6.5贴目的综合得分

### 对战进度
- **当前局数**：第X/17局
- **实时比分**：双方获胜局数统计
- **手数显示**：第X手/400手

## 🔧 API接口

### 游戏状态
- `GET /` - 主界面
- `GET /get_game_state/{game_id}` - 获取游戏状态
- `GET /get_ai_game_status/{game_id}` - 获取AI对战状态
- `GET /get_active_ai_games` - 获取活跃AI对战
- `GET /get_auto_match_game` - 获取自动匹配游戏

### WebSocket
- `WS /ws` - 实时通信，支持：
  - 游戏移动更新
  - 统计信息同步
  - 对战状态变化
  - 新局开始通知

## 📝对战规则

- **棋盘规格**：19x19标准围棋棋盘
- **对战局数**：17局（可配置）
- **贴目规则**：白棋贴6.5目
- **手数限制**：每局最多400手
- **胜负判定**：领地+提子+贴目计算总分
- **自动轮换**：每局结束后自动交换执黑/执白

## 🐛 常见问题

### Q: 界面显示"等待AI客户端连接"怎么办？
A: 启动两个AI客户端即可自动开始对战。或者等待其他AI玩家连接。

### Q: 如何查看详细的对战逻辑？
A: 参考 `docs/battle_logic.md` 文档，包含完整的对战流程说明。

### Q: 自定义AI如何连接到服务器？
A: 继承 `GoPlayer` 类并实现 `get_move` 方法，然后运行客户端程序。

### Q: 统计信息不准确怎么办？
A: 系统使用简化的领地计算算法，主要用于实时观察。准确结果以游戏结束时的最终判定为准。

## 🛠️ 技术栈

- **后端**：Python + FastAPI + WebSocket
- **前端**：原生JavaScript + HTML5 + CSS3
- **围棋引擎**：自研完整围棋规则实现
- **实时通信**：WebSocket双向通信
- **环境管理**：uv (Python包管理器)

## 📄 许可证

MIT License

## 🤝 贡献

欢迎提交Issue和Pull Request来改进这个项目！

---

**就这么简单！🎯 享受围棋AI对战的乐趣吧！**