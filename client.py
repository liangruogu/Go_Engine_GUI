#!/usr/bin/env python3
"""
围棋对战客户端 - AI玩家实现
用户需要继承GoPlayer类并实现get_move方法
"""

import requests
import time
import asyncio
import websockets
import json
from typing import List, Tuple, Optional
import random

class GoPlayer:
    """围棋玩家基类 - 用户需要继承这个类并实现get_move方法"""

    def __init__(self, name: str, server_url: str = "http://localhost:8000"):
        """
        初始化围棋玩家

        Args:
            name: 玩家名称
            server_url: 服务器地址
        """
        self.name = name
        self.server_url = server_url
        self.player_id = None
        self.game_id = None
        self.my_color = None
        self.moves_history = []

    async def connect(self):
        """连接到服务器"""
        try:
            # 创建WebSocket连接
            uri = self.server_url.replace('http://', 'ws://').replace('https://', 'wss://') + "/ws"
            self.websocket = await websockets.connect(uri)

            # 接收连接确认
            response = await self.websocket.recv()
            data = json.loads(response)

            if data["type"] == "connected":
                self.player_id = data["player_id"]
                print(f"✅ {self.name} 连接成功，玩家ID: {self.player_id}")
                return True
            else:
                print(f"❌ 连接失败: {data}")
                return False

        except Exception as e:
            print(f"❌ 连接服务器失败: {e}")
            return False

    async def join_game(self):
        """加入游戏匹配"""
        if not self.websocket:
            print("❌ 未连接到服务器")
            return False

        try:
            # 发送加入游戏请求
            message = {
                "type": "join",
                "name": self.name
            }
            await self.websocket.send(json.dumps(message))

            # 等待匹配结果
            while True:
                response = await self.websocket.recv()
                data = json.loads(response)

                if data["type"] == "match_found":
                    self.game_id = data["game_id"]
                    self.my_color = "black" if data["color"] == "black" else "white"
                    opponent_name = data["opponent"]["name"]
                    opponent_color = "white" if data["color"] == "black" else "black"

                    print(f"🎮 匹配成功！")
                    print(f"   游戏 ID: {self.game_id}")
                    print(f"   我执{self.my_color}，对手{opponent_name}执{opponent_color}")
                    return True

                elif data["type"] == "waiting":
                    print("⏳ 等待其他玩家加入...")
                    continue

                elif data["type"] == "error":
                    print(f"❌ 加入游戏失败: {data['message']}")
                    return False

        except Exception as e:
            print(f"❌ 加入游戏失败: {e}")
            return False

    async def play_move(self, x: int, y: int, max_retries: int = 3):
        """下棋"""
        if not self.websocket or not self.game_id:
            print("❌ 未连接或未加入游戏")
            return False

        for attempt in range(max_retries):
            try:
                message = {
                    "type": "move",
                    "game_id": self.game_id,
                    "x": x,
                    "y": y
                }
                await self.websocket.send(json.dumps(message))
                return True
            except Exception as e:
                print(f"❌ 下棋失败(尝试{attempt + 1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep(0.1)
                else:
                    return False

        return False

    async def pass_turn(self):
        """虚手"""
        if not self.websocket or not self.game_id:
            print("❌ 未连接或未加入游戏")
            return False

        try:
            message = {
                "type": "pass",
                "game_id": self.game_id
            }
            await self.websocket.send(json.dumps(message))
            return True
        except Exception as e:
            print(f"❌ 虚手失败: {e}")
            return False

    def get_move(self, game_state: dict) -> Tuple[int, int]:
        """
        AI决策方法 - 用户必须实现这个方法

        Args:
            game_state: 当前游戏状态
                - board: 棋盘状态 19x19数组
                - current_player: 当前玩家 (1=黑, 2=白)
                - captured_black: 黑被提子数
                - captured_white: 白被提子数
                - consecutive_passes: 连续虚手数
                - ko_point: 劫争位置
                - valid_moves: 有效移动列表
                - game_over: 游戏是否结束
                - winner: 获胜者

        Returns:
            Tuple[int, int]: 要下的位置坐标 (x, y)
        """
        raise NotImplementedError("子类必须实现get_move方法")

    async def listen_game(self):
        """监听游戏事件并自动下棋"""
        if not self.websocket:
            print("❌ 未连接到服务器")
            return

        try:
            while True:
                response = await self.websocket.recv()
                data = json.loads(response)

                if data["type"] == "move":
                    # 这是广播消息，表示对手刚刚下了一步棋，轮到我方了
                    # 或者对手的移动通知，我们不需要处理，等待your_turn信号即可
                    continue

                elif data["type"] == "your_turn":
                    print(f"[DEBUG] 收到your_turn消息: {data}")
                    # 轮到我方下棋
                    # 如果消息中包含game_id，则更新本地game_id（处理新游戏的情况）
                    if "game_id" in data and data["game_id"] != self.game_id:
                        print(f"[DEBUG] 🔄 更新游戏ID: {self.game_id} -> {data['game_id']}")
                        self.game_id = data["game_id"]
                        self.moves_history = []  # 重置移动历史

                    print(f"[DEBUG] 🔄 轮到我方({self.my_color})下棋，当前game_id={self.game_id}")

                    # 检查game_id是否有效
                    if not self.game_id:
                        print("⚠️ 游戏ID无效，等待新游戏...")
                        # await asyncio.sleep(0.5)
                        continue

                    # 优先使用WebSocket推送的棋盘状态
                    game_state = data.get("game_state")
                    if not game_state or "board" not in game_state:
                        try:
                            state_response = requests.get(
                                f"{self.server_url}/get_game_state/{self.game_id}?player_id={self.player_id}",
                                timeout=5.0
                            )
                            if state_response.status_code == 404:
                                print("⚠️ 游戏已结束或不存在，等待新游戏...")
                                continue
                            game_state = state_response.json()
                        except Exception as e:
                            print(f"❌ 获取棋盘状态失败: {e}")
                            continue

                    if not game_state or "board" not in game_state:
                        print("⚠️ 游戏状态无效，等待新游戏...")
                        continue

                    if game_state.get("game_over"):
                        print("🏁 游戏结束!")
                        break

                    # 调用AI决策
                    x, y = self.get_move(game_state)

                    # 下棋
                    move_success = await self.play_move(x, y)
                    if move_success:
                        self.moves_history.append((x, y))  # 记录移动历史
                        print(f"✅ 我方下在({x}, {y})")
                    else:
                        print(f"❌ 下棋失败，尝试重新选择位置...")
                        continue

                elif data["type"] == "pass":
                    # 对手虚手，轮到我方
                    if data["current_player"] != (1 if self.my_color == "black" else 2):
                        continue

                    print(f"🔄 对手虚手，轮到我方({self.my_color})...")

                    try:
                        state_response = requests.get(
                            f"{self.server_url}/get_game_state/{self.game_id}?player_id={self.player_id}"
                        )

                        if state_response.status_code == 404:
                            print("⚠️ 游戏已结束或不存在，等待新游戏...")
                            # await asyncio.sleep(1)
                            continue

                        game_state = state_response.json()

                        if not game_state or "board" not in game_state:
                            print("⚠️ 游戏状态无效，等待新游戏...")
                            # await asyncio.sleep(1)
                            continue

                        if game_state.get("game_over"):
                            print("🏁 游戏结束!")
                            break

                        # AI决策是否虚手
                        if self.should_pass(game_state):
                            await self.pass_turn()
                            print("✅ 我方虚手")
                        else:
                            x, y = self.get_move(game_state)
                            move_success = await self.play_move(x, y)
                            if move_success:
                                self.moves_history.append((x, y))  # 记录移动历史
                                print(f"✅ 我方下在({x}, {y})")

                    except requests.exceptions.RequestException as e:
                        print(f"⚠️ 网络请求错误: {e}，等待重试...")
                        # await asyncio.sleep(1)
                    except Exception as e:
                        print(f"❌ 下棋过程出错: {e}")
                        # await asyncio.sleep(1)

                elif data["type"] == "move_error":
                    print(f"❌ 移动被拒绝: {data.get('error', '未知错误')}，位置({data.get('attempted_move', [0, 0])[0]}, {data.get('attempted_move', [0, 0])[1]})")
                    # 等待下一轮重新尝试
                    # await asyncio.sleep(0.5)

                elif data["type"] == "game_over":
                    print(f"🏁 游戏结束! {data.get('winner', '未知结果')}")
                    # 重置游戏ID，准备接收下一局
                    self.game_id = None
                    self.moves_history = []
                    print("🔄 已重置客户端状态，等待新游戏...")
                    continue # 继续监听，等待 "match_found" 或 "new_game_start"

                elif data["type"] == "match_found":
                    # 新的匹配开始
                    self.game_id = data["game_id"]
                    self.moves_history = []  # 重置移动历史
                    self.my_color = "black" if data["color"] == "black" else "white"
                    opponent_name = data["opponent"]["name"]
                    opponent_color = "white" if data["color"] == "black" else "black"
                    print(f"🎮 新局开始！")
                    print(f"   游戏 ID: {self.game_id}")
                    print(f"   我执{self.my_color}，对手{opponent_name}执{opponent_color}")

                elif data["type"] == "new_game_start":
                    # 新游戏开始（用于AI对战系列的新局）
                    self.game_id = data["game_id"]
                    self.moves_history = []  # 重置移动历史

                    # 优先使用服务器明确指定的颜色
                    if "my_color" in data:
                        self.my_color = data["my_color"]
                        print(f"🎮 新局开始！服务器指定我执{self.my_color}")
                    else:
                        # 根据AI名称判断自己的颜色
                        if data.get('black_player') == self.name:
                            self.my_color = "black"
                        elif data.get('white_player') == self.name:
                            self.my_color = "white"
                        else:
                            # 如果名称不完全匹配，尝试模糊匹配
                            if "black" in self.name.lower() or "AI_BLACK" in self.name:
                                self.my_color = "black"
                            else:
                                self.my_color = "white"
                        print(f"🎮 新局开始！根据名称判断我执{self.my_color}")

                    print(f"   第{data.get('round_number', '?')}局")
                    print(f"   游戏 ID: {self.game_id}")
                    print(f"   黑方: {data.get('black_player', 'Unknown')}")
                    print(f"   白方: {data.get('white_player', 'Unknown')}")


                elif data["type"] == "new_game_ready":
                    # 新游戏准备就绪通知（用于白棋）
                    self.game_id = data["game_id"]
                    self.moves_history = []  # 重置移动历史
                    if "color" in data:
                        self.my_color = data["color"]
                    opponent_name = data.get("opponent", "Unknown")
                    print(f"📤 新游戏准备完成！")
                    print(f"   游戏 ID: {self.game_id}")
                    print(f"   我执{self.my_color}，对手{opponent_name}")

        except Exception as e:
            print(f"❌ 监听游戏失败: {e}")

    def should_pass(self, game_state: dict) -> bool:
        """
        判断是否应该虚手 - 改进版实现
        """
        # 如果没有有效移动，必须虚手
        valid_moves = game_state.get("valid_moves", [])
        if len(valid_moves) == 0:
            return True

        # 如果连续虚手数较高，考虑结束游戏
        consecutive_passes = game_state.get("consecutive_passes", 0)
        if consecutive_passes >= 1:
            # 对手已经虚手了，我们也虚手来结束
            return True

        # 如果游戏进展较慢（比如已下很多手），考虑战略性地虚手
        total_moves = len(self.moves_history)
        if total_moves > 150:  # 下到150手后可以考虑战略虚手
            # 30%的概率选择虚手来模拟思考
            return random.random() < 0.3

        # 其他情况不虚手
        return False

    def _get_valid_moves(self, board: List[List[int]], color: int) -> List[Tuple[int, int]]:
        """获取所有合法移动位置（简化版围棋规则验证）"""
        valid_moves = []

        for x in range(19):
            for y in range(19):
                if self._is_valid_move(board, x, y, color):
                    valid_moves.append((x, y))

        return valid_moves

    def _is_valid_move(self, board: List[List[int]], x: int, y: int, color: int) -> bool:
        """检查移动是否合法（简化版验证）"""
        # 1. 基本边界检查
        if not (0 <= x < 19 and 0 <= y < 19):
            return False

        # 2. 位置必须为空
        if board[x][y] != 0:
            return False

        # 3. 简化的自杀检查 - 避免在明显没有气的位置下棋
        # 检查周围是否有空位或可以提子
        has_liberty_or_capture = False
        enemy_color = 3 - color

        for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            nx, ny = x + dx, y + dy

            if not (0 <= nx < 19 and 0 <= ny < 19):
                continue

            if board[nx][ny] == 0:
                # 有空位，有气
                has_liberty_or_capture = True
                break
            elif board[nx][ny] == enemy_color:
                # 检查是否可以提子（简化检查）
                if self._would_be_captured(board, nx, ny, enemy_color):
                    has_liberty_or_capture = True
                    break

        return has_liberty_or_capture

    def _would_be_captured(self, board: List[List[int]], x: int, y: int, color: int) -> bool:
        """检查指定位置的棋子是否会被提子（简化版）"""
        # 统计周围空位数
        empty_count = 0
        for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            nx, ny = x + dx, y + dy
            if (0 <= nx < 19 and 0 <= ny < 19 and board[nx][ny] == 0):
                empty_count += 1

        # 如果周围没有空位，很可能会被提子
        return empty_count == 0

    async def start(self):
        """启动AI玩家 - 连接服务器并开始游戏"""
        print(f"🚀 启动围棋AI玩家: {self.name}")

        # 连接服务器
        if not await self.connect():
            return False

        # 加入游戏
        if not await self.join_game():
            return False

        # 开始监听游戏并自动下棋
        await self.listen_game()

    def close(self):
        """关闭连接"""
        if hasattr(self, 'websocket'):
            asyncio.create_task(self.websocket.close())


# 示例AI实现
class RandomGoPlayer(GoPlayer):
    """随机AI玩家示例"""

    def get_move(self, game_state: dict) -> Tuple[int, int]:
        """随机选择一个有效位置"""
        board = game_state["board"]
        current_player = game_state.get("current_player", 1)
        my_color = 1 if self.my_color == "black" else 2

        # 首先检查是否需要虚手
        if game_state.get("game_over", False):
            raise Exception("游戏已结束")

        # 使用服务器提供的有效移动列表（如果有的话）
        valid_moves = game_state.get("valid_moves", [])
        if valid_moves:
            return random.choice(valid_moves)

        # 如果没有有效移动列表，自己生成一个
        valid_positions = self._get_valid_moves(board, my_color)

        if not valid_positions:
            # 没有合法位置，虚手
            raise Exception("没有可下位置，应该虚手")

        # 随机选择一个有效位置
        return random.choice(valid_positions)


class CenterGoPlayer(GoPlayer):
    """中心控制AI玩家示例"""

    def get_move(self, game_state: dict) -> Tuple[int, int]:
        """优先控制棋盘中心"""
        board = game_state["board"]
        my_color = 1 if self.my_color == "black" else 2

        # 首先检查是否需要虚手
        if game_state.get("game_over", False):
            raise Exception("游戏已结束")

        # 使用服务器提供的有效移动列表
        valid_moves = game_state.get("valid_moves", [])

        # 中心位置优先级
        center_positions = [
            (9, 9), (8, 9), (10, 9), (9, 8), (9, 10),
            (8, 8), (8, 10), (10, 8), (10, 10)
        ]

        # 在有效移动中找中心位置
        if valid_moves:
            for pos in center_positions:
                if pos in valid_moves:
                    return pos
            return random.choice(valid_moves)

        # 找中心空位（使用父类的验证方法）
        for x, y in center_positions:
            if self._is_valid_move(board, x, y, my_color):
                return (x, y)

        # 使用父类的方法获取其他有效位置
        return super().get_move(game_state)


class SafeGoPlayer(GoPlayer):
    """安全型AI玩家示例"""

    def get_move(self, game_state: dict) -> Tuple[int, int]:
        """安全下棋，避免被提子"""
        board = game_state["board"]
        my_color = 1 if self.my_color == "black" else 2

        # 首先检查是否需要虚手
        if game_state.get("game_over", False):
            raise Exception("游戏已结束")

        # 使用服务器提供的有效移动列表
        valid_moves = game_state.get("valid_moves", [])

        # 寻找安全的空位（周围有己方棋子）
        safe_positions = []

        for x in range(19):
            for y in range(19):
                if board[x][y] == 0 and self._is_valid_move(board, x, y, my_color):
                    # 检查周围是否有己方棋子
                    is_safe = False
                    for dx in [-1, 0, 1]:
                        for dy in [-1, 0, 1]:
                            if dx == 0 and dy == 0:
                                continue
                            nx, ny = x + dx, y + dy
                            if (0 <= nx < 19 and 0 <= ny < 19 and
                                board[nx][ny] == my_color):
                                safe_positions.append((x, y))
                                is_safe = True
                                break
                        if is_safe:
                            break

        if safe_positions:
            return random.choice(safe_positions)

        # 如果没有安全位置，使用一般的有效位置
        if valid_moves:
            return random.choice(valid_moves)

        # 使用父类的方法获取其他有效位置
        return super().get_move(game_state)


# 使用示例
async def main():
    """主函数 - 启动AI玩家"""
    import sys

    if len(sys.argv) > 1:
        player_type = sys.argv[1].lower()
        server_url = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:8000"
        player_name = sys.argv[3] if len(sys.argv) > 3 else f"AI_{player_type}"
    else:
        # 默认使用随机AI
        player_type = "random"
        server_url = "http://localhost:8000"
        player_name = "AI_Random"

    # 根据类型创建AI玩家
    if player_type == "random":
        player = RandomGoPlayer(player_name, server_url)
    elif player_type == "center":
        player = CenterGoPlayer(player_name, server_url)
    elif player_type == "safe":
        player = SafeGoPlayer(player_name, server_url)
    else:
        print(f"❌ 不支持的AI类型: {player_type}")
        print("支持的类型: random, center, safe")
        return

    try:
        await player.start()
    except KeyboardInterrupt:
        print(f"\n🛑 {player.name} 停止")
    except Exception as e:
        print(f"❌ 运行出错: {e}")
    finally:
        player.close()


if __name__ == "__main__":
    asyncio.run(main())
