import os
import pandas as pd
import numpy as np
from collections import defaultdict

from feature_cluster import FeatureClusterer

from precise_simulator2 import PreciseSimulator

# === 1. 预扫描 ===
def pre_scan_stats(df_slice):
    stats = defaultdict(lambda: {'cnt': 0, 'last_ts': -1, 'irr_sum': 0, 'irr_cnt': 0})
    for ts, row in enumerate(df_slice.itertuples()):
        obj_id = str(row.obj_id)
        s = stats[obj_id]
        s['cnt'] += 1
        if s['last_ts'] != -1:
            irr = ts - s['last_ts']
            s['irr_sum'] += irr
            s['irr_cnt'] += 1
        s['last_ts'] = ts
    return stats


# === 2. 合并统计 ===
def merge_stats(hist_stats, curr_stats):
    all_keys = set(curr_stats.keys()) | set(hist_stats.keys())
    combined = {}

    for k in all_keys:
        h = hist_stats.get(k, {'cnt': 0, 'irr_sum': 0, 'irr_cnt': 0})
        c = curr_stats.get(k, {'cnt': 0, 'irr_sum': 0, 'irr_cnt': 0})

        combined[k] = {
            'cnt': h['cnt'] + c['cnt'],
            'irr_sum': h.get('irr_sum', 0) + c.get('irr_sum', 0),
            'irr_cnt': h.get('irr_cnt', 0) + c.get('irr_cnt', 0)
        }

    return combined


# === 3. 单次实验 ===
def run_single(trace_file, capacity_percent, fixed_half):
    dataset_name = os.path.basename(trace_file)

    print(f"\n=== {dataset_name} | cap={capacity_percent}% | fixed_half={fixed_half} ===")

    df = pd.read_csv(trace_file)
    if 'obj_id' not in df.columns:
        df.columns = ['timestamp', 'obj_id', 'size'][:len(df.columns)]

    unique_obj_count = df['obj_id'].nunique()

    # ⚠️ 修复：capacity_percent 直接是百分比
    total_capacity = max(1, int(unique_obj_count * capacity_percent / 100))

    print(f"Unique objects: {unique_obj_count}, Cache size: {total_capacity}")

    slices = np.array_split(df, 10)

    clusterer = FeatureClusterer()
    simulator = PreciseSimulator(total_capacity, fixed_half=fixed_half)

    results = []

    for i, df_slice in enumerate(slices):
        current_stats = pre_scan_stats(df_slice)
        combined_stats = merge_stats(simulator.obj_stats, current_stats)

        # 1. 运行流式聚类，获取最新的工作负载特征分类
        centers, scaler_params = clusterer.run_isodata_from_stats(combined_stats)

        # 2. 将聚类特征下发给主模拟器
        simulator.update_config(centers, scaler_params)

        # 3. 核心执行：真正单次遍历，0 额外开销的参数调优在底层顺手完成
        slice_hr = simulator.run_slice(df_slice)

        end_hits = simulator.total_hits
        end_access = simulator.total_accesses
        global_hr = end_hits / end_access if end_access > 0 else 0

        results.append({
            "dataset": dataset_name,
            "capacity_percent": capacity_percent,
            "fixed_half": fixed_half,
            "slice_id": i + 1,
            "slice_hit_rate": slice_hr,
            "global_hit_rate": global_hr,
            "final_hit_rate": None
        })

        simulator.decay_stats(0.7)

    final_hr = simulator.total_hits / simulator.total_accesses

    if len(results) > 0:
        results[-1]["final_hit_rate"] = final_hr

    print(f"Final HR: {final_hr:.4%}")

    return results


# === 4. 参数扫描 ===
def run_system(trace_file, capacity_list=None, fixed_half_list=None):
    if capacity_list is None:
        capacity_list = [5, 10, 20]

    if fixed_half_list is None:
        fixed_half_list = [16, 24, 32]

    dataset_name = os.path.basename(trace_file).replace(".csv", "")

    all_results = []

    for cap in capacity_list:
        for fh in fixed_half_list:
            try:
                res = run_single(trace_file, cap, fh)
                all_results.extend(res)
            except Exception as e:
                print(f"Error: cap={cap}, fixed_half={fh}, msg={e}")

    # === 保存 ===
    os.makedirs("results", exist_ok=True)

    output_path = f"results/{dataset_name}_results.csv"
    df = pd.DataFrame(all_results)
    df.to_csv(output_path, index=False)

    print(f"\nSaved results to: {output_path}")


# === 主入口 ===
if __name__ == "__main__":
    run_system(
        "dataset/msr0.csv",
        capacity_list=[0.1],   # 可配置 [0.05, 0.1, 0.5, 1, 2]
        fixed_half_list=[64]
    )