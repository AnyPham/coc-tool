"""Đoán đội nào dễ qua ải nhất, học từ mọi trận đã thua ở ải đó.

Mỗi con đứng ở mỗi cột làm trận thua sớm hay muộn vài giây, nên hai đội càng nhiều con đứng cùng cột thì kết quả
càng giống nhau. Đo trên 110 trận thật ở 33-13: đoán như vậy sai ít hơn 28% so với đoán bừa.
"""
from statistics import NormalDist

import numpy as np

from . import arrange

WIN = 10     # đoán đồng hồ còn dưới chừng này giây thì coi như thắng
START = 15   # chưa đánh trận nào thì đoán đồng hồ còn chừng này giây
# Kết quả lệch nhau (giây bình phương) do: ải khó hay dễ, một con ở một cột, riêng từng đội, may rủi của mỗi trận
STAGE, SPOT, TEAM, LUCK = 400, 4, 15, 64
CHANGE = 2   # mỗi con đứng khác cột so với đội giống nhất của người khác thì tệ đi chừng này giây
ODD = 3      # con chưa ai cho đứng đầu cột mà cho đứng đầu (hay ngược lại) thì đoán tệ đi chừng này giây
INDEX = {f: i for i, f in enumerate(arrange.ROLE)}


def again(times):
    """Đánh lại đội đã thua các trận này thì thắng được mấy phần. Đo trên 40 đội đánh lại ở bản Trung: phần lớn lần nào cũng
    ra gần y như nhau, chỉ vài đội lệch hơn 10 giây, nên lúc đầu coi như lệch 5 giây rồi tin dần vào các trận thật."""
    mean = sum(times) / len(times)
    spread = ((sum((t - mean) ** 2 for t in times) + 2 * 5 ** 2) / (len(times) + 1)) ** 0.5
    return NormalDist(mean, spread).cdf(WIN)


def put(goal, cell, f):
    """Đội goal với con f đứng ở ô cell: f đang ở ô khác thì hai ô đổi chỗ, chưa có trên bàn thì thay con đang đứng đó."""
    old, src = goal.get(cell), next((c for c, g in goal.items() if g == f), None)
    if not old and not src:
        return goal
    new = {c: g for c, g in goal.items() if c != src} | {cell: f}
    return new | {src: old} if old and src and src != cell else new


def spots(goal):
    return frozenset((c, f) for (_, c), f in goal.items())


def ranks(goal):
    """Từng con đứng đầu cột (True) hay đứng sau (False)."""
    heads = {min(cell for cell in goal if cell[1] == c) for c in {c for _, c in goal}}
    return [(f, cell in heads) for cell, f in goal.items()]


def table(goals):
    """Mỗi đội một hàng, mỗi ô là một con ở một cột: có thì ghi 1."""
    rows = np.zeros((len(goals), len(INDEX) * 5), np.float32)
    for row, goal in zip(rows, goals):
        row[[INDEX[f] * 5 + c for c, f in spots(goal)]] = 1
    return rows


class Guess:
    def __init__(self, fights, known=()):
        """fights: [(đội, [đồng hồ còn mấy giây lúc thua])]. known: các đội người khác đã xếp, để biết con nào đứng đâu là hợp."""
        goals = [goal for goal, _ in fights]
        self.known, self.lost = table(known), table(goals)
        self.ranks = {rank for goal in known for rank in ranks(goal)}
        self.pets = sorted({f for goal in known for f in goal.values()})
        near = STAGE + SPOT * self.lost @ self.lost.T + np.diag([TEAM + LUCK / len(times) for _, times in fights])
        self.inverse = np.linalg.inv(near.astype(float))
        self.part = self.inverse @ (np.array([sum(times) / len(times) for _, times in fights]) - self.before(goals, self.lost))

    def before(self, goals, rows):
        """Lời đoán khi chưa đánh trận nào: càng khác các đội người ta đã xếp thì đoán càng tệ."""
        if not len(self.known):
            return np.full(len(goals), float(START))
        changed = rows.sum(1) - (rows @ self.known.T).max(1)
        odd = np.array([sum(rank not in self.ranks for rank in ranks(goal)) for goal in goals])
        return START + CHANGE * changed + ODD * odd

    def seconds(self, goals):
        """(đoán đồng hồ còn mấy giây lúc thua, phương sai của lời đoán) của từng đội."""
        rows = table(goals)
        size, shared = rows.sum(1), rows @ self.lost.T
        twin = (shared == size[:, None]) & (shared == self.lost.sum(1))
        near = STAGE + SPOT * shared + TEAM * twin
        return self.before(goals, rows) + near @ self.part, STAGE + SPOT * size + TEAM - ((near @ self.inverse) * near).sum(1)

    def edge(self, goals):
        """Đội nào dễ thắng hơn thì số lớn hơn."""
        mean, var = self.seconds(goals)
        return (WIN - mean) / (var + LUCK) ** 0.5

    def chances(self, goals):
        """Khả năng thắng của từng đội."""
        return [NormalDist().cdf(edge) for edge in self.edge(goals)] if goals else []

    def improve(self, goal, steps=3):
        """Sửa đội từng chỗ một, mỗi lần chọn chỗ làm khả năng thắng tăng nhiều nhất. Chỉ dùng các con người khác hay dùng."""
        for _ in range(steps if self.pets else 0):
            options = [goal] + [put(goal, cell, f) for cell in goal for f in self.pets]
            edges = self.edge(options)
            if edges.max() <= edges[0] + 1e-6:
                break
            goal = options[int(edges.argmax())]
        return goal
