/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, useState } from "@odoo/owl";

class TicTacToe extends Component {
    static template = "tic_tac_toe_odoo.TicTacToe";

    setup() {
        this.state = useState({
            board: Array(9).fill(null),
            currentPlayer: 'X',
            winner: null,
            gameOver: false,
        });
    }

    playMove(index) {
        if (this.state.board[index] || this.state.gameOver) return;

        const newBoard = [...this.state.board];
        newBoard[index] = this.state.currentPlayer;
        this.state.board = newBoard; // This triggers reactivity in OWL

        if (this.checkWinner()) {
            this.state.winner = this.state.currentPlayer;
            this.state.gameOver = true;
            return;
        }

        if (this.state.board.every(cell => cell !== null)) {
            this.state.winner = 'Draw';
            this.state.gameOver = true;
            return;
        }

        this.state.currentPlayer = this.state.currentPlayer === 'X' ? 'O' : 'X';
    }

    checkWinner() {
        const lines = [
            [0,1,2],[3,4,5],[6,7,8],
            [0,3,6],[1,4,7],[2,5,8],
            [0,4,8],[2,4,6]
        ];
        return lines.some(([a,b,c]) =>
            this.state.board[a] &&
            this.state.board[a] === this.state.board[b] &&
            this.state.board[a] === this.state.board[c]
        );
    }

    resetGame() {
        this.state.board = Array(9).fill(null);
        this.state.currentPlayer = 'X';
        this.state.winner = null;
        this.state.gameOver = false;
    }
}

registry.category("actions").add("tic_tac_toe_game", TicTacToe);