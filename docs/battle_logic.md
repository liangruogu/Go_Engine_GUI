# 围棋AI对战系统完整对战逻辑

## 系统架构

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   前端网页界面      │    │    后端服务器      │    │   AI客户端        │
│   (Web Browser)    │◄──►│   (FastAPI)       │◄──►│   (WebSocket)    │
│                   │    │                   │    │                   │
│  - 实时显示棋盘      │    │  - 游戏逻辑管理     │    │  - AI决策算法     │
│  - 棋谱实时更新      │    │  - WebSocket服务  │    │  - 自动对战      │
│  - 对战统计显示      │    │  - 状态同步       │    │                   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## 完整对战流程详解

### 阶段1: 系统初始化与等待连接

#### 1.1 服务器启动
```python
# server.py:989-1007
def setup_default_ai_game():
    """在服务器启动时准备默认AI对战"""
    game_id = game_manager.register_ai_game("AI_BLACK", "AI_WHITE")
    return game_id
```
- 创建GameManager实例
- 准备默认AI对战记录
- 启动WebSocket服务 (端口8000)
- 初始化等待队列

#### 1.2 网页客户端连接
```javascript
// static/js/game.js:460-514
function connectWebSocket() {
    const ws = new WebSocket(protocol + '//' + window.location.host + '/ws');
    // 自动检测并观察正在进行的AI游戏
}
```

### 阶段2: AI客户端匹配

#### 2.1 第一个AI客户端连接
```python
# server.py:49-113
async def add_waiting_player(self, player_id: str, name: str, websocket: WebSocket):
    # 添加到等待队列
    self.waiting_players.append(player)
    # 广播连接更新
    await self.broadcast_connection_update()
```

#### 2.2 第二个AI客户端连接与自动匹配
```python
# server.py:66-113
if self.waiting_players:
    opponent = self.waiting_players.pop(0)
    # 创建自动匹配AI对战记录
    self.auto_match_ai_game_id = self.register_ai_game(
        opponent["name"], player["name"],
        target_games=self.target_games_per_match  # 17局
    )
    # 创建游戏引擎和游戏信息
    engine = GoEngine(19)
    game_id = str(uuid.uuid4())[:8]
```

#### 2.3 匹配成功通知
```python
# server.py:115-153
async def notify_match_success(self, player1, player2, game_id):
    # 通知双方玩家匹配成功
    # 通知黑棋开始第一手
    start_message = {"type": "move", "game_id": game_id, "current_player": 1}
    await player1["websocket"].send_text(json.dumps(start_message))
```

### 阶段3: 第一局对战

#### 3.1 游戏开始流程
1. **黑棋先手**: 服务器发送"move"消息给第一个AI客户端
2. **AI决策**: AI客户端接收消息，调用`get_move()`方法
3. **下棋请求**: AI发送"move"消息到服务器
4. **验证与执行**: 服务器验证权限并执行移动

#### 3.2 移动处理逻辑
```python
# server.py:159-229
async def play_move(self, game_id: str, player_id: str, x: int, y: int):
    # 1. 验证游戏存在
    # 2. 检查游戏是否已结束
    # 3. 验证玩家权限和回合
    # 4. 执行移动
    # 5. 广播移动信息
    # 6. 检查游戏是否结束
```

#### 3.3 游戏结束判断
- **正常结束**: 连续两次虚手
- **手数限制**: 达到400手
- **胜负判定**: 计算领地和提子

### 阶段4: 第一局结束

#### 4.1 游戏结束处理
```python
# server.py:312-367
async def broadcast_game_over(self, game_id: str, winner_text: str, end_reason: str):
    # 防止重复处理
    if game_info.get('is_ending', False):
        return
    game_info['is_ending'] = True

    # 更新AI对战统计
    await self.update_ai_game_stats(ai_game_id, winner_num, game_id)
```

#### 4.2 AI对战统计更新
```python
# server.py:369-394
async def update_ai_game_stats(self, ai_game_id: str, winner: int, finished_game_id: str):
    # 更新胜利记录
    if winner == 1:
        ai_game["ai1"]["wins"] += 1
    elif winner == 2:
        ai_game["ai2"]["wins"] += 1

    # 记录已完成的对局
    ai_game["total_games"] += 1
```

### 阶段5: 第二局自动开始

#### 5.1 准备下一局
```python
# server.py:430-517
async def prepare_next_round(self, ai_game_id: str):
    # 检查是否完成所有对局 (17局)
    if ai_game["total_games"] >= ai_game["target_games"]:
        return

    # 延迟3秒后开始下一局
    await asyncio.sleep(3)

    # 清理旧游戏
    if current_match_id in self.games:
        del self.games[current_match_id]

    # 创建新游戏
    match_id = self.start_ai_game(ai_game_id)
```

#### 5.2 新局游戏初始化
```python
# server.py:482-517
if match_id:
    # 更新游戏信息
    self.game_info[match_id]["player1"] = player1_info
    self.game_info[match_id]["player2"] = player2_info
    # 初始化新游戏状态
    self.game_info[match_id]["move_count"] = 0
    self.game_info[match_id]["is_ending"] = False

    # 通知黑棋开始第一手
    if player1_info and player1_info.get("websocket"):
        start_message = {"type": "move", "game_id": match_id, "current_player": 1}
        await player1_info["websocket"].send_text(json.dumps(start_message))
```

#### 5.3 广播新局开始
```python
# server.py:519-540
async def broadcast_new_round_start(self, ai_game_id: str, round_number: int):
    message = {
        "type": "new_round_start",
        "game_id": ai_game_id,
        "round_number": round_number,
        "total_rounds": ai_game["target_games"],
        "player1": ai_game["ai1"]["name"],
        "player2": ai_game["ai2"]["name"]
    }
    # 发送给所有网页观察者
    for websocket in self.websocket_connections.values():
        await websocket.send_text(json.dumps(message))
```

### 阶段6: 重复对战 (第3-16局)

- 重复阶段3-5的流程
- 每局独立计算胜负
- 累计对战统计
- 实时更新网页显示

### 阶段7: 第17局结束与系列完成

#### 7.1 检查系列完成
```python
# server.py:357-365
if self.ai_games[ai_game_id]["total_games"] >= self.ai_games[ai_game_id]["target_games"]:
    # 对战结束
    await self.finish_ai_series(ai_game_id)
    print(f"🏆 AI对战 {ai_game_id} 完成！总比分:")
```

#### 7.2 系列完成处理
```python
# server.py:395-428
async def finish_ai_series(self, ai_game_id: str):
    ai_game["status"] = "finished"

    # 广播最终结果
    message = {
        "type": "ai_series_complete",
        "game_id": ai_game_id,
        "final_results": {
            "ai1": ai_game["ai1"],
            "ai2": ai_game["ai2"],
            "total_games": ai_game["total_games"],
            "target_games": ai_game["target_games"]
        }
    }

    # 如果是自动匹配，重置状态准备下一组对战
    if ai_game_id == self.auto_match_ai_game_id:
        await asyncio.sleep(5)
        self.auto_match_ai_game_id = None
```

## 状态同步机制

### WebSocket消息类型
```python
# 服务器 -> 客户端
{
    "type": "move",           # 移动更新
    "game_over",             # 游戏结束
    "new_round_start",       # 新局开始
    "ai_game_update",        # AI对战状态更新
    "ai_series_complete",    # 系列完成
    "connection_update"      # 连接状态更新
}

# 客户端 -> 服务器
{
    "type": "join",           # 加入游戏
    "move",                 # 下棋
    "pass",                 # 虚手
    "resign",               # 认输
}
```

### 实时显示流程
1. **移动更新**: 每次下棋后立即广播
2. **棋盘同步**: 网页客户端主动获取完整棋盘状态
3. **统计更新**: 实时更新比分和局数
4. **状态通知**: 游戏状态变化立即通知

## 关键配置参数

```python
# server.py:46-47
self.max_moves_per_game = 400      # 每局最大手数
self.target_games_per_match = 17    # 每次对战目标局数

# go_engine.py:264-265
white_score += 6.5  # 白棋贴目
```

## 错误处理机制

1. **游戏结束保护**: 防止已结束游戏继续下棋
2. **重复处理保护**: 防止多次处理同一事件
3. **连接异常处理**: WebSocket断线自动重连
4. **数据验证**: 所有输入数据严格验证

## 扩展性设计

- **AI算法**: 支持多种AI策略
- **游戏规则**: 支持不同规则变体
- **对战模式**: 支持多人对战和锦标赛
- **观察模式**: 支持多个观察者同时观看