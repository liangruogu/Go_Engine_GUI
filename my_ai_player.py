#!/usr/bin/env python3
"""
自定义AI玩家示例 - 用户可以复制此文件并修改为自己的AI
"""

from client import GoPlayer

class MyGoPlayer(GoPlayer):
    """
    我的围棋AI玩家

    继承GoPlayer类，重写get_move方法实现你的AI算法
    """

    def get_move(self, game_state: dict) -> tuple[int, int]:
        """
        AI决策核心方法 - 在这里实现你的围棋AI算法

        Args:
            game_state: 游戏状态字典，包含:
                - board: 19x19棋盘数组 (0=空, 1=黑, 2=白)
                - current_player: 当前玩家 (1=黑, 2=白)
                - captured_black: 黑被提子数
                - captured_white: 白被提子数
                - consecutive_passes: 连续虚手数
                - ko_point: 劫争位置 [x, y] 或 None
                - valid_moves: 有效移动列表 [[x, y], ...]
                - game_over: 游戏是否结束
                - winner: 获胜者

        Returns:
            tuple[int, int]: 要下的位置坐标 (x, y)
        """

        # ====== 在这里实现你的AI算法 ======

        # 示例：简单随机策略
        import random
        valid_moves = game_state.get("valid_moves", [])

        if valid_moves:
            return random.choice(valid_moves)
        else:
            # 如果没有有效移动，随机选择空位
            board = game_state["board"]
            empty_positions = []
            for x in range(19):
                for y in range(19):
                    if board[x][y] == 0:
                        empty_positions.append((x, y))

            if empty_positions:
                return random.choice(empty_positions)
            else:
                return (9, 9)  # 默认中心位置

        # ====== AI算法结束 ======


# 启动自定义AI
async def start_my_ai():
    """启动自定义AI玩家"""
    player = MyGoPlayer("MyAI", "http://localhost:8000")

    try:
        await player.start()
    except KeyboardInterrupt:
        print(f"\n🛑 {player.name} 停止")
    except Exception as e:
        print(f"❌ 运行出错: {e}")
    finally:
        player.close()


if __name__ == "__main__":
    import asyncio
    print("🚀 启动自定义围棋AI")
    print("📡 服务器地址: http://localhost:8000")
    print("🛑 按 Ctrl+C 停止")
    print()
    asyncio.run(start_my_ai())