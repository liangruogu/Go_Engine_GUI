"""
围棋规则引擎
实现完整的围棋规则：提子、劫争、终局等
"""

from typing import List, Tuple, Set, Optional
import copy

class GoEngine:
    def __init__(self, size=19):
        self.size = size
        self.reset()

    def reset(self):
        """重置棋盘"""
        self.board = [[0 for _ in range(self.size)] for _ in range(self.size)]  # 0:空 1:黑 2:白
        self.current_player = 1  # 1:黑 2:白
        self.captured_black = 0  # 黑被提子数
        self.captured_white = 0  # 白被提子数
        self.ko_point = None  # 劫争位置
        self.history = []  # 历史记录
        self.last_move = None
        self.consecutive_passes = 0  # 连续虚手次数

    def get_state(self):
        """获取当前游戏状态"""
        return {
            'board': self.board,
            'current_player': self.current_player,
            'captured_black': self.captured_black,
            'captured_white': self.captured_white,
            'ko_point': self.ko_point,
            'last_move': self.last_move,
            'consecutive_passes': self.consecutive_passes,
            'game_over': self.is_game_over(),
            'winner': self.get_winner(),
            'valid_moves': self.get_valid_moves()
        }

    def is_valid_position(self, x, y):
        """检查位置是否有效"""
        return 0 <= x < self.size and 0 <= y < self.size

    def get_neighbors(self, x, y):
        """获取相邻位置"""
        neighbors = []
        for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            nx, ny = x + dx, y + dy
            if self.is_valid_position(nx, ny):
                neighbors.append((nx, ny))
        return neighbors

    def get_group(self, x, y):
        """获取连通的同色棋子组"""
        if self.board[x][y] == 0:
            return set()

        color = self.board[x][y]
        group = set()
        stack = [(x, y)]

        while stack:
            cx, cy = stack.pop()
            if (cx, cy) in group:
                continue
            group.add((cx, cy))

            for nx, ny in self.get_neighbors(cx, cy):
                if self.board[nx][ny] == color and (nx, ny) not in group:
                    stack.append((nx, ny))

        return group

    def get_liberties(self, group):
        """获取棋子组的气"""
        liberties = set()
        for x, y in group:
            for nx, ny in self.get_neighbors(x, y):
                if self.board[nx][ny] == 0:
                    liberties.add((nx, ny))
        return liberties

    def would_capture(self, x, y, color):
        """检查是否会造成提子"""
        # 临时放置棋子
        self.board[x][y] = color

        captured = []
        enemy_color = 3 - color

        for nx, ny in self.get_neighbors(x, y):
            if self.board[nx][ny] == enemy_color:
                enemy_group = self.get_group(nx, ny)
                if not self.get_liberties(enemy_group):
                    captured.extend(enemy_group)

        # 恢复棋盘
        self.board[x][y] = 0

        return captured

    def is_suicide(self, x, y, color):
        """检查是否是自杀"""
        if self.board[x][y] != 0:
            return True

        # 如果能提子就不是自杀
        if self.would_capture(x, y, color):
            return False

        # 临时放置棋子
        self.board[x][y] = color
        group = self.get_group(x, y)
        liberties = self.get_liberties(group)
        self.board[x][y] = 0

        return len(liberties) == 0

    def is_valid_move(self, x, y, color):
        """检查移动是否有效"""
        if not self.is_valid_position(x, y):
            return False

        if self.board[x][y] != 0:
            return False

        # 检查劫争
        if self.ko_point == (x, y):
            return False

        # 检查自杀
        if self.is_suicide(x, y, color):
            return False

        return True

    def get_valid_moves(self, color=None):
        """获取所有有效移动"""
        if color is None:
            color = self.current_player

        valid_moves = []
        for x in range(self.size):
            for y in range(self.size):
                if self.is_valid_move(x, y, color):
                    valid_moves.append((x, y))
        return valid_moves

    def play_move(self, x, y):
        """下棋"""
        if self.is_game_over():
            return {'success': False, 'error': '游戏已结束'}

        if not self.is_valid_move(x, y, self.current_player):
            return {'success': False, 'error': '无效移动'}

        # 保存当前状态用于劫争检测
        board_copy = copy.deepcopy(self.board)

        # 执行移动
        self.board[x][y] = self.current_player

        # 检查并执行提子
        captured = []
        enemy_color = 3 - self.current_player

        for nx, ny in self.get_neighbors(x, y):
            if self.board[nx][ny] == enemy_color:
                enemy_group = self.get_group(nx, ny)
                if not self.get_liberties(enemy_group):
                    for cx, cy in enemy_group:
                        self.board[cx][cy] = 0
                        captured.append((cx, cy))

        # 更新提子数
        if self.current_player == 1:  # 黑方提白子
            self.captured_white += len(captured)
        else:  # 白方提黑子
            self.captured_black += len(captured)

        # 检查劫争
        self.ko_point = None
        if len(captured) == 1 and len(self.get_group(x, y)) == 1:
            # 如果提子后棋盘恢复到之前的状态，形成劫争
            if copy.deepcopy(self.board) == board_copy:
                self.ko_point = captured[0]

        # 记录移动
        self.last_move = (x, y, self.current_player)
        self.history.append((x, y, self.current_player))
        self.consecutive_passes = 0

        # 切换玩家
        self.current_player = 3 - self.current_player

        return {'success': True, 'captured': captured}

    def pass_turn(self):
        """虚手"""
        if self.is_game_over():
            return {'success': False, 'error': '游戏已结束'}

        self.history.append(('pass', self.current_player))
        self.consecutive_passes += 1
        self.ko_point = None
        self.current_player = 3 - self.current_player

        return {'success': True}

    def is_game_over(self):
        """检查游戏是否结束"""
        return self.consecutive_passes >= 2

    def calculate_territory(self):
        """计算领地（改进版）"""
        territory = {1: set(), 2: set()}  # 黑白领地
        visited = set()

        for x in range(self.size):
            for y in range(self.size):
                if self.board[x][y] == 0 and (x, y) not in visited:
                    # 找空区域
                    empty_area = []
                    border_colors = set()
                    border_influence = {}  # 记录边界的影响力
                    stack = [(x, y)]

                    while stack:
                        cx, cy = stack.pop()
                        if (cx, cy) in visited:
                            continue
                        visited.add((cx, cy))
                        empty_area.append((cx, cy))

                        for nx, ny in self.get_neighbors(cx, cy):
                            if self.board[nx][ny] == 0 and (nx, ny) not in visited:
                                stack.append((nx, ny))
                            elif self.board[nx][ny] != 0:
                                color = self.board[nx][ny]
                                border_colors.add(color)
                                # 计算边界影响力：统计该颜色在边界上的棋子数
                                border_influence[color] = border_influence.get(color, 0) + 1

                    # 如果区域只接触一种颜色，明确属于该颜色
                    if len(border_colors) == 1:
                        color = list(border_colors)[0]
                        territory[color].update(empty_area)
                    # 如果区域接触两种颜色，按影响力分配
                    elif len(border_colors) == 2 and border_influence:
                        # 按边界影响力比例分配，但主要看数量
                        if border_influence[1] > border_influence[2]:
                            # 黑棋影响力更大
                            if border_influence[1] >= border_influence[2] * 1.5:
                                territory[1].update(empty_area)
                        elif border_influence[2] > border_influence[1]:
                            # 白棋影响力更大
                            if border_influence[2] >= border_influence[1] * 1.5:
                                territory[2].update(empty_area)
                        # 影响力接近的公共区域不分配给任何一方

        return territory

    def get_game_stats(self):
        """获取实时游戏统计信息"""
        # 计算当前棋盘上的棋子数
        black_stones = sum(1 for row in self.board for val in row if val == 1)
        white_stones = sum(1 for row in self.board for val in row if val == 2)

        # 计算领地（实时估算）
        territory = self.calculate_territory()

        # 实时得分估算
        black_score = black_stones + len(territory[1]) + self.captured_white
        white_score = white_stones + len(territory[2]) + self.captured_black + 6.5  # 贴目

        return {
            'black_stones': black_stones,
            'white_stones': white_stones,
            'black_captured': self.captured_black,
            'white_captured': self.captured_white,
            'black_territory': len(territory[1]),
            'white_territory': len(territory[2]),
            'black_score': round(black_score, 1),
            'white_score': round(white_score, 1),
            'total_moves': len(self.history)
        }

    def get_winner(self, force_end=False):
        """获取获胜者"""
        # 如果不是强制结束，检查是否真的游戏结束了
        if not force_end and not self.is_game_over():
            return None

        # 计算领地
        territory = self.calculate_territory()

        # 黑方得分：黑子数 + 黑领地 + 提白子数
        black_score = sum(1 for row in self.board for val in row if val == 1)
        black_score += len(territory[1])
        black_score += self.captured_white

        # 白方得分：白子数 + 白领地 + 提黑子数 + 贴目(6.5目)
        white_score = sum(1 for row in self.board for val in row if val == 2)
        white_score += len(territory[2])
        white_score += self.captured_black
        white_score += 6.5  # 贴目

        # 打印详细得分信息用于调试
        print(f"🔢 终局计算:")
        print(f"   黑方: 棋子{black_score - len(territory[1]) - self.captured_white} + 领地{len(territory[1])} + 提子{self.captured_white} = {black_score}")
        print(f"   白方: 棋子{white_score - len(territory[2]) - self.captured_black - 6.5} + 领地{len(territory[2])} + 提子{self.captured_black} + 贴目6.5 = {white_score}")

        if black_score > white_score:
            return 1  # 黑胜
        elif white_score > black_score:
            return 2  # 白胜
        else:
            return 0  # 平局

    def resign(self, player):
        """认输"""
        self.consecutive_passes = 2  # 结束游戏
        return {'success': True, 'winner': 3 - player}  # 对方获胜
