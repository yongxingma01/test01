import numpy as np
from collections import deque, defaultdict
import math
import hashlib


# ==========================================
# 辅助：运行时特征映射 (SFC - Streaming Feature Classifier)
# ==========================================
def assign_expert_runtime(freq, irr, centers, scaler_params):
    if centers is None or scaler_params is None:
        return 0
    if isinstance(centers, np.ndarray):
        if centers.size == 0: return 0
    elif len(centers) == 0:
        return 0

    mean = scaler_params['mean']
    scale = scaler_params['scale']
    s0 = scale[0] if scale[0] > 1e-9 else 1.0
    s1 = scale[1] if scale[1] > 1e-9 else 1.0

    zf = (np.log1p(float(freq)) - mean[0]) / s0
    zr = (np.log1p(float(irr)) - mean[1]) / s1

    best_k = 0
    min_dist = float('inf')
    for i, c in enumerate(centers):
        dist = (zf - c[0]) ** 2 + (zr - c[1]) ** 2
        if dist < min_dist:
            min_dist = dist
            best_k = i
    return best_k


# ==========================================
# 专家状态机 (PSA - Parallel Sampled Adjuster)
# 完全复刻论文 Algorithm 2
# ==========================================
class ExpertState:
    def __init__(self, init_half=16.0):
        # 参数设定 (参考论文 Table 3)
        self.r_curr = init_half  # 95% 流量使用的 Baseline R
        self.eta = 1.0  # 学习步长
        self.delta = 1  # 搜索方向 (+1 或 -1)
        self.r_new = self.r_curr + self.eta * self.delta  # 5% 流量使用的 Exploration R

        self.r_max = 256.0
        self.r_min = 0.1
        self.gamma = 0.002  # 惩罚系数

        # 统计计数器
        self.base_hits = 0
        self.base_acc = 0
        self.exp_hits = 0
        self.exp_acc = 0
        self.req_count = 0  # 距上次调优的访问计数

    def tune_parameters(self):
        """执行论文 Algorithm 2: PSA Update Procedure"""
        if self.base_acc < 5 or self.exp_acc < 5:
            # 样本量过少，不足以支撑梯度计算，跳过本次更新
            self._reset_counters()
            return

        h_base = self.base_hits / self.base_acc
        h_exp = self.exp_hits / self.exp_acc

        # 1. 计算惩罚项 (Anti-jitter Penalty)
        penalty = self.gamma * (self.r_curr / self.r_max)

        # 2. 判断探测增益是否足够
        if (h_exp - h_base) > penalty:
            # 接受更新，按原方向前进
            self.r_curr = self.r_curr + self.eta * self.delta
        else:
            # 回溯：学习率减半，方向反转
            self.eta *= 0.5
            self.delta = -self.delta
            self.r_curr = self.r_curr + self.eta * self.delta

        # 边界保护
        self.r_curr = max(self.r_min, min(self.r_max, self.r_curr))

        # 3. 预测下一轮的探测参数
        self.r_new = self.r_curr + self.eta * self.delta
        self.r_new = max(self.r_min, min(self.r_max, self.r_new))

        self._reset_counters()

    def _reset_counters(self):
        self.base_hits = 0
        self.base_acc = 0
        self.exp_hits = 0
        self.exp_acc = 0


class HillEntry:
    __slots__ = ('insert_level', 'insert_ts', 'h_recency')

    def __init__(self, insert_level=0, insert_ts=0, h_recency=False):
        self.insert_level = insert_level
        self.insert_ts = insert_ts
        self.h_recency = h_recency


# ==========================================
# UPR - Unified Physical Replacer (统一物理替换器)
# ==========================================
class HillSubReplacer:
    def __init__(self, size, ghost_size_ratio=4.0, top_ratio=0.05):
        self.size_ = int(max(1, size))
        self.max_level = 64
        self.max_points_ = 64

        # Composite Physical Execution Stack (论文 4.4.2)
        self.real_lru_ = [deque() for _ in range(self.max_points_)]
        self.real_map_ = {}
        self.ghost_map_ = {}
        self.ghost_lru_ = deque()
        self.ghost_size_ = int(self.size_ * ghost_size_ratio)

        self.top_lru_ = deque()
        self.top_lru_size_ = 0
        self.lru_size_ = max(1, int(top_ratio * self.size_))

        self.min_level_non_empty_ = self.max_points_
        self.hit_carry_ = defaultdict(float)

        self.rolling_ts = deque()
        self.cur_ts_ = 0
        self.used_ = 0

    def _accumulate_gain(self, key, g_k):
        """处理公式 13: Delta r = floor(rho_res + G_k)"""
        prev = self.hit_carry_.get(key, 0.0)
        total = prev + float(g_k)
        delta_r = int(total)
        self.hit_carry_[key] = total - delta_r
        return delta_r

    def get_current_level(self, entry):
        est_level = entry.insert_level
        if not self.rolling_ts: return est_level
        roll_count = sum(1 for roll_ts in self.rolling_ts if entry.insert_ts < roll_ts)
        return max(0, est_level >> roll_count)

    def access(self, key, g_k):
        """g_k 即为论文中的 RGM 生成的等级增益"""
        delta_r = self._accumulate_gain(key, g_k)
        hit = False

        if key in self.real_map_:
            hit = True
            entry = self.real_map_.pop(key)
            if not entry.h_recency:
                level = self.get_current_level(entry)
                try:
                    self.real_lru_[level].remove(key)
                except ValueError:
                    pass
                # r_target = min(r_curr + delta_r, L-1)
                new_lvl = min(self.max_level - 1, level + delta_r)
                self._insert_entry(key, new_lvl, False)
            else:
                try:
                    self.top_lru_.remove(key)
                except ValueError:
                    pass
                self.top_lru_size_ -= 1
                new_lvl = min(self.max_level - 1, entry.insert_level + delta_r)
                self._insert_entry(key, new_lvl, True)
        else:
            if self.used_ >= self.size_: self.evict()
            start_lvl = delta_r
            if key in self.ghost_map_:
                g_entry = self.ghost_map_.pop(key)
                try:
                    self.ghost_lru_.remove(key)
                except ValueError:
                    pass
                start_lvl = min(self.max_level - 1, self.get_current_level(g_entry) + delta_r + 4)
            self._insert_entry(key, start_lvl, h_recency=(key not in self.ghost_map_))
            self.used_ += 1

        self.cur_ts_ += 1
        return hit

    def _insert_entry(self, key, level, h_recency):
        entry = HillEntry(insert_level=level, insert_ts=self.cur_ts_, h_recency=h_recency)
        self.real_map_[key] = entry
        if h_recency:
            self.top_lru_.appendleft(key)
            self.top_lru_size_ += 1
            if self.top_lru_size_ > self.lru_size_:
                demote_key = self.top_lru_.pop()
                if demote_key in self.real_map_:
                    de = self.real_map_[demote_key]
                    self.top_lru_size_ -= 1
                    de.h_recency = False
                    de.insert_ts = self.cur_ts_
                    self.real_lru_[de.insert_level].appendleft(demote_key)
                    self.min_level_non_empty_ = min(self.min_level_non_empty_, de.insert_level)
        else:
            self.real_lru_[level].appendleft(key)
            self.min_level_non_empty_ = min(self.min_level_non_empty_, level)

    def evict(self):
        """MRU 淘汰最低非空等级 (论文 4.4.2 节)"""
        while self.min_level_non_empty_ < self.max_points_ and not self.real_lru_[self.min_level_non_empty_]:
            self.min_level_non_empty_ += 1
        if self.min_level_non_empty_ >= self.max_points_: return
        lvl = self.min_level_non_empty_
        victim_key = self.real_lru_[lvl].pop()
        if victim_key in self.real_map_:
            entry = self.real_map_.pop(victim_key)
            if len(self.ghost_map_) >= self.ghost_size_:
                k = self.ghost_lru_.pop()
                self.ghost_map_.pop(k, None)
            self.ghost_lru_.appendleft(victim_key)
            self.ghost_map_[victim_key] = entry
            self.used_ -= 1

    def rolling(self):
        """Algorithm 3: Scrolling Merge Procedure"""
        for i in range(1, self.max_points_):
            if self.real_lru_[i]:
                target = i >> 1
                self.real_lru_[target].extend(self.real_lru_[i])
                self.real_lru_[i].clear()
        self.rolling_ts.append(self.cur_ts_)
        if len(self.rolling_ts) > 6: self.rolling_ts.popleft()


# ==========================================
# PreciseSimulator - Expert-Cache Master Loop
# 完全复刻论文 Algorithm 1 流程
# ==========================================
class PreciseSimulator:
    def __init__(self, total_capacity, fixed_half=16.0, num_clusters=5):
        self.replacer = HillSubReplacer(total_capacity)
        self.obj_stats = defaultdict(lambda: {'cnt': 0, 'last_ts': -1, 'irr_sum': 0, 'irr_cnt': 0})

        self.centers = None
        self.scaler_params = None

        # 每个聚类维护一个专家状态 (用于 95/5 原位采样调参)
        self.experts = {i: ExpertState(init_half=fixed_half) for i in range(num_clusters)}

        self.tau = 10.0  # RGM Sensitivity coefficient (Table 3) [cite: 10]
        self.n_probe = max(100, int(total_capacity // (num_clusters * 2)))
        self.n_decay = int(fixed_half * total_capacity)  # 全局衰减周期

        self.total_hits = 0
        self.total_accesses = 0

    def update_config(self, centers, scaler_params):
        self.centers = centers
        self.scaler_params = scaler_params
        for i in range(len(centers) if centers is not None else 1):
            if i not in self.experts:
                self.experts[i] = ExpertState()

    def decay_stats(self, factor=0.7):
        to_remove = []
        for oid, s in self.obj_stats.items():
            s['cnt'] *= factor
            s['irr_sum'] *= factor
            if s['cnt'] < 0.1:
                to_remove.append(oid)
        for oid in to_remove:
            del self.obj_stats[oid]

    def _is_exploration_stream(self, obj_id):
        """低开销的一致性哈希，判断是否属于 5% 采样流 """
        h = int(hashlib.md5(obj_id.encode('utf-8')).hexdigest(), 16)
        return (h % 100) < 5

    def _get_rgm_gain(self, expert_id, r_value):
        """计算 Rank Gain Modulation (公式 12) """
        # 1. 计算所有活跃专家的平均 R_bar
        active_r = [exp.r_curr for exp in self.experts.values()]
        r_bar = sum(active_r) / len(active_r) if active_r else 16.0

        # 2. 映射公式
        g_k = self.tau * math.log1p(r_value / (r_bar + 1e-9))
        return g_k

    def run_slice(self, df_slice):
        """执行论文 Algorithm 1: Master Loop"""
        slice_hits = 0
        if len(df_slice) == 0: return 0.0

        for row in df_slice.itertuples():
            self.total_accesses += 1
            obj_id = str(row.obj_id)
            ts = row.Index

            # [Phase 1: Streaming Feature Classification]
            s = self.obj_stats[obj_id]
            s['cnt'] += 1
            if s['last_ts'] != -1:
                s['irr_sum'] += (ts - s['last_ts'])
                s['irr_cnt'] += 1
            s['last_ts'] = ts

            eid_idx = 0
            if self.centers is not None:
                avg_irr = (s['irr_sum'] / s['irr_cnt']) if s['irr_cnt'] > 0 else 0
                eid_idx = assign_expert_runtime(s['cnt'], avg_irr, self.centers, self.scaler_params)

            expert = self.experts.get(eid_idx, self.experts[0])

            # [Phase 2: Parallel Sampled Adjuster (Routing)]
            # 根据论文：切分为 Baseline(95%) 和 Exploration(5%)，同在一个物理池中
            is_explore = self._is_exploration_stream(obj_id)
            if is_explore:
                r_used = expert.r_new
                expert.exp_acc += 1
            else:
                r_used = expert.r_curr
                expert.base_acc += 1

            expert.req_count += 1

            # [Phase 3: State Retrieval & Rank Gain Modulation]
            g_k = self._get_rgm_gain(eid_idx, r_used)

            # 执行物理访问竞争
            hit = self.replacer.access(obj_id, g_k)

            if hit:
                self.total_hits += 1
                slice_hits += 1
                if is_explore:
                    expert.exp_hits += 1
                else:
                    expert.base_hits += 1

            # 定期触发当前专家的 PSA 调优 (Algorithm 2)
            if expert.req_count >= self.n_probe:
                expert.tune_parameters()
                expert.req_count = 0

            # [Phase 4: Scrolling Merge]
            if self.total_accesses % self.n_decay == 0:
                self.replacer.rolling()

                # 动态更新全局衰减周期 (基于平均 R)


        return slice_hits / len(df_slice)