#!/usr/bin/env python3
"""
围棋对战服务器 - 支持局域网在线对战
"""

import sys
import logging
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.requests import Request

# 配置日志输出到stderr
logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger(__name__)

from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import uuid
import json
import asyncio
from typing import Dict, List, Optional, Set
import uvicorn
from datetime import datetime

from go_engine import GoEngine

app = FastAPI(title="围棋对战服务器", version="1.0.0")

# 静态文件和模板配置
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# 游戏和玩家管理
class GameManager:
    def __init__(self):
        self.games: Dict[str, GoEngine] = {}
        self.game_info: Dict[str, Dict] = {}
        self.waiting_players: List[Dict] = []
        self.websocket_connections: Dict[str, WebSocket] = {}
        self.player_games: Dict[str, str] = {}  # player_id -> game_id
        self.ai_games: Dict[str, Dict] = {}  # AI对战信息
        self.tournament_mode: bool = False  # 锦标赛模式
        self.tournament_games: Dict[str, Dict] = {}  # 锦标赛游戏列表
        self.max_moves_per_game = 400  # 每局最大手数限制
        self.auto_match_ai_game_id = None  # 自动匹配的AI对战ID
        self.target_games_per_match = 17  # 每次AI对战的目标局数
        self.ai_players: List[Dict] = []  # AI玩家池，顺序稳定

    async def add_waiting_player(self, player_id: str, name: str, websocket: WebSocket):
        """添加等待匹配的玩家，并注册AI玩家"""
        logger.info(f"🔗 玩家连接: {name} (ID: {player_id})")

        player = {
            "id": player_id,
            "name": name,
            "websocket": websocket,
            "join_time": datetime.now()
        }

        # 如果是AI玩家且未注册，则加入AI玩家池
        if ("ai" in name.lower() or "AI" in name) and not any(p["id"] == player_id for p in self.ai_players):
            self.ai_players.append(player)
            logger.info(f"🤖 AI玩家已注册: {name} (ID: {player_id})，当前AI池: {len(self.ai_players)}")

        logger.info(f"📋 当前等待玩家数: {len(self.waiting_players)}")

        # 广播连接更新
        await self.broadcast_connection_update()

        # 其余逻辑保持不变
        if self.waiting_players:
            opponent = self.waiting_players.pop(0)
            game_id = str(uuid.uuid4())[:8]
            print(f"🎮 匹配成功: {opponent['name']} vs {name} (游戏ID: {game_id})")

            if not self.auto_match_ai_game_id:
                self.auto_match_ai_game_id = self.register_ai_game(
                    opponent["name"],
                    player["name"],
                    target_games=self.target_games_per_match
                )
                print(f"🆔 创建自动匹配AI对战记录: {self.auto_match_ai_game_id}")
                print(f"🎯 目标局数: {self.target_games_per_match} 局")

            engine = GoEngine(19)
            self.games[game_id] = engine
            self.game_info[game_id] = {
                "id": game_id,
                "player1": opponent,
                "player2": player,
                "created_at": datetime.now(),
                "state": "playing",
                "type": "ai_vs_ai",
                "ai_game_id": self.auto_match_ai_game_id,
                "move_count": 0,
                "current_round": 1
            }

            self.player_games[opponent["id"]] = game_id
            self.player_games[player_id] = game_id

            print(f"✅ 游戏创建成功，等待玩家开始下棋...")

            await self.notify_match_success(opponent, player, game_id)
            await self.broadcast_connection_update()
            await self.broadcast_ai_game_state(self.auto_match_ai_game_id)
            return game_id
        else:
            print(f"⏳ 玩家 {name} 进入等待队列...")
            self.waiting_players.append(player)
            return None

    async def notify_match_success(self, player1, player2, game_id):
        """通知匹配成功"""
        print(f"📤 发送匹配成功通知给 {player1['name']} 和 {player2['name']}")

        match_info = {
            "type": "match_found",
            "game_id": game_id,
            "opponent": {
                "id": player2["id"],
                "name": player2["name"]
            },
            "color": "black"  # 第一个等待的玩家执黑
        }

        await player1["websocket"].send_text(json.dumps(match_info))
        print(f"✅ 已通知 {player1['name']}: 执黑棋 vs {player2['name']}")

        match_info = match_info.copy()
        match_info["opponent"] = {"id": player1["id"], "name": player1["name"]}
        match_info["color"] = "white"  # 第二个玩家执白

        await player2["websocket"].send_text(json.dumps(match_info))
        print(f"✅ 已通知 {player2['name']}: 执白棋 vs {player1['name']}")

        # 通知黑棋开始第一手
        # await asyncio.sleep(0.1)  # 移除延迟，加快对战速度
        start_message = {
            "type": "your_turn",
            "game_id": game_id,
            "current_player": 1  # 黑棋先手
        }

        try:
            await player1["websocket"].send_text(json.dumps(start_message))
            print(f"🚀 已通知 {player1['name']} (黑棋) 开始第一手")
        except Exception as e:
            print(f"❌ 通知黑棋开始失败: {e}")

        print(f"🎯 对战开始！黑棋先行...")

    async def remove_waiting_player(self, player_id: str):
        """从等待列表移除玩家"""
        self.waiting_players = [p for p in self.waiting_players if p["id"] != player_id]

    async def play_move(self, game_id: str, player_id: str, x: int, y: int):
        """处理移动请求"""
        if game_id not in self.games:
            print(f"❌ 移动失败: 游戏不存在 {game_id}")
            return {"success": False, "error": "游戏不存在"}

        engine = self.games[game_id]
        game_info = self.game_info[game_id]

        # 检查游戏是否已结束
        if engine.is_game_over():
            print(f"⚠️ 游戏 {game_id} 已结束，拒绝新的移动")
            return {"success": False, "error": "游戏已结束"}

        # 验证玩家权限
        try:
            if "player1" in game_info and "player2" in game_info:
                if player_id not in [game_info["player1"]["id"], game_info["player2"]["id"]]:
                    print(f"❌ 移动失败: 无权操作游戏 {game_id}")
                    return {"success": False, "error": "无权操作此游戏"}

                # 验证是否轮到该玩家
                if player_id == game_info["player1"]["id"]:
                    player_color = 1
                    player_name = game_info["player1"]["name"]
                elif player_id == game_info["player2"]["id"]:
                    player_color = 2
                    player_name = game_info["player2"]["name"]
                else:
                    print(f"❌ 移动失败: 玩家ID不匹配 {game_id}")
                    return {"success": False, "error": "玩家ID不匹配"}

                print(f"🔍 [DEBUG] 玩家权限检查: player_id={player_id}, player_color={player_color}, current_player={engine.current_player}, player_name={player_name}")
            else:
                # 自动匹配游戏的简化处理
                player_color = 1 if len(str(player_id)) % 2 == 0 else 2  # 简单的奇偶判断
                player_name = f"Player_{player_id[:6]}"
        except Exception as e:
            print(f"⚠️ 玩家权限检查出错: {e}")
            player_color = 1
            player_name = f"Player_{player_id[:6]}"

        if engine.current_player != player_color:
            print(f"❌ 移动失败: 不是{player_name}的回合 (当前回合:{engine.current_player}, 玩家颜色:{player_color})")
            return {"success": False, "error": "不是你的回合"}

        # 执行移动
        result = engine.play_move(x, y)

        if result["success"]:
            color_text = "黑方" if player_color == 1 else "白方"
            print(f"♟️ {player_name}({color_text}) 下在 ({x}, {y})")

            # 更新回合计数
            if "move_count" in game_info:
                game_info["move_count"] += 1
                current_move = game_info["move_count"]
            else:
                current_move = engine.move_count if hasattr(engine, 'move_count') else 1

            # 广播移动给所有玩家，包含回合信息
            await self.broadcast_move(game_id, player_id, x, y, result, current_move)

            # 通知下一个玩家下棋（如果游戏还没结束）
            if not engine.is_game_over() and current_move < self.max_moves_per_game:
                await self.notify_next_player(game_id)

            # 再次检查游戏是否结束（400手限制或正常结束）
            if engine.is_game_over() or current_move >= self.max_moves_per_game:
                if current_move >= self.max_moves_per_game:
                    print(f"🏁 达到{self.max_moves_per_game}手限制，进行终局计算!")
                    winner = engine.get_winner(force_end=True)
                    winner_text = "黑方" if winner == 1 else ("白方" if winner == 2 else "平局")
                    print(f"🏁 游戏结束! 获胜者: {winner_text}")
                    await self.broadcast_game_over(game_id, winner_text, "move_limit")
                else:
                    winner = engine.get_winner()
                    winner_text = "黑方" if winner == 1 else ("白方" if winner == 2 else "平局")
                    print(f"🏁 游戏结束! 获胜者: {winner_text}")
                    await self.broadcast_game_over(game_id, winner_text, "normal")
        else:
            print(f"❌ 移动失败: {result.get('error', '未知错误')}")

        return result

    async def pass_turn(self, game_id: str, player_id: str):
        """处理虚手"""
        if game_id not in self.games:
            return {"success": False, "error": "游戏不存在"}

        engine = self.games[game_id]
        game_info = self.game_info[game_id]

        # 验证权限
        if player_id not in [game_info["player1"]["id"], game_info["player2"]["id"]]:
            return {"success": False, "error": "无权操作此游戏"}

        # 验证回合
        if player_id == game_info["player1"]["id"]:
            player_color = 1
            player_name = game_info["player1"]["name"]
        elif player_id == game_info["player2"]["id"]:
            player_color = 2
            player_name = game_info["player2"]["name"]
        else:
            return {"success": False, "error": "玩家ID不匹配"}

        if engine.current_player != player_color:
            return {"success": False, "error": "不是你的回合"}

        # 执行虚手
        result = engine.pass_turn()

        if result["success"]:
            player_name = game_info["player1"]["name"] if player_color == 1 else game_info["player2"]["name"]
            await self.broadcast_pass(game_id, player_name)

            # 检查游戏是否结束
            if engine.is_game_over():
                winner = engine.get_winner()
                winner_text = "黑方" if winner == 1 else ("白方" if winner == 2 else "平局")
                await self.broadcast_game_over(game_id, winner_text)

        return result

    async def notify_next_player(self, game_id: str):
        """通知下一个玩家下棋"""
        engine = self.games[game_id]
        game_info = self.game_info[game_id]

        # 确定当前回合对应的玩家ID (此时engine.current_player已经是下一个玩家)
        next_player_id = None
        if engine.current_player == 1:  # 黑棋回合
            # 找执黑棋的玩家 (player1通常是黑棋)
            if game_info.get("player1"):
                next_player_id = game_info["player1"]["id"]
        else:  # 白棋回合
            # 执白棋的玩家 (player2通常是白棋)
            if game_info.get("player2"):
                next_player_id = game_info["player2"]["id"]

        print(f"🔄 [DEBUG] notify_next_player: game_id={game_id}, current_player={engine.current_player}, next_player_id={next_player_id}")
        print(f"🔄 [DEBUG] player1={game_info.get('player1', {}).get('id')} , player2={game_info.get('player2', {}).get('id')}")

        # 如果找到了下一个玩家且WebSocket连接存在，发送通知（带棋盘状态）
        if (next_player_id and
            next_player_id in self.websocket_connections and
            self.websocket_connections[next_player_id]):

            message = {
                "type": "your_turn",
                "game_id": game_id,
                "current_player": engine.current_player,
                "game_state": engine.get_state()  # 直接带上完整棋盘状态
            }

            try:
                await self.websocket_connections[next_player_id].send_text(json.dumps(message))
                player_name = game_info.get("player1", {}).get("name") if next_player_id == game_info.get("player1", {}).get("id") else game_info.get("player2", {}).get("name", "Unknown")
                color_text = "黑棋" if engine.current_player == 1 else "白棋"
                print(f"📤 [DEBUG] 通知 {player_name} ({color_text}) 下棋 - 成功（含棋盘状态）")
            except Exception as e:
                print(f"❌ [DEBUG] 通知下一个玩家失败: {e}")
        else:
            print(f"❌ [DEBUG] 无法通知下一个玩家:")
            print(f"   next_player_id: {next_player_id}")
            print(f"   next_player_id in websocket_connections: {next_player_id in self.websocket_connections if next_player_id else False}")
            print(f"   websocket exists: {self.websocket_connections.get(next_player_id) is not None if next_player_id else False}")

    async def broadcast_move(self, game_id: str, player_id: str, x: int, y: int, result, move_count: int):
        """广播移动信息"""
        engine = self.games[game_id]
        game_info = self.game_info[game_id]

        # 安全地获取玩家名称和颜色
        try:
            if "player1" in game_info and "player2" in game_info:
                player_name = game_info["player1"]["name"] if game_info["player1"]["id"] == player_id else game_info["player2"]["name"]
                color = "黑方" if game_info["player1"]["id"] == player_id else "白方"
            else:
                # 从player_games中查找玩家信息
                player_name = f"Player_{player_id[:6]}"
                # 假设第一个找到的玩家是黑棋
                color = "黑方"  # 简化处理
        except Exception as e:
            print(f"⚠️ 获取移动信息时出错: {e}")
            player_name = f"Player_{player_id[:6]}"
            color = "黑方"

        # 获取实时游戏统计信息
        game_stats = engine.get_game_stats()

        # 发送给游戏中的所有玩家
        message = {
            "type": "move",
            "player": player_name,
            "color": color,
            "position": [x, y],
            "captured": result.get("captured", []),
            "current_player": engine.current_player,  # 数字：1=黑棋，2=白棋
            "move_count": move_count,  # 当前回合数
            "max_moves": self.max_moves_per_game,  # 最大回合数
            "game_id": game_id,  # 添加游戏ID以区分不同对局
            # 实时游戏统计信息
            "game_stats": {
                "black_stones": game_stats["black_stones"],
                "white_stones": game_stats["white_stones"],
                "black_captured": game_stats["black_captured"],
                "white_captured": game_stats["white_captured"],
                "black_territory": game_stats["black_territory"],
                "white_territory": game_stats["white_territory"],
                "black_score": game_stats["black_score"],
                "white_score": game_stats["white_score"],
                "total_moves": game_stats["total_moves"]
            }
        }

        logger.info(f"📢 广播移动: {player_name}({color}) 下在({x}, {y}), 第{move_count}手, 比分: 黑{game_stats['black_score']} vs 白{game_stats['white_score']}, 下一手: {'黑棋' if message['current_player'] == 1 else '白棋'}")
        await self.send_to_game_players(game_id, message)

        # 如果是AI游戏，同时广播AI对战状态
        if "ai_game_id" in game_info:
            await self.broadcast_ai_game_state(game_info["ai_game_id"])

    async def broadcast_pass(self, game_id: str, player_name: str):
        """广播虚手信息"""
        message = {
            "type": "pass",
            "player": player_name,
            "current_player": "黑方" if self.games[game_id].current_player == 1 else "白方"
        }

        await self.send_to_game_players(game_id, message)

    async def broadcast_game_over(self, game_id: str, winner_text: str, end_reason: str = "normal"):
        """广播游戏结束"""
        # 检查游戏是否已经标记为结束
        if game_id not in self.games:
            print(f"⚠️ 游戏 {game_id} 不存在，跳过结束广播")
            return

        engine = self.games[game_id]
        game_info = self.game_info[game_id]

        # 防止重复处理游戏结束
        if game_info.get('is_ending', False):
            print(f"⚠️ 游戏 {game_id} 正在处理结束，跳过重复处理")
            return

        # 标记游戏正在处理结束
        game_info['is_ending'] = True

        message = {
            "type": "game_over",
            "winner": winner_text,
            "end_reason": end_reason,  # normal, move_limit
            "move_count": game_info.get("move_count", 0),
            "final_score": {
                "black": 0,  # 简化版，实际可以计算
                "white": 0
            }
        }

        await self.send_to_game_players(game_id, message)

        # 如果是AI对战，更新胜负统计并准备下一局
        ai_game_id = game_info.get("ai_game_id")
        if ai_game_id and ai_game_id in self.ai_games:
            # 确定获胜者（1=黑棋胜，2=白棋胜，0=平局）
            winner_num = 0
            if winner_text == "黑方":
                winner_num = 1
            elif winner_text == "白方":
                winner_num = 2

            # 更新胜负记录
            await self.update_ai_game_stats(ai_game_id, winner_num, game_id)

            # 检查是否完成所有对局
            if self.ai_games[ai_game_id]["total_games"] >= self.ai_games[ai_game_id]["target_games"]:
                # 对战结束
                await self.finish_ai_series(ai_game_id)
                print(f"🏆 AI对战 {ai_game_id} 完成！总比分:")
                print(f"   {self.ai_games[ai_game_id]['ai1']['name']}: {self.ai_games[ai_game_id]['ai1']['wins']} 胜")
                print(f"   {self.ai_games[ai_game_id]['ai2']['name']}: {self.ai_games[ai_game_id]['ai2']['wins']} 胜")
            else:
                # 准备下一局
                await self.prepare_next_round(ai_game_id)

        print(f"🏁 游戏 {game_id} 结束处理完成")

    async def update_ai_game_stats(self, ai_game_id: str, winner: int, finished_game_id: str):
        """更新AI对战统计"""
        if ai_game_id not in self.ai_games:
            return

        ai_game = self.ai_games[ai_game_id]

        # 更新胜利记录
        if winner == 1:
            ai_game["ai1"]["wins"] += 1
        elif winner == 2:
            ai_game["ai2"]["wins"] += 1

        # 记录已完成的局
        ai_game["games_played"].append({
            "match_id": finished_game_id,
            "winner": winner,
            "finished_at": datetime.now()
        })
        ai_game["total_games"] += 1

        print(f"📊 AI对战 {ai_game_id} 第{ai_game['total_games']}局结束: {ai_game['ai1']['name']} {ai_game['ai1']['wins']} : {ai_game['ai2']['wins']} {ai_game['ai2']['name']}")

        # 注意：不要在这里清理游戏，等prepare_next_round处理
        # 因为AI客户端可能还在尝试获取游戏状态

    async def finish_ai_series(self, ai_game_id: str):
        """完成AI对战系列"""
        if ai_game_id not in self.ai_games:
            return

        ai_game = self.ai_games[ai_game_id]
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

        # 发送给所有网页观察者
        for websocket in self.websocket_connections.values():
            try:
                await websocket.send_text(json.dumps(message))
            except:
                pass

        # 如果是自动匹配的对战，重置状态以准备下一组对战
        if ai_game_id == self.auto_match_ai_game_id:
            print(f"🔄 自动匹配对战系列完成，准备重置以开始新的对战系列...")
            # 延迟后重置，给玩家时间看到结果
            # await asyncio.sleep(5)  # 移除AI系列结束等待，立即重置
            self.auto_match_ai_game_id = None
            print("✅ 自动匹配已重置，等待新的AI玩家连接...")

    async def prepare_next_round(self, ai_game_id: str):
        """准备下一轮比赛"""
        print(f"🔄 [DEBUG] prepare_next_round 开始: ai_game_id={ai_game_id}")

        if ai_game_id not in self.ai_games:
            print(f"❌ [DEBUG] AI对战不存在: {ai_game_id}")
            return

        ai_game = self.ai_games[ai_game_id]
        print(f"📊 [DEBUG] 当前AI对战状态: total_games={ai_game['total_games']}, target_games={ai_game['target_games']}")

        # 检查是否完成所有对局
        if ai_game["total_games"] >= ai_game["target_games"]:
            print(f"🏆 AI对战 {ai_game_id} 已完成所有{ai_game['target_games']}局对战")
            return

        # 延迟3秒后开始下一局，给AI客户端足够时间停止请求旧游戏
        print(f"⏱️ [DEBUG] 等待3秒后开始下一局...")
        await asyncio.sleep(3)  # 移除新局等待，直接开始下一局

        # 获取当前游戏的玩家信息，用于下一局
        current_match_id = ai_game.get("current_match")
        player1_info = None
        player2_info = None

        print(f"🔄 [DEBUG] 准备下一局，当前match_id: {current_match_id}")

        # 从AI玩家池中分配玩家，按局数奇偶轮换黑白
        if len(self.ai_players) >= 2:
            round_number = ai_game["total_games"] + 1
            if round_number % 2 == 1:
                # 奇数局，ai_players[0]黑，ai_players[1]白
                player1_info = self.ai_players[0]
                player2_info = self.ai_players[1]
            else:
                # 偶数局，ai_players[1]黑，ai_players[0]白
                player1_info = self.ai_players[1]
                player2_info = self.ai_players[0]
            print(f"✅ [AI池] 玩家分配: 第{round_number}局 黑:{player1_info['name']}({player1_info['id']}) 白:{player2_info['name']}({player2_info['id']})")
        else:
            print(f"❌ [AI池] AI玩家数量不足，无法分配新对局！")
            return

        # 清理旧游戏（在新游戏创建后清理，避免AI客户端访问到不存在的游戏）
        if current_match_id:
            if current_match_id in self.games:
                del self.games[current_match_id]
            if current_match_id in self.game_info:
                del self.game_info[current_match_id]

        # 开始下一局
        print(f"🔄 [DEBUG] 准备第{ai_game['total_games'] + 1}局对战...")
        match_id = self.start_ai_game(ai_game_id)
        print(f"🎯 [DEBUG] start_ai_game 返回: match_id={match_id}")

        if match_id:
            # 更新游戏信息
            self.game_info[match_id]["player1"] = player1_info or {"id": "auto1", "name": ai_game["ai1"]["name"], "websocket": None}
            self.game_info[match_id]["player2"] = player2_info or {"id": "auto2", "name": ai_game["ai2"]["name"], "websocket": None}

            # 初始化新游戏状态
            self.game_info[match_id]["move_count"] = 0
            self.game_info[match_id]["is_ending"] = False

            print(f"🎮 [DEBUG] 游戏信息更新完成:")
            print(f"   match_id: {match_id}")
            print(f"   player1: {self.game_info[match_id]['player1']['name']} (id: {self.game_info[match_id]['player1']['id']})")
            print(f"   player2: {self.game_info[match_id]['player2']['name']} (id: {self.game_info[match_id]['player2']['id']})")
            print(f"   move_count: {self.game_info[match_id]['move_count']}")
        else:
            print(f"❌ [DEBUG] start_ai_game 返回 None，游戏创建失败")

        if match_id:
            # 如果有玩家信息，更新玩家的游戏记录
            if player1_info:
                self.player_games[player1_info["id"]] = match_id
                print(f"📝 [DEBUG] 更新玩家1游戏记录: {player1_info['id']} -> {match_id}")
            if player2_info:
                self.player_games[player2_info["id"]] = match_id
                print(f"📝 [DEBUG] 更新玩家2游戏记录: {player2_info['id']} -> {match_id}")

            # 通知两个AI客户端开始新局
            # await asyncio.sleep(0.5)  # 移除新局设置等待，直接通知AI


            # 通知黑棋或白棋开始第一手（支持换先）
            first_player = 1  # 默认黑棋先手
            # 如果有换先需求，可在此处调整first_player
            if first_player == 1:
                # 黑棋先手
                if player1_info and player1_info.get("websocket"):
                    start_message = {
                        "type": "your_turn",
                        "game_id": match_id,
                        "current_player": 1
                    }
                    print(f"🚀 [DEBUG] 通知黑棋 {player1_info['name']} 开始第{ai_game['total_games'] + 1}局")
                    try:
                        await player1_info["websocket"].send_text(json.dumps(start_message))
                        print(f"✅ [DEBUG] 已通知 {player1_info['name']} (黑棋) 开始第{ai_game['total_games'] + 1}局")
                    except Exception as e:
                        print(f"❌ [DEBUG] 通知黑棋开始失败: {e}")
                        print(f"❌ [DEBUG] WebSocket状态: {player1_info.get('websocket') is not None}")
                else:
                    print(f"❌ [DEBUG] 黑棋玩家信息无效: player1_info={player1_info}, websocket={player1_info.get('websocket') if player1_info else None}")
            else:
                # 白棋先手（如有需求）
                if player2_info and player2_info.get("websocket"):
                    start_message = {
                        "type": "your_turn",
                        "game_id": match_id,
                        "current_player": 2
                    }
                    print(f"🚀 [DEBUG] 通知白棋 {player2_info['name']} 开始第{ai_game['total_games'] + 1}局")
                    try:
                        await player2_info["websocket"].send_text(json.dumps(start_message))
                        print(f"✅ [DEBUG] 已通知 {player2_info['name']} (白棋) 开始第{ai_game['total_games'] + 1}局")
                    except Exception as e:
                        print(f"❌ [DEBUG] 通知白棋开始失败: {e}")
                        print(f"❌ [DEBUG] WebSocket状态: {player2_info.get('websocket') is not None}")
                else:
                    print(f"❌ [DEBUG] 白棋玩家信息无效: player2_info={player2_info}, websocket={player2_info.get('websocket') if player2_info else None}")

            # 通知白棋准备（让它知道新游戏已开始）
            if player2_info and player2_info.get("websocket"):
                wait_message = {
                    "type": "new_game_ready",
                    "game_id": match_id,
                    "color": "white",  # 白棋
                    "opponent": player1_info["name"] if player1_info else "Unknown"
                }

                try:
                    await player2_info["websocket"].send_text(json.dumps(wait_message))
                    print(f" � 已通知{player2_info['name']} (白棋) 新游戏已准备")
                except Exception as e:
                    print(f"❌ 通知白棋准备失败: {e}")

            # 发送个性化新游戏开始消息给每个AI客户端
            print(f"📡 发送新游戏开始消息: 第{ai_game['total_games'] + 1}局")

            # 为黑棋玩家发送消息
            if player1_info and player1_info.get("websocket"):
                black_message = {
                    "type": "new_game_start",
                    "game_id": match_id,
                    "ai_game_id": ai_game_id,
                    "round_number": ai_game["total_games"] + 1,
                    "black_player": ai_game["ai1"]["name"],
                    "white_player": ai_game["ai2"]["name"],
                    "my_color": "black",
                    "my_role": "player1"  # 标识这是player1
                }
                try:
                    await player1_info["websocket"].send_text(json.dumps(black_message))
                    print(f"✅ 已向黑棋 {player1_info['name']} 发送新游戏开始通知")
                except Exception as e:
                    print(f"⚠️ 向黑棋发送新游戏通知失败: {e}")

            # 为白棋玩家发送消息
            if player2_info and player2_info.get("websocket"):
                white_message = {
                    "type": "new_game_start",
                    "game_id": match_id,
                    "ai_game_id": ai_game_id,
                    "round_number": ai_game["total_games"] + 1,
                    "black_player": ai_game["ai1"]["name"],
                    "white_player": ai_game["ai2"]["name"],
                    "my_color": "white",
                    "my_role": "player2"  # 标识这是player2
                }
                try:
                    await player2_info["websocket"].send_text(json.dumps(white_message))
                    print(f"✅ 已向白棋 {player2_info['name']} 发送新游戏开始通知")
                except Exception as e:
                    print(f"⚠️ 向白棋发送新游戏通知失败: {e}")

            # 向其他观察者发送通用消息（不包含颜色信息）
            general_message = {
                "type": "new_game_start",
                "game_id": match_id,
                "ai_game_id": ai_game_id,
                "round_number": ai_game["total_games"] + 1,
                "black_player": ai_game["ai1"]["name"],
                "white_player": ai_game["ai2"]["name"]
            }

            # 向其他连接（观察者）发送通用消息
            for player_id, websocket in self.websocket_connections.items():
                # 跳过已经发送个性化消息的玩家
                if (player1_info and player_id == player1_info["id"]) or \
                   (player2_info and player_id == player2_info["id"]):
                    continue
                try:
                    await websocket.send_text(json.dumps(general_message))
                    print(f"✅ 已向观察者 {player_id} 发送新游戏开始通知")
                except Exception as e:
                    print(f"⚠️ 向观察者 {player_id} 发送新游戏通知失败: {e}")

            # 通知所有观察者新一局开始
            await self.broadcast_new_round_start(ai_game_id, ai_game["total_games"] + 1)
            print(f"🎮 第{ai_game['total_games'] + 1}局对战开始，match_id: {match_id}")

            # 广播AI对战状态
            await self.broadcast_ai_game_state(ai_game_id)

    async def broadcast_new_round_start(self, ai_game_id: str, round_number: int):
        """广播新一局开始"""
        if ai_game_id not in self.ai_games:
            return

        ai_game = self.ai_games[ai_game_id]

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
            try:
                await websocket.send_text(json.dumps(message))
            except:
                pass

    async def send_to_game_players(self, game_id: str, message: Dict):
        """发送消息给游戏中的所有玩家和网页观察者"""
        game_info = self.game_info[game_id]

        # 安全地发送给游戏中的玩家
        try:
            if "player1" in game_info and "player2" in game_info:
                player_ids = [game_info["player1"]["id"], game_info["player2"]["id"]]
                for player_id in player_ids:
                    if player_id in self.websocket_connections:
                        try:
                            await self.websocket_connections[player_id].send_text(json.dumps(message))
                        except:
                            pass
        except Exception as e:
            print(f"⚠️ 发送消息给玩家时出错: {e}")

        # 发送给所有网页观察者
        for websocket in self.websocket_connections.values():
            try:
                await websocket.send_text(json.dumps(message))
            except:
                pass

    def get_game_state(self, game_id: str, player_id: str):
        """获取游戏状态"""
        if game_id not in self.games:
            return None

        engine = self.games[game_id]
        game_info = self.game_info[game_id]

        # 获取基本游戏状态
        state = engine.get_state()

        # 如果是observer，直接返回基本状态
        if player_id == "observer":
            return state

        # 如果没有玩家信息，返回基本状态
        if "player1" not in game_info or "player2" not in game_info:
            return state

        # 判断玩家颜色
        try:
            if player_id == game_info["player1"]["id"]:
                player_color = 1
                opponent_info = game_info["player2"]
            elif player_id == game_info["player2"]["id"]:
                player_color = 2
                opponent_info = game_info["player1"]
            else:
                # 玩家不在此游戏中
                return None

            state["my_color"] = "black" if player_color == 1 else "white"
            state["opponent"] = {
                "name": opponent_info.get("name", "Unknown"),
                "color": "white" if player_color == 1 else "black"
            }
        except Exception as e:
            print(f"⚠️ 获取玩家颜色时出错: {e}")
            return None

        return state

    def register_ai_game(self, ai1_name: str, ai2_name: str, target_games: int = 17) -> str:
        """注册AI对战"""
        game_id = str(uuid.uuid4())[:8]

        self.ai_games[game_id] = {
            "id": game_id,
            "ai1": {"name": ai1_name, "wins": 0},
            "ai2": {"name": ai2_name, "wins": 0},
            "total_games": 0,
            "current_game": 0,
            "target_games": target_games,  # 可配置的目标局数
            "games_played": [],
            "status": "waiting",  # waiting, playing, finished
            "created_at": datetime.now()
        }

        return game_id

    def start_ai_game(self, game_id: str):
        """开始一局AI对战"""
        if game_id not in self.ai_games:
            return None

        ai_game = self.ai_games[game_id]

        # 创建新的围棋引擎实例
        engine = GoEngine(19)

        # 为AI游戏创建唯一ID
        match_id = str(uuid.uuid4())[:8]
        self.games[match_id] = engine
        self.game_info[match_id] = {
            "id": match_id,
            "ai_game_id": game_id,
            "ai1_name": ai_game["ai1"]["name"],
            "ai2_name": ai_game["ai2"]["name"],
            "created_at": datetime.now(),
            "state": "playing",
            "type": "ai_vs_ai"
        }

        ai_game["current_match"] = match_id
        ai_game["status"] = "playing"

        return match_id

    def finish_ai_match(self, game_id: str, winner: int):
        """完成一局AI对战"""
        if game_id not in self.ai_games:
            return False

        ai_game = self.ai_games[game_id]
        match_id = ai_game.get("current_match")

        if not match_id:
            return False

        # 更新胜利记录
        if winner == 1:
            ai_game["ai1"]["wins"] += 1
        elif winner == 2:
            ai_game["ai2"]["wins"] += 1

        ai_game["games_played"].append({
            "match_id": match_id,
            "winner": winner,
            "finished_at": datetime.now()
        })
        ai_game["total_games"] += 1

        # 清理当前游戏
        if match_id in self.games:
            del self.games[match_id]
        if match_id in self.game_info:
            del self.game_info[match_id]

        ai_game["current_match"] = None

        # 检查是否完成所有对局
        if ai_game["total_games"] >= ai_game["target_games"]:
            ai_game["status"] = "finished"

        return True

    def get_ai_game_status(self, game_id: str) -> dict:
        """获取AI对战状态"""
        if game_id not in self.ai_games:
            return None

        ai_game = self.ai_games[game_id]

        # 获取当前对局状态
        current_state = None
        current_match_id = ai_game.get("current_match")

        # 首先尝试从当前匹配获取状态
        if current_match_id and current_match_id in self.games:
            current_state = self.games[current_match_id].get_state()

        # 如果没有找到，尝试从所有AI对局中找到正在进行的
        if not current_state:
            for game_info in self.game_info.values():
                if (game_info.get("ai_game_id") == game_id and
                    game_info.get("state") == "playing" and
                    game_info["id"] in self.games):
                    current_state = self.games[game_info["id"]].get_state()
                    break

        return {
            "ai1": ai_game["ai1"],
            "ai2": ai_game["ai2"],
            "total_games": ai_game["total_games"],
            "current_game": ai_game["current_game"],
            "target_games": ai_game["target_games"],
            "status": ai_game["status"],
            "current_state": current_state
        }

    async def broadcast_connection_update(self):
        """广播连接状态更新到所有网页观察者"""
        # 获取所有已连接的AI客户端名称（包括等待中和游戏中的）
        connected_names = []

        # 添加等待中的玩家
        for player in self.waiting_players:
            connected_names.append(player["name"])

        # 安全地添加游戏中的玩家
        for game_info in self.game_info.values():
            try:
                if "player1" in game_info and "player2" in game_info:
                    connected_names.append(game_info["player1"]["name"])
                    connected_names.append(game_info["player2"]["name"])
            except Exception as e:
                print(f"⚠️ 获取游戏玩家名称时出错: {e}")

        message = {
            "type": "connection_update",
            "count": len(connected_names),
            "names": connected_names
        }

        # 发送给所有网页观察者
        for websocket in self.websocket_connections.values():
            try:
                await websocket.send_text(json.dumps(message))
            except:
                pass

    async def broadcast_ai_game_state(self, game_id: str):
        """广播AI对战状态到所有连接"""

        # 处理所有AI对战（包括自动匹配的）
        if game_id not in self.ai_games:
            return

        ai_game = self.ai_games[game_id]
        status = self.get_ai_game_status(game_id)

        # 如果没有当前状态，尝试从正在进行的游戏中获取
        if not status.get("current_state") and ai_game.get("current_match"):
            current_match_id = ai_game["current_match"]
            if current_match_id in self.games:
                current_state = self.games[current_match_id].get_state()
                status["current_state"] = current_state

        # 如果有当前状态，添加游戏统计信息
        if status.get("current_state"):
            current_match_id = ai_game.get("current_match")
            if current_match_id and current_match_id in self.games:
                engine = self.games[current_match_id]
                game_stats = engine.get_game_stats()
                status["game_stats"] = game_stats

        message = {
            "type": "ai_game_update",
            "game_id": game_id,
            "data": status
        }

        # 发送给所有网页观察者
        for websocket in self.websocket_connections.values():
            try:
                await websocket.send_text(json.dumps(message))
            except:
                pass

game_manager = GameManager()

# Pydantic模型
class JoinRequest(BaseModel):
    player_name: str

class MoveRequest(BaseModel):
    game_id: str
    x: int
    y: int

class PassRequest(BaseModel):
    game_id: str

# HTTP接口
@app.get("/")
async def root(request: Request):
    """返回主页面"""
    return templates.TemplateResponse("index.html", {"request": request})

class WebSocketManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self.player_connections: Dict[str, WebSocket] = {}

ws_manager = WebSocketManager()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    logger.info(f"🌐 新WebSocket连接建立")

    connection_id = str(uuid.uuid4())[:8]
    logger.info(f"🆔 分配连接ID: {connection_id}")

    # 发送连接成功消息
    await websocket.send_text(json.dumps({
        "type": "connected",
        "player_id": connection_id
    }))
    logger.info(f"📤 已发送连接确认消息给 {connection_id}")

    # 添加到连接管理（网页观察者也加入）
    ws_manager.player_connections[connection_id] = websocket
    game_manager.websocket_connections[connection_id] = websocket
    logger.info(f"📝 连接 {connection_id} 已加入管理列表")

    # 发送初始连接状态
    await game_manager.broadcast_connection_update()

    try:
        while True:
            data = await websocket.receive_text()
            logger.info(f"📨 收到来自 {connection_id} 的消息: {data}")
            message = json.loads(data)
            logger.info(f"📋 解析消息类型: {message.get('type', 'unknown')}")

            if message["type"] == "join":
                player_name = message["name"]
                logger.info(f"🎮 处理join请求: {player_name}")

                # 尝试匹配
                game_id = await game_manager.add_waiting_player(connection_id, player_name, websocket)
                logger.info(f"🔄 add_waiting_player返回: {game_id}")

                if game_id:
                    logger.info(f"✅ 游戏匹配成功，通知连接 {connection_id}")
                    # 不需要再发送，因为notify_match_success已经处理了通知
                else:
                    await websocket.send_text(json.dumps({
                        "type": "waiting"
                    }))

            elif message["type"] == "cancel_join":
                await game_manager.remove_waiting_player(connection_id)

            elif message["type"] == "move":
                logger.info(f"🎮 处理移动请求: game_id={message['game_id']}, player={connection_id}, pos=({message['x']}, {message['y']})")

                result = await game_manager.play_move(
                    message["game_id"],
                    connection_id,
                    message["x"],
                    message["y"]
                )

                logger.info(f"🔄 移动处理结果: {result}")

                if not result["success"]:
                    error_message = {
                        "type": "move_error",
                        "game_id": message["game_id"],
                        "error": result["error"],
                        "attempted_move": [message["x"], message["y"]]
                    }
                    await websocket.send_text(json.dumps(error_message))
                    print(f"❌ 已向客户端发送移动失败通知: {result['error']}")

            elif message["type"] == "pass":
                result = await game_manager.pass_turn(message["game_id"], connection_id)

                if not result["success"]:
                    await websocket.send_text(json.dumps({
                        "type": "error",
                        "message": result["error"]
                    }))

            elif message["type"] == "resign":
                # 处理认输
                pass  # 简化版暂不实现

            elif message["type"] == "watch_ai_game":
                # 观看AI对战
                game_id = message.get("game_id")
                if game_id and game_id in game_manager.ai_games:
                    # 发送当前状态
                    await websocket.send_text(json.dumps({
                        "type": "ai_game_status",
                        "game_id": game_id,
                        "data": game_manager.get_ai_game_status(game_id)
                    }))

    except WebSocketDisconnect:
        # 清理连接
        if connection_id in ws_manager.player_connections:
            del ws_manager.player_connections[connection_id]
        if connection_id in game_manager.websocket_connections:
            del game_manager.websocket_connections[connection_id]
        await game_manager.remove_waiting_player(connection_id)

@app.get("/get_game_state/{game_id}")
async def get_game_state(game_id: str, player_id: str):
    """获取游戏状态"""
    # 如果是observer，返回简化的状态
    if player_id == "observer":
        if game_id in game_manager.games:
            engine = game_manager.games[game_id]
            return engine.get_state()
        else:
            raise HTTPException(status_code=404, detail="游戏不存在")

    state = game_manager.get_game_state(game_id, player_id)
    if state is None:
        raise HTTPException(status_code=404, detail="游戏不存在")
    return state

@app.get("/status")
async def get_status():
    """获取服务器状态"""
    return {
        "waiting_players": len(game_manager.waiting_players),
        "active_games": len(game_manager.games),
        "ai_games": len(game_manager.ai_games),
        "connected_players": len(ws_manager.player_connections)
    }

@app.post("/register_ai_game")
async def register_ai_game(ai1_name: str, ai2_name: str):
    """注册AI对战"""
    game_id = game_manager.register_ai_game(ai1_name, ai2_name)
    return {
        "success": True,
        "game_id": game_id,
        "message": f"AI对战注册成功: {ai1_name} vs {ai2_name}"
    }

@app.post("/start_ai_game/{game_id}")
async def start_ai_game(game_id: str):
    """开始AI对战"""
    match_id = game_manager.start_ai_game(game_id)
    if match_id:
        return {
            "success": True,
            "match_id": match_id,
            "message": f"AI对战开始，match_id: {match_id}"
        }
    else:
        return {
            "success": False,
            "error": "AI对战开始失败"
        }

@app.get("/get_ai_game_status/{game_id}")
async def get_ai_game_status(game_id: str):
    """获取AI对战状态"""
    status = game_manager.get_ai_game_status(game_id)
    if status is None:
        raise HTTPException(status_code=404, detail="AI对战不存在")
    return status

@app.get("/get_active_ai_games")
async def get_active_ai_games():
    """获取所有活跃的AI对战"""
    active_games = []
    for game_id, ai_game in game_manager.ai_games.items():
        if ai_game["status"] != "finished":
            active_games.append({
                "game_id": game_id,
                "ai1_name": ai_game["ai1"]["name"],
                "ai2_name": ai_game["ai2"]["name"],
                "total_games": ai_game["total_games"],
                "target_games": ai_game["target_games"],
                "status": ai_game["status"]
            })

    # 如果没有注册的AI游戏，但有自动匹配的游戏ID，检查是否有正在进行的游戏
    if not active_games and game_manager.auto_match_ai_game_id:
        auto_game_id = game_manager.auto_match_ai_game_id
        if auto_game_id in game_manager.ai_games and game_manager.ai_games[auto_game_id]["status"] != "finished":
            ai_game = game_manager.ai_games[auto_game_id]
            active_games.append({
                "game_id": auto_game_id,
                "ai1_name": ai_game["ai1"]["name"],
                "ai2_name": ai_game["ai2"]["name"],
                "total_games": ai_game["total_games"],
                "target_games": ai_game["target_games"],
                "status": ai_game["status"]
            })

    return {"active_games": active_games}

@app.get("/get_auto_match_game")
async def get_auto_match_game():
    """获取当前的自动匹配AI对战"""
    if game_manager.auto_match_ai_game_id:
        game_id = game_manager.auto_match_ai_game_id
        if game_id in game_manager.ai_games:
            return {
                "has_auto_match": True,
                "game_id": game_id,
                "ai_game": game_manager.ai_games[game_id]
            }

    return {"has_auto_match": False}

# 自动准备AI对战
def setup_default_ai_game():
    """在服务器启动时准备默认AI对战"""
    game_id = game_manager.register_ai_game("AI_BLACK", "AI_WHITE")
    print(f"🤖 已准备AI对战: {game_id}")
    return game_id

if __name__ == "__main__":
    print("🎯 围棋AI对战观察平台启动")
    print("📱 观察界面: http://服务器IP:8000")
    print("🤖 AI对战已自动准备，等待客户端连接...")
    print("🛑 按 Ctrl+C 停止")
    print("=" * 50)

    # 准备默认AI对战
    default_game_id = setup_default_ai_game()
    print(f"✅ 服务器初始化完成，开始监听8000端口...")
    print("⏳ 等待AI客户端连接...")

    uvicorn.run(app, host="0.0.0.0", port=8000)