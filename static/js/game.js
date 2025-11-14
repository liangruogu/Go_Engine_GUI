let ws = null;
let gameData = {
    player1Wins: 0,
    player2Wins: 0,
    currentGame: 1,
    totalGames: 17,
    isConnected: false,
    player1Name: '玩家1',
    player2Name: '玩家2',
    player1Color: '⚫',  // 玩家1在当前局的颜色
    player2Color: '⚪',  // 玩家2在当前局的颜色
    player1IsBlack: true,  // 玩家1是否执黑棋
    currentMove: 1,  // 当前手数
    maxMoves: 400    // 最大手数
};

let currentGameId = null;

function connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    ws = new WebSocket(protocol + '//' + window.location.host + '/ws');

    ws.onopen = function() {
        console.log('WebSocket连接成功');
        gameData.isConnected = true;
        updateStatusDisplay('🌐 WebSocket连接成功，检查AI游戏状态...', 'game-status status-waiting');

        // 自动开始观察AI对战
        setTimeout(() => {
            fetchActiveGames();
        }, 1000);
    };

    ws.onmessage = function(event) {
        const data = JSON.parse(event.data);
        handleMessage(data);
    };

    ws.onclose = function() {
        console.log('WebSocket连接关闭');
        gameData.isConnected = false;
        document.getElementById('ai-status').textContent = '⚠️ 连接断开，正在重连...';
        setTimeout(connectWebSocket, 3000);
    };
}

function handleMessage(data) {
    switch(data.type) {
        case 'ai_game_update':
            handleAIGameUpdate(data);
            break;
        case 'connection_update':
            handleConnectionUpdate(data);
            break;
        case 'move':
            handleMoveUpdate(data);
            break;
        case 'game_over':
            handleGameOver(data);
            break;
        case 'ai_series_complete':
            handleAISeriesComplete(data);
            break;
        case 'new_round_start':
            handleNewRoundStart(data);
            break;
    }
}

function handleConnectionUpdate(data) {
    console.log('连接状态更新:', data);

    // 合并连接信息和状态显示
    let statusText = '';
    let statusClass = 'game-status status-waiting';

    if (data.count >= 2) {
        statusText = `🎮 AI对战进行中... 已接入${data.count}个AI客户端 (${data.names.join(', ')})`;
        statusClass = 'game-status status-playing';

        // 立即尝试获取活跃游戏状态
        if (!currentGameId) {
            console.log('检测到AI客户端连接，尝试获取活跃游戏...');
            fetchActiveGames();
        }
    } else if (data.count === 1) {
        statusText = `⏳ 已接入1个AI客户端 (${data.names[0]})，等待第二个AI客户端...`;
        statusClass = 'game-status status-waiting';
    } else {
        statusText = '⏳ 等待AI客户端连接...';
        statusClass = 'game-status status-waiting';
    }

    // 更新状态显示
    updateStatusDisplay(statusText, statusClass);
}

function updateStatusDisplay(text, className) {
    const statusElement = document.getElementById('ai-status');
    if (statusElement) {
        statusElement.textContent = text;
        statusElement.className = className;
    }
}

function fetchActiveGames() {
    fetch('/get_auto_match_game')
        .then(response => response.json())
        .then(autoData => {
            console.log('自动匹配游戏:', autoData);
            if (autoData.has_auto_match) {
                console.log('发现自动匹配游戏:', autoData.game_id);
                watchAIGame(autoData.game_id);
                return;
            }

            // 如果没有自动匹配游戏，获取所有活跃的AI对战
            return fetch('/get_active_ai_games');
        })
        .then(response => response ? response.json() : {active_games: []})
        .then(data => {
            if (data && data.active_games && data.active_games.length > 0) {
                const firstGame = data.active_games[0];
                console.log('开始观察活跃AI游戏:', firstGame.game_id);
                watchAIGame(firstGame.game_id);
            } else {
                console.log('暂无AI游戏，等待客户端连接...');
                // 如果没有活跃游戏，回到等待状态
                updateStatusDisplay('⏳ 等待AI客户端连接...', 'game-status status-waiting');
            }
        })
        .catch(error => {
            console.error('获取AI游戏失败:', error);
            updateStatusDisplay('❌ 获取AI游戏失败', 'game-status status-waiting');
        });
}

function handleMoveUpdate(data) {
    // 更新手数显示
    gameData.currentMove = data.move_count;
    gameData.maxMoves = data.max_moves;
    updateMoveCounter();

    // 立即更新状态显示，表明游戏正在进行
    updateStatusDisplay(`🎮 ${data.player}(${data.color}) 下在(${data.position[0]}, ${data.position[1]})`, 'game-status status-playing');

    // 更新实时游戏统计信息
    if (data.game_stats) {
        updateGameStats(data.game_stats);
    }

    // 处理棋盘更新 - 从服务器获取最新棋盘状态
    updateBoardFromMove(data);

    console.log(`移动更新: ${data.player}(${data.color}) 下在(${data.position[0]}, ${data.position[1]}), 第${data.move_count}手`);
}

function updateBoardFromMove(moveData) {
    // 获取当前游戏ID，如果没有设置则使用移动数据中的game_id
    if (!currentGameId) {
        currentGameId = moveData.game_id;
    }

    // 使用AI游戏状态接口获取最新的棋盘状态
    fetch(`/get_ai_game_status/${currentGameId}`)
        .then(response => response.json())
        .then(status => {
            if (status && status.current_state && status.current_state.board) {
                // 从AI游戏状态获取棋盘
                renderBoard(status.current_state.board);
                console.log('棋盘已更新，棋子数:', countStones(status.current_state.board));

                // 同时更新当前手数
                if (status.current_state.move_count) {
                    gameData.currentMove = status.current_state.move_count;
                    updateMoveCounter();
                }

                // current-turn element has been removed - no need to update
            } else {
                console.warn('AI游戏状态中没有棋盘数据');
            }
        })
        .catch(error => {
            console.error('获取AI游戏状态失败:', error);
            // 尝试备用方案
            fetch(`/get_game_state/${moveData.game_id}?player_id=observer`)
                .then(response => response.json())
                .then(status => {
                    if (status && status.board) {
                        renderBoard(status.board);
                        console.log('棋盘已更新(备用方案)，棋子数:', countStones(status.board));
                    }
                })
                .catch(err => {
                    console.error('备用方案也失败:', err);
                });
        });
}

function countStones(board) {
    let count = 0;
    for (let x = 0; x < 19; x++) {
        for (let y = 0; y < 19; y++) {
            if (board[x][y] !== 0) count++;
        }
    }
    return count;
}

function handleGameOver(data) {
    // 游戏结束处理
    updateStatusDisplay(`🏁 游戏结束! 获胜者: ${data.winner}`, 'game-status status-waiting');

    // 如果是自动匹配的对局，准备开始新局
    if (data.end_reason === 'move_limit') {
        setTimeout(() => {
            updateStatusDisplay('🔄 准备开始下一局...', 'game-status status-waiting');
        }, 2000);
    }
}

function updateMoveCounter() {
    // move-counter element has been removed - no need to update
}

function handleAISeriesComplete(data) {
    const results = data.final_results;
    const ai1 = results.ai1;
    const ai2 = results.ai2;

    // 更新最终比分
    gameData.player1Wins = ai1.wins;
    gameData.player2Wins = ai2.wins;

    // 显示最终结果
    let winnerText = '';
    if (ai1.wins > ai2.wins) {
        winnerText = `🏆 ${ai1.name} 获胜！`;
    } else if (ai2.wins > ai1.wins) {
        winnerText = `🏆 ${ai2.name} 获胜！`;
    } else {
        winnerText = '🤝 平局！';
    }

    document.getElementById('ai-status').textContent = `🏁 AI对战系列完成！${winnerText}`;
    document.getElementById('ai-status').className = 'game-status status-waiting';

    // 更新显示
    updateDisplay();
    updatePlayerDisplay();

    // 显示详细结果
    setTimeout(() => {
        alert(`AI对战系列完成！\n\n${ai1.name}: ${ai1.wins} 胜\n${ai2.name}: ${ai2.wins} 胜\n\n总对局: ${results.total_games} / ${results.target_games}\n${winnerText}`);
    }, 1000);
}

function handleNewRoundStart(data) {
    console.log('新一局开始:', data);

    // 设置当前游戏ID (注意：这里传入的是AI对战ID，不是具体游戏ID)
    // 我们需要获取活跃的游戏ID
    currentGameId = data.game_id;

    // 更新玩家信息
    gameData.player1Name = data.player1;
    gameData.player2Name = data.player2;
    gameData.currentGame = data.round_number;

    // 每局游戏开始时交换颜色
    if (data.round_number > 1) {
        swapColors();
    }

    // 更新显示
    updateDisplay();
    updatePlayerDisplay();

    // 重置棋盘
    renderBoard(Array(19).fill(null).map(() => Array(19).fill(0)));

    // 重置手数
    gameData.currentMove = 1;
    updateMoveCounter();

    // 更新状态
    updateStatusDisplay('🎮 新一局AI对战开始...', 'game-status status-playing');

    // 等待一下后获取游戏状态
    setTimeout(() => {
        watchAIGame(data.game_id);
    }, 500);
}

function handleAIGameUpdate(data) {
    const status = data.data;

    // 设置当前游戏ID
    currentGameId = data.game_id;

    // 更新玩家名称和颜色信息
    gameData.player1Name = status.ai1.name;
    gameData.player2Name = status.ai2.name;

    // 更新分数
    gameData.player1Wins = status.ai1.wins;
    gameData.player2Wins = status.ai2.wins;

    // 更新当前局数
    const previousGame = gameData.currentGame;
    gameData.currentGame = status.total_games + 1;

    // 每局游戏开始时交换颜色
    if (previousGame !== gameData.currentGame && gameData.currentGame > 1) {
        swapColors();
    }

    updateDisplay();
    updatePlayerDisplay();

    // 更新状态
    if (status.status === 'playing') {
        updateStatusDisplay('🎮 AI对战进行中...', 'game-status status-playing');

        // 更新棋盘
        if (status.current_state) {
            renderBoard(status.current_state.board);
            const currentPlayer = status.current_state.current_player;
            console.log('AI状态更新 - 棋子数:', countStones(status.current_state.board));

            // 更新实时游戏统计信息
            if (status.game_stats) {
                updateGameStats(status.game_stats);
            }

            // current-turn element has been removed - no need to update
        } else {
            console.warn('AI状态更新缺少current_state数据');
        }
    } else if (status.status === 'waiting') {
        updateStatusDisplay('⏳ 等待AI客户端连接...', 'game-status status-waiting');
    }
}

function swapColors() {
    // 交换颜色
    gameData.player1Color = gameData.player1Color === '⚫' ? '⚪' : '⚫';
    gameData.player2Color = gameData.player2Color === '⚫' ? '⚪' : '⚫';
    gameData.player1IsBlack = !gameData.player1IsBlack;
    console.log('颜色已交换:', gameData.player1Color, gameData.player2Color);
}

function updatePlayerDisplay() {
    const player1Display = document.getElementById('player1-display');
    const player2Display = document.getElementById('player2-display');

    // 更新文本内容
    player1Display.textContent = `${gameData.player1Color} ${gameData.player1Name}`;
    player2Display.textContent = `${gameData.player2Color} ${gameData.player2Name}`;

    // 根据当前颜色更新样式
    if (gameData.player1Color === '⚫') {
        player1Display.style.background = '#fff';
        player1Display.style.color = '#333';
        player2Display.style.background = '#666';
        player2Display.style.color = '#fff';
    } else {
        player1Display.style.background = '#666';
        player1Display.style.color = '#fff';
        player2Display.style.background = '#fff';
        player2Display.style.color = '#333';
    }
}

function updateDisplay() {
    document.getElementById('player1-wins').textContent = gameData.player1Wins;
    document.getElementById('player2-wins').textContent = gameData.player2Wins;
    // game-progress element has been removed - no need to update
}

function resignGame() {
    if (confirm('确定要认输吗？')) {
        document.getElementById('ai-status').textContent = '🏳️ 一方认输，对战结束';
        document.getElementById('ai-status').className = 'game-status status-waiting';
    }
}

function pauseGame() {
    document.getElementById('ai-status').textContent = '⏸️ 对战已暂停';
    document.getElementById('ai-status').className = 'game-status status-waiting';
}

function watchAIGame(gameId) {
    console.log('开始观察AI游戏:', gameId);
    currentGameId = gameId;

    // 获取AI游戏状态
    fetch(`/get_ai_game_status/${gameId}`)
        .then(response => response.json())
        .then(status => {
            console.log('AI游戏状态:', status);

            if (status) {
                // 更新玩家信息
                gameData.player1Name = status.ai1.name;
                gameData.player2Name = status.ai2.name;
                gameData.player1Wins = status.ai1.wins;
                gameData.player2Wins = status.ai2.wins;
                gameData.currentGame = status.total_games + 1;

                // 更新显示
                updateDisplay();
                updatePlayerDisplay();

                // 如果有当前状态，更新棋盘
                if (status.current_state) {
                    renderBoard(status.current_state.board);

                    // 更新手数
                    if (status.current_state.move_count) {
                        gameData.currentMove = status.current_state.move_count;
                        updateMoveCounter();
                    }

                    // 更新实时游戏统计信息
                    if (status.game_stats) {
                        updateGameStats(status.game_stats);
                    }

                    // current-turn element has been removed - no need to update
                }

                // 更新游戏状态
                if (status.status === 'playing') {
                    updateStatusDisplay('🎮 AI对战进行中...', 'game-status status-playing');
                } else if (status.status === 'waiting') {
                    updateStatusDisplay('⏳ 等待AI客户端连接...', 'game-status status-waiting');
                }
            } else {
                updateStatusDisplay('⚠️ 无法获取AI游戏状态', 'game-status status-waiting');
            }
        })
        .catch(error => {
            console.error('获取AI游戏状态失败:', error);
            updateStatusDisplay('❌ 获取游戏状态失败', 'game-status status-waiting');
        });
}

function updateGameStats(stats) {
    // 显示统计区域
    const statsDiv = document.getElementById('game-stats');
    if (statsDiv) {
        statsDiv.style.display = 'grid';
    }

    // 更新黑棋得分
    const blackScore = document.getElementById('black-score');
    if (blackScore) blackScore.textContent = stats.black_score.toFixed(1);

    // 更新白棋得分
    const whiteScore = document.getElementById('white-score');
    if (whiteScore) whiteScore.textContent = stats.white_score.toFixed(1);

    console.log(`游戏统计更新: 黑${stats.black_score.toFixed(1)} vs 白${stats.white_score.toFixed(1)}`);
}

function renderBoard(board) {
    console.log('renderBoard 被调用，棋盘尺寸:', board.length, 'x', board[0].length);

    const boardDiv = document.getElementById('ai-board');
    if (!boardDiv) {
        console.error('找不到棋盘元素 #ai-board');
        return;
    }

    boardDiv.innerHTML = '';

    // 定义星位位置 (3,3), (3,9), (3,15), (9,3), (9,9), (9,15), (15,3), (15,9), (15,15)
    const starPoints = [
        [3, 3], [3, 9], [3, 15],
        [9, 3], [9, 9], [9, 15],
        [15, 3], [15, 9], [15, 15]
    ];

    let stoneCount = 0;
    for (let y = 18; y >= 0; y--) {
        const row = document.createElement('div');
        row.className = 'row';
        for (let x = 0; x < 19; x++) {
            const cell = document.createElement('div');
            cell.className = 'cell';

            // 添加星位
            if (starPoints.some(point => point[0] === x && point[1] === y)) {
                cell.classList.add('star-point');
            }

            const stone = board[x][y];
            if (stone === 1) {
                // 黑棋
                stoneCount++;
                const stoneDiv = document.createElement('div');
                stoneDiv.className = 'stone black-stone';
                cell.appendChild(stoneDiv);
            } else if (stone === 2) {
                // 白棋
                stoneCount++;
                const stoneDiv = document.createElement('div');
                stoneDiv.className = 'stone white-stone';
                cell.appendChild(stoneDiv);
            }

            row.appendChild(cell);
        }
        boardDiv.appendChild(row);
    }

    console.log(`棋盘渲染完成，共渲染 ${stoneCount} 个棋子`);
}

// 页面加载完成后连接WebSocket
window.onload = function() {
    connectWebSocket();
    // 初始化空棋盘
    renderBoard(Array(19).fill(null).map(() => Array(19).fill(0)));
};